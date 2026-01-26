import requests
from typing import Dict, Optional
import concurrent.futures
from urllib.parse import quote

# === CONFIGURATION ===
ODL_BASE_URL = "http://192.168.227.241:8181/restconf"
ODL_USERNAME = "admin"
ODL_PASSWORD = "admin"
ODL_AUTH = ("admin",  "admin")
# === INPUT PARAMS ===


# === ODL API HEADERS ===
HEADERS = {
    'Content-Type': 'application/json',
    'Accept': 'application/json'
}
def send_odl_request(method: str, url_suffix: str, data: Optional[Dict] = None, timeout: int = 30) -> requests.Response:
    """
        Helper function to send requests to ODL REST API
        Args:
            method (str): HTTP method ('get', 'post', 'put', 'delete')
            url_suffix (str): The API endpoint suffix (e.g., '/nodes')
            data (dict, optional): JSON payload for POST/PUT requests
            timeout (int): Request timeout in seconds
        Returns:
            requests.Response: The response object from the requests library
        Raises:
            requests.exceptions.RequestException: If the request fails
    """
    url = f"{ODL_BASE_URL}{url_suffix}"
    try:
        response = requests.request(
            method,
            url,
            json=data,
            auth=ODL_AUTH,
            headers=HEADERS, 
            timeout=timeout
        )
        response.raise_for_status()
        return response
    except requests.exceptions.RequestException as e:
        raise

def get_nodes()-> Dict:
    """
        Fetch the list of nodes from ODL
        Returns:
            dict: Parsed JSON response containing nodes data
        In case of failure, returns an empty nodes structure.
        Side Effects:
            Makes a GET request to the ODL REST API
    """
    url_suffix = "/operational/opendaylight-inventory:nodes"
    try: 
        resp = send_odl_request("get",url_suffix )
        return resp.json()
    except requests.exceptions.RequestException:
        return {'nodes': {'node': []}}
    

def  get_devices_params(ip:str) -> Optional[Dict]: 
    """
        Fetch device parameters (datapath ID and interfaces) from ODL by IP address
        Args:
            ip (str): IP address of the device to look up
        Returns:
            dict: Dictionary with 'datapath_id' and 'Interfaces' list if found, None otherwise  
        Side Effects:
            Makes a GET request to the ODL REST API
    """
    
    nodes = get_nodes()  # Fresh data each call
    for node in nodes['nodes']['node']:
        node_id = node['id']  # e.g., openflow:1
        if 'flow-node-inventory:ip-address' in node:
            if node['flow-node-inventory:ip-address'] == ip:
                Interfaces = [c.get("flow-node-inventory:name", "Unknown") for c in node.get("node-connector", [])]
                return {
                    "datapath_id":node_id.split(sep=":")[1],
                    "Interfaces":Interfaces
                }
    return None 

def get_device_status(ip: str) -> str:
    """
        Check if an Openflow device with the given IP is connected and its status (up/down)
        Args:
            ip (str): IP address of the device to check
        Returns:
            str: 'up' if the device is connected and live, 'down' otherwise
        Side Effects:
            Makes a GET request to the ODL REST API
    """
    nodes = get_nodes()  # Fresh data each call
    for node in nodes.get('nodes', {}).get('node', []):
        if node.get('flow-node-inventory:ip-address') == ip:
            for connector in node.get('node-connector', []):
                state = connector.get('flow-node-inventory:state')
                if state and state.get("live"):
                    return "up"  # Return as soon as we find a live connector
    return "down"

def find_node_by_ip(ip: str) -> Optional[str]:
    """
        Find the node ID corresponding to a given IP address 
        Args:
            ip (str): IP address to search for
        Returns:
            str: Node ID if found, None otherwise
    """
    nodes_data = get_nodes() # Fresh data each call
    for node in nodes_data['nodes']['node']:
        node_id = node['id']  # e.g., openflow:1
        if 'flow-node-inventory:ip-address' in node:
            if node['flow-node-inventory:ip-address'] == ip:
                return node_id
    return None

def get_port_number_by_name( node_id:str, port_name:str) -> Optional[str]:
    """Find the port number by its name in the specified node.

    Args:
        node_id (str): ID of the node to search in
        port_name (str): Name of the port to find

    Returns:
        The port number if found, None otherwise
    """
    nodes = get_nodes()  # Fresh data each call
    # Iterate through the nodes to find the specified node
    for node in nodes['nodes']['node']:
        if node['id'] == node_id:
            for connector in node.get('node-connector', []):
                if connector.get('flow-node-inventory:name') == port_name:
                    # Prefer to return the explicit port number if available
                    port_number = connector.get('id')
                    return port_number
    return None

