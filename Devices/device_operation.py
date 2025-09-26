import csv
from io import StringIO
import json
from django.forms import modelformset_factory
from django.views import View
from django.views.generic import TemplateView
from django.views.generic.edit import UpdateView, DeleteView
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.http import HttpResponseBadRequest, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.db import transaction
from django.urls import reverse_lazy
from django.contrib.auth.decorators import login_required


from Devices.Devices_connect import NetworkDevice
from Devices.flows_utils import delete_flow, flow_from_file, get_device_status, get_nodes  
from .device_registrations_utils import process_openflow_devices,  process_ssh_devices  
from .forms import ApparatoForm, ApparatoUpdateForm
from .models import  * 

@method_decorator(login_required, name='dispatch')
class DeviceRegistrationView(View):
    template_name = 'Devices/device_registration.html'

    def get(self, request, *args, **kwargs):
        DeviceFormSet = modelformset_factory(Apparato, form=ApparatoForm, extra=1, can_delete=True)
        formset = DeviceFormSet(queryset=Apparato.objects.none())
        return render(request, self.template_name, {'formset': formset})

    @method_decorator(csrf_exempt)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request, *args, **kwargs):
        if 'submit_form' in request.POST:
            DeviceFormSet = modelformset_factory(Apparato, form=ApparatoForm, extra=0, can_delete=True)
            formset = DeviceFormSet(request.POST)

            if formset.is_valid():
                with transaction.atomic():
                    devices = formset.save()
                    openflow_devices, ssh_devices = [
                        [d.id for d in devices if d.protocol == proto] 
                        for proto in ('OpenFlow', 'SSH')
                    ] 
                    VLAN.objects.bulk_create(
                        [VLAN(device=device, vlan_number=4094, vlan_description="security") for device in devices]
                    )

                    # Initialize session state
                    request.session['processing_state'] = {
                        'ssh': {
                            'pending': ssh_devices,
                            'completed': [],
                            'failed': []
                        },
                        'openflow': {
                            'pending': openflow_devices,
                            'completed': [],
                            'failed': []
                        },
                        'total_devices': len(devices)
                    }
                    request.session.modified = True 
                if ssh_devices:
                    print("Processing SSH devices...")
                    process_ssh_devices(request)
                if openflow_devices:
                    process_openflow_devices(request)
                return redirect('device-list')
            return render(request, self.template_name, {'formset': formset})
    
        return HttpResponseBadRequest("Invalid request")
    

@method_decorator(login_required, name='dispatch')
class DeviceUpdateView(UpdateView):
    model = Apparato
    form_class = ApparatoUpdateForm
    template_name = 'Devices/device_update.html'
    success_url = reverse_lazy('index')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        device = self.get_object()
        has_interfaces = Interfacce.objects.filter(device_id=device.id).exists()
        kwargs['has_interfaces'] = has_interfaces
        return kwargs

    def form_valid(self, form):
        # device = self.get_object()
        device = form.save(commit=False)
        has_interfaces = Interfacce.objects.filter(device_id=device.id).exists()
        # Server-side enforcement (protection from tampering)
        if has_interfaces:
            form.instance.protocol = device.protocol
            form.instance.device_type = device.device_type
        if  form.cleaned_data['ssh_password']: 
            device.ssh_password = device._encrypt(form.cleaned_data['ssh_password'])
        if  form.cleaned_data['enable_password']: 
            device.enable_password = device._encrypt(form.cleaned_data['enable_password'])
        device.save()
        return super().form_valid(form)

