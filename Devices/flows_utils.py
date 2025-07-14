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
    url_suffix = "/operational/opendaylight-inventory:nodes"
    resp = send_odl_request("get",url_suffix )
    return resp.json()

def  get_devices_params(nodes, ip): 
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
    for node in nodes.get('nodes', {}).get('node', []):
        if node.get('flow-node-inventory:ip-address') == ip:
            for connector in node.get('node-connector', []):
                state = connector.get('flow-node-inventory:state')
                if state and state.get("live"):
                    return "up"  # Return as soon as we find a live connector
    return "down"