def flow_from_file(node_id, table_id, flow_id, flow_body):
    """Construct the correct ODL RESTCONF URL for a specific flow."""
    url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/{table_id}/flow/{flow_id}"
    try: 
        return send_odl_request("put", url, data=flow_body)
    except requests.exceptions.RequestException:
        raise


def delete_flow_robust(node_id: str, table_id: int, flow_id: str) -> bool:
    """
        Delete a specific flow from a node, with robust error handling for special characters in flow ID
        Args:
            node_id (str): ID of the node
            table_id (int): Table ID where the flow resides
            flow_id (str): ID of the flow to delete
        Returns:
            bool: True if deletion was successful, False otherwise
        Side Effects:
            Makes DELETE requests to the ODL REST API
    """
    # URL-encode the flow ID to handle special characters
    encoded_flow_id = quote(flow_id, safe='')
    alt_flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/{table_id}/flow/{encoded_flow_id}"
    try:
        send_odl_request("DELETE", alt_flow_url)
        return True
    except requests.exceptions.HTTPError as e:
        pass
    
    return False



def access_interface_vlan(node_id: str, interface_name: str, vlan_id: int, allowed_interfaces: list) -> bool:
    """Assign a VLAN to a specific interface on a node in access mode.

    This creates two flows:
    1. Tag untagged packets FROM access port with the VLAN ID and forward to allowed interfaces
    2. Untag packets TO access port (remove VLAN tag before delivery to access port)
    """
    if not validate_vlan_id(vlan_id):
        return False
        
    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        return False
     # Use structured cookies for easy identification
    from_port_cookie = 0x30000000 | (vlan_id << 8) | int(port_number.split(':')[-1])
    to_port_cookie = 0x30010000 | (vlan_id << 8) | int(port_number.split(':')[-1]) 
    # === FLOW 1: FROM access interface (tag untagged packets and forward) ===
    flow1_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/access_from_{interface_name}_vlan{vlan_id}"
    
    # Create output actions for all allowed interfaces (except the input interface)
    output_actions = []
    action_order = 2  # Start after push-vlan and set-field actions
    
    for iface in allowed_interfaces:
        if iface != interface_name:  # Don't send back to source interface
            target_port = get_port_number_by_name(node_id, iface)
            if target_port:
                output_actions.append({
                    "order": action_order,
                    "output-action": {"output-node-connector": target_port}
                })
                action_order += 1
    
    
    flow1_body = {
        "flow": {
            "id": f"access_from_{interface_name}_vlan{vlan_id}",
            "table_id": 1,
            "priority": 2000,
            "idle-timeout": 0,
            "hard-timeout": 0,
            "match": {
                "in-port": port_number,
                "vlan-match": {
                    "vlan-id": {
                        "vlan-id-present": False  # Match untagged packets FROM access port
                    },
                }, 
               
            },
            "instructions": {
                "instruction": [
                    {
                        "order": 0,
                        "apply-actions": {
                            "action": [
                                {"order": 0, "push-vlan-action": {"ethernet-type": 33024}},
                                {"order": 1, "set-field": {"vlan-match": {"vlan-id": {"vlan-id": vlan_id, "vlan-id-present": True}}}},
                            ] + output_actions  # Forward to all allowed interfaces
                        }
                    }
                ]
            }, 
            "cookie": from_port_cookie,  # Unique identifier
            "flow-name": f"access_vlan{vlan_id}_from_{interface_name}"
        }
    }
    
    # === FLOW 2: TO access interface (untag packets destined for access port) ===
    flow2_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/access_to_{interface_name}_vlan{vlan_id}"
    
    flow2_body = {
        "flow": {
            "id": f"access_to_{interface_name}_vlan{vlan_id}",
            "table_id": 1,
            "priority": 2000,
            "idle-timeout": 0,
            "hard-timeout": 0,
            "match": {
                "vlan-match": {
                    "vlan-id": {
                        "vlan-id": vlan_id,
                        "vlan-id-present": True  # Match tagged packets with this VLAN
                    }
                }
            },
            "instructions": {
                "instruction": [
                    {
                        "order": 0,
                        "apply-actions": {
                            "action": [
                                {"order": 0, "pop-vlan-action": {}},  # Remove VLAN tag
                                {"order": 1, "output-action": {"output-node-connector": port_number}}  # Send to access port
                            ]
                        }
                    }
                ]
            }, 
            "cookie": to_port_cookie,   # Unique identifier
            "flow-name": f"access_to_{interface_name}_vlan{vlan_id}"
        }
    }
    
    try:
        # Install both flows
        send_odl_request("PUT", flow1_url, data=flow1_body)
        send_odl_request("PUT", flow2_url, data=flow2_body)
        return True
    except requests.exceptions.RequestException as e:
        return False

