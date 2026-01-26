from django.db import transaction
from django.contrib import messages
from .models import VLAN, Apparato, Interfacce
from .Devices_connect import NetworkDevice
from .flows_utils import  *

def process_ssh_devices(request):
    """
        Process all SSH devices while maintaining state
        Args:        request (HttpRequest): The incoming request with session data.
        Returns:        None
        Modifies:        request.session['processing_state'] to track progress.
        Side Effects:        Connects to devices, creates VLANs, collects interfaces.
        Note:        This function assumes that the session has been initialized with a 'processing_state' dictionary containing:
                {
                    'ssh': {
                        'pending': [list of device IDs to process],
                        'completed': [],
                        'failed': []
                    }
                }   
    """
    while True:
        with transaction.atomic():
            # Get current state atomically
            state = request.session['processing_state']
            ssh_state = state['ssh']
            
            if not ssh_state['pending']:
                break
                
            device_id = ssh_state['pending'].pop(0)
            request.session.modified = True
            
            try:
                device = Apparato.active.get(id=device_id) 
                # Ensure the device has a VLAN object for isolation
                vlan = VLAN.objects.get(vlan_description = "security",device=device )
                # Prepare device parameters
                device_params = {
                    "host": device.ip_address,
                    "device_type": device.device_type,
                    "username": device.ssh_username,
                    "password": device.decrypted_ssh_password,
                    "secret": device.decrypted_enable_password,
                }
                # Connect and create VLAN
                netdev = NetworkDevice(device_params)   
                netdev.create_vlan([{"vlan_id": vlan.vlan_number, "vlan_name": vlan.vlan_description}])
                # Collect interfaces for the device
                success, result = collect_interfaces(device)
                if success:
                    ssh_state['completed'].append({
                        'id': device_id,
                        'interfaces': result
                    })
                else:
                    ssh_state['failed'].append({
                        'id': device_id,
                        'error': result
                    })
            except Exception as e:
                ssh_state['failed'].append({
                    'id': device_id,
                    'error': str(e)
                })

def process_openflow_devices(request):
    """
        Process all OpenFlow devices while maintaining state
        Args:
            request (HttpRequest): The incoming request with session data.
        Returns:
            None
        Modifies:
            request.session['processing_state'] to track progress.
        Side Effects:
            Connects to OpenFlow controller, retrieves device info, collects interfaces.
    """
    with transaction.atomic():
        state = request.session['processing_state']
        of_state = state['openflow']
        
        if not of_state['pending']:
            return
            
        try:
            pending_ids = of_state['pending'].copy()

            
            for device_id in pending_ids:
                try:
                    device = Apparato.active.get(id=device_id)
                    # Get device parameters from ODL
                    device_params = get_devices_params(device.ip_address)

                    if  device_params: 
                        device_dpid= device_params['datapath_id']
                        interfaces = device_params["Interfaces"]
                        node_id = f"openflow:{device_dpid}"
                        
                        # Push management flows to ensure SSH/ping connectivity
                        try:
                            push_management_flows(node_id, device.ip_address)
                        except Exception as flow_error:
                            # Log but continue - management flows are important but not critical for registration
                            pass
                        
                        # Clear existing interfaces first?  
                        Interfacce.objects.filter(device=device).delete() 
                        # Create new interfaces
                        Interfacce.objects.bulk_create([
                            Interfacce(device=device, interface_name=name, vlan=None)
                            for name in interfaces
                        ])
                        device.datapath_id = device_dpid
                        device.save()
                        of_state['completed'].append({
                            'id': device_id,
                            'interfaces': len(interfaces)
                        }) 
                    else:
                        of_state['failed'].append({
                            'id': device_id,
                            'error': "No matching datapath in ODL"
                        })
                    
                except Exception as e:
                    of_state['failed'].append({
                        'id': device_id,
                        'error': str(e)
                    })
                    
            request.session.modified = True
        except Exception as e:
            # Mark all pending as failed if ODL query fails
            for device_id in of_state['pending']:
                of_state['failed'].append({
                    'id': device_id,
                    'error': f"ODL query failed: {str(e)}"
                })
            of_state['pending'] = []
            request.session.modified = True

def collect_interfaces(device):
    """
        Handles interface collection for a single device
        Args:
            device (Apparato): The device instance to collect interfaces from.
        Returns:
            tuple: (success: bool, result: int or str)
                On success, returns (True, number_of_interfaces_collected).
                On failure, returns (False, error_message).
        Side Effects:
            Connects to the device via SSH, retrieves interface list, updates database.
        Note:        Existing interfaces for the device are cleared before adding new ones. 
                     assuming the device is reachable and credentials are correct.

    """
    try:

        device_params = {
                "host": device.ip_address,
                "device_type": device.device_type,
                "username": device.ssh_username,
                "password": device.decrypted_ssh_password,
                "secret": device.decrypted_enable_password,
            }
        
        SSH_device = NetworkDevice(device_params)
        interfaces = SSH_device.interface_discovery()
        
        if not interfaces:
            return False, "No interfaces discovered"
        
        # Clear existing interfaces first to prevent duplicates
        deleted_count = Interfacce.objects.filter(device=device).delete()[0]
        
        # Create new interfaces (use get_or_create to prevent duplicates)
        created_interfaces = []
        for name in interfaces:
            interface, created = Interfacce.objects.get_or_create(
                device=device, 
                interface_name=name,
                defaults={'vlan': None}
            )
            if created:
                created_interfaces.append(interface)
        
        return True, len(created_interfaces)
    except Exception as e:
        return False, str(e)
    
