import json
from django import conf
from django.views import View
from django.shortcuts import render, redirect
from django.contrib import messages
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
import requests
from Devices.flows_utils import flow_from_file
from Devices.forms import ConfigFileUploadForm
from Devices.models import Configfile, Apparato
from Devices.Devices_connect import NetworkDevice

@method_decorator(login_required, name='dispatch')
class ConfigFileUploadView(View):
    template_name = 'Devices/upload_configfile.html'

    def get_device(self):
        device_id = self.kwargs.get('device_id') or self.request.GET.get('device')
        if device_id:
            return Apparato.objects.filter(id=device_id).first()
        return None

    def get(self, request, *args, **kwargs):
        selected_device = self.get_device()
        form = ConfigFileUploadForm()
        context = {
            'form': form,
            'selected_device': selected_device,
            'devices': Apparato.objects.all().order_by('device_name'),
            'show_device_select': 'device_id' not in kwargs
        }
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        selected_device = self.get_device()
        form = ConfigFileUploadForm(request.POST, request.FILES)
        if not selected_device:
            messages.error(request, 'No device selected.')
            return self.render_form(request, form) 
        if form.is_valid():
            configfile = form.save(commit=False)
            configfile.device = selected_device
            if selected_device.protocol == 'SSH':
                try:
                    netdev = NetworkDevice({
                    "host": selected_device.ip_address,
                    "device_type": selected_device.device_type,
                    "username": selected_device.ssh_username,
                    "password": selected_device.decrypted_ssh_password,
                    "secret": selected_device.decrypted_enable_password,
                    })
                    # Use the uploaded file before saving to DB
                    uploaded_file = request.FILES.get('conf_file')
                    if uploaded_file:
                        # You may need to read the file content
                        try:
                            netdev.additionalConfig(uploaded_file)
                            messages.success(request, 'Configuration sent to device.')
                        except Exception as config_error:
                            messages.warning(request, f'Error sending configuration: {str(config_error)}')
                except Exception as e:
                    messages.warning(request, f'SSH failed: {str(e)}')
                configfile.save()
                messages.success(request, 'File uploaded successfully.')
                return redirect('configfile-upload')
            
            elif selected_device.protocol == 'OpenFlow':
                try:
                    if 'conf_file' not in request.FILES:
                        messages.error(request, 'il file di configurazione non è stato caricato.')
                        return self.render_form(request, form) 
                    config_file = request.FILES['conf_file']
                    # Process the uploaded file as needed for OpenFlow
                    # For example, read its content or send it to the device 
                    config_data = config_file.read().decode('utf-8')
                    config_data = json.loads(config_data)
                    print(" config_data", config_data)
                    # Ensure the device has a datapath_id
                    device = Apparato.objects.get(id=selected_device.id)
                    node_id = f"openflow:{device.datapath_id}"
                    flows = config_data.get('flows', [])
                    if not flows:
                        messages.error(request, 'No flows found in the uploaded configuration file.')
                        return self.render_form(request, form)

                    # 6. Process each flow individually
                    
                    flows = config_data.get('flows', [])
                    successful_flows = []
                    failed_flows = [] 
                    for flow in flows:
                        flow_id = flow.get('id') 
                        table_id = flow.get('table_id',  0 )

                        if not flow_id:
                            failed_flows.append({
                                'flow': flow,
                                'error':  "Manca l'ID del flusso"
                            }) 
                            continue
                        try: 
                            if  isinstance(flow_id, str) and  not  flow_id.isdigit():
                                if not  flow.get('flow-name'):
                                    flow['flow-name'] = flow_id
                            elif  isinstance(flow_id, str):
                                flow['flow_id'] = flow_id
                            response = flow_from_file(node_id, table_id, flow_id, {"flow": flow}) 
                            if response.status_code in [200, 201]:
                                successful_flows.append(flow)
                            else:
                                failed_flows.append({
                                    'flow': flow,
                                    'error': f"aggiungimento fallito: {response.text}"
                                })
                        except requests.RequestException as req_err:
                            failed_flows.append({
                                'flow': flow,
                                'error': f"Request error: {str(req_err)}"
                            })
                        configfile.save()
                    # 7. If there are failed flows, show an error message
                    if failed_flows:
                        messages.error(request, 'Alcuni flussi non sono stati elaborati:')
                        for failed in failed_flows:
                            messages.error(request, f"Flow: {failed['flow']}, Error: {failed['error']}")
                        return self.render_form(request, form)

                    # 8. If all flows are successful, show a success message
                    messages.success(request, 'Flussi elaborati con successo.')
                    return redirect('configfile-upload')
                except json.JSONDecodeError:
                    messages.error(request, 'il file di configurazione non è in formato JSON valido.')
        else:
            messages.error(request, 'Error uploading file.')
        return self.render_form(request, form)

    def render_form(self, request, form):
        selected_device = self.get_device()
        context = {
            'form': form,
            'selected_device': selected_device,
            'devices': Apparato.objects.all().order_by('device_name'),
            'show_device_select': 'device_id' not in self.kwargs
        }
        return render(request, self.template_name, context)
