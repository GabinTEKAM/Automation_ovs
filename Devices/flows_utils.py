import requests
from typing import Dict, Optional


# === CONFIGURATION ===
ODL_BASE_URL = "http://192.168.102.50:8181/restconf"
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
    """Helper function to send requests to ODL"""
    url = f"{ODL_BASE_URL}{url_suffix}"
    print(f"Sending {method.upper()} request to ODL: {url} with data: {data}")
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
        print(f"ODL API error: {str(e)}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"Response content: {e.response.text}")  # Add this line
        raise

def get_nodes()-> Dict:
    """Get all nodes from ODL"""
    """Returns a dict with all nodes and their interfaces"""
    url_suffix = "/operational/opendaylight-inventory:nodes"
    try: 
        resp = send_odl_request("get",url_suffix )
        return resp.json()
    except requests.exceptions.RequestException:
        return {'nodes': {'node': []}}
    

def  get_devices_params(ip:str) -> Optional[Dict]: 
    """Get device parameters from ODL based on IP address"""
    """Returns a dict with 'datapath_id' and 'Interfaces'"""
    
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
    """Check if the device is up based on its IP address"""
    """Returns 'up' if any interface is live, otherwise 'down'"""
    nodes = get_nodes()  # Fresh data each call
    for node in nodes.get('nodes', {}).get('node', []):
        print(f"Checking node: {node.get('id')}")
        print(f"Node IP: {node.get('flow-node-inventory:ip-address')}")
        if node.get('flow-node-inventory:ip-address') == ip:
            for connector in node.get('node-connector', []):
                state = connector.get('flow-node-inventory:state')
                if state and state.get("live"):
                    return "up"  # Return as soon as we find a live connector
    return "down"

def find_node_by_ip(ip: str) -> Optional[str]:
    """Find the node ID by its IP address in the ODL nodes data"""
    nodes_data = get_nodes() # Fresh data each call
    for node in nodes_data['nodes']['node']:
        node_id = node['id']  # e.g., openflow:1
        if 'flow-node-inventory:ip-address' in node:
            if node['flow-node-inventory:ip-address'] == ip:
                print(f"Node ID for IP {ip} is {node_id}")
                return node_id
    return None

def get_port_number_by_name( node_id:str, port_name:str) -> Optional[str]:
    """Find the port number by its name in the specified node
    
    Args:
        nodes_data: The complete nodes data structure
        node_id: ID of the node to search in
        port_name: Name of the port to find
        
    Returns:
        The port number if found, None otherwise
    """
    print(f"Searching for port {port_name} in node {node_id}")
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

def add_isolation_vlan(node_id:str, vlan_id: int = 4094) -> bool:
    """
        Add a flow to isolate VLAN 1000 on the specified node
        Args:
            node_id: Node ID to add the flow to
            vlan_id: VLAN ID to isolate (default: 4094 - reserved VLAN)
            
        Returns:
            True if successful, False otherwise
    """
    if not 1 <= vlan_id <= 4094:
        return False
    
    flow_id = f"vlan_isolation_{node_id}"
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/{flow_id}"
    print(f"Flow URL for isolation VLAN: {flow_url}")
    # Define the flow body with the isolation VLAN configuration
    flow_body = {
        "flow": {
            "id": flow_id ,
            "flow-name":flow_id, 
            "table_id": 1,
            "priority": 4000,
            "match": {
                "vlan-match": {
                "vlan-id": {
                    "vlan-id": vlan_id, # Use a reserved VLAN ID for isolation
                    "vlan-id-present": True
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
                                    "drop-action": {}
                                }
                            ]
                        }
                    }
                ]
            },
            "hard-timeout": 0,
            "idle-timeout": 0,
            "installHw": True, 
            "cookie":1997
        }
    }
    print(f"Adding isolation VLAN flow to node {node_id}")
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        return True
    except requests.exceptions.RequestException:
        return False
    
def remove_isolation_vlan(node_id:str) -> bool:
    """Remove the isolation VLAN flow from the specified node"""
    flow_id = f"vlan-isolation_{node_id}"
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/{flow_id}"
    # Send the request to delete the flow
    try:
        send_odl_request("delete", flow_url)
        return True
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            print("Flow not found, nothing to delete.")
            return False
        else:
            print(f"❌ Error deleting flow vlan isolation on node '{node_id}': {e}")
            return False 

