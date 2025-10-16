import csv
from io import StringIO
import json
from django.forms import modelformset_factory
from django.views import View
from django.views.generic import TemplateView
from django.views.generic.edit import UpdateView, DeleteView
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.contrib import messages
from django.http import HttpResponseBadRequest, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.db import transaction
from django.urls import reverse_lazy
from django.contrib.auth.decorators import login_required
from Devices.Devices_connect import NetworkDevice
from Devices.flows_utils import    get_device_status
from .device_registrations_utils import process_openflow_devices,  process_ssh_devices  
from .forms import ApparatoForm, ApparatoUpdateForm
from .models import  * 

@method_decorator(login_required, name='dispatch')
class DeviceRegistrationView(View):
    """
    DeviceRegistrationView handles the registration of network devices via a formset.
    Attributes:
        template_name (str): Path to the HTML template for device registration.
    Methods:
        get(request, *args, **kwargs):
            Renders the device registration formset for new device entries.
        dispatch(*args, **kwargs):
            Overrides the default dispatch method to exempt CSRF protection.
        post(request, *args, **kwargs):
            Processes submitted device registration forms:
                - Validates and saves device data atomically.
                - Categorizes devices by protocol (OpenFlow, SSH).
                - Creates a default security VLAN for each device.
                - Initializes session state for device processing.
                - Triggers processing functions for SSH and OpenFlow devices.
                - Redirects to the device list on success.
            Returns a bad request response for invalid submissions.
    """
    template_name = 'Devices/device_registration.html'

    def get(self, request, *args, **kwargs):
        """Render an empty device registration formset.

        Args:
            request (HttpRequest): The incoming request.

        Returns:
            HttpResponse: Rendered registration page with an empty formset.
        """
        DeviceFormSet = modelformset_factory(Apparato, form=ApparatoForm, extra=1, can_delete=True)
        formset = DeviceFormSet(queryset=Apparato.objects.none())
        return render(request, self.template_name, {'formset': formset})

    @method_decorator(csrf_exempt)
    def dispatch(self, *args, **kwargs):
        """Override dispatch to exempt CSRF for specific POST handling.

        This view intentionally exempts CSRF to allow session-driven background processing.
        """
        return super().dispatch(*args, **kwargs)

    def post(self, request, *args, **kwargs):
        """Process posted device registration forms.

        Validates the formset, saves devices atomically, creates a default security VLAN
        for each device and initializes session state used by background processors.

        Args:
            request (HttpRequest): The incoming POST request containing the formset data.

        Returns:
            HttpResponseRedirect or HttpResponse: Redirects to device list on success; renders the form with errors otherwise.
        """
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
                        [VLAN(device=device, vlan_number=999, vlan_description="security") for device in devices]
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
    """
    View for updating an Apparato device instance.
    Inherits from Django's UpdateView and uses ApparatoUpdateForm for validation.
    Renders the 'Devices/device_update.html' template and redirects to 'index' on success.
    Methods:
        get_form_kwargs():
            Extends form kwargs with 'has_interfaces', indicating if the device has related Interfacce objects.
        form_valid(form):
            Handles form submission:
                - Enforces server-side protection for protocol and device_type fields if interfaces exist.
                - Encrypts and updates ssh_password and enable_password if provided.
                - Saves the device instance and proceeds with the default form_valid behavior.
    """
    model = Apparato
    form_class = ApparatoUpdateForm
    template_name = 'Devices/device_update.html'
    success_url = reverse_lazy('index')

    def get_form_kwargs(self):
        """Return kwargs for the update form, injecting 'has_interfaces'.

        Returns:
            dict: Form kwargs including 'has_interfaces' boolean which disables some fields when true.
        """
        kwargs = super().get_form_kwargs()
        device = self.get_object()
        has_interfaces = Interfacce.objects.filter(device_id=device.id).exists()
        kwargs['has_interfaces'] = has_interfaces
        return kwargs

    def form_valid(self, form):
        """Handle a valid update form by encrypting passwords and saving the device.

        The method enforces protection of protocol and device_type when the device has interfaces,
        and encrypts any provided SSH/enable passwords before saving.

        Args:
            form (ModelForm): The validated form instance.

        Returns:
            HttpResponseRedirect: Result of the parent form_valid() method (redirect to success_url).
        """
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
    """
        DeviceCSVImportView handles CSV file uploads for device import.
        POST:
            - Expects a file upload with key 'csv_file' containing device data in CSV format.
            - Validates that the file contains at least a header and one data row.
            - Parses the CSV and extracts device information fields:
                - device_name
                - ip_address
                - device_type
                - protocol (defaults to 'SSH' if missing)
                - ssh_username
                - ssh_password
                - enable_password
            - Returns a JSON response with the parsed devices on success.
            - Returns error messages in JSON format for invalid files or exceptions.
        Decorators:
            - Requires user authentication (login_required).
    """
    def post(self, request, *args, **kwargs):
        """Handle CSV upload and parse devices from the uploaded file.

        Expects a multipart POST with a file field named 'csv_file'. The CSV must include a header
        row and at least one data row. Parsed device dicts are returned as JSON on success.

        Args:
            request (HttpRequest): Incoming POST request containing the uploaded CSV file.

        Returns:
            JsonResponse: On success returns {'status': 'success', 'devices': [...]},
                on failure returns {'status': 'error', 'message': ...} with an appropriate HTTP status.
        """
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
    """
    Displays the main interface configuration dashboard for devices.

    Attributes:
        template_name (str): The template used to render the device list view.

    Methods:
        get_context_data(**kwargs):
            Retrieves all Apparato instances, orders them by device name, and prepares
            a list of device data dictionaries to be passed to the template context
            under the 'devices' key.
    """
    template_name = 'Devices/device_list.html'    
    def get_context_data(self, **kwargs):
        """Build the context data for the devices list template.

        Aggregates active Apparato instances and transforms them into a list of serializable
        dictionaries used by the template.

        Returns:
            dict: Template context containing a 'devices' key with list of device dicts.
        """
        context = super().get_context_data(**kwargs)
        apparati = Apparato.active.all().order_by("device_name")  # Only non-deleted devices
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
        return context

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
    """DeviceDeleteView handles the deletion of Apparato devices using a soft-delete approach.
    This view extends Django's DeleteView to override the default deletion behavior.
    Instead of removing the Apparato instance from the database, it sets the `is_deleted`
    attribute to True, effectively marking the device as deleted while retaining its data.
    Attributes:
        model (Apparato): The model class representing the device.
        success_url (str): URL to redirect to after successful deletion.
        template_name (str): Template used to confirm device deletion.
    Methods:
        post(request, *args, **kwargs): Handles POST requests to perform the soft-delete.
            - Marks the device as deleted by setting `is_deleted=True`.
            - Saves the updated device instance.
            - Redirects to the success URL.
    """
    
    model = Apparato
    success_url = reverse_lazy('device-list')
    template_name = 'Devices/device_confirm_delete.html'

    def post(self, request, *args, **kwargs):
        """Handle POST for device deletion.

        This view implements a soft-delete by setting `is_deleted=True` on the target Apparato and saving.

        Args:
            request (HttpRequest): Incoming POST which may include deletion options.

        Returns:
            HttpResponseRedirect: Redirects to `success_url` after marking the device deleted.
        """
        device = self.get_object()
        # Soft-delete: mark the device as deleted instead of removing from DB
        try:
            device.is_deleted = True
            device.save()
        except Exception as e:
            raise e

        return redirect(self.success_url)
        #
        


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
    """
    View to retrieve the status of one or multiple network devices.
    Methods
    -------
    get(request, device_id=None, **kwargs):
        Handles GET requests to fetch the status of devices.
        If a device_id is provided, returns the status for that device;
        otherwise, returns the status for all devices.
        Uses caching to avoid repeated status checks within a short interval.
    check_ssh_device(device):
        Checks the status of a device using the SSH protocol.
        Attempts to connect to the device via SSH and returns "up" if successful,
        otherwise returns "down".
    check_openflow_device(device):
        Checks the status of a device using the OpenFlow protocol.
        Returns the device status if available, otherwise returns "down".
    """
    
    def get(self, request,device_id = None, **kwargs):
        """Return status information for one or multiple devices.

        If a `device_id` is provided (either as a path parameter or query parameter),
        the status for that single device is returned. Otherwise the status for all
        active devices is returned. Results are cached briefly to avoid repeated probes.

        Args:
            request (HttpRequest): Incoming request, may include 'device_id' query parameter.
            device_id (int|None): Optional device id to filter the result to one device.

        Returns:
            JsonResponse: A JSON array of device status objects.
        """
        device_id = device_id or request.GET.get('device_id')
        if device_id:
            # Use the 'active' manager so we only return non-deleted (active) devices
            device = Apparato.active.filter(id=device_id).first()
            devices = [device] if device else [] 
        else: 
            devices = Apparato.active.all()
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
        return JsonResponse(response_data, safe=False)

    def check_ssh_device(self, device):
        """Check device reachability using SSH.

        Attempts to establish an SSH connection using NetworkDevice. If connection
        and immediate disconnect succeed the device is considered 'up'. Exceptions
        are caught and treated as a 'down' status.

        Args:
            device (Apparato): The device instance to check.

        Returns:
            str: 'up' if SSH connection succeeded, otherwise 'down'.
        """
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
        """Check device status via OpenFlow controller utilities.

        Uses the project's `get_device_status` helper to query the OpenFlow controller
        for the device status. Any exceptions are converted to a 'down' status.

        Args:
            device (Apparato): The device instance to check.

        Returns:
            str: Status string (e.g., 'up' or 'down').
        """
        try:
            return get_device_status(device.ip_address) or "down"
        except Exception:
            return "down"

