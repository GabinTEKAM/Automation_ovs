import json
from django import conf
from django.views import View
from django.shortcuts import render, redirect
from django.contrib import messages
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
import requests
from Devices.flows_utils import  delete_flow_robust, flow_from_file
from Devices.forms import ConfigFileUploadForm
from Devices.models import Apparato, Configfile
from Devices.Devices_connect import NetworkDevice
from django.http import JsonResponse

@method_decorator(login_required, name='dispatch')
class ConfigFileUploadView(View):
    """View for handling configuration file uploads for network devices.

    This view supports both GET and POST requests:
    - GET: Renders the configuration file upload form, optionally pre-selecting a device.
    - POST: Handles the upload and processing of configuration files for devices using either SSH or OpenFlow protocols.
    Key Methods:
    -----------
    - get_device(): Retrieves the selected device from URL kwargs or GET parameters.
    - get(): Renders the upload form with device selection.
    - post(): Processes the uploaded configuration file:
        - For SSH devices: Sends the configuration to the device using SSH.
        - For OpenFlow devices: Parses the uploaded JSON file, processes each flow, and sends them to the device.
        - Handles AJAX requests with JSON responses for success or error cases.
    - render_form(): Helper to render the form with context.
    Attributes:
    -----------
    - template_name: Path to the template used for rendering the upload form.
    Context Variables:
    ------------------
    - form: The configuration file upload form.
    - selected_device: The device selected for configuration.
    - devices: List of all available devices.
    - show_device_select: Boolean indicating whether to show the device selection dropdown.
    Error Handling:
    ---------------
    - Provides user-friendly error messages for missing device selection, invalid file formats, and flow processing failures.
    - Supports both standard and AJAX requests with appropriate responses.
    """
    template_name = 'Devices/upload_configfile.html'

    def get_device(self):
        """Retrieve the selected device from URL kwargs or GET params.

        Returns:
            Apparato or None: Selected device instance or None when not provided.
        """
        device_id = self.kwargs.get('device_id') or self.request.GET.get('device')
        if device_id:
            return Apparato.objects.filter(id=device_id).first()
        return None

    def get(self, request, *args, **kwargs):
        """Render the configuration file upload form.

        Args:
            request (HttpRequest): Incoming GET request.

        Returns:
            HttpResponse: Rendered upload form template with device context.
        """
        selected_device = self.get_device()
        form = ConfigFileUploadForm()
        context = {
            'form': form,
            'selected_device': selected_device,
            'devices': Apparato.active.all().order_by('device_name'),
            'show_device_select': 'device_id' not in kwargs
        }
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        """Handle uploaded configuration file and apply it to the selected
        device.

        Supports both SSH and OpenFlow devices. For SSH devices, the uploaded file
        is applied via Netmiko. For OpenFlow devices, the uploaded JSON file is
        parsed and flows are pushed to the controller.

        Args:
            request (HttpRequest): Incoming POST with form data and files.

        Returns:
            HttpResponse or JsonResponse: Redirect or JSON response depending on request type.
        """
        selected_device = self.get_device()
        form = ConfigFileUploadForm(request.POST, request.FILES)
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' 
        if not selected_device:
            if is_ajax:
                return JsonResponse({'error': 'Apparato non selezionato.'}, status=400)
            messages.error(request, 'Nessun apparato selezionato.')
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
                            if is_ajax:
                                return JsonResponse({'success': True, 'message': 'Configurazione inviata con successo.'})
                        except Exception as config_error:
                            if is_ajax:
                                return JsonResponse({'success': False, 'message': f'Error sending configuration: {str(config_error)}'}, status=400)
                except Exception as e:
                    if is_ajax:
                        return JsonResponse({'success': False, 'message': f'SSH failed: {str(e)}'}, status=400)
                configfile.save()
                if is_ajax:
                    return JsonResponse({'success': True, 'message': 'il file è stato caricato con successo.'})
                return redirect('configfile-upload')
            
            elif selected_device.protocol == 'OpenFlow':
                try:
                    if 'conf_file' not in request.FILES:
                        if is_ajax:
                            return JsonResponse({'success': False, 'message': 'il file di configurazione non è stato caricato.'}, status=400)
                        return self.render_form(request, form) 
                    config_file = request.FILES['conf_file']
                    # Process the uploaded file as needed for OpenFlow
                    # For example, read its content or send it to the device 
                    config_data = config_file.read().decode('utf-8')
                    config_data = json.loads(config_data)
                    # Ensure the device has a datapath_id
                    device = Apparato.active.get(id=selected_device.id)
                    node_id = f"openflow:{device.datapath_id}"
                    flows = config_data.get('flows', [])
                    if not flows:
                        if is_ajax:
                            return JsonResponse({'success': False, 'message': 'Nessun flusso trovato nel file di configurazione caricato.'}, status=400)
                       

                    # 6. Process each flow individually
                    
                    flows = config_data.get('flows', [])
                    successful_flows = []
                    failed_flows = [] 
                    for flow in flows:
                        print("Processing flow:", flow)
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
                            print(f"Processing flow ID: {flow_id} on device {node_id}")
                            print(f"Flow details: {flow}")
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
                    if failed_flows and successful_flows:
                        if is_ajax:
                            return JsonResponse({'success': True, "has_failed": True, 'message': "Ci sono {} flussi non elaborati e {} flussi elaborati.".format(len(failed_flows), len(successful_flows))}, status=200)
                        
                    # 8. If all flows are successful, show a success message
                    if is_ajax:
                        return JsonResponse({'success': True,"has_failed": False, 'message': 'Flussi elaborati con successo.'})
                except json.JSONDecodeError:
                    if is_ajax:
                        return JsonResponse({'success': False, 'message': 'il file di configurazione non è in formato JSON valido.'}, status=400)
        else:
            if is_ajax:
                return JsonResponse({'success': False, 'message': 'Errore durante il caricamento del file.'}, status=400)
        return self.render_form(request, form)

    def render_form(self, request, form):
        """Render helper used when returning the upload form with context.

        Args:
            request (HttpRequest): Incoming request.
            form (Form): The form instance to render.

        Returns:
            HttpResponse: Rendered template with the provided form and device context.
        """
        selected_device = self.get_device()
        context = {
            'form': form,
            'selected_device': selected_device,
            'devices': Apparato.active.all().order_by('device_name'),
            'show_device_select': 'device_id' not in self.kwargs
        }
        return render(request, self.template_name, context)

