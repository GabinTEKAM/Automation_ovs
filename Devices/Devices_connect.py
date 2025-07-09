from netmiko import ConnectHandler,  NetMikoTimeoutException, NetMikoAuthenticationException
from paramiko.ssh_exception import SSHException
import logging
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
import time

class DeviceConnectionError(Exception):
    """Custom exception for connection failures"""
    pass

class TemplateLoader:
    def __init__(self, template_dir="devices_templates"):
        self.env = Environment(
            loader=FileSystemLoader(template_dir),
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
        self.device_type = device_info['type']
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

    def connect(self, max_retries=3, retry_delay=5):
        """Establish SSH connection with error handling"""
        netmiko_params = {
            'device_type': self._netmiko_type_map.get(self.device_type, 'cisco_ios'),
            'host': self.device_info['ip'],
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
                self.logger.warning(f"Error during disconnect: {str(e)}")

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
            print(f"Created VLANs: {[v['vlan_id'] for v in vlan_list]}")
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
    
    def __isconnected__(self):
        """Checking is instance has already established a SSH connection"""
        if not self.connection: 
            try:
                self.connect() 
            except Exception: 
                raise


    
    def interface_discovery(self):
        if not self.connection:
            self.connect()
        command = self.template_loader.render(self.device_type, "discovery", context={})
        return  self.connection.send_command(command[0])


