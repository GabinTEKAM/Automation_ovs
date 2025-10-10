"""
OpenFlow VLAN Management Functions
Handles VLAN modification and deletion for OpenFlow devices
"""

from typing import List, Dict, Optional
from .flows_utils import (
    delete_flow_robust, 
    access_interface_vlan,
    trunk_interface_vlan,
    delete_interface_flows,
    reset_interface_flows,
)
from .models import VLAN, Interfacce, Apparato


def modify_vlan_openflow(device: Apparato, old_vlan_number: int, new_vlan_number: int, access_interfaces: List = None, trunk_interfaces: List = None) -> bool:
    """
    Modify a VLAN on an OpenFlow device by updating all related flows
    
    Args:
        device: The OpenFlow device
        old_vlan_number: Current VLAN number
        new_vlan_number: New VLAN number
        new_vlan_description: New VLAN description
        access_interfaces: List of access interfaces using this VLAN (optional)
        trunk_interfaces: List of trunk interfaces using this VLAN (optional)
    
    Returns:
        bool: Success status
    """
    node_id = f"openflow:{device.datapath_id}"
    
    try:
        print(f"Modifying VLAN {old_vlan_number} -> {new_vlan_number} on device {node_id}")
        print(f"Device ID: {device.id}, Device name: {device.device_name}")
        
        # If interfaces not provided, query them using the updated VLAN object
        if access_interfaces is None or trunk_interfaces is None:
            print(f"Querying interfaces for VLAN modification...")
            # Get the VLAN object (which now has the new number)
            vlan_obj = VLAN.objects.get(device=device, vlan_number=new_vlan_number)
            print(f"Found VLAN object: ID={vlan_obj.id}, Number={vlan_obj.vlan_number}")
            
            # Get all interfaces affected by this VLAN (including isolated ones for cleanup)
            access_interfaces = list(Interfacce.objects.filter(
                device=device, 
                vlan=vlan_obj, 
                mode='access'
                # Note: Include isolated interfaces to clean up their flows
            )) if access_interfaces is None else access_interfaces
            
            trunk_interfaces = list(Interfacce.objects.filter(
                device=device,
                allowed_vlans=vlan_obj,
                mode='trunk'
                # Note: Include isolated interfaces to clean up their flows  
            )) if trunk_interfaces is None else trunk_interfaces
        
        print(f"Found {len(access_interfaces)} access and {len(trunk_interfaces)} trunk interfaces using VLAN {old_vlan_number}")
        
        # Delete old flows for this VLAN
        _delete_vlan_flows(node_id, old_vlan_number, access_interfaces, trunk_interfaces)
        
        # Create new flows with updated VLAN number (only for non-isolated interfaces)
        # Note: Database has already been updated by Django view
        non_isolated_access = [intf for intf in access_interfaces if not intf.is_isolated]
        non_isolated_trunk = [intf for intf in trunk_interfaces if not intf.is_isolated]
        _create_vlan_flows(node_id, new_vlan_number, non_isolated_access, non_isolated_trunk, device)
        
        print(f"✅ Successfully modified VLAN {old_vlan_number} -> {new_vlan_number}")
        return True
        
    except Exception as e:
        print(f"❌ Error modifying VLAN: {e}")
        return False


