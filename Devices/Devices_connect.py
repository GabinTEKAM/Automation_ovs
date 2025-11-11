from netmiko import ConnectHandler,  NetMikoTimeoutException, NetMikoAuthenticationException
from paramiko.ssh_exception import SSHException
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
import time 
import os
import re
class DeviceConnectionError(Exception):
    """Custom exception for connection failures."""
    pass

class TemplateLoader:
    """Loads and renders Jinja2 templates for device configurations.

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
        """Initialize the template loader.

        Args:
            template_dir (str): Directory relative to this file where templates live.
        """
        base_dir = os.path.dirname(os.path.abspath(__file__))  
        full_path = os.path.join(base_dir, template_dir)     
        self.env = Environment(
            loader=FileSystemLoader(full_path),
            trim_blocks=True,
            lstrip_blocks=True
        )
    
    def render(self, vendor, template_name, context):
        """Render a Jinja2 template and return it as a list of lines.

        Args:
            vendor (str): Subdirectory vendor name.
            template_name (str): Template filename without extension.
            context (dict): Context variables for rendering.

        Returns:
            list[str]: Rendered template split into lines.

        Raises:
            FileNotFoundError: If the template cannot be found.
        """
        template_path = f"{vendor}/{template_name}.j2"
        try:
            template = self.env.get_template(template_path)
            print(f"Loaded template: {template}")
            print(f"Rendering template: {template_path} with context: {context}")
        except FileNotFoundError as e:
            # Explicitly raise FileNotFoundError so callers can handle it
            raise FileNotFoundError(f"Template {template_path} not found") from e
        except Exception as e:
            # Wrap other errors in a clear runtime error
            raise RuntimeError(f"Error loading template {template_path}: {e}") from e
        return template.render(**context).splitlines()
    
class NetworkDevice:
    def __init__(self, device_info):
        """Initialize NetworkDevice with connection parameters.

        Args:
            device_info (dict): Dictionary with keys 'host', 'device_type', 'username', 'password', 'secret'.
        """
        self.device_info = device_info
        self.device_type = device_info['device_type']
        self.connection = None
        self.template_loader = TemplateLoader()
        

    def connect(self, max_retries=1, retry_delay=5):
        """
        Establish SSH connection with error handling.
        Args:
            max_retries (int): Number of connection attempts.
            retry_delay (int): Delay between connection attempts in seconds.

        Returns:
            bool: True if connection is successful, raises DeviceConnectionError otherwise.
        """
        netmiko_params = {
            'device_type': self.device_info['device_type'],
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
        """Close connection gracefully
            Side Effects:
                Closes the SSH connection if it is open.
        """
        if self.connection:
            try:
                self.connection.disconnect()
                print("Connection closed")
            except Exception as e:
                print(f"Error during disconnect: {str(e)}")
            finally: 
                self.connection = None

    def _send_commands(self, commands):
        """Internal method to send commands with error handling.

        Args:
            commands (list[str]): List of commands to send to the device.

        Returns:
            bool: True if commands were sent successfully, False otherwise.
        """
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
        """Create one or more VLANs using a template.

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

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self 
    
    
    def interface_discovery(self):
        """Discover interfaces from the device using a discovery template.

        Returns:
            list[str]: List of discovered interface names. Returns [] on error.
        """
        if not self.connection:
            self.connect()
        try:
            command = self.template_loader.render(self.device_type, "discovery", context={})
            interface_output = self.connection.send_command(command[0]) 
            return self.__class__.parsing_interfaces(interface_output)
        except Exception as e : 
            return []
        finally: 
            self.disconnect()
        # return self.__class__.parsing_interfacce(interf_list) 

    def delete_vlan(self, vlan_list: list[int]):
        """Delete one or more VLANs using a template.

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
                raise
            
        try:
            self._send_commands(all_commands)
        except Exception as e:
            raise

             
    
    def assign_interf_vlan_access(self, mapping_list: list[dict]):
        """Assign VLANs to multiple interfaces in access mode.

        This method handles mode transitions intelligently:
        - When switching from trunk to access mode, it clears trunk-specific 
          configuration (allowed VLANs, native VLAN, trunk encapsulation).
        - Uses vendor-specific commands to ensure clean configuration state.

        Args:
            mapping_list (list[dict]): A list of dictionaries, each containing:
                'interface_name' (str): The name of the interface.
                'vlan_id' (int): The VLAN ID to assign to the interface.
                'previous_mode' (str, optional): Previous mode ('trunk', 'access', or None).
                'previous_vlan' (int, optional): Previous VLAN ID.
                'previous_allowed_vlans' (list, optional): Previous allowed VLANs (for trunk).
                'mode_changed' (bool, optional): Whether mode changed from previous state.

        Returns:
            None

        Raises:
            Exception: Propagates any exception raised during command rendering or sending.

        Example:
            mapping_list = [
                {
                    'interface_name': 'GigabitEthernet0/1', 
                    'vlan_id': 10,
                    'previous_mode': 'trunk',
                    'mode_changed': True
                },
                {'interface_name': 'GigabitEthernet0/2', 'vlan_id': 20}
            ]
            assign_interf_vlan_access(mapping_list)
        """
        # mapping_list is a list of dicts: [{'interface_name': ..., 'vlan_id': ...}, ...]
        context = {
            'interface_vlan_mapping': mapping_list
        }
        try:
            commands = self.template_loader.render(
                self.device_type,
                'assign_vlan_access',
                context
            )
            self._send_commands(commands)
        except Exception as e:
            raise

    def assign_interf_vlan_trunk(self, mapping_list: list[dict]):
        """Assigns VLAN trunk configurations to device interfaces.

        This method handles vendor-specific behaviors:
        - Cisco IOS: Replaces allowed VLANs entirely with new list (no append).
          Uses 'switchport trunk allowed vlan <list>' which overwrites previous config.
        - HP ProCurve: APPENDS VLANs to existing configuration.
          MUST explicitly remove old VLANs before adding new ones to avoid accumulation.
        
        Mode transitions are handled automatically:
        - When switching from access to trunk, clears access mode configuration.
        - When updating trunk VLANs, clears old VLANs based on vendor behavior.

        Args:
            mapping_list (list[dict]): List of interface-to-VLAN trunk mappings.
                Each dictionary should contain:
                - 'interface_name' (str): Name of the interface to configure.
                - 'vlan_native' (int or str, optional): Native VLAN ID for the trunk.
                - 'allowed_vlans' (list): VLAN IDs allowed on the trunk.
                - 'previous_mode' (str, optional): Previous mode ('access', 'trunk', or None).
                - 'previous_vlan' (int, optional): Previous VLAN ID.
                - 'previous_allowed_vlans' (list, optional): Previous allowed VLANs.
                - 'mode_changed' (bool, optional): Whether mode changed from previous state.
                - 'vlans_changed' (bool, optional): Whether allowed VLANs changed.

        Returns:
            None

        Raises:
            Exception: Propagates any exception encountered during command rendering or sending.

        Example:
            mapping_list = [
                {
                    'interface_name': 'GigabitEthernet0/1',
                    'vlan_native': 1,
                    'allowed_vlans': [10, 20, 30],
                    'previous_mode': 'trunk',
                    'previous_allowed_vlans': [10, 40],  # Will be cleaned up
                    'vlans_changed': True
                }
            ]
        """
        
        # mapping_list is a list of dicts: [{'interface_name': ..., 'vlan_native': ..., 'allowed_vlans': [...]}, ...]
        context = {
            'interface_vlan_mapping': mapping_list
        }
        try:
            commands = self.template_loader.render(
                self.device_type,
                'assign_vlan_trunk',
                context
            )
            self._send_commands(commands)
        except Exception as e:
            raise
        
    @staticmethod
    def parsing_interfaces(output: str) -> list:
        """Parses interface names from command output.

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

            if line.startswith("Interface") or line.startswith("Port"):
                start_parsing = True
                continue

            if start_parsing:
                parts = line.split()
                if len(parts) < 1:
                    continue

                interface_name = parts[0]
                if interface_name.lower().startswith(("vlan", "loopback", "null", "tunnel", "-")):
                    continue

                interfaces.append(interface_name)

        return interfaces
    
    
    def additionalConfig(self, device):
        """Send additional configuration from a file to the device."""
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
   

    
    