def trunk_interface_vlan(node_id: str, interface_name: str, allowed_vlan: int, allowed_interfaces: list) -> bool:
    """Allow a specific VLAN on a trunk interface.

    This creates flows to:
    1. Accept tagged packets with the allowed VLAN from trunk port
    2. Forward them to all allowed interfaces for this VLAN (broadcast/flooding)
    """
    if not validate_vlan_id(allowed_vlan):
        return False
    trunk_cookies = 0x40000000 | (allowed_vlan << 8) | int(get_port_number_by_name(node_id, interface_name).split(':')[-1])
     # Use structured cookies for easy identification
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/trunk_interface_{interface_name}_vlan{allowed_vlan}"
    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        return False
    
    # Create output actions for all allowed interfaces (except the input interface)
    output_actions = []
    action_order = 0
    
    for iface in allowed_interfaces:
        if iface != interface_name:  # Don't send back to source interface
            target_port = get_port_number_by_name(node_id, iface)
            if target_port:
                output_actions.append({
                    "order": action_order,
                    "output-action": {"output-node-connector": target_port}
                })
                action_order += 1
    
    # If no valid output interfaces, use FLOOD as fallback
    if not output_actions:
        output_actions = [{"order": 0, "output-action": {"output-node-connector": "FLOOD"}}]
    
    flow_body = {
        "flow": {
            "id": f"trunk_interface_{interface_name}_vlan{allowed_vlan}",
            "table_id": 1,
            "priority": 2000,
            "idle-timeout": 0,
            "hard-timeout": 0,
            "match": {
                "in-port": port_number,
                "vlan-match": {
                    "vlan-id": {
                        "vlan-id": allowed_vlan,
                        "vlan-id-present": True
                    }
                }
            },
            "instructions": {
                "instruction": [
                    {
                        "order": 0,
                        "apply-actions": {
                            "action": output_actions  # Forward to all allowed interfaces
                        }
                    }
                ]
            }, 
            "cookie": trunk_cookies,  # Unique identifier 
            "flow-name": f"trunk_interface_{interface_name}_vlan{allowed_vlan}"
        }
    }
    
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        return True
    except requests.exceptions.RequestException as e:
        return False

def validate_vlan_id(vlan_id: int) -> bool:
    """Validate VLAN ID is in acceptable range."""
    return 1 <= vlan_id <= 4094