def delete_vlan_openflow(device: Apparato, vlan_number: int) -> bool:
    """
    Delete a VLAN from an OpenFlow device and handle interface reassignment
    
    Args:
        device: The OpenFlow device
        vlan_number: VLAN number to delete
    
    Returns:
        bool: Success status
    """
    node_id = f"openflow:{device.datapath_id}"
    
    try:
        print(f"Deleting VLAN {vlan_number} from device {node_id}")
        
        # Get the VLAN object being deleted
        vlan_obj = VLAN.objects.get(device=device, vlan_number=vlan_number)
        
        # Get all interfaces affected by this VLAN (including isolated ones for cleanup)
        access_interfaces = list(Interfacce.objects.filter(
            device=device, 
            vlan=vlan_obj, 
            mode='access'
            # Note: Include isolated interfaces to clean up their flows
        ))
        
        trunk_interfaces = list(Interfacce.objects.filter(
            device=device,
            allowed_vlans=vlan_obj,
            mode='trunk'
            # Note: Include isolated interfaces to clean up their flows
        ))
        
        print(f"Found {len(access_interfaces)} access and {len(trunk_interfaces)} trunk interfaces using VLAN {vlan_number}")
        
        # Delete flows for this VLAN
        _delete_vlan_flows(node_id, vlan_number, access_interfaces, trunk_interfaces)
        
        # Handle interface reassignment
        interfaces_to_reset = []
        interfaces_to_reconfigure = []
        
        # Handle access interfaces - they lose their VLAN and need to be reset
        for interface in access_interfaces:
            # Use update() to bypass model validation when setting both to None
            Interfacce.objects.filter(id=interface.id).update(
                vlan=None,
                mode=None
            )
            interfaces_to_reset.append(interface.interface_name)
            print(f"Reset access interface {interface.interface_name} (mode=None, vlan=None)")
        
        # Handle trunk interfaces
        for interface in trunk_interfaces:
            # Remove deleted VLAN from allowed_vlans
            interface.allowed_vlans.remove(vlan_obj)
            
            # Check remaining allowed VLANs
            remaining_vlans = list(interface.allowed_vlans.all())
            
            if not remaining_vlans:
                # No VLANs left, reset interface using update() to bypass validation
                Interfacce.objects.filter(id=interface.id).update(
                    vlan=None,
                    mode=None
                )
                interfaces_to_reset.append(interface.interface_name)
                print(f"Reset trunk interface {interface.interface_name} (no VLANs remaining)")
            else:
                # Keep as trunk with remaining VLANs
                # No need to manage native VLAN anymore
                interface.save()
                interfaces_to_reconfigure.append(interface)
                print(f"Trunk interface {interface.interface_name} still has {len(remaining_vlans)} VLANs")
        
        # Recreate flows for trunk interfaces that still have VLANs (only non-isolated)
        if interfaces_to_reconfigure:
            non_isolated_to_reconfigure = [intf for intf in interfaces_to_reconfigure if not intf.is_isolated]
            if non_isolated_to_reconfigure:
                _reconfigure_remaining_trunk_interfaces(node_id, non_isolated_to_reconfigure, device)
        
        # Database deletion will be handled by the Django view
        # Do not delete vlan_obj here - let the view handle it
        
        print(f"✅ Successfully deleted VLAN {vlan_number}")
        print(f"📊 Reset {len(interfaces_to_reset)} interfaces, reconfigured {len(interfaces_to_reconfigure)} trunk interfaces")
        return True
        
    except Exception as e:
        print(f"❌ Error deleting VLAN: {e}")
        return False


def _delete_vlan_flows(node_id: str, vlan_number: int, access_interfaces: List, trunk_interfaces: List) -> None:
    """Delete all flows related to a specific VLAN using targeted deletion"""
    
    # Delete access interface flows (2 flows per interface) - only VLAN flows
    for interface in access_interfaces:
        interface_name = interface.interface_name
        interface_data = {
            'mode': 'access',
            'vlan_id': vlan_number
        }
        delete_interface_flows(node_id, interface_name, interface_data)
    
    # Delete trunk interface flows (1 flow per VLAN per interface)
    for interface in trunk_interfaces:
        interface_name = interface.interface_name
        # Only delete the flow for the specific VLAN being deleted
        flow_id = f"trunk_interface_{interface_name}_vlan{vlan_number}"
        if delete_flow_robust(node_id, 1, flow_id):
            print(f"🗑️ Deleted trunk flow: {flow_id}")
        else:
            print(f"❌ Failed to delete trunk flow: {flow_id}")


