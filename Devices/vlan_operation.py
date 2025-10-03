from django.http import JsonResponse
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic.edit import UpdateView, DeleteView
from django.forms import BaseModelFormSet, ValidationError, modelformset_factory
from django.contrib import messages
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from Devices.Devices_connect import NetworkDevice
from Devices.flows_utils import vlan_forwarding_flow
from .forms import VlanForm
from .models import VLAN, Apparato


@method_decorator(login_required, name='dispatch')
class VlanCreateView(View):
    """
    View for creating VLANs and associating them with a selected device.
    This view handles both GET and POST requests:
    - GET: Renders a formset for VLAN creation, allowing the user to select a device and input VLAN details.
    - POST: Processes the submitted formset, validates input, saves VLANs to the database, and pushes configuration to the device via SSH or OpenFlow as appropriate.
    Key Methods:
    - get_device(): Retrieves the selected device from URL kwargs or GET parameters.
    - get_formset(data=None): Constructs the VLAN formset, optionally initialized with POST data.
    - get(request, *args, **kwargs): Renders the VLAN creation form.
    - post(request, *args, **kwargs): Handles form submission, validates and saves VLANs, and pushes configuration to the device.
    - render_form(request, formset): Helper to render the form with context.
    Inner Classes:
    - VlanFormSet: Custom formset class with validation to prevent duplicate VLAN numbers and descriptions, and to ensure at least one VLAN is added.
    Context Variables:
    - formset: The VLAN formset for user input.
    - selected_device: The device selected for VLAN creation.
    - devices: List of all available devices for selection.
    - show_device_select: Boolean indicating whether to display the device selector.
    Error Handling:
    - Displays error messages for missing device selection, form validation errors, and exceptions during VLAN creation.
    Template:
    - Renders 'devices/create_vlan.html' with the provided context.
    """
    template_name = 'devices/create_vlan.html'
    
    def get_device(self):
        """Helper method to get the selected device from URL or GET parameter"""
        
        device_id = self.kwargs.get('device_id') or self.request.GET.get('device')
        if device_id:
            return Apparato.objects.filter(id=device_id).first()
        return None
    
    def get_formset(self, data=None):
        """Helper method to create the formset"""
        VLANFormSet = modelformset_factory(
            VLAN,
            form=VlanForm,
            extra=1,
            can_delete=True,
            formset=self.VlanFormSet
        )
        # If data is provided, use it to initialize the formset
        # Otherwise, return an empty formset
        if data:
            return VLANFormSet(data)
        return VLANFormSet(queryset=VLAN.objects.none())
    
    def get(self, request, *args, **kwargs):
        """Handle GET requests - show the form"""
        selected_device = self.get_device()
        formset = self.get_formset()
        
        context = {
            'formset': formset,
            'selected_device': selected_device,
            'devices': Apparato.objects.all().order_by('device_name'),
            # Only show device selector if we didn't come from inventory
            'show_device_select': 'device_id' not in kwargs
        }
        print(f"Context for rendering: {context}")
        # Render the template with the context
        return render(request, self.template_name, context)
    
    def post(self, request, *args, **kwargs):
        """Handle POST requests - process the form"""
        selected_device = self.get_device()
        formset = self.get_formset(request.POST)
        
        if not selected_device:
            messages.error(request, "No device selected.")
            return self.render_form(request, formset)
            
        if formset.is_valid():
            try:
                count = 0
                vlan_objects = formset.save(commit=False)           
                # Save VLANs to the selected device
                for vlan in vlan_objects:
                    vlan.device = selected_device
                    vlan.save()
                    count += 1 
                if selected_device.protocol=='SSH':
                    # Use NetworkDevice to create VLANs via SSH
                    netdev = device_class(selected_device)
                    netdev.create_vlan([{'vlan_id': vlan.vlan_number, 'vlan_name': vlan.vlan_description} 
                                        for vlan in vlan_objects])
                    push_vlan_to_device(vlan_objects, selected_device)
                elif selected_device.protocol=='OpenFlow':
                    node_id = f"openflow:{selected_device.datapath_id}"
                    for vlan in vlan_objects:
                        vlan_id = vlan.vlan_number
                        # vlan_forwarding_flow(node_id, vlan_id)
                return redirect(reverse('vlan-list') + f'?device={selected_device.id}')
                
            except Exception as e:
                print(f"Error creating VLANs: {str(e)}")
                messages.error(request, f"Error creating VLANs: {str(e)}")
        
        # If form is invalid or error occurred
        return self.render_form(request, formset)
    
    def render_form(self, request, formset):
        """Helper method to render the form with context"""
        selected_device = self.get_device()
        context = {
            'formset': formset,
            'selected_device': selected_device,
            'devices': Apparato.objects.all().order_by('device_name'),
            'show_device_select': 'device_id' not in self.kwargs
        }
        return render(request, self.template_name, context)
    
    class VlanFormSet(BaseModelFormSet):
        """Your existing formset validation logic"""
        def clean(self):
            super().clean()
            
            if any(self.errors):
                return

            seen_numbers = set()
            seen_descriptions = set()
            valid_forms = []

            for form in self.forms:
                if form.cleaned_data and not form.cleaned_data.get('DELETE'):
                    vlan_number = form.cleaned_data.get('vlan_number')
                    vlan_description = form.cleaned_data.get('vlan_description')

                    if vlan_number in seen_numbers:
                        form.add_error('vlan_number', f"Duplicate VLAN number '{vlan_number}'")
                        continue

                    if vlan_description and vlan_description.lower() in seen_descriptions:
                        form.add_error('vlan_description', f"Duplicate description '{vlan_description}'")
                        continue

                    seen_numbers.add(vlan_number)
                    seen_descriptions.add(vlan_description.lower())
                    valid_forms.append(form)
            
            if not valid_forms:
                raise ValidationError("Add at least one VLAN") 

