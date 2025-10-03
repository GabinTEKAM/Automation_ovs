from netmiko import ConnectHandler,  NetMikoTimeoutException, NetMikoAuthenticationException
from paramiko.ssh_exception import SSHException
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
import time 
import os
import re
class DeviceConnectionError(Exception):
    """Custom exception for connection failures"""
    pass

class TemplateLoader:
    """
    Loads and renders Jinja2 templates for device configurations.
    Args:
        template_dir (str): Directory containing template files, relative to the current file. Defaults to "devices_templates".
    Attributes:
        env (jinja2.Environment): Jinja2 environment configured with the template directory.
    Methods:
        render(vendor, template_name, context):
            Renders a template for the specified vendor and template name using the provided context.
            Args:
                vendor (str): Name of the vendor (used as a subdirectory).
                template_name (str): Name of the template file (without extension).
                context (dict): Dictionary of variables to pass to the template.
            Returns:
                list: Rendered template as a list of lines.
            Raises:
                FileNotFoundError: If the specified template cannot be found.
    """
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
            self.connection.send_config_set(commands)
            return self.connection.send_command("write memory")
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
            print("Commands to be sent:", commands)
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
        all_commands = []
        for vlan_id in vlan_list:
            context = {'vlan_id': vlan_id}
            
            try:
                commands = self.template_loader.render(
                    self.device_type,
                    'delete_vlan',
                    context
                )
                all_commands.extend(commands)
            except Exception as e:
                print(f"Failed to render VLAN {vlan_id}: {str(e)}")
                raise
            
        try:
            self._send_commands(all_commands)
        except Exception as e:
            print(f"VLAN deletion failed: {str(e)}")
            raise 
    
    def assign_interf_vlan_access(self, mapping_list):
        """ Assign VLANs to multiple interfaces based on a mapping dictionary.  
        :param mapping_dict: Dict[str, int] - Keys are interface names, values are VLAN IDs
        """
        print("Mapping list for VLAN assignment:", mapping_list)
        # mapping_list is a list of dicts: [{'interface_name': ..., 'vlan_id': ...}, ...]
        context = {
            'interface_vlan_mapping': mapping_list
        }
        print("Context for VLAN assignment:", context)
        try:
            commands = self.template_loader.render(
                self.device_type,
                'assign_vlan_access',
                context
            )
            print("Commands to be sent:", commands)
            self._send_commands(commands)
        except Exception as e:
            for mapping in mapping_list:
                print(f"Failed to assign VLAN {mapping['vlan_id']} to {mapping['interface_name']}: {str(e)}")
            raise
    
    def assign_interf_vlan_trunk(self, mapping_list):
        """ Assign VLANs to multiple interfaces in trunk mode based on a mapping dictionary.  
        :param mapping_dict: Dict[str, int] - Keys are interface names, values are VLAN IDs
        """
        print("Mapping list for VLAN trunk assignment:", mapping_list)
        # mapping_list is a list of dicts: [{'interface_name': ..., 'vlan_id': ..., 'vlan_native': ...}, ...]
        context = {
            'interface_vlan_mapping': mapping_list
        }
        print("Context for VLAN trunk assignment:", context)
        try:
            commands = self.template_loader.render(
                self.device_type,
                'assign_vlan_trunk',
                context
            )
            print("Commands to be sent:", commands)
            self._send_commands(commands)
        except Exception as e:
            for mapping in mapping_list:
                print(f"Failed to assign VLAN {mapping['vlan_id']} to {mapping['interface_name']}: {str(e)}")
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
    
    def get_device_config(self): 
        """
        Get device configuration using a template.
        """
        try:
            commands = self.template_loader.render(
                self.device_type,
                "vlan_list",
                context={}
            )
            if not self.connection:
                self.connect()
            vlan_list  = self.connection.send_command(commands[0])
            vlan_list = self.parse_vlan_brief(vlan_list)
            commands = self.template_loader.render(
                self.device_type,
                "interface_config",
                context={}
            )
            running_config = self.connection.send_command(commands[0])
            print("running config", running_config)
            
            # Parse the running config to extract interfaces
            interfaces = self.parse_running_config(running_config) 
            print("interfaces",  interfaces)
            return vlan_list , interfaces
        except Exception as e:
            print(f"Failed to get device configuration: {str(e)}")
            raise
        finally:
            if self.connection:
                self.disconnect()
    
    def additionalConfig(self, device):
        """
        Send additional configuration from a file to the device.
        """
        try:
            if not self.connection:
                self.connect()
            print("Applying additional configuration from file", device)
            import tempfile
            uploaded_file = device  # This is likely an InMemoryUploadedFile
            with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as temp_file:
                temp_path = Path(temp_file.name)
                for chunk in uploaded_file.chunks():
                    temp_file.write(chunk)
            self.connection.send_config_from_file(str(temp_path))
            print("Additional configuration applied successfully")
            temp_path.unlink()  # Remove temp file after use
        except Exception as e:
            print(f"Failed to apply additional configuration: {str(e)}")
            raise
        finally:
            if self.connection:
                self.disconnect()
   

    def parse_vlan_brief( vlan_output):
        """Parse 'show vlan brief' into structured data"""
        vlans = []
        for line in vlan_output.split('\n'):
            if re.match(r'^\d+\s+\S+', line):  # Lines starting with VLAN ID
                parts = re.split(r'\s+',  line.strip(), maxsplit=3)  # Split on 2+ spaces
                if len(parts) >= 3 and parts[2]=='active':
                    vlans.append({
                        'id': parts[0],
                        'name': parts[1],
                        'status': parts[2],
                        'ports': parts[3] if len(parts) > 3 else ''
                    })
        return vlans
    
    @staticmethod
    # def parse_running_config( config_output):
    #     """Extract interface configurations from running config"""
    #     interfaces = []
    #     current_interface = None
    #     current_config = []
    #     try: 
        
    #         for line in config_output.split('\n'):
    #             if line.startswith('interface '):
    #                 if current_interface:
    #                     interfaces.append({
    #                         'name': current_interface,
    #                         'config': '\n'.join(current_config)
    #                     })
    #                 current_interface = line[10:].strip()
    #                 current_config = [line]
    #             elif current_interface:
    #                 current_config.append(line)
            
    #         # Add the last interface
    #         if current_interface:
    #             interfaces.append({
    #                 'name': current_interface,
    #                 'config': '\n'.join(current_config)
    #             })
            
    #         return interfaces 
    #     except Exception as e: 
    #         print('error', str(e))

    def parse_running_config(config_output):
        """Extract interface configurations from running config.
        Stops collecting config for an interface when an empty line is encountered.
        """
        interfaces = []
        current_interface = None
        current_config = []
        
        try:
            for line in config_output.split('\n'):
                stripped_line = line.strip()
                
                # Case 1: New interface found
                if line.startswith('interface '):
                    if current_interface:  # Save the previous interface
                        interfaces.append({
                            'name': current_interface,
                            'configuration': '\n'.join(current_config)
                        })
                    current_interface = line[10:].strip()
                    current_config = [line]  # Reset config for the new interface
                
                # Case 2: Empty line marks end of current interface config
                elif (not stripped_line and current_interface) or  (line.startswith('!') and current_interface  ):
                    interfaces.append({
                        'name': current_interface,
                        'configuration': '\n'.join(current_config)
                    })
                    current_interface = None  # Reset to avoid further collection
                
                # Case 3: Non-empty line and inside an interface block
                elif current_interface:
                    current_config.append(line)
            
            # Add the last interface if config wasn't closed by an empty line
            if current_interface:
                interfaces.append({
                    'name': current_interface,
                    'configuration': '\n'.join(current_config)
                })
            print("interfaces", interfaces)
            return interfaces
        
        except Exception as e:
            print('Error:', str(e))
            return []
device_params = {
        "device_type":  "cisco_ios",
        "host": "192.168.50.227",
        "username": "gabino",
        "password": "gabino",
        "secret": "gabino"
    }

