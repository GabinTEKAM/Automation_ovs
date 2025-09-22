from django.views import View
from django.shortcuts import render, redirect
from django.contrib import messages
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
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
        print("Selected Device:", selected_device)
        print("Form Data:", form.data, form.files)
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