@method_decorator(login_required, name='dispatch')   
class VlanListView(View):
    """
    VlanListView displays a list of VLANs for a selected device.
    Attributes:
        template_name (str): Path to the template used for rendering the VLAN list.
    Methods:
        get(request, *args, **kwargs):
            Handles GET requests to display VLANs associated with a selected device.
            - Retrieves the device ID from URL parameters or query string.
            - If a device is selected, fetches its VLANs excluding those with the description 'security'.
            - If no device is selected, lists all devices.
            - Passes the selected device, VLANs, and all devices (ordered by name) to the template context.
    """
    template_name = 'devices/vlan_list.html'
    
    def get(self, request, *args, **kwargs):
        """Handle GET requests - show the VLAN list"""
        device_id = kwargs.get('device_id') or request.GET.get('device')
        selected_device = Apparato.objects.filter(id=device_id).first() if device_id else None
        
        if not selected_device:
            vlans =Apparato.objects.all()
        else:
            vlans = selected_device.vlans.all().exclude(vlan_description='security')
        context = {
            'selected_device': selected_device,
            'vlans': vlans,
            'devices': Apparato.objects.all().order_by('device_name'),
        }
        return render(request, self.template_name, context)

@method_decorator(login_required, name='dispatch')
# class VlanUpdateView(UpdateView):
#     model = VLAN
#     form_class = VlanForm
#     template_name = 'devices/vlan_update.html'
#     def get_success_url(self):
#         # Redirect to the VLAN list for the same device
#         return reverse('vlan-list') + f'?device={self.object.device.id}'
    
#     def form_valid(self, form):
#         response = super().form_valid(form)  # Save to DB first

#         vlan = self.object
#         device = vlan.device

#         if device.protocol == 'SSH':
#             try:
#                 netdev = device_class(device)
#                 # Push the updated VLAN to the device
#                 netdev.create_vlan([{'vlan_id': vlan.vlan_number, 'vlan_name': vlan.vlan_description}])
#             except Exception as e:
#                 messages.warning(self.request, f"VLAN saved, but SSH failed: {str(e)}")
#         return response

# views.py (updated for modal support)
@method_decorator(login_required, name='dispatch')
class VlanUpdateView(UpdateView):
    model = VLAN
    form_class = VlanForm
    
    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        print("self.object", self.object)
        form = self.get_form()
        
        if form.is_valid():
            return self.form_valid(form)
        else:
            return self.form_invalid(form)

    def form_valid(self, form):
        self.object = form.save()
        device = self.object.device
        warning_message = None
        
        # if device.protocol == 'SSH':
        #     try:
        #         netdev = device_class(device)
        #         netdev.create_vlan([{
        #             'vlan_id': self.object.vlan_number, 
        #             'vlan_name': self.object.vlan_description
        #         }])
        #     except Exception as e:
        #         warning_message = f"VLAN saved, but SSH failed: {str(e)}"
        
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            response_data = {
                'success': True,
                'message': 'VLAN updated successfully',
                'warning': warning_message,
                'redirect_url': reverse('vlan-list') + f'?device={self.object.device.id}'
            }
            return JsonResponse(response_data)
        else:
            if warning_message:
                messages.warning(self.request, warning_message)
            return super().form_valid(form)

    def form_invalid(self, form):
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'errors': form.errors.get_json_data()
            }, status=400)
        else:
            return super().form_invalid(form)

    def get_success_url(self):
        return reverse('vlan-list') + f'?device={self.object.device.id}'



@method_decorator(login_required, name='dispatch')
class VLANDeleteView(DeleteView):
    model = VLAN
    template_name = "vlan_delete.html"  # your template
    success_url = reverse_lazy("vlan-list")     # redirect after deletion

    def delete(self, request, *args, **kwargs):
        self.object = self.get_object()
        device = self.object.device
        vlan_numero = self.object.vlan_number

        # Only SSH if the device type requires it
        if device.protocol == "SSH":
    
            try:
                netdev = device_class(device)
                netdev.delete_vlan([vlan_numero])  # assuming this takes a list
                print(request, f"VLAN {vlan_numero} removed via SSH.")
            except Exception as e:
                print(f"SSH VLAN deletion failed: {str(e)}")
                return redirect(self.success_url)

        # Delete object and return appropriate response
        response = super().delete(request, *args, **kwargs)

        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"success": True})
        else:
            messages.success(request, f"VLAN {vlan_numero} deleted from database.")
            return response
        
    
def push_vlan_to_device(vlan_objects, device):
    if device.protocol != 'SSH':
        return
    
    vlan_list = [
                    {"vlan_id": vlan.vlan_number, "vlan_name": vlan.vlan_description} 
                    for vlan in vlan_objects
                ]
    config = {
        "host": device.ip_address,
        "device_type": device.device_type,
        "username": device.ssh_username,
        "password": device.decrypted_ssh_password,
        "secret": device.decrypted_enable_password,
    }
    netdev = NetworkDevice(config)
    netdev.create_vlan(vlan_list) 


def  device_class(device):
    config = {
        "host": device.ip_address,
        "device_type": device.device_type,
        "username": device.ssh_username,
        "password": device.decrypted_ssh_password,
        "secret": device.decrypted_enable_password,
    } 
    return NetworkDevice(config)