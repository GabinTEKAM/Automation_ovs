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
from .forms import VlanForm
from .models import VLAN, Apparato, Interfacce
from .openflow_vlan_management import modify_vlan_openflow, delete_vlan_openflow


@method_decorator(login_required, name='dispatch')
class VlanCreateView(View):
    """View for creating VLANs and associating them with a selected device.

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
    - Renders 'Devices/create_vlan.html' with the provided context.
    """
    template_name = 'Devices/create_vlan.html'
    
    def get_device(self):
        """Retrieve the selected Apparato instance from URL kwargs or GET
        params.

        Returns:
            Apparato or None: The selected device instance, or None if not specified.
        """
        device_id = self.kwargs.get('device_id') or self.request.GET.get('device')
        if device_id:
            return Apparato.active.filter(id=device_id).first()
        return None
    
    def get_formset(self, data=None):
        """Construct and return the VLAN formset.

        Args:
            data (QueryDict|None): POST data to bind to the formset (optional).

        Returns:
            ModelFormSet: The constructed formset (bound if data provided).
        """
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
        """Render the VLAN creation page for the selected device.

        Args:
            request (HttpRequest): Incoming request.

        Returns:
            HttpResponse: Rendered page.
        """
        selected_device = self.get_device()
        formset = self.get_formset()
        
        context = {
            'formset': formset,
            'selected_device': selected_device,
            'devices': Apparato.active.all().order_by('device_name'),
            # Only show device selector if we didn't come from inventory
            'show_device_select': 'device_id' not in kwargs
        }
        print(f"Context for rendering: {context}")
        # Render the template with the context
        return render(request, self.template_name, context)
    
    def post(self, request, *args, **kwargs):
        """Process submitted VLAN creation formset and push configuration to
        the device.

        Validates formset, saves VLAN objects attached to the selected device, and
        applies changes to the physical device via SSH or OpenFlow depending on device protocol.

        Args:
            request (HttpRequest): The incoming POST with form data.

        Returns:
            HttpResponseRedirect or HttpResponse: Redirects on success or re-renders the form on error.
        """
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
        """Render the VLAN formset with the standard context.

        Args:
            request (HttpRequest): Incoming request.
            formset (ModelFormSet): The formset to render.

        Returns:
            HttpResponse: Rendered template with context.
        """
        selected_device = self.get_device()
        context = {
            'formset': formset,
            'selected_device': selected_device,
            'devices': Apparato.active.all().order_by('device_name'),
            'show_device_select': 'device_id' not in self.kwargs
        }
        return render(request, self.template_name, context)
    
    class VlanFormSet(BaseModelFormSet):
        """Formset validation for VLAN creation.

        Ensures:
        - No duplicate VLAN numbers within the submitted formset.
        - No duplicate VLAN descriptions (case-insensitive).
        - At least one non-deleted, valid VLAN form is present.

        Raises:
            ValidationError: If no valid VLAN forms are provided.
        """
        def clean(self):
            """Validate the submitted VLAN formset entries.

            Ensures no duplicate VLAN numbers or descriptions are
            present and that at least one non-deleted form is included.
            Raises ValidationError when the validation rules are not
            met.
            """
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
    template_name = 'Devices/vlan_list.html'
    
    def get(self, request, *args, **kwargs):
        """Display the VLAN list for the selected device or list devices if
        none selected.

        Args:
            request (HttpRequest): Incoming request.

        Returns:
            HttpResponse: Rendered page containing VLANs and device selection context.
        """
        device_id = kwargs.get('device_id') or request.GET.get('device')
        selected_device = Apparato.objects.filter(id=device_id).first() if device_id else None
        
        if not selected_device:
            vlans = Apparato.active.all()
        else:
            vlans = selected_device.vlans.all().exclude(vlan_description='security')
        context = {
            'selected_device': selected_device,
            'vlans': vlans,
            'devices': Apparato.active.all().order_by('device_name'),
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
        """Handle POST for the UpdateView form submission.

        Validates the provided form and dispatches to form_valid or form_invalid
        accordingly. This method ensures `self.object` is set for later processing.
        """
        self.object = self.get_object()
        print("self.object", self.object)
        form = self.get_form()

        if form.is_valid():
            return self.form_valid(form)
        else:
            return self.form_invalid(form)

    def form_valid(self, form):
        """Handle successful form submission.

        Applies the database changes and then synchronizes the change to
        the physical device using SSH or OpenFlow-specific helpers. Any
        warnings from device push operations are returned to the caller
        via messages or JSON.
        """
        old_vlan = VLAN.objects.get(pk=self.object.pk)  # Get original values before saving
        self.object = form.save()
        device = self.object.device
        warning_message = None
        
        if device.protocol == 'SSH':
            try:
                netdev = device_class(device)
                
                # Check if VLAN number changed
                vlan_number_changed = old_vlan.vlan_number != self.object.vlan_number
                
                if vlan_number_changed:
                    # 1. Delete the old VLAN from the device
                    netdev.delete_vlan([old_vlan.vlan_number])
                    # 2. First create the new VLAN on the device
                    netdev.create_vlan([{
                        'vlan_id': self.object.vlan_number, 
                        'vlan_name': self.object.vlan_description
                    }])
                    
                    # 3. Reconfigure all affected interfaces to use the new VLAN
                    self._reconfigure_affected_interfaces_on_update(netdev, self.object)
                    
                    
                    print(f"Deleted old VLAN {old_vlan.vlan_number} and created new VLAN {self.object.vlan_number}")
                else:
                    # Only description changed, just update the VLAN
                    netdev.create_vlan([{
                        'vlan_id': self.object.vlan_number, 
                        'vlan_name': self.object.vlan_description
                    }])
                    print(f"Updated VLAN {self.object.vlan_number} description")
                    
            except Exception as e:
                warning_message = f"VLAN saved, but SSH failed: {str(e)}"
        
        elif device.protocol == 'OpenFlow':
            try:
                # Get interfaces using old VLAN before database changes
                
                # Get all interfaces affected by this VLAN using the VLAN object ID
                access_interfaces = list(Interfacce.objects.filter(
                    device=device, 
                    vlan_id=old_vlan.id,  # Use ID, not vlan_number
                    mode='access',
                ))
                
                trunk_interfaces = list(Interfacce.objects.filter(
                    device=device,
                    allowed_vlans=old_vlan.id,  # Use ID, not vlan_number
                    mode='trunk',
                    is_isolated=False
                ))
                
                # Handle OpenFlow VLAN modification
                success = modify_vlan_openflow(
                    device, 
                    old_vlan.vlan_number,  # Original number
                    self.object.vlan_number,  # New number
                    access_interfaces,  # Pass interfaces
                    trunk_interfaces    # Pass interfaces
                )
                if not success:
                    warning_message = "VLAN updated in database, but OpenFlow configuration failed"
                else:
                    print(f"Successfully modified OpenFlow VLAN {old_vlan.vlan_number} -> {self.object.vlan_number}")
                    
            except Exception as e:
                warning_message = f"VLAN updated in database, but OpenFlow configuration failed: {str(e)}"
        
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
        """Handle invalid form submissions for both AJAX and normal requests.

        Returns JSON errors for AJAX clients, otherwise falls back to
        the base implementation.
        """
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'errors': form.errors.get_json_data()
            }, status=400)
        else:
            return super().form_invalid(form)

    def get_success_url(self):
        """Return the URL to redirect to after a successful update.

        The URL includes the device query parameter to return to the
        correct device context.
        """
        return reverse('vlan-list') + f'?device={self.object.device.id}'
    
    def _reconfigure_affected_interfaces_on_update(self, netdev, updated_vlan):
        """Reconfigure interfaces that were using the VLAN when it's
        updated."""
        from .models import Interfacce
        
        # Find interfaces that have this VLAN as their native VLAN (access or trunk native)
        affected_interfaces = Interfacce.objects.filter(vlan=updated_vlan, is_isolated=False)
        
        # Find interfaces that have this VLAN in their allowed_vlans (trunk interfaces)
        trunk_interfaces_with_allowed = Interfacce.objects.filter(
            allowed_vlans=updated_vlan,
            mode='trunk'
        ).distinct()
        
        access_mappings = []
        trunk_mappings = []
        
        # Handle native VLAN assignments (both access and trunk)
        for interface in affected_interfaces:
            if interface.mode == 'access':
                access_mappings.append({
                    'interface_name': interface.interface_name,
                    'vlan_id': updated_vlan.vlan_number
                })
            elif interface.mode == 'trunk':
                # For trunk interfaces, we need all allowed VLANs
                allowed_vlan_numbers = list(interface.allowed_vlans.values_list('vlan_number', flat=True))
                trunk_mappings.append({
                    'interface_name': interface.interface_name,
                    'vlan_native': updated_vlan.vlan_number,
                    'allowed_vlans': allowed_vlan_numbers
                })
        
        # Handle trunk interfaces where this VLAN is only in allowed_vlans (not native)
        for interface in trunk_interfaces_with_allowed:
            if interface not in affected_interfaces:  # Not already handled above
                allowed_vlan_numbers = list(interface.allowed_vlans.values_list('vlan_number', flat=True))
                native_vlan_number = interface.vlan.vlan_number if interface.vlan else 1
                trunk_mappings.append({
                    'interface_name': interface.interface_name,
                    'vlan_native': native_vlan_number,
                    'allowed_vlans': allowed_vlan_numbers
                })
        
        # Apply configurations
        if access_mappings:
            netdev.assign_interf_vlan_access(access_mappings)
            print(f"Reconfigured {len(access_mappings)} access interfaces due to VLAN update")
            
        if trunk_mappings:
            netdev.assign_interf_vlan_trunk(trunk_mappings)
            print(f"Reconfigured {len(trunk_mappings)} trunk interfaces due to VLAN update")



