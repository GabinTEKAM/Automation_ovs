from netmiko import ConnectHandler,  NetMikoTimeoutException, NetMikoAuthenticationException
from paramiko.ssh_exception import SSHException
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
import time 
import os

class DeviceConnectionError(Exception):
    """Custom exception for connection failures"""
    pass

class TemplateLoader:
    def __init__(self, template_dir="devices_templates"):
        base_dir = os.path.dirname(os.path.abspath(__file__))  
        full_path = os.path.join(base_dir, template_dir)     
        self.env = Environment(
            loader=FileSystemLoader(full_path),
            trim_blocks=True,
            lstrip_blocks=True
        )
    
    def render(self, vendor, template_name, context):
        template_path = f"{vendor}/{template_name}.j2"
        try:
            template = self.env.get_template(template_path)
        except Exception as e:
            raise FileNotFoundError(f"Template {template_path} not found") from e
        return template.render(**context).splitlines()
    
class NetworkDevice:
    def __init__(self, device_info):
        self.device_info = device_info
        self.device_type = device_info['device_type']
        self.connection = None
        self.template_loader = TemplateLoader()
        
        # Device type to Netmiko device_type mapping
        self._netmiko_type_map = {
            'cisco_ios': 'cisco_ios',
            'huawei': 'huawei',
            'hp_procurve': 'hp_procurve',
            'aruba_aoscx': 'aruba_os',
            'dlink': 'dlink_ds'
        }

    def connect(self, max_retries=1, retry_delay=5):
        """Establish SSH connection with error handling"""
        netmiko_params = {
            'device_type': self._netmiko_type_map.get(self.device_type, 'cisco_ios'),
            'host': self.device_info['host'],
            'username': self.device_info['username'],
            'password': self.device_info['password'],
            'secret': self.device_info['secret'],
            'timeout': 10
        }
        for attempt in range(max_retries):
            try:
                self.connection = ConnectHandler(**netmiko_params)
                self.connection.enable()  # Enter enable mode if needed
                return True
                
            except (NetMikoTimeoutException, NetMikoAuthenticationException, SSHException) as e:
                print(f"Attempt {attempt + 1}/{max_retries} failed: {str(e)}")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                continue
            except Exception as e:
                print(f"Unexpected error: {str(e)}")
                raise DeviceConnectionError(f"Connection failed: {str(e)}")

        raise DeviceConnectionError(f"Failed to connect after {max_retries} attempts")

    def disconnect(self):
        """Close connection gracefully"""
        if self.connection:
            try:
                self.connection.disconnect()
                print("Connection closed")
            except Exception as e:
                print(f"Error during disconnect: {str(e)}")
            finally: 
                self.connection = None

    def _send_commands(self, commands):
        """Internal method to send commands with error handling"""

        try:
            if not self.connection:
                self.connect()
            return self.connection.send_config_set(commands)
        except Exception as e:
            print(f"Command execution failed: {str(e)}")
            raise
        finally:
            self.disconnect()

    def create_vlan(self, vlan_list, **kwargs):
        """
        Create one or more VLANs using a template.

        :param vlan_list: List[Dict] - Each dict should contain 'vlan_id', 'vlan_name', and any additional context
        """
        all_commands = []

        for vlan in vlan_list:
            context = {
                'vlan_id': vlan['vlan_id'],
                'vlan_name': vlan['vlan_name'],
                **{k: v for k, v in vlan.items() if k not in ('vlan_id', 'vlan_name')},
                **kwargs
            }

            try:
                commands = self.template_loader.render(
                    self.device_type,
                    'create_vlan',
                    context
                )
                all_commands.extend(commands)
            except Exception as e:
                print(f"Failed to render VLAN {vlan['vlan_id']}: {str(e)}")
                raise

        try:
            self._send_commands(all_commands)
        except Exception as e:
            print(f"VLAN creation failed: {str(e)}")
            raise

    def assign_vlan(self, interface, vlan_id, mode='access', **kwargs):
        """Assign VLAN to interface"""
        context = {
            'interface': interface,
            'vlan_id': vlan_id,
            'mode': mode,
            **kwargs
        }
        
        try:
            template = f"interface/assign_{mode}"
            commands = self.template_loader.render(
                self.device_type,
                template,
                context
            )
            self._send_commands(commands)
            print(f"Assigned VLAN {vlan_id} to {interface} ({mode} mode)")
        except Exception as e:
            print(f"VLAN assignment failed: {str(e)}")
            raise

    def __enter__(self):
        """Context manager entry"""
        self.connect()
        return self 
    
    
    def interface_discovery(self):
        if not self.connection:
            self.connect()
        try:
            command = self.template_loader.render(self.device_type, "discovery", context={})
            interface_output = self.connection.send_command(command[0]) 
            return self.__class__.parsing_interfaces(interface_output)
        except Exception as e : 
            print(str(e))
        finally: 
            self.disconnect()
        # return self.__class__.parsing_interfacce(interf_list) 
    
    def delete_vlan(self, vlan_list):
        """
        Delete one or more VLANs using a template.

        :param vlan_list: List[int] - List of VLAN IDs to delete
        """

        for vlan_id in vlan_list:
            context = {'vlan_id': vlan_id}

            try:
                commands = self.template_loader.render(
                    self.device_type,
                    'delete_vlan',
                    context
                )
            except Exception as e:
                print(f"Failed to render VLAN {vlan_id}: {str(e)}")
                raise

        try:
            self._send_commands(commands)
        except Exception as e:
            print(f"VLAN deletion failed: {str(e)}")
            raise 
    
    def assign_interf_vlan_access(self, mapping_list):
        """ Assign VLANs to multiple interfaces based on a mapping dictionary.  
        :param mapping_dict: Dict[str, int] - Keys are interface names, values are VLAN IDs
        """
        context = {
            'interface_vlan_mapping': {
                "interface_name": interface,
                "vlan_id": vlan_id}
                for interface, vlan_id in mapping_list
            }
        
        try:
            
            commands = self.template_loader.render(
                self.device_type,
                'assign_vlan_access',
                context
            )
            self._send_commands(commands)
        except Exception as e:
            for interface, vlan_id in mapping_list:
                print(f"Failed to assign VLAN {vlan_id} to {interface}: {str(e)}")
            raise
    
    @staticmethod
    def parsing_interfaces(output: str) -> list:
        """
        Parses interface names from command output.

        Args:
            output (str): Raw output from interface discovery command.

        Returns:
            list: List of valid interface names (excluding VLAN, Loopback, etc.)
        """
        interfaces = []
        start_parsing = False

        for line in output.splitlines():
            line = line.strip()
            if not line:
                continue

            if line.startswith("Interface"):
                start_parsing = True
                continue

            if start_parsing:
                parts = line.split()
                if len(parts) < 1:
                    continue

                interface_name = parts[0]
                if interface_name.lower().startswith(("vlan", "loopback", "null", "tunnel")):
                    continue

                interfaces.append(interface_name)

        return interfaces
    
    def get_port_from_mac(self, mac_address):
        """
        Get MAC address mapping using a template.

        :param mac_address: str - The MAC address to query
        """
        context = {'mac_address': mac_address}

        try:
            commands = self.template_loader.render(
                self.device_type,
                'mac_address_mapping',
                context
            )
            if not self.connection:
                self.connect() 
            output = self.connection.send_command(commands[0])
            # Assuming the output is in a format that can be parsed

            lines = output.splitlines()
            for line in lines:
                # Skip header or empty lines
                if line.strip() == "" or line.startswith("Vlan") or line.startswith("-") or line.startswith("Mac Address Table"):
                    continue
                
                parts = line.split()
                if len(parts) >= 4:
                    # Assuming the format is: Vlan Mac Address Type Ports
                    vlan, mac, _, port = parts[0], parts[1], parts[2], parts[3]
                    # Check if the MAC address matches 
                    if mac.lower().strip() == mac_address.lower().strip():
                        return port
            return None

        except Exception as e:
            print(f"Failed to get MAC address mapping: {str(e)}")
            raise
        finally:
            if self.connection:
                self.disconnect()
                


device_params = {
        "device_type":  "cisco_ios",
        "host": "192.168.50.227",
        "username": "gabino",
        "password": "gabino",
        "secret": "gabino"
    }