def isolated_interface(node_id: str, interface_name: str) -> bool:
    """Block all traffic from a specific interface (isolation)"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/isolate-interface-{interface_name}"
    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        return False
    
    flow_body = {
        "flow": {
            "id": f"isolate-interface-{interface_name}",
            "table_id": 0,
            "priority": 4500,  # High priority to override other flows
            "idle-timeout": 0,
            "hard-timeout": 0,
            "match": {
                "in-port": port_number
            },
            "instructions": {
                "instruction": [
                    {
                        "order": 0,
                        "apply-actions": {
                            "action": [
                                
                            ]
                        }
                    }
                ]
            },
            "cookie": 5000  # Unique identifier
        }
    }
    
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        return True
    except requests.exceptions.RequestException as e:
        return False
    
def remove_isolated_interface(node_id: str, interface_name: str) -> bool:
    """
        Remove isolation flow from a specific interface
        Args:
            node_id (str): OpenFlow node ID (e.g., "openflow:123")
            interface_name (str): Name of the interface to remove isolation from
        Returns:
            bool: True if removal was successful, False otherwise
        Side Effects:
            May impact traffic flow for the specified interface
    """
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/isolate-interface-{interface_name}"
    try:
        send_odl_request("DELETE", flow_url)
        return True
    except requests.exceptions.RequestException as e:
        return False

def create_classification_flow(node_id: str,  redirect_table: int = 1) -> bool:
    """
        Create high-priority flow in table 0 to redirect traffic to another table
        Args:
            node_id (str): OpenFlow node ID (e.g., "openflow:123")
            redirect_table (int): Table ID to redirect traffic to (default is 1)
        Returns:
            bool: True if creation was successful, False otherwise
    """
    
    flow_id = f"redirect__to_table_{redirect_table}"
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/{flow_id}"
    
    flow_body = {
        "flow": {
            "id": flow_id,
            "table_id": 0,
            "priority": 3500,  # Higher priority than VLAN flows
            "idle-timeout": 0,
            "hard-timeout": 0,
            "match": {
                # Match all packets
            },
            "instructions": {
                "instruction": [
                    {
                        "order": 0,
                        "go-to-table": {
                            "table_id": redirect_table
                        }
                    }
                ]
            },
            "cookie": 0x50000000 ,  # Redirect flows cookie
            "flow-name": f"redirect__to_table_{redirect_table}"
        }
    }
    
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        return True
    except requests.exceptions.RequestException as e:
        return False 

def remove_classification_flow(node_id: str, redirect_table: int = 1) -> bool:
    """
        Remove the classification flow that redirects traffic to another table
        Args:
            node_id (str): OpenFlow node ID (e.g., "openflow:123")
            redirect_table (int): Table ID that traffic was redirected to (default is 1)
        Returns:
            bool: True if removal was successful, False otherwise
    """
    flow_id = f"redirect__to_table_{redirect_table}"
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/{flow_id}"
    
    try:
        send_odl_request("DELETE", flow_url)
        return True
    except requests.exceptions.RequestException as e:
        return False 

def delete_interface_flows(node_id: str, interface_name: str, interface_data: dict) -> bool:
    """
    Delete VLAN-related flows for a specific interface based on its current configuration
    NOTE: This function only handles VLAN flows (table 1). Isolation flows (table 0) are managed separately.
    
    Args:
        node_id: OpenFlow node ID (e.g., "openflow:123")
        interface_name: Name of the interface (e.g., "eth0")
        interface_data: Dict containing interface configuration:
            {
                'mode': 'access'|'trunk'|None,
                'vlan_id': int (for access mode),
                'allowed_vlans': [int, int, ...] (for trunk mode)
            }
    
    Returns:
        bool: True if all VLAN flows were successfully deleted
    """
    success = True
    deleted_count = 0
    
    mode = interface_data.get('mode')
    
    if mode == 'access':
        vlan_id = interface_data.get('vlan_id')
        if vlan_id:
            # Delete access flows (2 flows)
            flow_ids = [
                f"access_from_{interface_name}_vlan{vlan_id}",
                f"access_to_{interface_name}_vlan{vlan_id}"
            ]
            
            for flow_id in flow_ids:
                if delete_flow_robust(node_id, 1, flow_id):
                    deleted_count += 1
                else:
                    success = False
    
    elif mode == 'trunk':
        allowed_vlans = interface_data.get('allowed_vlans', [])
        for vlan_id in allowed_vlans:
            # Delete trunk flow for each VLAN
            flow_id = f"trunk_interface_{interface_name}_vlan{vlan_id}"
            if delete_flow_robust(node_id, 1, flow_id):
                deleted_count += 1
            else:
                success = False
    
    return success


def reset_interface_flows(node_id: str, interface_name: str, current_interface_data: dict) -> bool:
    """Reset an interface by deleting all its current flows (VLAN + isolation)
    This is used when setting mode=None and vlan=None.

    Args:
        node_id: OpenFlow node ID
        interface_name: Name of the interface to reset
        current_interface_data: Current interface configuration before reset

    Returns:
        bool: True if reset was successful
    """
    # Delete VLAN flows
    vlan_success = delete_interface_flows(node_id, interface_name, current_interface_data)
    
    # Delete isolation flows (if any exist)
    isolation_success = True
    isolation_flow_id = f"isolate-interface-{interface_name}"
    delete_flow_robust(node_id, 0, isolation_flow_id)
    # Note: It's normal if isolation flow doesn't exist - interface wasn't isolated
    
    success = vlan_success and isolation_success
    
    return success


def cleanup_table_flows(node_id: str, table_id: int=1) -> bool:
    """Clean up ALL flows in a specific table."""
    try:
        # Get all flows in the table
        url = f"/config/opendaylight-inventory:nodes/node/{node_id}"
        resp = send_odl_request("GET", url)
        node_data = resp.json()
        
        flows_deleted = 0
        for table in node_data.get('node', [{}])[0].get('flow-node-inventory:table', []):
            if table.get('id') == table_id:
                flows = table.get('flow', [])
                for flow in flows:
                    flow_id = flow.get('id')
                    if delete_flow_robust(node_id, table_id, flow_id):
                        flows_deleted += 1
                break
        
        return True
        
    except Exception as e:
        return False

def get_device_mac_address(node_id: str) -> Optional[str]:
    """
    Retrieve the MAC address of the LOCAL port for the given node from ODL.
    
    Args:
        node_id (str): OpenFlow node ID (e.g., "openflow:123")
    
    Returns:
        str: MAC address in format "xx:xx:xx:xx:xx:xx" if found, None otherwise
    
    Side Effects:
        Makes a GET request to the ODL REST API
    """
    try:
        nodes = get_nodes()
        for node in nodes.get('nodes', {}).get('node', []):
            if node.get('id') == node_id:
                # Look for LOCAL port connector
                for connector in node.get('node-connector', []):
                    connector_id = connector.get('id', '')
                    if 'LOCAL' in connector_id:
                        # Get hardware address from connector
                        mac = connector.get('flow-node-inventory:hardware-address')
                        if mac:
                            return mac
        return None
    except Exception as e:
        return None

def push_management_flows(node_id: str, device_ip: str, device_mac: Optional[str] = None) -> bool:
    """
    Push critical management flows to ensure SSH and ping connectivity to OVS device.
    These flows have high priority (4200) to prevent other flows from blocking management access.
    
    Creates three flows:
    1. Management MAC - Routes traffic destined to device MAC to LOCAL port
    2. Management IP - Routes traffic destined to device IP to LOCAL port  
    3. From LOCAL - Routes traffic from LOCAL port to NORMAL processing
    
    Args:
        node_id (str): OpenFlow node ID (e.g., "openflow:123")
        device_ip (str): IP address of the OVS device (e.g., "10.144.45.4")
        device_mac (str, optional): MAC address of the OVS device. If not provided, will attempt to retrieve from ODL.
    
    Returns:
        bool: True if all flows were successfully created, False otherwise
    
    Side Effects:
        Overwrites existing management flows if they exist
    """
    # If MAC not provided, try to get it from ODL
    if not device_mac:
        device_mac = get_device_mac_address(node_id)
    
    try:
        # Flow 1: Management MAC - forward traffic to device MAC to LOCAL
        if device_mac:
            flow1_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/management_mac"
            flow1_body = {
                "flow": {
                    "id": "management_mac",
                    "table_id": 0,
                    "priority": 4200,
                    "hard-timeout": 0,
                    "idle-timeout": 0,
                    "match": {
                        "ethernet-match": {
                            "ethernet-destination": {
                                "address": device_mac
                            }
                        }
                    },
                    "instructions": {
                        "instruction": [
                            {
                                "order": 0,
                                "apply-actions": {
                                    "action": [
                                        {
                                            "order": 0,
                                            "output-action": {
                                                "output-node-connector": "LOCAL"
                                            }
                                        }
                                    ]
                                }
                            }
                        ]
                    },
                    "cookie": 0x60000001,
                    "flow-name": "management_mac"
                }
            }
            send_odl_request("PUT", flow1_url, data=flow1_body)
        
        # Flow 2: Management IP - forward traffic to device IP to LOCAL
        flow2_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/management_ip"
        flow2_body = {
            "flow": {
                "id": "management_ip",
                "table_id": 0,
                "priority": 4200,
                "hard-timeout": 0,
                "idle-timeout": 0,
                "match": {
                    "ethernet-match": {
                        "ethernet-type": {
                            "type": 2048  # IPv4
                        }
                    },
                    "ipv4-destination": f"{device_ip}/32"
                },
                "instructions": {
                    "instruction": [
                        {
                            "order": 0,
                            "apply-actions": {
                                "action": [
                                    {
                                        "order": 0,
                                        "output-action": {
                                            "output-node-connector": "LOCAL"
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                },
                "cookie": 0x60000002,
                "flow-name": "management_ip"
            }
        }
        send_odl_request("PUT", flow2_url, data=flow2_body)
        
        # Flow 3: From LOCAL - forward traffic from LOCAL to NORMAL processing
        flow3_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/from_local"
        flow3_body = {
            "flow": {
                "id": "from_local",
                "table_id": 0,
                "priority": 4200,
                "hard-timeout": 0,
                "idle-timeout": 0,
                "match": {
                    "in-port": "LOCAL"
                },
                "instructions": {
                    "instruction": [
                        {
                            "order": 0,
                            "apply-actions": {
                                "action": [
                                    {
                                        "order": 0,
                                        "output-action": {
                                            "output-node-connector": "NORMAL"
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                },
                "cookie": 0x60000003,
                "flow-name": "from_local"
            }
        }
        send_odl_request("PUT", flow3_url, data=flow3_body)
        
        return True
        
    except requests.exceptions.RequestException as e:
        return False