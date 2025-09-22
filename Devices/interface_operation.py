from django.shortcuts import redirect
from django.views.generic import TemplateView
from django.views import View
from django.http import JsonResponse
from django.core.exceptions import ValidationError
from .flows_utils import * 
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
from .device_registrations_utils import collect_interfaces
from Devices.Devices_connect import NetworkDevice 
from .models import Apparato, Interfacce, VLAN
import json
import csv
from io import StringIO
import re 

@method_decorator(login_required, name='dispatch')
class InterfaceManagerView(TemplateView):
    """Main interface configuration dashboard"""
    template_name = 'Devices/interfaces_manager.html'
    
    def get_context_data(self, **kwargs):
        """Get context data for rendering the interface manager"""
        context = super().get_context_data(**kwargs)
        context['devices'] = Apparato.objects.all().order_by('device_name')
        if 'device_id' in self.kwargs or  "device" in self.request.GET:
            device_id = self.kwargs.get('device_id') or self.request.GET.get('device')
            print(f"Selected device ID: {device_id}")
            selected_device = Apparato.objects.filter(id=device_id).first()
            context["devices"] = Apparato.objects.all().order_by('device_name')
            context['selected_device'] = selected_device
            print(f'context', context)
            return context
        context['selected_device'] = None
        print(f'context', context)
        return context

@method_decorator(login_required, name='dispatch')
class DeviceConfigAPI(View):
    """Handles device configuration data"""
    
    def get(self, request):
        """Get all configuration data for selected device"""
        device_id = request.GET.get('device_id')
        print(f"Fetching configuration for device ID: {device_id}")
        if not device_id:
            return JsonResponse({'error': 'Device ID required'}, status=400)
        
        try:
            device = Apparato.objects.get(id=device_id)
            
            # Get all interfaces with their current configuration
            interfaces = Interfacce.objects.filter(device=device,  is_isolated=False).values('id', 'device', 'interface_name', 'vlan',  'mode')
            interfaces_isolated = Interfacce.objects.all().filter(device=device, is_isolated=True).values('id', 'device_id', 'device__device_name', 'isolation_date', 'interface_name', "device__ip_address")
            # Get available VLANs for dropdown
            vlans = VLAN.objects.filter(device=device).exclude(vlan_description = "security").values('id', 'vlan_number')
            return JsonResponse({
                'status': 'success',
                'interfaces': list(interfaces),
                'vlans': {str(vlan['id']): vlan['vlan_number'] for vlan in vlans}, 
                "interfaces_isolated": list(interfaces_isolated)
            })
            
        except Exception as e:
            print(f"Error fetching device config: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    def post(self, request):
        """Apply configuration to device"""

        try:
            # Update database with new configuration
            config = json.loads(request.body)
            print(f"Applying configuration: {config}") 
            print(f"Device ID: {config['device_id']}")
            print(f"Interfaces_test: {config['interfaces']}")
            for interface in config['interfaces']:
                Interfacce.objects.filter(
                    id=interface['id']
                ).update(
                    vlan_id=interface['vlan'],
                    mode=interface['mode']
                )
            
            device = Apparato.objects.get(id=config['device_id']) 
            access_interfaces, trunk_interfaces = [], []
            for interface in config['interfaces']:
                if interface['mode'] == 'access':
                    access_interfaces.append({
                        'interface_name': interface['interface_name'],
                        'vlan_id': VLAN.objects.get(id = int(interface['vlan'])).vlan_number
                    })
                elif interface['mode'] == 'trunk':
                    trunk_interfaces.append({
                        'interface_name': interface['interface_name'],
                        'vlan_id':  VLAN.objects.get(id = int(interface['vlan'])).vlan_number
                    }) 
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
                connection.assign_interf_vlan_access(access_interfaces) 
            else:
                interfaces_vlan = access_interfaces + trunk_interfaces
                print(f"Applying configuration to device {device.id} with interfaces: {interfaces_vlan}")
                print(f"Applying VLANs to interfaces: {interfaces_vlan}")

                for interface in interfaces_vlan:
                    print(f'interface: {interface}')
                    print(f'interface_name: {interface["interface_name"]}')
                    print(f"Applying VLAN {interface['vlan_id']} to interface {interface['interface_name']}")
                    # Here you would call the method to apply VLANs via ODL 
                    node_id = find_node_by_ip(device.ip_address)
                    print(f"Node ID for {device.ip_address}: {node_id}")

                    if node_id:
                        print(f"Adding VLAN {interface['vlan_id']} to interface {interface['interface_name']} on node {node_id}")
                        add_vlan_flow(node_id, interface['vlan_id'], interface['interface_name'])
                    else:  
                        print(f"Node not found for device {device.ip_address}")
                        raise ValidationError(f"Node not found for device {device.ip_address}")
            # If everything is successful, return success response
            print("Configuration applied successfully")
            return JsonResponse({
                'status':"success"
            })
            
        except Exception as e:
            print(f"Error applying configuration: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

@method_decorator(login_required, name='dispatch')
class InterfaceCSVImportView(View):
    """Handles CSV file processing"""
    
    def post(self, request):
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
    """Discover interfaces for a device"""
    
    def get(self, request):
        device_id = request.GET.get('device_id')
        if not device_id:
            return JsonResponse({'status': 'error', 'message': 'Device ID required'}, status=400)

        try:
            device = Apparato.objects.get(id=device_id) 
            if  device.protocol != "SSH":
                return JsonResponse({'status': 'error', 'message': 'Only SSH devices supported'}, status=400)
            
            else:
                Interfaces = collect_interfaces(request, device)
                if not Interfaces[0]:
                    return JsonResponse({'status': 'error', 'message': collect_interfaces[1]}, status=400)
                
                netdev = NetworkDevice({
                'device_type': device.device_type,
                'host': device.ip_address,
                'username': device.ssh_username,
                'password': device.decrypted_ssh_password,
                'secret': device.decrypted_enable_password,
            })
            interfaces = netdev.interface_discovery()
            
            # Save interfaces to the database
            Interfacce.objects.bulk_create([
                Interfacce(device=device, interface_name=name, vlan=None)
                for name in interfaces
            ])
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
                return JsonResponse({'status': 'error', 'message': 'Device not found'}, status=404)
            elif isinstance(e, ValidationError):
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            else:
                print(f"Unexpected error: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)