@method_decorator(login_required, name='dispatch')
class DeviceCSVImportView(View):
    def post(self, request, *args, **kwargs):
        if request.FILES.get('csv_file'):
            try:
                csv_file = request.FILES['csv_file']
                content = csv_file.read().decode('utf-8')
                lines = content.strip().splitlines()

                # Check if file has at least header + 1 data row
                if len(lines) < 2:
                    return JsonResponse({
                        'status': 'error',
                        'message': 'CSV file must contain at least a header and one data row.'
                    }, status=400)

                reader = csv.DictReader(StringIO(content))
                devices = []

                for row in reader:
                    devices.append({
                        'device_name': row.get('device_name', '').strip(),
                        'ip_address': row.get('ip_address', '').strip(),
                        'device_type': row.get('device_type', '').strip(),
                        'protocol': row.get('protocol', 'SSH').strip(),
                        'device_layer': row.get('device_layer', 'L2').strip(),
                        'ssh_username': row.get('ssh_username', '').strip(),
                        'ssh_password': row.get('ssh_password', '').strip(),
                        'enable_password': row.get('enable_password', '').strip(),
                    })

                return JsonResponse({'status': 'success', 'devices': devices})

            except Exception as e:
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

        return JsonResponse({'status': 'error', 'message': 'Invalid request'}, status=400) 

@method_decorator(login_required, name='dispatch')
class DeviceListView(TemplateView):
    """Main interface configuration dashboard"""
    template_name = 'Devices/device_list.html'    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        apparati = Apparato.objects.all().order_by("device_name")  # Get all model instances
        formset_data = []
        for device in apparati:
            formset_data.append({
                'id': device.id,
                'device_name': device.device_name,
                'ip_address': device.ip_address,
                'device_type': device.device_type,
                "protocol":  device.protocol,
                "device_layer":  device.device_layer,
            })
        context['devices'] = formset_data
        return  context

@method_decorator(login_required, name='dispatch')
# class DeviceDeleteView(DeleteView):
#     model = Apparato
#     success_url = reverse_lazy('device-list')  # Adjust name
#     template_name = 'devices/device_confirm_delete.html'  # Not used with modal, but required


#     def delete(self, request, *args, **kwargs):
#         device = self.get_object()
#         # check if we should  delete config from device
#         print(f"Device to delete: {device.device_name} (ID: {device.id})")
#         print(f"POST data: {request.POST}")
#         print('postdata', dict(request.POST))
#         print(request.POST, request.POST.get('delete_config'))
#         delete_config_flag = request.POST.get('delete_config', 'False') == 'True'
#         print(f"Delete config flag: {delete_config_flag}")
#         # return super().delete(request, *args, **kwargs) 