# delete flow  from  file 
def delete_flow_from_file(device):
    """Deletes flows associated with the given device from its configuration
    file.

    This function retrieves the configuration file for the specified device, parses its JSON content,
    and attempts to delete each flow listed in the file by calling the `delete_flow_robust` function.
    The function handles HTTP request errors and reports the status of each flow deletion.
    After processing, it returns a JsonResponse indicating success or failure.

    Args:
        device: The device object for which flows should be deleted. Must have a `datapath_id` attribute.

    Returns:
        JsonResponse: A response object indicating whether the flows were successfully deleted or if the
        configuration file was not found.
    """
    file = Configfile.objects.filter(device=device).first()
    if file:
        file_data = file.read().decode('utf-8')
        # Assuming the file contains JSON data with flows
        node_id = f"openflow:{device.datapath_id}"
        file_data = json.loads(file_data)
        # Remove the flow from the file
        flows = file_data.get('flows', [])
        for flow in flows:
            flow_id = flow.get('id')
            if flow_id:
                try:
                    response = delete_flow_robust(node_id, flow.get('table_id', 0), flow_id) 
                    if response.status_code in [200, 204]:
                        print(f"Flow {flow_id} deleted successfully from device {node_id}.")
                    else:
                        print(f"Failed to delete flow {flow_id} from device {node_id}: {response.text}")
                except requests.RequestException as req_err:
                    print(f"Request error while deleting flow {flow_id}: {str(req_err)}")
        file_data['flows'] = flows
        return JsonResponse({'success': True, 'message': 'Flusso eliminato con successo.'})
    return JsonResponse({'success': False, 'message': 'File di configurazione non trovato.'})
