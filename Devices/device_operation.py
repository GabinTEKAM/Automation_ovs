import csv
from io import StringIO
from django.forms import modelformset_factory
from django.views import View 
from django.views.generic.edit import UpdateView

from django.shortcuts import redirect, render
from django.http import HttpResponseBadRequest, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.db import transaction
from django.urls import reverse_lazy  
from .device_registrations_utils import process_openflow_devices,  process_ssh_devices  
from .forms import ApparatoForm, ApparatoUpdateForm
from .models import  Apparato, Interfacce 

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
                    process_ssh_devices(request)
                if openflow_devices:
                    process_openflow_devices(request)
                return redirect('index')
            return render(request, self.template_name, {'formset': formset})
    
        return HttpResponseBadRequest("Invalid request")
    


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
        device = self.get_object()
        has_interfaces = Interfacce.objects.filter(device_id=device.id).exists()

        # Server-side enforcement (protection from tampering)
        if has_interfaces:
            form.instance.protocol = device.protocol
            form.instance.device_type = device.device_type

        return super().form_valid(form)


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