@method_decorator(login_required, name='dispatch')
class DeviceDeleteView(DeleteView):
    model = Apparato
    success_url = reverse_lazy('device-list')
    template_name = 'devices/device_confirm_delete.html'

    def post(self, request, *args, **kwargs):
        print("=== POST METHOD CALLED ===")
        print(f"POST data: {dict(request.POST)}")
        return self.delete(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs): 
        print("=== DELETE METHOD CALLED ===")
        device = self.get_object()

        # --- Pre-deletion logic ---
        if device.protocol == 'OpenFlow':
            print(f"Device to delete: {device.device_name} (ID: {device.id})")
            print(f"POST data: {request.POST}")
            node_id = f"openflow:{device.datapath_id}"
            conf_file = Configfile.objects.filter(device=device).first()

            if request.POST.get('delete_config') == 'true':
                if conf_file and conf_file.conf_file:
                    print("Deleting flows from config file...", conf_file.conf_file)
                    try:
                        # with conf_file.conf_file.open('r') as f:
                        #     file_data = json.load(f)
                        # flows = file_data.get('flows', [])
                        # for flow in flows:
                            # delete_flow(node_id, flow.get('table_id', 0), flow.get('id'))
                        for interface in Interfacce.objects.filter(device=device):
                            flow_id = f"vlan-on-interface-{interface.interface_name}"
                            delete_flow(node_id, 0, flow_id)
                        for other_flow in ["default_flow", f"vlan_isolation_{node_id}", f"forwarding_vlan_{node_id}"]:
                            delete_flow(node_id, 1, other_flow)
                    except Exception as e:
                        print(f"Error reading config file: {str(e)}")
                else:
                    try:
                        for interface in Interfacce.objects.filter(device=device):
                            flow_id = f"vlan_on_interface_{interface.interface_name}"
                            delete_flow(node_id, 0, flow_id)
                        for other_flow in ["default_flow", f"vlan_isolation_{node_id}"]:
                            delete_flow(node_id, 1, other_flow)
                        for vlan in VLAN.objects.filter(device=device):
                            flow_id = f"table1-vlan{vlan.vlan_number}-normal"
                            delete_flow(node_id, 1, flow_id)
                    except Exception as e:
                        print(f"Error deleting flows without config file: {str(e)}")

        elif device.protocol == 'SSH':
            print(f"Device to delete1: {device.device_name} (ID: {device.id})")
            print(f"POST data: {request.POST}")
            print(f"Delete config value: '{request.POST.get('delete_config')}'")
            
            if request.POST.get('delete_config') == 'true': 
                print("Deleting VLANs and updating interfaces...")
                vlans = VLAN.objects.filter(device=device)
                print(f"VLANs to remove: {vlans}")
                vlans = [vlan.vlan_number for vlan in vlans]
                print(f"VLAN numbers to remove: {vlans}")
                interfaces = Interfacce.objects.filter(device=device, vlan__isnull=False) 
                interfaces = [interface.interface_name for interface in interfaces]
                
                try:
                    device_params = {
                            "host": device.ip_address,
                            "device_type": device.device_type,
                            "username": device.ssh_username,
                            "password": device.decrypted_ssh_password,
                            "secret": device.decrypted_enable_password,
                        }
                    netdev = NetworkDevice(device_params)
                    if  vlans:
                        print(f"Removing VLANs: {vlans}")
                        try:
                            netdev.delete_vlan([30, 60, 100]) 
                            # netdev.delete_vlan(vlans) 

                        except Exception as e:
                            print(f"SSH connection error: {str(e)}") 
                    if  interfaces:
                        print(f"Updating interfaces: {interfaces}")
                        try:
                            list_interfaces = [{"interface_name": interface, "vlan_id": 1} for interface in interfaces]
                            netdev.assign_interf_vlan_access(list_interfaces)  # Remove VLAN assignment

                        except Exception as e:
                            print(f"SSH connection error: {str(e)}")
                except Exception as e:
                    print(f"SSH connection error: {str(e)}")
            # only delete local DB records, not device config
            else:
                print("Skipping VLAN and interface updates as per user request.")
                
        # --- Simulated deletion (skip actual database delete) ---
        print("Simulated deletion, not deleting object")
        super().delete(request, *args, **kwargs)
        return redirect(self.success_url)


# class DeviceDeleteView(DeleteView):
#     model = Apparato
#     success_url = reverse_lazy('device-list')
#     template_name = 'devices/device_confirm_delete.html'

#     def get(self, request, *args, **kwargs):
#         print("=== GET METHOD CALLED ===")
#         return super().get(request, *args, **kwargs)

#     def post(self, request, *args, **kwargs):
#         print("=== POST METHOD CALLED ===")
#         print(f"POST data: {dict(request.POST)}")
#         return self.delete(request, *args, **kwargs)

#     def delete(self, request, *args, **kwargs):
#         print("=== DELETE METHOD CALLED ===")
#         device = self.get_object()
#         print(f"Device to delete: {device.device_name} (ID: {device.id})")
#         print(f"POST data: {dict(request.POST)}")
#         print(f"Delete config value: '{request.POST.get('delete_config')}'")
        
#         delete_config_flag = request.POST.get('delete_config', 'False') == 'True'
#         print(f"Delete config flag: {delete_config_flag}")

#         # TEMPORARY: Prevent deletion for testing
#         print("=== REDIRECTING TO PREVENT DELETION ===")
#         return redirect('device-list')

