from django.db import transaction
from django.contrib import messages
from .models import VLAN, Apparato, Interfacce
from .Devices_connect import NetworkDevice
from .flows_utils import  *

def process_ssh_devices(request):
    """Process all SSH devices while maintaining state"""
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
                device = Apparato.objects.get(id=device_id) 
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
                success, result = collect_interfaces(request, device)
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
    """Process all OpenFlow devices while maintaining state"""
    with transaction.atomic():
        state = request.session['processing_state']
        of_state = state['openflow']
        
        if not of_state['pending']:
            return
            
        try:
            pending_ids = of_state['pending'].copy()

            
            for device_id in pending_ids:
                try:
                    device = Apparato.objects.get(id=device_id)
                    # Get device parameters from ODL
                    device_params = get_devices_params(device.ip_address)

                    if  device_params: 
                        device_dpid= device_params['datapath_id']
                        interfaces = device_params["Interfaces"]
                        print(f"Processing device {device_id} with DPID {device_dpid} and interfaces {interfaces}")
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
                        # Add isolation VLAN flow
                        # node_id = find_node_by_ip( device.ip_address)
                        # print(f"Node ID for {device.ip_address}: {node_id}")
                        # if node_id:
                        #     iso = add_isolation_vlan(node_id) 
                        #     print(f"Isolation VLAN added for node {node_id}: {iso}")
                        #     # Add default flow if needed
                        #     iso = add_default_flow(node_id) 
                        #     print(f"Default flow added for node {node_id}: {iso}")
                            # fw = add_forwarding_vlan_flow(node_id)
                            # print(f"Forwarding flow added for node {node_id}: {fw}")
                    else:
                        print(f"No matching datapath for device {device_id} with IP {device.ip_address}")
                        of_state['failed'].append({
                            'id': device_id,
                            'error': "No matching datapath in ODL"
                        })
                    
                except Exception as e:
                    print(f"Error processing device {device_id}: {str(e)}")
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

def generate_final_report(request, state):
    """Generate summary messages from the processing state"""
    ssh_success = len(state['ssh']['completed'])
    ssh_failed = len(state['ssh']['failed'])
    of_success = len(state['openflow']['completed'])
    of_failed = len(state['openflow']['failed'])
    
    if ssh_success or of_success:
        messages.success(request, 
            f"""Successfully processed:
            - SSH: {ssh_success} devices ({sum(d['interfaces'] for d in state['ssh']['completed'])} interfaces)
            - OpenFlow: {of_success} devices ({sum(d['interfaces'] for d in state['openflow']['completed'])} interfaces)""")
    
    if ssh_failed or of_failed:
        messages.error(request,
            f"""Failed to process:
            - SSH: {ssh_failed} devices 
            - OpenFlow: {of_failed} devices""")
    
def collect_interfaces(request, device):
    """Handles interface collection for a single device"""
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
        print(f"Cleared {deleted_count} existing interfaces for device {device.device_name}")
        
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
            else:
                print(f"Interface {name} already exists, skipping...")
        
        print(f"Created {len(created_interfaces)} new interfaces for device {device.device_name}")
        return True, len(created_interfaces)
    except Exception as e:
        print(f"Interface collection failed for {device}: {str(e)}")
        return False, str(e)
    
    