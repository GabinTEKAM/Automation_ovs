from django.views import View
from django.forms import BaseModelFormSet, ValidationError, modelformset_factory
from django.contrib import messages
from django.shortcuts import render, redirect
from Devices.Devices_connect import NetworkDevice
from .forms import VlanForm
from .models import VLAN, Apparato

class VlanCreateView(View):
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
                vlan_list = [
                    {"vlan_id": vlan.vlan_number, "vlan_name": vlan.vlan_description} 
                    for vlan in vlan_objects
                ] 
                print(f"VLAN list to create: {vlan_list}")
                # Save VLANs to the selected device
                for vlan in vlan_objects:
                    vlan.device = selected_device
                    vlan.save()
                    count += 1 
                if selected_device.protocol=='SSH':
                    # Use NetworkDevice to create VLANs via SSH
                    netmiko_config = {
                        "host": selected_device.ip_address,
                        "device_type": selected_device.device_type,
                        "username": selected_device.ssh_username,
                        "password": selected_device.decrypted_ssh_password,
                        "secret": selected_device.decrypted_enable_password,
                        "Vlans": vlan_list
                    } 
                    
                    netmiko_device = NetworkDevice(netmiko_config)
                    netmiko_device.create_vlan(vlan_list)
                return redirect('device-inventory')
                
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