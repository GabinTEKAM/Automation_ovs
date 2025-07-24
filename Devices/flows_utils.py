import requests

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
def send_odl_request(method, url_suffix, data=None):
    """Helper function to send requests to ODL"""
    url = f"{ODL_BASE_URL}{url_suffix}"
    try:
        response = requests.request(
            method,
            url,
            json=data,
            auth=ODL_AUTH,
            headers=HEADERS
        )
        response.raise_for_status()
        return response
    except requests.exceptions.RequestException as e:
        print(f"ODL API error: {str(e)}")        
        print(f"Response content: {e.response.text}")  # Add this line
        raise

def get_nodes():
    """Get all nodes from ODL"""
    """Returns a dict with all nodes and their interfaces"""
    url_suffix = "/operational/opendaylight-inventory:nodes"
    resp = send_odl_request("get",url_suffix )
    return resp.json()

def  get_devices_params(nodes, ip): 
    """Get device parameters from ODL based on IP address"""
    """Returns a dict with 'datapath_id' and 'Interfaces'"""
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

def get_device_status(nodes, ip):
    """Check if the device is up based on its IP address"""
    """Returns 'up' if any interface is live, otherwise 'down'"""
    for node in nodes.get('nodes', {}).get('node', []):
        if node.get('flow-node-inventory:ip-address') == ip:
            for connector in node.get('node-connector', []):
                state = connector.get('flow-node-inventory:state')
                if state and state.get("live"):
                    return "up"  # Return as soon as we find a live connector
    return "down"

def find_node_by_ip(nodes_data, ip):
    """Find the node ID by its IP address in the ODL nodes data"""
    for node in nodes_data['nodes']['node']:
        node_id = node['id']  # e.g., openflow:1
        if 'flow-node-inventory:ip-address' in node:
            if node['flow-node-inventory:ip-address'] == ip:
                print(f"Node ID for IP {ip} is {node_id}")
                return node_id
    return None

def get_port_number_by_name(nodes_data, node_id, port_name):
    """Find the port number by its name in the specified node
    
    Args:
        nodes_data: The complete nodes data structure
        node_id: ID of the node to search in
        port_name: Name of the port to find
        
    Returns:
        The port number if found, None otherwise
    """
    print(f"Searching for port {port_name} in node {node_id}")
    
    # Iterate through the nodes to find the specified node
    for node in nodes_data['nodes']['node']:
        if node['id'] == node_id:
            for connector in node.get('node-connector', []):
                if connector.get('flow-node-inventory:name') == port_name:
                    # Prefer to return the explicit port number if available
                    port_number = connector.get('flow-node-inventory:port-number')
                    if port_number is not None:
                        print(f"Found port number {port_number} for {port_name} on node {node_id}")
                        return port_number
                    # Fallback to extracting from ID if port-number not available
                    connector_id = connector.get('id')
                    if connector_id and ':' in connector_id:
                        port_from_id = connector_id.split(':')[-1]
                        print(f"Using ID fallback - port number {port_from_id} for {port_name} on node {node_id}")
                        return port_from_id
    return None

def add_isolation_vlan(node_id):
    """Add a flow to isolate VLAN 1000 on the specified node"""
    
    flow_id = f"vlan-isolation_{node_id}"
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
                    "vlan-id": 4094, # Use a reserved VLAN ID for isolation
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
    send_odl_request("put", flow_url, data=flow_body)
    return True 

def remove_isolation_vlan(node_id):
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

def add_default_flow(node_id): 
    """Add a default flow to send unmatched packets to the controller"""
    # This flow will send all unmatched packets to the controller
    print(f"Adding default flow to node {node_id}")
    # Use the node_id to construct the flow URL
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/1/flow/default_flow" 
    print(f"Flow URL for default flow: {flow_url}")
    # Define the flow body
    # This flow will send all unmatched packets to the controller
    flow_body = {
        "flow": {
            "id": "default_flow",
            "table_id": 1,
            "priority": 0,  # Lowest priority for default flow
            "flow-name": "default_flow",
            "match": {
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
                                    "output-node-connector": "CONTROLLER",
                                    "max-length": 65535  # Maximum length for output to controller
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
        }
    }
    print(f"Flow body for default flow: {flow_body}")
    # Send the request to ODL
    send_odl_request("put",  flow_url, data = flow_body )
    return True  

def delete_default_table_flow(node_id): 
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
            return False
        else:
            print(f"❌ Error deleting default flow on node '{node_id}': {e}")
            return False 

def add_vlan_flow(node_id, vlan_id, interface_name):
    """Add a flow to assign a VLAN to a specific port"""
    port_number = get_port_number_by_name(get_nodes(), node_id, interface_name)
    if not port_number:
        print(f"Port {interface_name} not found on node {node_id}")
        return False
    
    flow_url = f"/config/opendaylight-inventory:nodes/node/{node_id}/table/0/flow/vlan-{vlan_id}"
    print(f"Adding VLAN flow to node {node_id} for VLAN {vlan_id} on port {port_number}")
    # Define the flow body with the VLAN configuration
    flow_body = {
        "flow": {
            "id": f"vlan-{vlan_id}",
            "table_id": 0,
            "priority": 5000,
            "flow-name": f"vlan-{vlan_id}",
            "cookie": 1997,
            "match": {
                "vlan-match": {
                    "vlan-id": {
                        "vlan-id": vlan_id,
                        "vlan-id-present": True
                    }
                },
                "in-port": port_number
            },
            "instructions": {
                "instruction": [
                    {
                        "order": 0,
                        "apply-actions": {
                            "action": [
                                {
                                    "order": 0,
                                    "set-field": {
                                        "vlan-match": {
                                            "vlan-id": {
                                                "vlan-id": vlan_id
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
            "hard-timeout": 0,
            "idle-timeout": 0,
            "installHw": True
        }
    }
    send_odl_request("put", flow_url, data=flow_body)
    return True