@method_decorator(login_required, name='dispatch')
class VLANDeleteView(DeleteView):
    model = VLAN
    template_name = "vlan_delete.html"  # your template
    
    def get_success_url(self):
        """Return the URL to redirect to after a successful delete.

        Redirects back to the VLAN list for the device the VLAN belonged
        to.
        """
        # Redirect to the VLAN list for the same device
        return reverse('vlan-list') + f'?device={self.object.device.id}'

    def delete(self, request, *args, **kwargs):
        """Delete the VLAN and reconfigure the device and database as needed.

        Performs device-specific deletion steps (SSH/OpenFlow) and
        reconfigures affected interfaces before removing the VLAN
        record. Returns JSON for AJAX requests or redirects with
        messages for normal requests.
        """
        self.object = self.get_object()
        device = self.object.device
        vlan_numero = self.object.vlan_number
        vlan_to_delete = self.object
        print("Deleting VLAN:", vlan_numero, "from device:", device.device_name)

        # Handle interface reconfiguration before deleting the VLAN from device
        if device.protocol == "SSH":
            try:
                netdev = device_class(device)
                
                # 1. Reconfigure affected interfaces BEFORE deleting the VLAN
                self._reconfigure_interfaces_on_vlan_deletion(netdev, vlan_to_delete)
                
                # 2. Delete the VLAN from the device
                netdev.delete_vlan([vlan_numero])
                print(f"VLAN {vlan_numero} removed via SSH.")
                
            except Exception as e:
                print(f"SSH VLAN deletion failed: {str(e)}")
                messages.error(request, f"Failed to delete VLAN from device: {str(e)}")
                return redirect(reverse('vlan-list') + f'?device={device.id}')
        
        elif device.protocol == "OpenFlow":
            try:
                # Handle OpenFlow VLAN deletion
                success = delete_vlan_openflow(device, vlan_numero)
                if not success:
                    messages.error(request, f"Failed to delete VLAN {vlan_numero} from OpenFlow device")
                    return redirect(reverse('vlan-list') + f'?device={device.id}')
                else:
                    print(f"VLAN {vlan_numero} removed via OpenFlow.")
                    
            except Exception as e:
                print(f"OpenFlow VLAN deletion failed: {str(e)}")
                messages.error(request, f"Failed to delete VLAN from OpenFlow device: {str(e)}")
                return redirect(reverse('vlan-list') + f'?device={device.id}')

        # Delete object and return appropriate response
        response = super().delete(request, *args, **kwargs)

        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"success": True})
        else:
            messages.success(request, f"VLAN {vlan_numero} deleted from database.")
            return response
    
    def _reconfigure_interfaces_on_vlan_deletion(self, netdev, vlan_to_delete):
        """Reconfigure interfaces affected by VLAN deletion."""
        from .models import Interfacce, VLAN
        
        print(f"Reconfiguring interfaces for VLAN {vlan_to_delete.vlan_number} deletion...")
        
        # Find interfaces that have this VLAN as their native VLAN
        interfaces_with_native_vlan = Interfacce.objects.filter(vlan=vlan_to_delete)
        print(f"Found {interfaces_with_native_vlan.count()} interfaces with native VLAN {vlan_to_delete.vlan_number}")
        
        # Find trunk interfaces that have this VLAN in their allowed_vlans
        trunk_interfaces_with_allowed = Interfacce.objects.filter(
            allowed_vlans=vlan_to_delete,
            mode='trunk'
        ).distinct()
        print(f"Found {trunk_interfaces_with_allowed.count()} trunk interfaces with VLAN {vlan_to_delete.vlan_number} in allowed list")
        
        access_mappings = []
        trunk_mappings = []
        
        # Handle interfaces with deleted VLAN as native VLAN
        for interface in interfaces_with_native_vlan:
            print(f"Processing interface {interface.interface_name} (mode: {interface.mode})")
            
            if interface.mode == 'access':
                # Assign to VLAN 1 for access interfaces
                access_mappings.append({
                    'interface_name': interface.interface_name,
                    'vlan_id': 1
                })
                # Update database: set native VLAN to VLAN 1
              
                # Use update() to bypass model validation when setting both to None
                Interfacce.objects.filter(id=interface.id).update(
                    vlan=None,
                    mode=None
                )
                print(f"Moved interface {interface.interface_name} to VLAN 1 (access)")
                    
            elif interface.mode == 'trunk':
                # For trunk interfaces, remove from allowed list and check if we need a new native
                interface.allowed_vlans.remove(vlan_to_delete)
                
                # Get remaining allowed VLANs
                remaining_allowed = list(interface.allowed_vlans.values_list('vlan_number', flat=True))
                
                if remaining_allowed:
                    # If there are remaining VLANs, use the first one as native
                    interface.save()
                    
                    trunk_mappings.append({
                        'interface_name': interface.interface_name,
                        'allowed_vlans': remaining_allowed
                    })
                else:
                    # No remaining VLANs, convert to access mode with VLAN 1
                    # Use update() to bypass model validation when setting both to None
                    Interfacce.objects.filter(id=interface.id).update(
                        vlan=None,
                        mode=None
                    )

                    access_mappings.append({
                        'interface_name': interface.interface_name,
                        'vlan_id': 1
                    })
        
        # Handle trunk interfaces where deleted VLAN is only in allowed_vlans (not native)
        for interface in trunk_interfaces_with_allowed:
            if interface not in interfaces_with_native_vlan:  # Not already handled above
                # Remove the deleted VLAN from allowed list
                interface.allowed_vlans.remove(vlan_to_delete)
                
                # Get remaining allowed VLANs
                remaining_allowed = list(interface.allowed_vlans.values_list('vlan_number', flat=True))
                
                if remaining_allowed:
                    # Keep current native VLAN, just update allowed list
                    trunk_mappings.append({
                        'interface_name': interface.interface_name,
                        'allowed_vlans': remaining_allowed
                    })
                else:
                    # No remaining VLANs, convert to access mode with VLAN 1
                    # Use update() to bypass model validation when setting both to None
                    Interfacce.objects.filter(id=interface.id).update(
                        vlan=None,
                        mode=None
                    )

                    access_mappings.append({
                        'interface_name': interface.interface_name,
                            'vlan_id': 1
                        })
        
        # Apply configurations to the device
        if access_mappings:
            netdev.assign_interf_vlan_access(access_mappings)
            print(f"Reconfigured {len(access_mappings)} access interfaces due to VLAN deletion")
            
        if trunk_mappings:
            netdev.assign_interf_vlan_trunk(trunk_mappings)
            print(f"Reconfigured {len(trunk_mappings)} trunk interfaces due to VLAN deletion")
        
    
def push_vlan_to_device(vlan_objects, device):
    """Push a list of VLAN objects to a device via SSH.

    This helper prepares the Netmiko/NetworkDevice configuration and invokes
    the device API to create the provided VLANs. No-op for non-SSH devices.

    Args:
        vlan_objects (iterable[VLAN]): Iterable of VLAN model instances to push.
        device (Apparato): The device instance where VLANs should be created.
    """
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
    """Create and return a NetworkDevice wrapper configured for the given
    device.

    Args:
        device (Apparato): Device model instance.

    Returns:
        NetworkDevice: Configured network device helper instance.
    """
    config = {
        "host": device.ip_address,
        "device_type": device.device_type,
        "username": device.ssh_username,
        "password": device.decrypted_ssh_password,
        "secret": device.decrypted_enable_password,
    }
    return NetworkDevice(config)