from django.shortcuts import redirect
from django.views.generic import TemplateView
from django.views import View
from django.http import JsonResponse
from django.core.exceptions import ValidationError
from .flows_utils import * 
from .openflow_vlan_management import reset_interface_openflow, delete_interface_flows 
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
from .device_registrations_utils import collect_interfaces
from Devices.Devices_connect import NetworkDevice 
from  django.db.models import Prefetch
from .models import Apparato, Interfacce, VLAN, Isolation_History
from .threadflow import configure_vlan_access_ports_parallel, configure_vlan_trunk_ports_parallel
import json
import csv
from io import StringIO
import re 

@method_decorator(login_required, name='dispatch')
class InterfaceManagerView(TemplateView):
    """Displays the main dashboard for interface configuration.

    Attributes:
        template_name (str): Path to the template used for rendering the view.
    Methods:
        get_context_data(**kwargs):
            Extends the context data for the template with a list of all devices,
            and, if a device is selected via URL kwargs or GET parameters, adds
            the selected device to the context.
            Context:
                devices (QuerySet): All Apparato objects ordered by device_name.
                selected_device (Apparato or None): The currently selected device, if any.
    """
    """Main interface configuration dashboard."""
    template_name = 'Devices/interfaces_manager.html'
    
    def get_context_data(self, **kwargs):
        """Get context data for rendering the interface manager."""
        context = super().get_context_data(**kwargs)
        context['devices'] = Apparato.active.all().order_by('device_name')
        if 'device_id' in self.kwargs or  "device" in self.request.GET:
            device_id = self.kwargs.get('device_id') or self.request.GET.get('device')
            print(f"Selected device ID: {device_id}")
            # Use the active manager to ensure only non-deleted devices are selectable
            selected_device = Apparato.active.filter(id=device_id).first()
            context["devices"] = Apparato.active.all().order_by('device_name')
            context['selected_device'] = selected_device
            print(f'context', context)
            return context
        context['selected_device'] = None
        print(f'context', context)
        return context

