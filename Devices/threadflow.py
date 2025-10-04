import concurrent.futures
from typing import List, Dict 
from .flows_utils import access_interface_vlan, vlan_to_access_interface, trunk_interface_vlan, remove_vlan_flows 

def configure_vlan_access_ports_parallel(node_id: str, access_ports: List[Dict], trunk_ports: List[str]=[]) -> Dict:
    """
    Configure multiple access ports for a VLAN in parallel
    access_ports: List of dicts [{"name": "eth1", "allowed_interfaces": ["eth2", "eth3"], "vlan_id": 100}, ...]
    """
    results = {
        "success": [],
        "failed": []
    }
    
    def configure_single_access_port(port_config: Dict) -> tuple:
        port_name = port_config["name"]
        allowed_interfaces = port_config["allowed_interfaces"]
        
        try:
            # remove existing flows
            remove_vlan_flows(node_id, port_name)
            # Configure access port
            access_success = access_interface_vlan(node_id, port_name, allowed_interfaces)
            
            # Configure return path
            return_success = vlan_to_access_interface(node_id, port_name, port_config["vlan_id"])
            return (port_name, access_success and return_success, None)
            
        except Exception as e:
            return (port_name, False, str(e))
    
    # Execute in parallel
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        future_to_port = {executor.submit(configure_single_access_port, port_config): port_config["name"] 
                         for port_config in access_ports}
        
        for future in concurrent.futures.as_completed(future_to_port):
            port_name = future_to_port[future]
            try:
                port_name, success, error = future.result()
                if success:
                    results["success"].append(port_name)
                else:
                    results["failed"].append({"port": port_name, "error": error})
            except Exception as e:
                results["failed"].append({"port": port_name, "error": str(e)})
    
    return results

def configure_vlan_trunk_ports_parallel(node_id: str, trunk_ports: List[Dict], vlan_id: int) -> Dict:
    """
    Configure multiple trunk ports for a VLAN in parallel
    trunk_ports: List of dicts [{"name": "eth2", "allowed_interfaces": ["eth1", "eth3"], "vlan_id": 100}, ...]
    """
    results = {
        "success": [],
        "failed": []
    }
    
    def configure_single_trunk_port(port_config: Dict) -> tuple:
        port_name = port_config["name"]
        allowed_interfaces = port_config["allowed_interfaces"]
        vlan_id = port_config["vlan_id"]

        try:
            # remove existing flows
            remove_vlan_flows(node_id, port_name)
            # Configure trunk port
            success = trunk_interface_vlan(node_id, port_name, vlan_id, allowed_interfaces)
            return (port_name, success, None)
        except Exception as e:
            return (port_name, False, str(e))
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        future_to_port = {executor.submit(configure_single_trunk_port, port_config): port_config["name"] 
                         for port_config in trunk_ports}
        
        for future in concurrent.futures.as_completed(future_to_port):
            port_name = future_to_port[future]
            try:
                port_name, success, error = future.result()
                if success:
                    results["success"].append(port_name)
                else:
                    results["failed"].append({"port": port_name, "error": error})
            except Exception as e:
                results["failed"].append({"port": port_name, "error": str(e)})
    
    return results