import json
from django.http import JsonResponse
from django.shortcuts import render
from django.views import View
from rest_framework.decorators import api_view
from rest_framework.response import Response

from Devices.Devices_connect import NetworkDevice
from Devices.models import *


class InterfaceIsolatedView(View):
    """Main interface configuration dashboard"""
    template_name = 'Devices/interfaces_isolated.html'
    
    def get(self, request):
        interfaces = Interfacce.objects.all().filter(is_isolated=True).values('id', 'device_id', 'device__device_name', 'isolation_date', 'interface_name')
        return render(request, self.template_name, {'interfaces': interfaces}) 
    
    def  post(self, request): 
        try: 
            interface_id  = json.loads(request.body)["interface_id"]
            interface = Interfacce.objects.get(id= interface_id)
            interface_name,  device, vlan_number = interface.interface_name, interface.device,  interface.vlan.vlan_number 
            
            if  device.protocol=="SSH": 
            # Connect to device and apply configuration
                netmiko_params = { 
                    'device_type': device.device_type,
                    'host': device.ip_address,
                    'username': device.ssh_username,
                    'password': device.decrypted_ssh_password,
                    'secret': device.decrypted_enable_password,
                }
                connection = NetworkDevice(netmiko_params)
                connection.assign_interf_vlan_access([{"interface_name": interface_name, "vlan_id": vlan_number}]) 
                # Update interface status
                interface.is_isolated = False
                interface.save()
                return JsonResponse({"success": "success"})
            else: 
                pass
        except Exception as e: 
            return JsonResponse({"success":False}) 

@api_view(["POST"]) 
def interface_isolation(request):
    target_ip = request.data.get('ip_address')
    interface_name = request.data.get('interface_name') 
    device = Apparato.objects.get(ip_address=target_ip)
    vlan = VLAN.objects.get(vlan_description = "security",device=device ).vlan_number 

    if  device.protocol=="SSH": 
        # Connect to device and apply configuration
        netmiko_params = { 
            'device_type': device.device_type,
            'host': device.ip_address,
            'username': device.ssh_username,
            'password': device.decrypted_ssh_password,
            'secret': device.decrypted_enable_password,
        }
        connection = NetworkDevice(netmiko_params)
        connection.assign_interf_vlan_access([{"interface_name": interface_name, "vlan_id": vlan}])
        # Update interface status
        interface = Interfacce.objects.get(interface_name=interface_name, device=device)
        interface.is_isolated = True
        interface.save()
        return Response({"success": "success"})

    else: 
        pass