@method_decorator(login_required, name='dispatch')
class DeviceConfigAPI(View):
    """API view for handling device configuration operations.

    Methods
    -------
    get(request):
        Retrieves all configuration data for a selected device, including interfaces, isolated interfaces, and available VLANs.
        - Expects 'device_id' as a GET parameter.
        - Returns a JSON response with interface details and VLANs, or an error if device_id is missing or retrieval fails.
    post(request):
        Applies configuration changes to a device's interfaces.
        - Expects a JSON payload containing 'device_id' and a list of interfaces with their configuration.
        - Updates the database with new interface configurations.
        - Applies configuration to the device via SSH or ODL, depending on the device protocol.
        - Returns a success response if configuration is applied, or an error if any step fails.
    """
    
    def get(self, request):
        """Get all configuration data for selected device."""
        device_id = request.GET.get('device_id')
        print(f"Fetching configuration for device ID: {device_id}")
        if not device_id:
            return JsonResponse({'error': 'Device ID required'}, status=400)
        
        try:
            device = Apparato.active.get(id=device_id)
            
            # Get all interfaces with their current configuration
            allowed_vlans_prefetch = Prefetch(
                'allowed_vlans', 
                queryset=VLAN.objects.filter(device=device).only('id')
            )

            # Don't use .values() here - keep as model instances
            interfaces = Interfacce.objects.filter(
                device=device, 
                is_isolated=False
            ).prefetch_related(allowed_vlans_prefetch).order_by('interface_name')

            # Now build the data manually to include allowed_vlans
            interfaces_data = []
            for interface in interfaces:
                interface_data = {
                    'id': interface.id,
                    'device': interface.device_id,
                    'interface_name': interface.interface_name,
                    'vlan': interface.vlan_id,
                    'mode': interface.mode,
                    'allowed_vlans': [vlan.id for vlan in interface.allowed_vlans.all()],
                }
                interfaces_data.append(interface_data)
            # Get isolated interfaces separately
            interfaces_isolated = Interfacce.objects.filter(device=device, is_isolated=True).select_related('device')
            interfaces_data_isolated = [{
                "device_name": intf.device.device_name,
                "device_ip": intf.device.ip_address,
                'interface_name': intf.interface_name,
                'isolation_date': intf.current_isolation.isolation_date if intf.current_isolation else None
            } for intf in interfaces_isolated]
            print(f"Isolated interfaces: {list(interfaces_isolated)}")
            # Get available VLANs for dropdown
            vlans = VLAN.objects.filter(device=device).exclude(vlan_description="security").values('id', 'vlan_number')
            print('interfaces_data', interfaces_data)
            return JsonResponse({
                'status': 'success',
                'interfaces': interfaces_data,
                'vlans': {str(vlan['id']): vlan['vlan_number'] for vlan in vlans},
                "interfaces_isolated": interfaces_data_isolated,

            })
            
        except Exception as e:
            print(f"Error fetching device config: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    def post(self, request):
        """Apply configuration to device."""

        try:
            config = json.loads(request.body)
            device = Apparato.active.get(id=config['device_id'])
            
            # Get all interface IDs first
            interface_ids = [interface['id'] for interface in config['interfaces']]

            # STEP 1: Capture PREVIOUS state BEFORE any updates
            # Prefetch all interfaces and their allowed_vlans in one query
            interfaces_objs = Interfacce.objects.filter(id__in=interface_ids).prefetch_related('allowed_vlans')

            # Create a mapping for quick access and store previous state
            interface_map = {}
            previous_state = {}
            
            for obj in interfaces_objs:
                interface_map[str(obj.id)] = obj
                # Capture previous state before any modifications
                previous_state[str(obj.id)] = {
                    'mode': obj.mode,
                    'vlan': obj.vlan.vlan_number if obj.vlan else None,
                    'allowed_vlans': [v.vlan_number for v in obj.allowed_vlans.all()]
                }

            # STEP 2: Update database with new configuration
            for interface in config['interfaces']:
                interface_obj = interface_map.get(interface['id'])
                if interface_obj:
                    # Handle reset case (no mode selected)
                    if not interface.get('mode') or interface['mode'] == '':
                        # Reset interface - clear mode and vlan
                        interface_obj.vlan_id = None
                        interface_obj.mode = None
                        interface_obj.allowed_vlans.clear()  # Clear all allowed VLANs
                    else:
                        # Update regular fields
                        # For trunk mode, vlan can be null (no native VLAN)
                        interface_obj.vlan_id = interface['vlan'] if interface.get('vlan') else None
                        interface_obj.mode = interface['mode']
                        
                        # Handle ManyToMany field
                        allowed_vlan_ids = interface.get('allowed_vlans', [])
                        if allowed_vlan_ids and isinstance(allowed_vlan_ids[0], str):
                            allowed_vlan_ids = [int(vlan_id) for vlan_id in allowed_vlan_ids]
                        
                        interface_obj.allowed_vlans.set(allowed_vlan_ids)

            # Bulk save all objects (except ManyToMany which is already handled)
            Interfacce.objects.bulk_update(
                [interface_map[str(obj.id)] for obj in interfaces_objs],
                ['vlan_id', 'mode']
            )
            
            # STEP 3: Build device configuration mappings with previous state for proper cleanup
            access_interfaces, trunk_interfaces, reset_interfaces = [], [], []
            
            for interface in config['interfaces']:
                # Get the PREVIOUS state we captured earlier
                prev_state = previous_state.get(interface['id'], {})
                old_mode = prev_state.get('mode')
                old_vlan = prev_state.get('vlan')
                old_allowed_vlans = prev_state.get('allowed_vlans', [])
                
                new_mode = interface.get('mode', '')
                
                # Detect mode transitions that require explicit cleanup
                mode_changed = (old_mode is not None and old_mode != '' and old_mode != new_mode)
                
                if interface['mode'] == 'access':
                    access_interfaces.append({
                        'interface_name': interface['interface_name'],
                        'vlan_id': VLAN.objects.get(id = int(interface['vlan'])).vlan_number,
                        'previous_mode': old_mode,
                        'previous_vlan': old_vlan,
                        'previous_allowed_vlans': old_allowed_vlans,
                        'mode_changed': mode_changed
                    })
                elif interface['mode'] == 'trunk':
                    new_allowed_vlans = [VLAN.objects.get(id = int(vlan_id)).vlan_number for vlan_id in interface['allowed_vlans']]
                    new_native_vlan = VLAN.objects.get(id = int(interface['vlan'])).vlan_number if interface.get('vlan') else None
                    
                    # For trunk mode, check if allowed VLANs changed (needs explicit cleanup on some devices)
                    vlans_changed = (old_mode == 'trunk' and set(old_allowed_vlans) != set(new_allowed_vlans))
                    
                    trunk_interfaces.append({
                        'interface_name': interface['interface_name'],
                        'allowed_vlans': new_allowed_vlans,
                        'vlan_native': new_native_vlan,
                        'previous_mode': old_mode,
                        'previous_vlan': old_vlan,
                        'previous_allowed_vlans': old_allowed_vlans,
                        'mode_changed': mode_changed,
                        'vlans_changed': vlans_changed
                    })
                elif not interface['mode'] or interface['mode'] == '':
                    # Reset interface - set to default VLAN 1 for SSH devices
                    reset_interfaces.append({
                        'interface_name': interface['interface_name'],
                        'previous_mode': old_mode,
                        'previous_vlan': old_vlan,
                        'previous_allowed_vlans': old_allowed_vlans
                    })
            
            print(f"Processing: {len(access_interfaces)} access, {len(trunk_interfaces)} trunk, {len(reset_interfaces)} reset interfaces")
            if device.protocol == "SSH":
            # Connect to device and apply configuration
                netmiko_params = { 
                    'device_type': device.device_type,
                    'host': device.ip_address,
                    'username': device.ssh_username,
                    'password': device.decrypted_ssh_password,
                    'secret': device.decrypted_enable_password,
                }
                connection = NetworkDevice(netmiko_params)
                
                # Apply access mode configurations
                if access_interfaces:
                    connection.assign_interf_vlan_access(access_interfaces)
                
                # Apply trunk mode configurations with proper cleanup
                if trunk_interfaces:
                    connection.assign_interf_vlan_trunk(trunk_interfaces)
                
                # Handle reset interfaces - set to default VLAN 1 (access mode)
                if reset_interfaces:
                    print(f"Resetting {len(reset_interfaces)} interfaces to default VLAN 1")
                    reset_access_interfaces = []
                    for reset_intf in reset_interfaces:
                        reset_access_interfaces.append({
                            'interface_name': reset_intf['interface_name'],
                            'vlan_id': 1,  # Default VLAN
                            'previous_mode': reset_intf.get('previous_mode'),
                            'previous_vlan': reset_intf.get('previous_vlan'),
                            'previous_allowed_vlans': reset_intf.get('previous_allowed_vlans', []),
                            'mode_changed': True
                        })
                    connection.assign_interf_vlan_access(reset_access_interfaces) 
            else:
                # For ODL managed devices, find node_id
                node_id = f"openflow:{device.datapath_id}"
                if not device.datapath_id: 
                    raise ValidationError(f"Node datapath_id not found for device {device.ip_address}")
                
                # Apply configuration via ODL flows
                print(f"Configuring OpenFlow device {node_id}")
                
                # First, handle interface resets and modifications by deleting old flows
                interfaces_to_reset = []
                interfaces_to_modify = []
                
                # Categorize interfaces for targeted deletion
                # For OpenFlow, we query the UPDATED database state because flows are managed there
                for interface in config['interfaces']:
                    interface_name = interface['interface_name']
                    new_mode = interface.get('mode')
                    
                    # Get current interface configuration from database (already updated)
                    try:
                        current_intf = Interfacce.objects.get(
                            device=device, 
                            interface_name=interface_name
                        )
                        
                        current_config = {
                            'mode': current_intf.mode,
                            'vlan_id': current_intf.vlan.vlan_number if current_intf.vlan else None,
                            'allowed_vlans': [v.vlan_number for v in current_intf.allowed_vlans.all()]
                        }
                        
                        if not new_mode or new_mode == '':
                            # Interface being reset
                            interfaces_to_reset.append({
                                'name': interface_name,
                                'current_config': current_config
                            })
                        else:
                            # Interface being modified
                            interfaces_to_modify.append({
                                'name': interface_name,
                                'current_config': current_config
                            })
                    except Interfacce.DoesNotExist:
                        print(f"Interface {interface_name} not found in database")
                
                # Delete flows for interfaces being reset
                for reset_intf in interfaces_to_reset:
                    interface_name = reset_intf['name']
                    current_config = reset_intf['current_config']
                    print(f"🔄 Resetting interface {interface_name}")
                    delete_interface_flows(node_id, interface_name, current_config)
                
                # Delete flows for interfaces being modified (they'll get new flows)
                for modify_intf in interfaces_to_modify:
                    interface_name = modify_intf['name']
                    current_config = modify_intf['current_config']
                    print(f"🔧 Preparing interface {interface_name} for modification")
                    delete_interface_flows(node_id, interface_name, current_config)
                
                # Log reset interfaces for clarity
                if reset_interfaces:
                    reset_interface_names = [intf['interface_name'] for intf in reset_interfaces]
                    print(f"Reset interfaces (flows deleted): {reset_interface_names}")
                
                # Ensure classification flow exists for new flows
                create_classification_flow(node_id)
                
                # Get current VLAN-interface mapping for the device after database update
                vlans = VLAN.objects.filter(device=device).exclude(vlan_description="security").prefetch_related(
                    Prefetch('interfaces', queryset=Interfacce.objects.filter(device=device, is_isolated=False)),
                    Prefetch('allowed_interfaces', queryset=Interfacce.objects.filter(device=device, is_isolated=False))
                )

                # Build complete VLAN to interface mapping
                vlan_interface_mapping = {}
                for vlan in vlans:
                    associated_interfaces = []
                    
                    # Interfaces where this VLAN is the main/native VLAN (access mode )
                    for interface in vlan.interfaces.all():
                        associated_interfaces.append({
                            'id': interface.id,
                            'interface': interface.interface_name,
                            'mode': interface.mode
                        })
                    
                    # Interfaces where this VLAN is in allowed_vlans (trunk mode)
                    for interface in vlan.allowed_interfaces.all():
                        if interface.mode == 'trunk':
                            associated_interfaces.append({
                                'id': interface.id,
                                'interface': interface.interface_name,
                                'mode': interface.mode
                            })
                    
                    # Remove duplicates based on interface ID
                    unique_interfaces = {intf['id']: intf for intf in associated_interfaces}.values()
                    vlan_interface_mapping[vlan.vlan_number] = list(unique_interfaces)

                
                # Prepare access port configurations
                access_ports = []
                for interface in access_interfaces:
                    vlan_number = interface['vlan_id']
                    interface_name = interface['interface_name']
                    
                    # Get all other interfaces on this VLAN for forwarding
                    vlan_interfaces = vlan_interface_mapping.get(vlan_number, [])
                    allowed_interfaces = [intf['interface'] for intf in vlan_interfaces 
                                        if intf['interface'] != interface_name]
                    
                    access_ports.append({
                        'name': interface_name,
                        'vlan_id': vlan_number,
                        'allowed_interfaces': allowed_interfaces
                    })
                
                print("Access Ports to be configured:", access_ports)

                # Prepare trunk port configurations
                trunk_ports = []
                for interface in trunk_interfaces:
                    interface_name = interface['interface_name']
                    allowed_vlans = interface['allowed_vlans']
                    
                    # For each allowed VLAN, create a trunk configuration
                    for vlan_number in allowed_vlans:
                        vlan_interfaces = vlan_interface_mapping.get(vlan_number, [])
                        allowed_interfaces = [intf['interface'] for intf in vlan_interfaces 
                                            if intf['interface'] != interface_name]
                        
                        trunk_ports.append({
                            'name': interface_name,
                            'vlan_id': vlan_number,
                            'allowed_interfaces': allowed_interfaces
                        })
                
                print("Trunk Ports to be configured:", trunk_ports)

                # Apply configurations in parallel
                results = {}
                try:
                    if access_ports:
                        print(f"Configuring {len(access_ports)} access ports...{access_ports}")
                        access_results = configure_vlan_access_ports_parallel(node_id, access_ports)
                        results['access'] = access_results
                        
                        if access_results['failed']:
                            failed_ports = [f"{p['port']}: {p['error']}" for p in access_results['failed']]
                            print(f"Failed access ports: {failed_ports}")
                    
                    if trunk_ports:
                        print(f"Configuring {len(trunk_ports)} trunk port VLANs... {trunk_ports}")
                        trunk_results = configure_vlan_trunk_ports_parallel(node_id, trunk_ports)
                        results['trunk'] = trunk_results
                        
                        if trunk_results['failed']:
                            failed_ports = [f"{p['port']}: {p['error']}" for p in trunk_results['failed']]
                            print(f"Failed trunk ports: {failed_ports}")
                    
                    print(f"OpenFlow configuration results: {results}")
                    
                except Exception as e:
                    print(f"Error configuring OpenFlow device: {e}")
                    raise ValidationError(f"Error configuring OpenFlow device: {e}")
                
            # If everything is successful, return success response
            print("Configuration applied successfully")
            return JsonResponse({
                'status':"success"
            })
            
        except Exception as e:
            print(e)
            print(f"Error applying configuration: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@method_decorator(login_required, name='dispatch')
class InterfaceCSVImportView(View):
    """Django view for importing and validating device interface configurations
    from a CSV file. This view processes a POST request containing a CSV file
    and a device ID. It parses each row of the CSV, normalizes interface and
    mode values, matches interfaces against the device's existing interfaces,
    and validates VLAN assignments. The results for each row, including
    validation status and any errors, are returned in a JSON response.

    Methods
    -------
    post(request):
        Handles the CSV file upload and processes each row for interface and VLAN validation.
    _normalize_row(interface, mode):
        Normalizes the interface string and mode value for consistent matching and validation.
    _match_interface(normalized_name, interfaces):
        Attempts to match a normalized interface name against the list of device interfaces.
    Returns
    -------
    JsonResponse
        A JSON response containing the validation results for each row and summary statistics.
    """
    
    def post(self, request):
        """Handle CSV import POST: validate and return interface validation results.

        Expects a file upload under 'csv_file' and a 'device_id' POST field. Parses rows,
        normalizes interface names and modes, validates VLANs against the device, and
        returns a JSON summary with per-row validation details.

        Args:
            request (HttpRequest): Django request containing FILES and POST data.

        Returns:
            JsonResponse: JSON object with 'status', 'results' and 'stats'.
        """
        try:
            device_id = request.POST.get('device_id')
            if not device_id:
                return JsonResponse({'status': 'error', 'message': 'Device ID required'}, status=400)

            # Get all device interfaces
            interfaces = list(Interfacce.objects.filter(device_id=device_id)
                            .values('id', 'interface_name'))
            
            # Get all VLANs as {vlan_number: {vlan_data}}
            vlans = {
                str(v.vlan_number): {
                    'id': v.id,
                    'number': v.vlan_number,
                   
                }
                for v in VLAN.objects.filter(device_id=device_id)
            }

            results = []
            csv_file = request.FILES['csv_file']
            reader = csv.reader(StringIO(csv_file.read().decode('utf-8')))
            
            for row_num, row in enumerate(reader, 1):
                if len(row) < 3:
                    continue  # Skip incomplete rows
                
                try:
                    interface, vlan_input, mode = row[0], str(row[1]).strip(), row[2].strip()
                    
                    # Normalize the row data
                    normalized = self._normalize_row(interface,mode)
                    if not normalized['interface'] or not normalized['mode']:
                        raise ValueError("Invalid interface or mode format")
                    
                    # Find matching interface
                    matched_intf = self._match_interface(normalized['interface'], interfaces)
                    
                    # Prepare VLAN info
                    vlan_info = vlans.get(vlan_input)
                    vlan_valid = vlan_info is not None
                    
                    results.append({
                        'row_num': row_num,
                        'raw_interface': interface,
                        'vlan': {
                            'input': vlan_input,
                            'valid': vlan_valid,
                            'display_value': vlan_info['number'] if vlan_valid else vlan_input,
                            'id': vlan_info['id'] if vlan_valid else None
                        },
                        'mode': normalized['mode'],
                        'interface_match': matched_intf,
                        'valid': all([matched_intf, vlan_valid, normalized['mode']])
                    })
                    
                except Exception as e:
                    results.append({
                        'row_num': row_num,
                        'error': str(e),
                        'raw_data': row
                    })
            return JsonResponse({
                'status': 'success',
                'results': results,
                'stats': {
                    'total_rows': len(results),
                    'valid_rows': sum(1 for r in results if r.get('valid', False))
                }
            })
            
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    
    def _normalize_row(self, interface, mode):
        """
        Normalize the interface string into:
        - Lowercased format
        - Prefix (letters before first digit)
        - Numbers (digits/slashes)
        
        Example:
        'Gi0/1'       → 'gi0/1'
        'Gig1/0/0'    → 'gig1/0/0'
        '0/0/1'       → '0/0/1' (no prefix)
        """
        interface = interface.strip().lower()

        # Match pattern: optional letters + digits/slashes
        match = re.match(r'^([a-z]*)(\d+(?:/\d+)*)$', interface)
        if not match:
            return {'interface': None, 'mode': None}

        prefix = match.group(1) or ''
        numbers = match.group(2)

        # Construct normalized form (just lowercase version)
        normalized_interface = f"{prefix}{numbers}"

        # Normalize mode
        mode_map = {
            'a': 'access', 'ac': 'access', 'acc': 'access', 'access': 'access',
            't': 'trunk', 'tr': 'trunk', 'tru': 'trunk', 'trunk': 'trunk'
        }
        normalized_mode = mode_map.get(mode.lower().strip(), None)

        return {
            'interface': normalized_interface,
            'mode': normalized_mode
        }
    def _match_interface(self, normalized_name, interfaces):
        """
        Match normalized interface name dynamically using:
        - Start-with prefix slice from the short name
        - End-with check for numeric parts
        """
        normalized_name = normalized_name.lower().strip()

        # Split the normalized_name into prefix and number part
        prefix_match = re.match(r'^([a-z]+)?(\d+(?:/\d+)*)$', normalized_name)
        if not prefix_match:
            return None

        short_prefix = prefix_match.group(1) or ''
        short_numbers = prefix_match.group(2)

        for intf in interfaces:
            full_name = intf['interface_name'].strip().lower()

            if full_name.startswith(short_prefix) and full_name.endswith(short_numbers):
                return intf

        return None


@method_decorator(login_required, name='dispatch')
class InterfaceDiscoveryView(View):
    """View to discover network interfaces for a given device.

    GET request parameters:
        - device_id (str): The ID of the device to discover interfaces for.
    Workflow:
        1. Validates the presence of device_id in the request.
        2. Retrieves the device from the database using device_id.
        3. Ensures the device uses the SSH protocol.
        4. Collects interface information from the device.
        5. Saves discovered interfaces to the database.
        6. Retrieves the 'security' VLAN for the device and creates it on the device.
        7. Redirects to the interface manager view for the device.
    Responses:
        - 400 Bad Request: If device_id is missing, device protocol is not SSH, or interface discovery fails.
        - 404 Not Found: If the device does not exist.
        - 302 Redirect: On successful interface discovery and VLAN creation.
    Exceptions handled:
        - Apparato.DoesNotExist: Device not found.
        - ValidationError: Validation errors during processing.
        - Other exceptions: Unexpected errors during interface discovery.
    """
    
    def get(self, request):
        """Discover interfaces for a device and persist them.

        Query params:
            device_id (str): ID of the device to discover.

        Behavior:
            - For SSH devices, uses `collect_interfaces` to retrieve and store interfaces.
            - For OpenFlow devices, queries ODL for datapath/interfaces and creates Interfacce records.

        Returns:
            JsonResponse or HttpResponseRedirect: Error responses are JSON; on success redirects to the interface manager.
        """
        device_id = request.GET.get('device_id')
        if not device_id:
            return JsonResponse({'status': 'error', 'message': 'Device ID required'}, status=400)

        try:
            device = Apparato.active.get(id=device_id) 
            if  device.protocol != "SSH":
                # Handle OpenFlow devices
                try:
                    # Get device parameters from ODL
                    device_params = get_devices_params(device.ip_address)

                    if device_params: 
                        device_dpid = device_params['datapath_id']
                        interfaces = device_params["Interfaces"]
                        print(f"Processing OpenFlow device {device_id} with DPID {device_dpid} and interfaces {interfaces}")
                        
                        # Clear existing interfaces first
                        Interfacce.objects.filter(device=device).delete() 
                        
                        # Create new interfaces
                        Interfacce.objects.bulk_create([
                            Interfacce(device=device, interface_name=name, vlan=None)
                            for name in interfaces
                        ])
                        
                        # Update device datapath_id
                        device.datapath_id = device_dpid
                        device.save()
                        
                        print(f"Successfully discovered {len(interfaces)} interfaces for OpenFlow device")
                        return redirect('interface-manager', device_id=device.id)
                    else:
                        print(f"No matching datapath for device  with IP {device.ip_address}")
                        return JsonResponse({'status': 'error', 'message': 'No matching datapath found in ODL'}, status=400)
                        
                except Exception as e:
                    print(f"Error processing OpenFlow device {device_id}: {str(e)}")
                    return JsonResponse({'status': 'error', 'message': f'OpenFlow discovery failed: {str(e)}'}, status=400)
            
            else:
                # Handle SSH devices
                interfaces_result = collect_interfaces( device)
                if not interfaces_result[0]:
                    return JsonResponse({'status': 'error', 'message': interfaces_result[1]}, status=400)
                
                print(f"Successfully discovered {interfaces_result[1]} interfaces for device {device.device_name}")
            vlan = VLAN.objects.get(vlan_description = "security",device=device )
            # Prepare device parameters
            device_params = {
                "host": device.ip_address,
                "device_type": device.device_type,
                "username": device.ssh_username,
                "password": device.decrypted_ssh_password,
                "secret": device.decrypted_enable_password,
            }
            netdev = NetworkDevice(device_params)   
            netdev.create_vlan([{"vlan_id": vlan.vlan_number, "vlan_name": vlan.vlan_description}])

            return redirect('interface-manager', device_id=device.id)

        except Exception as e:
            print(f"Error during interface discovery: {str(e)}")
            if isinstance(e, Apparato.DoesNotExist):
                print("Device not found.")
                return JsonResponse({'status': 'error', 'message': 'Device not found'}, status=404)
            elif isinstance(e, ValidationError):
                print(f"Validation error: {str(e)}")
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            else:
                print(f"Unexpected error: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400) 
        
@method_decorator(login_required, name='dispatch')
class IsolationHistoryView(TemplateView):
    """View to display the history of interfaces that have been isolated and
    then reinitialized.

    Only shows interfaces with reinitialization_date (completed
    isolation cycles). Groups by device for better organization.
    """
    template_name = 'Devices/isolation_history.html'
    
    def get_context_data(self, **kwargs):
        """Build context for the isolation history template.

        Returns context containing grouped isolation history records by
        device and counts for presentation.
        """
        context = super().get_context_data(**kwargs)
        
        # Get isolation history records that have been reinitialized (completed cycles)
        # and belong to active (non-deleted) devices only
        history_records = Isolation_History.objects.filter(
            reinitialization_date__isnull=False,
            interface__device__is_deleted=False
        ).select_related('interface__device').order_by(
            'interface__device__device_name', 
            '-isolation_date'
        )

        # Get count of currently isolated interfaces for active devices only
        currently_isolated_count = Interfacce.objects.filter(is_isolated=True, device__is_deleted=False).count()
        
        # Group by device for better presentation
        devices_history = {}
        for record in history_records:
            device = record.interface.device
            device_key = f"{device.device_name}_{device.id}"
            
            if device_key not in devices_history:
                devices_history[device_key] = {
                    'device': device,
                    'records': [],
                    'count': 0
                }
            
            devices_history[device_key]['records'].append(record)
            devices_history[device_key]['count'] += 1
        
        context['devices_history'] = devices_history
        context['total_records'] = history_records.count()
        context['currently_isolated_count'] = currently_isolated_count
        
        return context