@method_decorator(login_required, name='dispatch')
class DeviceStatusBatchView(View):
    def get(self, request,device_id = None, **kwargs):
        device_id = device_id or request.GET.get('device_id')
        if device_id:
            device = Apparato.objects.filter(id=device_id).first()
            devices = [device] if device else [] 
        else: 
            devices = Apparato.objects.all()
        response_data = []
        
        for device in devices:
            print(f"Checking status for device ID: {device}")
            # Use cache to avoid repeated checks within 2 minutes
            cache_key = f"device_status_{device.id}"
            cached_status = cache.get(cache_key)

            if cached_status is not None:
                status = cached_status
            else:
                if device.protocol == "SSH":
                    status = self.check_ssh_device(device)
                elif device.protocol == "OpenFlow":
                    status = self.check_openflow_device(device)
                else:
                    status = "unknown"
                
                # Cache for 2 minutes
                cache.set(cache_key, status, timeout=60)

            response_data.append({
                "id": device.id,
                "device_name": device.device_name,
                "status": status,
                "protocol": device.protocol,
            })
        print(f"Device status response: {response_data}")
        return JsonResponse(response_data, safe=False)

    def check_ssh_device(self, device):
        print("device", device)
        try:
            device_params = {
                "host": device.ip_address,
                "device_type": device.device_type,
                "username": device.ssh_username,
                "password": device.decrypted_ssh_password,
                "secret": device.decrypted_enable_password,
            }
            print("device_params", device_params)
            # Create and connect the device
            SSH_device = NetworkDevice(device_params)
            SSH_device.connect()
            SSH_device.disconnect()
            return "up"
        except Exception as  e:
            print(f"SSH connection failed for {device.ip_address}: {str(e)}")
            return "down"

    def check_openflow_device(self, device):
        try:
            return get_device_status(device.ip_address) or "down"
        except Exception:
            return "down"

@method_decorator(login_required, name='dispatch')
class DeviceListInventoryView(DeviceListView):
    template_name = 'Devices/device_inventory.html'
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        apparati = Apparato.with_configuration_state().order_by("device_name")

        formset_data = []
        for device in apparati:
            formset_data.append({
                'id': device.id,
                'device_name': device.device_name,
                'ip_address': device.ip_address,
                'device_type': device.device_type,
                'protocol': device.protocol,
                'configuration_state': device.configuration_state,
            })
        context['devices'] = formset_data 
        return context

@method_decorator(login_required, name='dispatch')
class DeviceConfigCli(View):
    def get(self, request, *args, **kwargs):
        device_id = request.GET.get('device_id')
        print(f"Fetching device config for ID: {device_id}")
        if not device_id:
            return JsonResponse({'error': 'Device ID is required'}, status=400)

        device = Apparato.objects.filter(id=device_id).first()
        if not device:
            return JsonResponse({'error': 'Device not found'}, status=404)

        try:
            netdev = NetworkDevice({
                "host": device.ip_address,
                "device_type": device.device_type,
                "username": device.ssh_username,
                "password": device.decrypted_ssh_password,
                "secret": device.decrypted_enable_password,
            })
            config = netdev.get_device_config()
            print(f"Device config fetched for ID {device_id}: {config}")
            return JsonResponse({'vlan_data': config[0], 'interfaces_data': config[1]}, status=200)
        except Exception as e: 
            print(f"Error fetching device config: {str(e)}")
            print(f"Failed to fetch device config for ID {device_id}: {str(e)}")
            return JsonResponse({'error': str(e)}, status=500)
        
@method_decorator(login_required, name='dispatch')
class DeviceConfigDisplay(View):
    template_name = 'devices/device_configuration.html'
    
    def get(self, request, *args, **kwargs):
        """Handle GET requests - show the VLAN list"""
        context = {
            
            'devices': Apparato.objects.all().exclude(protocol='OpenFlow').order_by('device_name'),
        }
        return render(request, self.template_name, context)
