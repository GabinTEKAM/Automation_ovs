from django import forms
from django.core.exceptions import ValidationError
from .models import *

class ApparatoForm(forms.ModelForm):
    ssh_password = forms.CharField(widget=forms.PasswordInput(render_value=True), required=False, label='SSH Password')
    enable_password = forms.CharField(widget=forms.PasswordInput(render_value=True), required=False, label='Enable Password')

    class Meta:
        model = Apparato
        exclude = ['ssh_password', 'enable_password', 'datapath_id']  # Exclude the BinaryFields

    def __init__(self, *args, **kwargs):
        """Initialize the form, populating password fields from decrypted
        values.

        If an instance exists, populate the password fields with
        decrypted values so the admin UI shows the current password
        (rendered into the password input when desired). Also capture
        plaintext password submissions into the instance temporary
        attributes that will be encrypted on save.
        """
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['ssh_password'].initial = self.instance.decrypted_ssh_password
            self.fields['enable_password'].initial = self.instance.decrypted_enable_password
        if  self.instance and  self.data:
            self.instance._plaintext_ssh_password = self.data.get(self.add_prefix("ssh_password"))
            self.instance._plaintext_enable_password = self.data.get(self.add_prefix("enable_password"))
            
    def clean(self):
        """Validate form data and enforce SSH-required fields when protocol is
        SSH.

        Ensures username and password are present for SSH devices. Also
        returns the cleaned_data for downstream processing.
        """
        cleaned_data = super().clean()
        protocol = cleaned_data.get("protocol")
        # Inject ssh_password from plain password if present
        ssh_plain = cleaned_data.get("ssh_password")
        if protocol == 'SSH':
            if not cleaned_data.get('ssh_username'):
                raise ValidationError('ssh_username', "Username required for SSH devices.")
            if not ssh_plain:
                raise ValidationError('ssh_password', "Password required for SSH devices.")
        return cleaned_data
    
    def save(self, commit=True):
        """Save the form while preserving plaintext passwords for encryption.

        Stores plaintext password values into temporary instance
        attributes that the model's save() will encrypt before
        persisting.
        """
        instance = super().save(commit=False)
        instance._plaintext_ssh_password = self.cleaned_data.get('ssh_password')
        instance._plaintext_enable_password = self.cleaned_data.get('enable_password')       
        if commit:
            instance.save()
        return instance 
    

class VlanForm(forms.ModelForm): 
    class Meta: 
        model = VLAN
        fields = ['vlan_number', 'vlan_description']
        widgets = {
            'vlan_number': forms.NumberInput(attrs={'required': True}),
            'vlan_description': forms.TextInput(attrs={'required': True})
        }
        
    def clean(self):
        """Validate VLAN form fields for presence and range.

        Ensures `vlan_number` and `vlan_description` are provided when the form is not marked
        for deletion, and that the VLAN number falls within the expected range.
        """
        cleaned_data = super().clean()
        # Check if this is NOT a deleted form (for formsets)
        if not self.cleaned_data.get('DELETE', False):
            vlan_number = cleaned_data.get("vlan_number")
            vlan_description = cleaned_data.get("vlan_description")
            
            if not vlan_number:
                raise ValidationError('vlan_number', "This field is required.")
            if not vlan_description:
                raise  ValidationError('vlan_description', "This field is required.")
            if vlan_number > 4094:
                raise ValidationError('vlan_number', "vlan number should be  between  2 and  4093")
        
        return cleaned_data 

class InterfaceForm(forms.ModelForm): 
    class Meta: 
        fields=["interface_name", "device"] 
        def __init__(self, *args, **kwargs ):
            """Initialize the InterfaceForm; clear initial values for new
            instances.

            For edit forms, the fields are intentionally blank to
            encourage explicit input.
            """
            super().__init__(*args, **kwargs)
            if self.instance and self.instance.pk:
                self.fields['interface_name'].initial = ""
                self.fields['device'].initial = ""


class ApparatoUpdateForm(forms.ModelForm):
    ssh_password = forms.CharField(
        widget=forms.PasswordInput(render_value=True,         
            attrs={'placeholder': 'Nuova password SSH'}),
        help_text='Lascia vuoto per mantenere la password attuale',
        required=False,
        label="SSH Password", 
    )
    
    enable_password = forms.CharField(
        widget=forms.PasswordInput(render_value=True, 
            attrs={'placeholder': 'Nuova password Enable'}),
        required=False,
        label="Enable Password", 
        help_text="Lascia vuoto per mantenere la password attuale"
    )
    class Meta:
        model = Apparato
        exclude = ['datapath_id']
    def __init__(self, *args, **kwargs):
        """Initialize the update form and optionally disable fields when
        interfaces exist.

        When `has_interfaces` is True the `protocol` and `device_type` fields are disabled
        to prevent inconsistent changes that would break existing interfaces.
        """
        self.has_interfaces = kwargs.pop('has_interfaces', False)
        super().__init__(*args, **kwargs)

        if self.has_interfaces:
            self.fields['protocol'].disabled = True
            self.fields['device_type'].disabled = True

# Config file upload form (exclude device, handle in view)
class ConfigFileUploadForm(forms.ModelForm):
    class Meta:
        model = Configfile
        fields = ['conf_file']