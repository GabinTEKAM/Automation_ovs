import concurrent.futures
from typing import List, Dict 
from .flows_utils import access_interface_vlan,  trunk_interface_vlan

def configure_vlan_interfaces_parallel(node_id: str, interface_configs: List[Dict]) -> Dict:
    """
    Configure multiple interfaces (both access and trunk) for VLANs in parallel
    
    interface_configs: List of dicts with format:
    [
        {
            "name": "eth1", 
            "mode": "access", 
            "vlan_id": 100, 
            "allowed_interfaces": ["eth2", "eth3"]  # REQUIRED - explicitly specify target interfaces
        },
        {
            "name": "eth2", 
            "mode": "trunk", 
            "vlan_id": 100, 
            "allowed_interfaces": ["eth1", "eth3"]  # REQUIRED - explicitly specify target interfaces
        }
    ]
    """
    results = {
        "success": [],
        "failed": []
    }
    
    def configure_single_interface(interface_config: Dict) -> tuple:
        """Configure a single interface according to provided config.

        Args:
            interface_config (dict): Must include 'name', 'mode', 'vlan_id' and 'allowed_interfaces'.

        Returns:
            tuple: (interface_name, success: bool, error_message or None)
        """
        interface_name = interface_config["name"]
        mode = interface_config["mode"]
        vlan_id = interface_config["vlan_id"]
        
        # allowed_interfaces is now REQUIRED - no automatic discovery
        if "allowed_interfaces" not in interface_config:
            return (interface_name, False, "allowed_interfaces parameter is required")
        
        allowed_interfaces = interface_config["allowed_interfaces"]
        
        try:
            
            
            success = False
            if mode == "access":
                success = access_interface_vlan(node_id, interface_name, vlan_id, allowed_interfaces)
            elif mode == "trunk":
                success = trunk_interface_vlan(node_id, interface_name, vlan_id, allowed_interfaces)
            else:
                return (interface_name, False, f"Unknown mode: {mode}")
            
            return (interface_name, success, None)
            
        except Exception as e:
            return (interface_name, False, str(e))
    
    # Execute in parallel
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        future_to_interface = {executor.submit(configure_single_interface, config): config["name"] 
                              for config in interface_configs}
        
        for future in concurrent.futures.as_completed(future_to_interface):
            interface_name = future_to_interface[future]
            try:
                interface_name, success, error = future.result()
                if success:
                    results["success"].append(interface_name)
                else:
                    results["failed"].append({"interface": interface_name, "error": error})
            except Exception as e:
                results["failed"].append({"interface": interface_name, "error": str(e)})
    
    return results 

def configure_vlan_access_ports_parallel(node_id: str, access_ports: List[Dict], trunk_ports: List[str]=[]) -> Dict:
    """
    Configure multiple access ports for a VLAN in parallel
    access_ports: List of dicts [{"name": "eth1", "vlan_id": 100, "allowed_interfaces": ["eth2", "eth3"]}, ...]
    Note: allowed_interfaces is REQUIRED - you must explicitly specify where packets should be forwarded
    """
    results = {
        "success": [],
        "failed": []
    }
    
    def configure_single_access_port(port_config: Dict) -> tuple:
        """Configure a single access port.

        Args:
            port_config (dict): Must include 'name', 'vlan_id', and 'allowed_interfaces'.

        Returns:
            tuple: (port_name, success: bool, error_message or None)
        """
        port_name = port_config["name"]
        vlan_id = port_config["vlan_id"]
        
        # allowed_interfaces is REQUIRED
        if "allowed_interfaces" not in port_config:
            return (port_name, False, "allowed_interfaces parameter is required")
        
        allowed_interfaces = port_config["allowed_interfaces"]
        
        try:
            
            # Configure access port with explicit forwarding interfaces
            access_success = access_interface_vlan(node_id, port_name, vlan_id, allowed_interfaces)
            
            return (port_name, access_success, None)
            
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

def configure_vlan_trunk_ports_parallel(node_id: str, trunk_ports: List[Dict]) -> Dict:
    """
    Configure multiple trunk ports for a VLAN in parallel
    trunk_ports: List of dicts [{"name": "eth2", "vlan_id": 100, "allowed_interfaces": ["eth1", "eth3"]}, ...]
    Note: allowed_interfaces is REQUIRED - you must explicitly specify where packets should be forwarded
    """
    results = {
        "success": [],
        "failed": []
    }
    
    def configure_single_trunk_port(port_config: Dict) -> tuple:
        """Configure a single trunk port.

        Args:
            port_config (dict): Must include 'name', 'vlan_id', and 'allowed_interfaces'.

        Returns:
            tuple: (port_name, success: bool, error_message or None)
        """
        port_name = port_config["name"]
        vlan_id = port_config["vlan_id"]
        
        # allowed_interfaces is REQUIRED
        if "allowed_interfaces" not in port_config:
            return (port_name, False, "allowed_interfaces parameter is required")
        
        allowed_interfaces = port_config["allowed_interfaces"]

        try:
            # Configure trunk port with explicit forwarding interfaces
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