@method_decorator(login_required, name='dispatch')
class DeviceListInventoryView(DeviceListView):
    """
    View for displaying a list of devices with their inventory details.
    Attributes:
        template_name (str): The template used to render the device inventory view.
    Methods:
        get_context_data(**kwargs):
            Extends the context data with a list of devices, each represented as a dictionary
            containing device details such as id, name, IP address, type, protocol, and configuration state.
            The devices are retrieved using Apparato.with_configuration_state() and ordered by device name.
    """
    template_name = 'Devices/device_inventory.html'
    def get_context_data(self, **kwargs):
        """Build context data for the inventory listing template.

        Returns a list of devices enriched with their configuration state to be rendered
        in the inventory template.

        Returns:
            dict: Template context containing a 'devices' key with device dictionaries.
        """
        context = super().get_context_data(**kwargs)

        apparati = Apparato.with_configuration_state().filter(is_deleted=False).order_by("device_name")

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
    """
    DeviceConfigCli is a Django class-based view that handles GET requests to fetch the configuration of a network device.
    Methods:
        get(request, *args, **kwargs):
            Retrieves the device ID from the request's query parameters.
            - Validates the presence of the device ID.
            - Fetches the device object from the database using the provided ID.
            - If the device exists, establishes a connection using NetworkDevice and retrieves its configuration.
            - Returns the VLAN and interface data in a JSON response.
            - Handles errors and returns appropriate JSON error responses with status codes.
    Returns:
        JsonResponse containing device configuration data or error messages.
    """
    def get(self, request, *args, **kwargs):
        """Fetch and return the device configuration via SSH.

        Args:
            request (HttpRequest): Incoming GET request. Requires 'device_id' query parameter.

        Returns:
            JsonResponse: On success returns {'vlan_data': ..., 'interfaces_data': ...}.
                If the device is missing or an error occurs an error JSON with the
                appropriate HTTP status is returned.
        """
        device_id = request.GET.get('device_id')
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
            return JsonResponse({'vlan_data': config[0], 'interfaces_data': config[1]}, status=200)
        except Exception as e: 
            return JsonResponse({'error': str(e)}, status=500)
        
@method_decorator(login_required, name='dispatch')
class DeviceConfigDisplay(View):
    """
    View for displaying device configurations excluding devices using the 'OpenFlow' protocol.
    Attributes:
        template_name (str): The path to the template used for rendering the device configuration page.
    Methods:
        get(request, *args, **kwargs):
            Handles GET requests by retrieving all Apparato objects that do not use the 'OpenFlow' protocol,
            ordered by device name, and renders them in the specified template.
    """
    template_name = 'Devices/device_configuration.html'
    
    def get(self, request, *args, **kwargs):
        """Handle GET requests - show the VLAN list"""
        context = {
            
            'devices': Apparato.objects.all().exclude(protocol='OpenFlow').order_by('device_name'),
        }
        return render(request, self.template_name, context)
