import json
from django.http import JsonResponse
from django.shortcuts import render
from django.views import View
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import permission_classes
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
from Devices.Devices_connect import NetworkDevice
from Devices.flows_utils import  find_node_by_ip, isolated_interface,  remove_isolated_interface
from Devices.models import *


@method_decorator(login_required, name='dispatch')
class InterfaceIsolatedView(View):
    """View for managing isolated network interfaces.

    This view provides a dashboard to display all isolated interfaces and allows users to remove isolation from a selected interface.
    Methods:
        get(request):
            Retrieves all interfaces marked as isolated and renders them in the dashboard template.
        post(request):
            Removes isolation from a specified interface. Depending on the device protocol (SSH or other), it connects to the device and applies the necessary configuration to reassign the interface to its VLAN, then updates the interface status in the database.
    """
    """Main interface configuration dashboard."""
    template_name = 'Devices/interfaces_isolated2.html'
    
    def get(self, request):
        """Render a dashboard listing all currently isolated interfaces.

        The view collects interfaces marked as isolated and includes
        their current isolation timestamp from the associated
        Isolation_History record. Returns a rendered HTML page with the
        list.
        """
        # Get isolated interfaces with their current isolation date from the history
        interfaces = Interfacce.objects.filter(is_isolated=True).select_related('device', 'current_isolation').values(
            'id', 
            'device_id', 
            'device__device_name', 
            'interface_name', 
            'device__ip_address'
        )
        
        # Add isolation date from current isolation history
        interface_list = []
        for interface_data in interfaces:
            interface_obj = Interfacce.objects.get(id=interface_data['id'])
            current_isolation = interface_obj.current_isolation
            interface_data['isolation_date'] = current_isolation.isolation_date if current_isolation else None
            interface_list.append(interface_data)
            
        return render(request, self.template_name, {'interfaces': interface_list}) 
    
    def  post(self, request): 
        """Remove isolation from a selected interface.

        The request body must contain JSON with key 'interface_id'.
        Depending on the device protocol, the method will either connect
        via SSH to reassign the VLAN or use OpenFlow utilities to remove
        the isolation flow. The interface database record is updated on
        success. Returns a JsonResponse indicating success or failure.
        """
        try: 
            interface_id  = json.loads(request.body)["interface_id"]
            interface = Interfacce.objects.get(id= interface_id)
            if interface.vlan is None:
                vlan_number = None
            else:
                vlan_number = interface.vlan.vlan_number

            interface_name,  device = interface.interface_name, interface.device
            if  device.protocol=="SSH": 
            # Connect to device and apply configuration
                from django.utils import timezone
                
                netmiko_params = { 
                    'device_type': device.device_type,
                    'host': device.ip_address,
                    'username': device.ssh_username,
                    'password': device.decrypted_ssh_password,
                    'secret': device.decrypted_enable_password,
                }
                connection = NetworkDevice(netmiko_params)
                
                # Capture timestamp RIGHT BEFORE sending the reinitialization command
                reinitialization_timestamp = timezone.now()
                
                # Send the reinitialization command
                connection.assign_interf_vlan_access([{"interface_name": interface_name, "vlan_id": vlan_number}])
                
                # Update interface status with the captured timestamp
                interface.is_isolated = False
                interface.save(reinitialization_timestamp=reinitialization_timestamp)
                
                return JsonResponse({"success": "success"})
            else:
                from django.utils import timezone
                
                node_id = find_node_by_ip(device.ip_address)
                if node_id:
                    # Capture timestamp RIGHT BEFORE removing the isolation flow
                    reinitialization_timestamp = timezone.now()
                    
                    # Remove isolation flow from OpenFlow device
                    remove_isolated_interface(node_id, interface_name)
                    
                    # Update interface status and handle reinitialization history with captured timestamp
                    interface.is_isolated = False
                    interface.save(reinitialization_timestamp=reinitialization_timestamp)
                    
                    return JsonResponse({"success": "success"})
        except Exception as e:
            return JsonResponse({"success":False}) 

# @api_view(["POST"])
# @permission_classes([IsAuthenticated])
# def interface_isolation(request):
#     """API endpoint to isolate an interface"""
#     target_ip = request.data.get('ip_address')
#     target_mac = request.data.get('target_mac') 
#     device = Apparato.objects.get(ip_address=target_ip)
#     vlan = VLAN.objects.get(vlan_description = "security",device=device ).vlan_number 

#     if  device.protocol=="SSH": 
#         try:
#             # Connect to device and apply configuration
#             netmiko_params = { 
#                 'device_type': device.device_type,
#                 'host': device.ip_address,
#                 'username': device.ssh_username,
#                 'password': device.decrypted_ssh_password,
#                 'secret': device.decrypted_enable_password,
#             }
#             connection = NetworkDevice(netmiko_params)
#             interface_name= connection.get_port_from_mac(target_mac) # Assuming this returns an interface name
#             connection.assign_interf_vlan_access([{"interface_name": interface_name, "vlan_id": vlan}])
#             # # Update interface status
#             interface = Interfacce.objects.get(interface_name=interface_name, device=device)
#             interface.is_isolated = True
#             interface.save()
#             return Response({"success": True, "message": f"Interface {interface_name} isolated successfully."}) 
#         except Exception as e:
#             print(f"Error isolating interface: {str(e)}")
#             return Response({"success": False, "error": str(e)}, status=500)