def _create_vlan_flows(node_id: str, vlan_number: int, access_interfaces: List, trunk_interfaces: List, device: Apparato) -> None:
    """Create flows for a VLAN with updated number"""
    
    # Build interface mapping for forwarding decisions
    all_vlan_interfaces = []
    for intf in access_interfaces + trunk_interfaces:
        all_vlan_interfaces.append(intf.interface_name)
    
    # Create access interface flows
    for interface in access_interfaces:
        interface_name = interface.interface_name
        allowed_interfaces = [iface for iface in all_vlan_interfaces if iface != interface_name]
        
        success = access_interface_vlan(node_id, interface_name, vlan_number, allowed_interfaces)
        if success:
            print(f"✅ Created access flows for {interface_name} VLAN {vlan_number}")
        else:
            print(f"❌ Failed to create access flows for {interface_name} VLAN {vlan_number}")
    
    # Create trunk interface flows
    for interface in trunk_interfaces:
        interface_name = interface.interface_name
        allowed_interfaces = [iface for iface in all_vlan_interfaces if iface != interface_name]
        
        success = trunk_interface_vlan(node_id, interface_name, vlan_number, allowed_interfaces)
        if success:
            print(f"✅ Created trunk flow for {interface_name} VLAN {vlan_number}")
        else:
            print(f"❌ Failed to create trunk flow for {interface_name} VLAN {vlan_number}")


def _reconfigure_remaining_trunk_interfaces(node_id: str, trunk_interfaces: List, device: Apparato) -> None:
    """Reconfigure trunk interfaces that still have remaining VLANs after deletion"""
    
    for interface in trunk_interfaces:
        interface_name = interface.interface_name
        remaining_vlans = list(interface.allowed_vlans.all())
        
        # Get all interfaces that share VLANs with this trunk interface
        for vlan in remaining_vlans:
            # Get all interfaces on this VLAN for forwarding
            vlan_interfaces = []
            
            # Access interfaces on this VLAN
            access_intfs = Interfacce.objects.filter(
                device=device, 
                vlan=vlan, 
                mode='access',
                is_isolated=False
            )
            vlan_interfaces.extend([intf.interface_name for intf in access_intfs])
            
            # Trunk interfaces with this VLAN in allowed_vlans
            trunk_intfs = Interfacce.objects.filter(
                device=device,
                allowed_vlans=vlan,
                mode='trunk',
                is_isolated=False
            )
            vlan_interfaces.extend([intf.interface_name for intf in trunk_intfs])
            
            # Remove duplicates and exclude self
            allowed_interfaces = list(set(vlan_interfaces))
            if interface_name in allowed_interfaces:
                allowed_interfaces.remove(interface_name)
            
            # Create trunk flow for this VLAN
            success = trunk_interface_vlan(node_id, interface_name, vlan.vlan_number, allowed_interfaces)
            if success:
                print(f"✅ Reconfigured trunk flow for {interface_name} VLAN {vlan.vlan_number}")
            else:
                print(f"❌ Failed to reconfigure trunk flow for {interface_name} VLAN {vlan.vlan_number}")


def reset_interface_openflow(device: Apparato, interface_name: str, current_interface_data: dict = None) -> bool:
    """
    Reset an interface on OpenFlow device (remove all VLAN flows)
    This is called when mode=None and vlan=None
    
    Args:
        device: The OpenFlow device
        interface_name: Interface to reset
        current_interface_data: Current interface configuration (if available)
    
    Returns:
        bool: Success status
    """
    node_id = f"openflow:{device.datapath_id}"
    
    try:
        print(f"🔄 Resetting interface {interface_name} on device {node_id}")
        
        if current_interface_data:
            # Use provided current configuration - reset everything
            success = reset_interface_flows(node_id, interface_name, current_interface_data)
        else:
            # Get current configuration from database
            interface_obj = Interfacce.objects.get(device=device, interface_name=interface_name)
            
            # Build current configuration data
            interface_data = {
                'mode': interface_obj.mode,
                'vlan_id': interface_obj.vlan.vlan_number if interface_obj.vlan else None,
                'allowed_vlans': [v.vlan_number for v in interface_obj.allowed_vlans.all()]
            }
            
            # Reset everything including isolation
            success = reset_interface_flows(node_id, interface_name, interface_data)
        
        if success:
            print(f"✅ Successfully reset interface {interface_name}")
        else:
            print(f"❌ Partial failure resetting interface {interface_name}")
        
        return success
        
    except Exception as e:
        print(f"❌ Error resetting interface {interface_name}: {e}")
        return False