def add_default_flow(node_id:str) -> bool: 
    """
        Add a default flow to send unmatched packets to the controller
        Args:
            node_id: Node ID to add the default flow to
            
        Returns:
            True if successful, False otherwise
    
    """
    # This flow will send all unmatched packets to the controller
    print(f"Adding default flow to node {node_id}")
    # Use the node_id to construct the flow URL
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/default_flow" 
    print(f"Flow URL for default flow: {flow_url}")
    # Define the flow body
    # This flow will send all unmatched packets to the controller
    flow_body = {
        "flow": {
            "id":"default_flow",
            "table_id": 1,
            "priority": 0,  # Lowest priority for default flow
            "flow-name": "default_flow",
            "match": {
                # Match all packets (no specific criteria)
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
                                        "output-node-connector": "CONTROLLER"  # Flood to all ports
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
            "hard-timeout": 0,
            "idle-timeout": 0,
            "installHw": True,
            "cookie": 1998 # Just a unique identifier
        }
    }
    print(f"Flow body for default flow: {flow_body}")
    # Send the request to ODL
    try:
        send_odl_request("put",  flow_url, data = flow_body )
        return True
    except requests.exceptions.RequestException as e:
        print(f"❌ Error adding default flow on node '{node_id}': {e}")
        return False
     

def delete_default_table_flow(node_id:str) -> bool: 
    """Delete the default flow from the specified node"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/default_flow"
    print(f"Deleting default flow from node {node_id}")
    # Send the request to delete the flow
    try:
        send_odl_request("delete", flow_url)
        return True
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            print("Default flow not found, nothing to delete.")
            return True
        else:
            print(f"❌ Error deleting default flow on node '{node_id}': {e}")
            return False 

# def add_vlan_flow(node_id:str, vlan_id:int, interface_name:str) -> bool:
#     """
#     Add a flow to assign a VLAN to a specific port.

#     The flow body matches packets entering the specified port, sets the VLAN ID, 
#     and then forwards the packet to table 1 for further processing.
#     The instructions include:
#       - Setting the VLAN ID on the packet using 'set-field'.
#       - Jumping to table 1 using 'go-to-table'.

#     Args:
#         node_id: The ID of the node (switch) to add the flow to.
#         vlan_id: The VLAN ID to assign to packets from the interface.
#         interface_name: The name of the interface/port to match.

#     Returns:
#         True if the flow was successfully added, False otherwise.
#     """
#     port_number = get_port_number_by_name(node_id, interface_name)
#     if not port_number:
#         print(f"Port {interface_name} not found on node {node_id}")
#         return False
    
#     flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/vlan_on_interface_{interface_name}"
#     # Define the flow body with the VLAN configuration
#     flow_body = {
#         "flow": {
#             "id": f"vlan_on_interface_{interface_name}",
#             "table_id": 0,
#             "priority": 1000,
#             "flow-name": f"vlan_on_interface_{interface_name}",
#             "match": {
#                 "in-port": port_number
#             },
#             "instructions": {
#                 "instruction": [
#                     {
#                         "order": 0,
#                         "apply-actions": {
#                             "action": [
#                                 {
#                                     "order": 0,
#                                     "push-vlan-action": { "ethernet-type": 33024 } # 0x8100
#                                 },
#                                 {
#                                     "order": 1,
#                                     "set-field": {
#                                         "vlan-match": {        # This wrapper is REQUIRED by the ODL YANG model.
#                                             "vlan-id": {
#                                                 "vlan-id": vlan_id,
#                                                 "vlan-id-present": True # This means "apply/Set this VLAN ID"
#                                             }
#                                         }
#                                     }
#                                 }
#                             ]
#                         }
#                     },
#                     {
#                         "order": 1,
#                         "go-to-table": {
#                             "table_id": 1
#                         }
#                     }
#                 ]
#             },
#             # "hard-timeout": 0,
#             # "idle-timeout": 0,
#             # "installHw": True, 
#             "cookie": 1999 # Just a unique identifier
#         }
#     }
   
#     try:
#         # Send the request to ODL
#         send_odl_request("put", flow_url, data=flow_body)
#         return True 
#     except requests.exceptions.RequestException:
#         return False

def add_vlan_flow(node_id:str, vlan_id:int, interface_name:str) -> bool:

    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        print(f"Port {interface_name} not found on node {node_id}")
        return False
    
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/vlan_on_interface_{interface_name}"

    flow_body = {
        "flow": {
            "id": f"vlan_on_interface_{interface_name}",
            "table_id": 0,
            "priority": 1000,
            "match": {
                "in-port": port_number,
                "vlan-match": {  # ✅ Match only untagged packets
                    "vlan-id": {
                        "vlan-id": 0,
                        "vlan-id-present": False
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
                                    "push-vlan-action": { 
                                        "ethernet-type": 33024  # 0x8100
                                    }
                                },
                                {
                                    "order": 1,
                                    
                                    "set-field": {  # ✅ CORRECT SYNTAX
                                        "vlan-match": {        # This wrapper is REQUIRED by the ODL YANG model.
                                            "vlan-id": {
                                                "vlan-id": vlan_id,
                                                "vlan-id-present": True # This means "apply/Set this VLAN ID"
                                            }
                                        }
                                    }
                                }
                            ]
                        }
                    },
                    {
                        "order": 1,
                        "go-to-table": {
                            "table_id": 1
                        }
                    }
                ]
            },
            "cookie": 1999
        }
    }

    try:
        send_odl_request("put", flow_url, data=flow_body)
        return True
    except requests.exceptions.RequestException:
        return False