#     else: 
#         nodes = get_nodes()
#         for node in nodes['nodes']['node']:
#             if node["flow-node-inventory:ip-address"] == target_ip:
#                 print(f"Found matching node with IP: {target_ip}")
#                 for connector in node['node-connector']:
#                     if connector['flow-node-inventory:hardware-address'].lower() == target_mac.lower().strip() and connector.get('flow-node-inventory:name')!= "br-ovs":  # Exclude the bridge interface
#                         print(f"Found matching MAC: {target_mac} on node {node['id']}")
#                         interface_name = connector["flow-node-inventory:name"]
#                         # # Update interface status
#                         interface = Interfacce.objects.get(interface_name=interface_name, device=device)
#                         interface.is_isolated = True
#                         interface.save()
#                         add_vlan_flow(node['id'], vlan, interface_name)
#                         return Response({"success": True, "message": f"Interface {interface_name} isolated successfully."})
#         return Response({"success": False, "error": "Device or interface not found."}, status=404)               
    



@api_view(["POST"])
@permission_classes([IsAuthenticated])
def interface_isolation(request):
    """Isolates a network interface on a device by assigning it to a security
    VLAN.

    This function retrieves the target device and interface from the request data,
    processes the interface name, and assigns the interface to a VLAN designated for security.
    The isolation is performed using either SSH (via Netmiko) or OpenFlow, depending on the device protocol.
    The interface's isolation status is updated in the database.

    Args:
        request: A Django REST framework request object containing:
            - 'ip_address': The IP address of the target device.
            - 'interface_name': The name of the interface to isolate.

    Returns:
        Response: A DRF Response object with:
            - success (bool): True if isolation was successful, False otherwise.
            - message (str): Success or error message.
            - isolation_date (datetime, optional): The date when the interface was isolated (from isolation history).
            - error (str, optional): Error message if isolation failed.

    Raises:
        Exception: If device or VLAN lookup fails, or if isolation operation encounters an error.
    """
    """API endpoint to isolate a network interface by assigning it to the
    security VLAN.

    Expects `ip_address` and `interface_name` in the request data. Uses SSH or OpenFlow
    depending on the device protocol. Returns a DRF Response with details about the isolation result.
    """
    target_ip = request.data.get('ip_address')
    interface_name = request.data.get('interface_name').strip()
    device = Apparato.active.get(ip_address=target_ip) 
    if  ":" in interface_name:
        interface_name = interface_name.split(":", 1)[1].strip()
    if interface_name.endswith(","):
        interface_name = interface_name[:-1].strip()
    vlan = VLAN.objects.get(vlan_description = "security",device=device ).vlan_number
    if  device.protocol=="SSH": 
        try:            
            # Connect to device and apply configuration
            netmiko_params = { 
                'device_type': device.device_type,
                'host': device.ip_address,
                'username': device.ssh_username,
                'password': device.decrypted_ssh_password,
                'secret': device.decrypted_enable_password,
            }
            connection = NetworkDevice(netmiko_params)
            
            # Capture timestamp RIGHT BEFORE sending the isolation command
            isolation_timestamp = timezone.now()
            
            # Send the isolation command
            connection.assign_interf_vlan_access([{"interface_name": interface_name, "vlan_id": vlan}])
            
            # Update interface status and create isolation history with the captured timestamp
            interface = Interfacce.objects.get(interface_name=interface_name, device=device)
            interface.is_isolated = True
            interface.save(isolation_timestamp=isolation_timestamp)
            
            # Refresh to get the isolation history with the correct timestamp
            interface.refresh_from_db()
            
            # Convert isolation_date to local timezone for response
            isolation_date_local = None
            if interface.current_isolation:
                isolation_date_local = timezone.localtime(interface.current_isolation.isolation_date)
            
            return Response({
                "success": True, 
                "message": f"Interface {interface_name} isolated successfully.",
                "isolation_date": isolation_date_local
            }) 
        except Exception as e:
            return Response({"success": False, "error": str(e)}, status=500)
    else:
        try:            
            node_id = f"openflow:{device.datapath_id}"
            
            # Capture timestamp RIGHT BEFORE sending the OpenFlow rule
            isolation_timestamp = timezone.now()
            
            # Get result and timestamp from OpenFlow (it returns tuple)
            success = isolated_interface(node_id, interface_name)
            
            if success: 
                # Use the OpenFlow timestamp if available, otherwise use the pre-captured one
                actual_timestamp =  isolation_timestamp
                
                # Update interface status and create isolation history with the captured timestamp
                interface = Interfacce.objects.get(interface_name=interface_name, device=device)
                interface.is_isolated = True
                interface.save(isolation_timestamp=actual_timestamp)
                
                # Refresh to get the isolation history with the correct timestamp
                interface.refresh_from_db()
                
                # Convert isolation_date to local timezone for response
                isolation_date_local = None
                if interface.current_isolation:
                    isolation_date_local = timezone.localtime(interface.current_isolation.isolation_date)
                
                return Response({
                    "success": True, 
                    "message": f"Interface {interface_name} isolated successfully.",
                    "isolation_date": isolation_date_local
                })
            else:
                return Response({"success": False, "error": "Failed to apply OpenFlow isolation rule"}, status=500)
        except Exception as e:
            return Response({"success": False, "error": str(e)}, status=500)