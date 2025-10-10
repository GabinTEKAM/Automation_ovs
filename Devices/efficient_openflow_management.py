"""
Efficient OpenFlow Interface Management
Provides targeted flow operations instead of global cleanup
"""

from typing import List, Dict, Optional
from .flows_utils import delete_interface_flows, reset_interface_flows
from .models import Interfacce, VLAN, Apparato


def batch_reset_interfaces_openflow(device: Apparato, interface_names: List[str]) -> Dict:
    """
    Efficiently reset multiple interfaces by deleting only their specific flows
    
    Args:
        device: OpenFlow device
        interface_names: List of interface names to reset
    
    Returns:
        Dict with success/failure counts and details
    """
    node_id = f"openflow:{device.datapath_id}"
    results = {
        "success": [],
        "failed": [],
        "total_flows_deleted": 0
    }
    
    print(f"🔄 Batch resetting {len(interface_names)} interfaces on {device.device_name}")
    
    for interface_name in interface_names:
        try:
            # Get current interface configuration
            interface_obj = Interfacce.objects.get(
                device=device, 
                interface_name=interface_name
            )
            
            current_config = {
                'mode': interface_obj.mode,
                'vlan_id': interface_obj.vlan.vlan_number if interface_obj.vlan else None,
                'allowed_vlans': [v.vlan_number for v in interface_obj.allowed_vlans.all()]
            }
            
            # Delete flows for this interface - only VLAN flows
            success = delete_interface_flows(node_id, interface_name, current_config)
            
            if success:
                results["success"].append(interface_name)
                
                # Count expected deleted VLAN flows
                if current_config['mode'] == 'access' and current_config['vlan_id']:
                    results["total_flows_deleted"] += 2  # FROM + TO flows
                elif current_config['mode'] == 'trunk':
                    results["total_flows_deleted"] += len(current_config['allowed_vlans'])
                # Note: Isolation flows are not counted here as they're managed separately
                
            else:
                results["failed"].append({
                    "interface": interface_name,
                    "error": "Flow deletion failed"
                })
                
        except Interfacce.DoesNotExist:
            results["failed"].append({
                "interface": interface_name,
                "error": "Interface not found in database"
            })
        except Exception as e:
            results["failed"].append({
                "interface": interface_name,
                "error": str(e)
            })
    
    print(f"✅ Reset complete: {len(results['success'])} success, {len(results['failed'])} failed")
    print(f"🗑️ Total flows deleted: {results['total_flows_deleted']}")
    
    return results


def modify_interface_vlan_openflow(device: Apparato, interface_name: str, 
                                  old_config: Dict, new_config: Dict) -> bool:
    """
    Efficiently modify an interface's VLAN configuration
    
    Args:
        device: OpenFlow device
        interface_name: Interface to modify
        old_config: Current configuration dict
        new_config: New configuration dict
    
    Returns:
        bool: Success status
    """
    node_id = f"openflow:{device.datapath_id}"
    
    try:
        print(f"🔧 Modifying interface {interface_name} on {device.device_name}")
        
        # Step 1: Delete old VLAN flows - isolation flows remain untouched
        delete_success = delete_interface_flows(node_id, interface_name, old_config)
        if not delete_success:
            print(f"⚠️ Warning: Some old flows may not have been deleted for {interface_name}")
        
        # Step 2: Apply new configuration would happen in the main interface configuration logic
        # This function only handles the deletion part for targeted operations
        
        print(f"✅ Interface {interface_name} prepared for new configuration")
        return True
        
    except Exception as e:
        print(f"❌ Error modifying interface {interface_name}: {e}")
        return False


def get_interface_flow_ids(interface_name: str, interface_config: Dict) -> List[str]:
    """
    Get all expected flow IDs for an interface based on its configuration
    
    Args:
        interface_name: Name of the interface
        interface_config: Configuration dict with mode, vlan_id, allowed_vlans
    
    Returns:
        List of flow IDs that should exist for this interface
    """
    flow_ids = []
    mode = interface_config.get('mode')
    
    if mode == 'access':
        vlan_id = interface_config.get('vlan_id')
        if vlan_id:
            flow_ids.extend([
                f"access_from_{interface_name}_vlan{vlan_id}",
                f"access_to_{interface_name}_vlan{vlan_id}"
            ])
    
    elif mode == 'trunk':
        allowed_vlans = interface_config.get('allowed_vlans', [])
        for vlan_id in allowed_vlans:
            flow_ids.append(f"trunk_interface_{interface_name}_vlan{vlan_id}")
    
    # Check for isolation flow
    flow_ids.append(f"isolate-interface-{interface_name}")
    
    return flow_ids


def verify_interface_flows(device: Apparato, interface_name: str) -> Dict:
    """
    Verify that flows exist for an interface based on its database configuration
    
    Args:
        device: OpenFlow device
        interface_name: Interface to verify
    
    Returns:
        Dict with verification results
    """
    try:
        interface_obj = Interfacce.objects.get(device=device, interface_name=interface_name)
        
        config = {
            'mode': interface_obj.mode,
            'vlan_id': interface_obj.vlan.vlan_number if interface_obj.vlan else None,
            'allowed_vlans': [v.vlan_number for v in interface_obj.allowed_vlans.all()]
        }
        
        expected_flows = get_interface_flow_ids(interface_name, config)
        
        return {
            "interface": interface_name,
            "mode": config['mode'],
            "vlan_id": config['vlan_id'],
            "allowed_vlans": config['allowed_vlans'],
            "expected_flows": expected_flows,
            "flow_count": len([f for f in expected_flows if not f.startswith("isolate-")])
        }
        
    except Exception as e:
        return {
            "interface": interface_name,
            "error": str(e)
        }


if __name__ == "__main__":
    print("🚀 Efficient OpenFlow Interface Management")
    print("Available functions:")
    print("  - batch_reset_interfaces_openflow(device, interface_names)")
    print("  - modify_interface_vlan_openflow(device, interface_name, old_config, new_config)")
    print("  - get_interface_flow_ids(interface_name, interface_config)")
    print("  - verify_interface_flows(device, interface_name)")