def openflow_isolation(target_ip:str,  interface_name:str,  vlan_id:int)-> bool: 
    """
    Main function to set up OpenFlow isolation for a specific interface
    
    Args:
        target_ip: Switch IP address
        interface_name: Interface name to isolate
        vlan_id: VLAN ID to use for isolation
        
    Returns:
        True if successful, False otherwise
    """
    try:
        node_id = find_node_by_ip( target_ip)
        if not node_id:
            print(f"❌ No switch with IP {target_ip} found in ODL topology.")
            return False
        # Add VLAN flow to the interface
        success = add_vlan_flow(node_id, vlan_id, interface_name)
        if success:
            print(f"Successfully set up OpenFlow isolation for interface {interface_name} on {target_ip}")
        else:
            print(f"Failed to set up OpenFlow isolation for interface {interface_name} on {target_ip}")
        return success    
    except Exception as e:
        print(f"Unexpected error in openflow_isolation: {str(e)}")
        return False

def flow_from_file(node_id, table_id, flow_id, flow_body):
    """Construct the correct ODL RESTCONF URL for a specific flow"""
    url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/{table_id}/flow/{flow_id}"
    try: 
        return send_odl_request("put", url, data=flow_body)
    except requests.exceptions.RequestException:
        raise

def delete_flow(node_id, table_id, flow_id):
    """Delete a specific flow from a node"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/flow-node-inventory:table/{table_id}/flow/{flow_id}"
    try:
        send_odl_request("delete", flow_url)
        print(f"Successfully deleted flow {flow_id} from node {node_id}")
        return True
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            print(f"Flow {flow_id} not found on node {node_id}, nothing to delete.")
            return True
        else:
            print(f"❌ Error deleting flow {flow_id} on node '{node_id}': {e}")
            return False

def add_forwarding_vlan_flow(node_id: str) -> bool:
    """Forward all VLAN traffic using FLOOD (broadcast to all ports except input)"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/forwarding_vlan"
    
    flow_body = {
        "flow": {
            "id": f"forwarding_vlan",
            "table_id": 1,
            "priority": 1000,
            "match": {
                "vlan-match": {
                    "vlan-id": {
                        "vlan-id-present": True  # Any VLAN tagged packet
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
                                        "output-node-connector": "FLOOD"  # Flood to all ports except input
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
            "cookie": 2000
        }
    }
    
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        return True
    except requests.exceptions.RequestException as e:
        print(f"Error adding forwarding flow: {e}")
        return False
        

def vlan_forwarding_flow(node_id: str, vlan_id: int) -> bool:
    """Forward specific VLAN traffic using FLOOD (broadcast to all ports except input)"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/table1-vlan{vlan_id}-flood"

    flow_body = {
        "flow": {

            "id": f"table1-vlan{vlan_id}-flood",
            "table_id": 1,
            "priority": 1000,
            "match": {
                "vlan-match": {
                    "vlan-id": {
                        "vlan-id": vlan_id,
                        "vlan-id-present": True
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
                                        "output-node-connector": "FLOOD"  # Flood to all ports except input
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
        }
    } 

    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        return True 
    except requests.exceptions.RequestException as e:
        print(f"Error adding VLAN forwarding flow: {e}")
        return False


def  interface_vlan(node_id:str, interface_name:str, vlan_id:int) -> bool: 
    """Assign a VLAN to a specific interface on a node"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/interface-{interface_name}-vlan{vlan_id}"
    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        print(f"Port {interface_name} not found on node {node_id}")
        return False
    flow_body = {
        "flow": {
            "id": f"interface-{interface_name}-vlan{vlan_id}",
            "table_id": 0,
            "priority": 1000,
            "match": {
                "in-port": port_number
            },
            "instructions": {
            "instruction": [
                {
                "order": 0,
                "apply-actions": {
                    "action": [
                    { "order": 0, "push-vlan-action": { "ethernet-type": "0x8100" } },
                    { "order": 1, "set-field": { "vlan-match": { "vlan-id": { "vlan-id": vlan_id, "vlan-id-present": True }}}},
                    { "order":2, "output-action": { "output-node-connector": "1" }}
                    ]
                }
                }
            ]
            }
        }
    }
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        return True 
    except requests.exceptions.RequestException as e:
        print(f"Error adding interface VLAN flow: {e}")
        return False

# def access_interface_vlan(node_id:str, interface_name:str, vlan_id:int, other_interfaces: list) -> bool:
#     """Assign a VLAN to a specific interface on a node in access mode"""
#     flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/access-interface-{interface_name}-vlan"
#     port_number = get_port_number_by_name(node_id, interface_name)
#     if not port_number:
#         print(f"Port {interface_name} not found on node {node_id}")
#         return False
    
#     # Prepare actions to output to other interfaces
#     output_actions = [{"order": idx, "output-action": {"output-node-connector": get_port_number_by_name(node_id, iface)}} 
#                       for idx, iface in enumerate(other_interfaces)]
    
#     flow_body = {
#         "flow": {
#             "id": f"access-interface-{interface_name}-vlan",
#             "table_id": 0,
#             "priority": 1000,
#             "match": {
#                 "in-port": port_number,
#                 "vlan-match": {
#                     "vlan-id": {
#                         "vlan-id-present": False  # Match untagged packets
#                     }
#                 }
#             },
#             "instructions": {
#                 "instruction": [
#                     {
#                         "order": 0,
#                         "apply-actions": {
#                             "action": [
#                                 { "order": 0, "push-vlan-action": { "ethernet-type": 33024 } }, # 0x8100
#                                 { "order": 1, "set-field": { "vlan-match": { "vlan-id": { "vlan-id": vlan_id, "vlan-id-present": True }}}},
#                             ] + output_actions
#                         }
#                     }
#                 ]
#             }
#         }
#     }
    
#     try:
#         send_odl_request("PUT", flow_url, data=flow_body)
#         return True 
#     except requests.exceptions.RequestException as e:
#         print(f"Error adding access interface VLAN flow: {e}")
#         return False

# def trunk_interface_vlan(node_id:str, interface_name:str, allowed_vlan:int, other_interfaces: list) -> bool:
#     """Assign a VLAN to a specific interface on a node in trunk mode"""
#     flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/trunk-interface-{interface_name}-vlan{allowed_vlan}"
#     port_number = get_port_number_by_name(node_id, interface_name)
#     if not port_number:
#         print(f"Port {interface_name} not found on node {node_id}")
#         return False
    
#     # Prepare actions to output to other interfaces
#     output_actions = [{"order": idx + 1, "output-action": {"output-node-connector": get_port_number_by_name(node_id, iface)}} 
#                       for idx, iface in enumerate(other_interfaces)]
#     flow_body = {
#         "flow": {   
#             "id": f"trunk-interface-{interface_name}-vlan{allowed_vlan}",
#             "table_id": 0,
#             "priority": 1000,
#             "match": {
#                 "in-port": port_number,
#                 "vlan-match": {
#                     "vlan-id": {
#                         "vlan-id": allowed_vlan,    
#                         "vlan-id-present": True  # Match tagged packets only on this VLAN
#                     }
#                 }
#             },
#             "instructions": {
#                 "instruction": [
#                     {
#                         "order": 0,
#                         "apply-actions": {
#                             "action":  [
#                                 { "order": 0, "pop-vlan-action": {} },
#                                 *output_actions
#                             ]
#                         }
#                     }
#                 ]
#             }
#         }   
#     }
#     try:
#         send_odl_request("PUT", flow_url, data=flow_body)
#         return True
#     except requests.exceptions.RequestException as e:
#         print(f"Error adding trunk interface VLAN flow: {e}")
#         return False
    
# def native_interface_vlan(node_id:str, interface_name:str, native_vlan:int, other_interfaces: list) -> bool:
#     """Assign a native VLAN to a specific interface on a node"""
#     flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/native-interface-{interface_name}-vlan{native_vlan}"
#     port_number = get_port_number_by_name(node_id, interface_name)
#     if not port_number:
#         print(f"Port {interface_name} not found on node {node_id}")
#         return False
    
#     # Prepare actions to output to other interfaces
#     output_actions = [{"order": idx + 2, "output-action": {"output-node-connector": get_port_number_by_name(node_id, iface)}} 
#                       for idx, iface in enumerate(other_interfaces)]
    
#     flow_body = {
#         "flow": {
#             "id": f"native-interface-{interface_name}-vlan{native_vlan}",
#             "table_id": 0,
#             "priority": 999,
#             "match": {
#                 "in-port": port_number,
#                 "vlan-match": {
#                     "vlan-id": {
#                         "vlan-id-present": False  # Match untagged packets
#                     }
#                 }
#             },
#             "instructions": {
#                 "instruction": [
#                     {
#                         "order": 0,
#                         "apply-actions": {
#                             "action": [
#                                 { "order": 0, "push-vlan-action": { "ethernet-type": 33024 } }, # 0x8100
#                                 { "order": 1, "set-field": { "vlan-match": { "vlan-id": { "vlan-id": native_vlan, "vlan-id-present": True }}}},
#                             ] + output_actions
#                         }
#                     }
#                 ]
#             }
#         }
#     }
    
#     try:
#         send_odl_request("PUT", flow_url, data=flow_body)
#         return True 
#     except requests.exceptions.RequestException as e:
#         print(f"Error adding native interface VLAN flow: {e}")
#         return False


def access_interface_vlan(node_id: str, interface_name: str, vlan_id: int, allowed_interfaces: list) -> bool:
    """Assign a VLAN to a specific interface on a node in access mode
    
    This creates two flows:
    1. Tag untagged packets FROM access port with the VLAN ID and forward to allowed interfaces
    2. Untag packets TO access port (remove VLAN tag before delivery to access port)
    """
    if not validate_vlan_id(vlan_id):
        print(f"Invalid VLAN ID: {vlan_id}")
        return False
        
    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        print(f"Port {interface_name} not found on node {node_id}")
        return False
    
    # === FLOW 1: FROM access interface (tag untagged packets and forward) ===
    flow1_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/access-from-{interface_name}-vlan{vlan_id}"
    
    # Create output actions for all allowed interfaces (except the input interface)
    output_actions = []
    action_order = 2  # Start after push-vlan and set-field actions
    
    # for iface in allowed_interfaces:
    #     if iface != interface_name:  # Don't send back to source interface
    #         target_port = get_port_number_by_name(node_id, iface)
    #         if target_port:
    #             output_actions.append({
    #                 "order": action_order,
    #                 "output-action": {"output-node-connector": target_port}
    #             })
    #             action_order += 1
    
    # If no valid output interfaces, use FLOOD as fallback
    if not output_actions:
        output_actions = [{"order": 2, "output-action": {"output-node-connector": "FLOOD"}}]
    
    flow1_body = {
        "flow": {
            "id": f"access-from-{interface_name}-vlan{vlan_id}",
            "table_id": 0,
            "priority": 1000,
            "idle-timeout": 0,
            "hard-timeout": 0,
            "match": {
                "in-port": port_number,
                "vlan-match": {
                    "vlan-id": {
                        "vlan-id-present": False  # Match untagged packets FROM access port
                    }
                }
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
            }
        }
    }
    
    # === FLOW 2: TO access interface (untag packets destined for access port) ===
    flow2_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/access-to-{interface_name}-vlan{vlan_id}"
    
    flow2_body = {
        "flow": {
            "id": f"access-to-{interface_name}-vlan{vlan_id}",
            "table_id": 0,
            "priority": 1000,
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
            }
        }
    }
    
    try:
        # Install both flows
        send_odl_request("PUT", flow1_url, data=flow1_body)
        send_odl_request("PUT", flow2_url, data=flow2_body)
        print(f"Access VLAN flows added for {interface_name}:")
        print(f"  FROM {interface_name}: untagged -> VLAN {vlan_id} -> {[iface for iface in allowed_interfaces if iface != interface_name]}")
        print(f"  TO {interface_name}: VLAN {vlan_id} -> untagged -> {interface_name}")
        return True
    except requests.exceptions.RequestException as e:
        print(f"Error adding access interface VLAN flows: {e}")
        return False

def trunk_interface_vlan(node_id: str, interface_name: str, allowed_vlan: int, allowed_interfaces: list) -> bool:
    """Allow a specific VLAN on a trunk interface
    
    This creates flows to:
    1. Accept tagged packets with the allowed VLAN from trunk port
    2. Forward them to all allowed interfaces for this VLAN (broadcast/flooding)
    """
    if not validate_vlan_id(allowed_vlan):
        print(f"Invalid VLAN ID: {allowed_vlan}")
        return False
        
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/trunk-interface-{interface_name}-vlan{allowed_vlan}"
    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        print(f"Port {interface_name} not found on node {node_id}")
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
            "id": f"trunk-interface-{interface_name}-vlan{allowed_vlan}",
            "table_id": 0,
            "priority": 1000,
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
            }
        }
    }
    
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        print(f"Trunk VLAN flow added: {interface_name} -> VLAN {allowed_vlan} -> {[iface for iface in allowed_interfaces if iface != interface_name]}")
        return True
    except requests.exceptions.RequestException as e:
        print(f"Error adding trunk interface VLAN flow: {e}")
        return False

def validate_vlan_id(vlan_id: int) -> bool:
    """Validate VLAN ID is in acceptable range"""
    return 1 <= vlan_id <= 4094



def remove_vlan_flows(node_id: str, interface_name: str = None, vlan_id: int = None) -> bool:
    """Remove VLAN flows for a specific interface and/or VLAN"""
    if interface_name and vlan_id:
        # Remove specific interface+VLAN flows (both directions for access)
        flow_ids = [
            f"access-from-{interface_name}-vlan{vlan_id}",
            f"access-to-{interface_name}-vlan{vlan_id}",
            f"trunk-interface-{interface_name}-vlan{vlan_id}"
        ]
    elif interface_name:
        # Remove all flows for this interface (use wildcard patterns)
        flow_ids = [
            f"access-from-{interface_name}-vlan",
            f"access-to-{interface_name}-vlan",
            f"trunk-interface-{interface_name}-vlan", 
            f"isolate-interface-{interface_name}"
        ]
    elif vlan_id:
        # Remove all flows for this VLAN
        flow_ids = [f"vlan-forwarding-{vlan_id}"]
    else:
        print("Must specify either interface_name or vlan_id")
        return False
    
    success = True
    for flow_id in flow_ids:
        flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/{flow_id}"
        try:
            send_odl_request("DELETE", flow_url)
            print(f"Removed flow: {flow_id}")
        except requests.exceptions.RequestException as e:
            print(f"Error removing flow {flow_id}: {e}")
            success = False
    
    return success 

def isolated_interface(node_id: str, interface_name: str) -> bool:
    """Block all traffic from a specific interface (isolation)"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/isolate-interface-{interface_name}"
    port_number = get_port_number_by_name(node_id, interface_name)
    if not port_number:
        print(f"Port {interface_name} not found on node {node_id}")
        return False
    
    flow_body = {
        "flow": {
            "id": f"isolate-interface-{interface_name}",
            "table_id": 0,
            "priority": 2000,  # High priority to override other flows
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
            "cookie": 3000  # Unique identifier
        }
    }
    
    try:
        send_odl_request("PUT", flow_url, data=flow_body)
        print(f"Isolation flow added for interface {interface_name}")
        return True
    except requests.exceptions.RequestException as e:
        print(f"Error adding isolation flow: {e}")
        return False
    
def remove_isolated_interface(node_id: str, interface_name: str) -> bool:
    """Remove isolation flow from a specific interface"""
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/isolate-interface-{interface_name}"
    try:
        send_odl_request("DELETE", flow_url)
        print(f"Removed isolation flow for interface {interface_name}")
        return True
    except requests.exceptions.RequestException as e:
        print(f"Error removing isolation flow: {e}")
        return False

