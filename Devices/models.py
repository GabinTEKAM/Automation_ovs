from django.db import models
from django.db.models import Count, Q, Case, When, Value, CharField, Exists, OuterRef
from django.core.exceptions import ValidationError
from django.conf import settings
from django.utils import timezone
from cryptography.fernet import Fernet, InvalidToken
from netmiko.ssh_dispatcher  import CLASS_MAPPER

fernet = Fernet(settings.FERNET_SECRET_KEY)

class Apparato(models.Model):
    """Represents a network device ("Apparato") in the system.
    Fields:
        device_name (CharField): Name of the device.
        ip_address (GenericIPAddressField): IP address of the device.
        device_type (CharField): Type of device, chosen from CLASS_MAPPER keys excluding '_telnet' and '_ssh' suffixes.
        device_layer (CharField): Device layer, either 'L2' or 'L3'.
        protocol (CharField): Communication protocol, either 'SSH' or 'OpenFlow'.
        datapath_id (CharField): Optional identifier for OpenFlow datapath.
        ssh_username (CharField): SSH username for device access.
        ssh_password (BinaryField): Encrypted SSH password.
        enable_password (BinaryField): Encrypted enable password.
    Properties:
        decrypted_ssh_password (str): Returns the decrypted SSH password.
        decrypted_enable_password (str): Returns the decrypted enable password.
        config_complete (bool): Indicates if the device configuration is complete (at least one VLAN and one interface assigned to a VLAN).
    Methods:
        __init__(self, *args, **kwargs): Initializes the device, optionally accepting plaintext passwords for encryption.
        _encrypt(self, value): Encrypts a plaintext string using Fernet.
        _decrypt(self, value): Decrypts an encrypted value using Fernet.
        __str__(self): Returns a string representation of the device.
        clean(self): Validates required fields based on protocol.
        save(self, *args, **kwargs): Encrypts plaintext passwords before saving.
        _compute_config_complete(self): Computes if the device is fully configured.
        with_configuration_state(): Returns a queryset annotated with the configuration state of each device.
    Configuration State Annotation:
        - "Interfacce Apparato non rilevate": No interfaces discovered.
        - "Non Configurato": Not configured (less than 2 VLANs or no valid VLAN assignment).
        - "Parzialmente configurato": Partial configuration (at least 2 VLANs, but no valid VLAN assignment).
        - "Configurato": Fully configured (at least 2 VLANs and valid VLAN assignment).
        - "Unknown": Default state if none of the above apply.
    Relationships:
        - Assumes related models 'Interfacce' (interfaces) and 'vlans' (VLANs) exist and are linked to Apparato.
    """
    
    PROTOCOL_CHOICES = [('SSH', 'SSH'), ('OpenFlow', 'OpenFlow')]
    DEVICE_LAYER_CHOICES = [('L2', 'L2'), ('L3', 'L3')]

    device_name = models.CharField(max_length=100, blank=False, null=False)
    ip_address = models.GenericIPAddressField()
    device_type = models.CharField(max_length=50, choices=[(dev, dev) for  dev  in  CLASS_MAPPER.keys()
                                if  not dev.endswith('_telnet')
                                    and  not dev.endswith('_ssh') ], blank=True )
    device_layer = models.CharField(max_length=2, choices=DEVICE_LAYER_CHOICES, default='L2')
    protocol = models.CharField(max_length=20, choices=PROTOCOL_CHOICES)
    datapath_id = models.CharField(max_length=100, blank=True, null=True)
    ssh_username = models.CharField(max_length=100, blank=True, null=True)
    ssh_password = models.BinaryField(blank=True, null=True)
    enable_password = models.BinaryField(blank=True, null=True)
    # Soft-delete flag
    is_deleted = models.BooleanField(default=False)

    # Custom managers: default manager will only return non-deleted objects
    objects = models.Manager()

    class ActiveManager(models.Manager):
        def get_queryset(self):
            """Return a queryset limited to non-deleted (active) Apparato
            instances.

            Returns:
                QuerySet: Filtered queryset where is_deleted=False.
            """
            return super().get_queryset().filter(is_deleted=False)

    # Use `active` to get only non-deleted devices, and `all_objects` to access everything
    active = ActiveManager()
    all_objects = models.Manager()
    
    class Meta:
        constraints = [
            # Ensure IP is unique among active (non-deleted) devices only
            models.UniqueConstraint(
                fields=['ip_address'],
                condition=Q(is_deleted=False),
                name='unique_active_ip'
            )
        ]
    
    def __init__(self, *args, **kwargs):
        """Initialize the Aparato instance.

        Accepts optional plaintext passwords in kwargs which will be encrypted
        and stored when saved.

        Args:
            *args: Passed to the Django model initializer.
            **kwargs: May include 'plaintext_ssh_password' and 'plaintext_enable_password'.
        """
        self._plaintext_ssh_password = kwargs.pop('plaintext_ssh_password', None)
        self._plaintext_enable_password = kwargs.pop('plaintext_enable_password', None)
        super().__init__(*args, **kwargs)
    
    def _encrypt(self, value):
        """Encrypt a plaintext string using Fernet.

        Args:
            value (str): Plaintext to encrypt.

        Returns:
            bytes or None: Encrypted bytes when value provided, otherwise None.
        """
        return fernet.encrypt(value.encode()) if value else None

    def _decrypt(self, value):
        """Decrypt an encrypted value using Fernet.

        Args:
            value (bytes|memoryview): Encrypted data to decrypt.

        Returns:
            str or None: Decrypted string or None if decryption fails or value is falsy.
        """
        try:
            if isinstance(value, memoryview):
                value = bytes(value)    
            return fernet.decrypt(value).decode() if value else None 
        except InvalidToken:
            return None

    def __str__(self):
        """Return a human-readable representation of the device."""
        return f"Apparato {self.device_name}-{self.ip_address}"

    @property
    def decrypted_ssh_password(self):
        """Return the decrypted SSH password, or None if not set."""
        return self._decrypt(self.ssh_password) if self.ssh_password else None

    @decrypted_ssh_password.setter
    def decrypted_ssh_password(self, value):
        """Set the SSH password by encrypting the provided plaintext value."""
        self.ssh_password = self._encrypt(value)

    @property
    def decrypted_enable_password(self):
        """Return the decrypted enable password, or None if not set."""
        return self._decrypt(self.enable_password) if self.enable_password else None

    @decrypted_enable_password.setter
    def decrypted_enable_password(self, value):
        """Set the enable password by encrypting the provided plaintext
        value."""
        self.enable_password = self._encrypt(value)

    def clean(self):
        """Validate required fields based on the selected protocol.

        Raises:
            ValidationError: If required SSH fields are missing when protocol is 'SSH'.
        """
        if self.protocol == 'SSH':
            if not self.ssh_username:
                raise ValidationError({'ssh_username': 'Username required for SSH.'})
            # Check either the new plaintext password or existing decrypted password
            if not (self._plaintext_ssh_password or self.decrypted_ssh_password):
                raise ValidationError({'ssh_password': 'Password required for SSH.'})

    def save(self, *args, **kwargs):
        """Encrypt provided plaintext passwords (if any) and save the model.

        This method looks for internal attributes set at initialization
        (`_plaintext_ssh_password` and `_plaintext_enable_password`) and
        will encrypt and store them before delegating to the base save().
        """
        if self._plaintext_ssh_password is not None:
            self.decrypted_ssh_password = self._plaintext_ssh_password
        if self._plaintext_enable_password is not None:
            self.decrypted_enable_password = self._plaintext_enable_password
        super().save(*args, **kwargs) 

    @property
    def config_complete(self) -> bool:
        """Read-only property to check if device configuration is complete.

        A device is considered configured if:
        1. It has at least one VLAN
        2. At least one VLAN is assigned to an interface
        """
        if not hasattr(self, '_config_complete_cache'):
            # Cache the result to avoid repeated computations
            self._config_complete_cache = self._compute_config_complete()
        return self._config_complete_cache

    def _compute_config_complete(self) -> bool:
        """Performs the actual computation (separated for clarity)"""
        return (
            self.vlans.exists() and 
            self.interfaces.filter(vlan__isnull=False).exists()
        )
    
    @staticmethod
    def with_configuration_state():
        """Annotate each device with a 'configuration_state' string:

        - 'No interfaces discovered'
        - 'Not configured'
        - 'Configured'
        """
        # return Apparato.objects.annotate(
        #     interface_count=Count('interfaces', distinct=True),
        #     vlan_count=Count('interfaces__vlan', filter=Q(interfaces__vlan__isnull=False), distinct=True),
        #     configuration_state=Case(
        #         When(interface_count=0, then=Value("No interfaces discovered")),
        #         When(Q(interface_count__gt=0) & Q(vlan_count=0), then=Value("Not configured")),
        #         When(Q(vlan_count__gt=0), then=Value("Configured")),
        #         default=Value("Unknown"),
        #         output_field=CharField()
        #     )
        # )
        # Subquery: does at least one interface on this device have a VLAN that belongs to the same device?
        has_valid_vlan_assignment = Exists(
            Interfacce.objects.filter(
                device=OuterRef('pk'),
                vlan__device=OuterRef('pk'),
                vlan__isnull=False
            )
        ) 
        return Apparato.objects.annotate(
            interface_count=Count('interfaces', distinct=True),
            vlan_count=Count('vlans', distinct=True),  # Only VLANs *defined* on this device
            valid_vlan=has_valid_vlan_assignment,
            configuration_state=Case(
                When(
                    Q(interface_count__gt=0) &
                    Q(vlan_count__gte=2) &
                    Q(valid_vlan=False),
                    #then=Value("Partial Config")
                    then=Value("Parzialmente configurato")
                ),
                # When(interface_count=0, then=Value("No interfaces discovered")),
                When(interface_count=0, then=Value("Interfacce Apparato non rilevate")),
                When(
                    Q(interface_count__gt=0) &
                    (Q(vlan_count__lt=2) | Q(valid_vlan=False)),
                    # then=Value("Not configured")
                    then=Value("Non Configurato")
                ),
                When(
                    Q(interface_count__gt=0) &
                    Q(vlan_count__gte=2) &
                    Q(valid_vlan=True),
                    # then=Value("Configured")
                    then=Value("Configurato")
                ),
                default=Value("Unknown"),
                output_field=CharField()
            )
        )
class VLAN(models.Model):
    """Represents a VLAN (Virtual Local Area Network) associated with a
    specific device.

    Attributes:
        vlan_description (CharField): A brief description of the VLAN (max length 100).
        vlan_number (IntegerField): The VLAN identifier number.
        device (ForeignKey): Reference to the associated Apparato device. Cannot be null or blank.
    Meta:
        constraints: Ensures that each device can only have one VLAN with a given vlan_number (unique per device).
    Methods:
        __str__(): Returns a human-readable representation of the VLAN, including its number and description.
    """
    vlan_description = models.CharField(max_length=100)
    vlan_number = models.IntegerField()
    device = models.ForeignKey('Apparato', on_delete=models.CASCADE, related_name='vlans', null=False, blank=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["device", "vlan_number"], name='vlan_number_per_device')
        ]

    def __str__(self):
        """Return a human-readable representation of the VLAN.

        Returns:
            str: Formatted string including the VLAN number and description.
        """
        return f"VLAN {self.vlan_number} - {self.vlan_description}"

class Isolation_History(models.Model):
    """Represents the isolation history for network interfaces. Tracks when
    interfaces are isolated and reinitialized.

    Attributes:
        interface (ForeignKey): Reference to the Interfacce this history belongs to.
        isolation_date (DateTimeField): Timestamp when the interface was isolated.
        reinitialization_date (DateTimeField): Timestamp when the interface was reinitialized (optional).
    """
    interface = models.ForeignKey(
        'Interfacce',
        on_delete=models.CASCADE,
        related_name='isolation_history'
    )
    isolation_date = models.DateTimeField()
    reinitialization_date = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-isolation_date']
        verbose_name = "Isolation History"
        verbose_name_plural = "Isolation Histories"

    def __str__(self):
        """Return a short description of this isolation history record.

        The output includes the interface name, the active/resolved status, and the isolation timestamp.

        Returns:
            str: Human-readable summary of the isolation event.
        """
        status = "Active" if self.reinitialization_date is None else "Resolved"
        return f"{self.interface.interface_name} - {status} ({self.isolation_date.strftime('%Y-%m-%d %H:%M')})"

    @property
    def is_active(self):
        """Returns True if this isolation is still active (no reinitialization
        date)"""
        return self.reinitialization_date is None

class Interfacce(models.Model):
    """Represents a network interface associated with a device.

    Attributes:
        MODE_CHOICES (list): Available interface modes ('access' or 'trunk').
        device (ForeignKey): Reference to the Apparato device this interface belongs to.
        interface_name (CharField): Name of the interface.
        vlan (ForeignKey): Reference to the VLAN associated with this interface.
        is_isolated (BooleanField): Indicates if the interface is isolated.
        mode (CharField): Mode of the interface ('access' or 'trunk').
    Properties:
        current_isolation: Returns the active isolation history record if the interface is currently isolated.
        isolation_count: Returns the total number of isolation events for this interface.
    Methods:
        clean():
            Validates that a VLAN is selected when a mode is specified and that the VLAN belongs to the same device.
        save(*args, **kwargs):
            Handles automatic creation of isolation history records when the interface is isolated or reinitialized.
        isolate():
            Manually isolate the interface.
        reinitialize():
            Manually reinitialize the interface.
    """
    MODE_CHOICES = [
        ('access', 'Access'),
        ('trunk', 'Trunk'),
    ]
    device = models.ForeignKey(
        'Devices.Apparato',
        on_delete=models.CASCADE,
        related_name='interfaces'
    )
    interface_name = models.CharField(max_length=100, blank=False, null=False)
    vlan = models.ForeignKey(
        'VLAN',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='interfaces'
    )
    is_isolated = models.BooleanField(default=False)
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, blank=True, null=True)
    allowed_vlans = models.ManyToManyField(
        'VLAN',
        blank=True,
        related_name='allowed_interfaces'
    )

    class Meta:
        unique_together = ['device', 'interface_name']
        verbose_name = "Interface"
        verbose_name_plural = "Interfaces"

    def clean(self):
        """Validate interface configuration constraints.

        Validation rules enforced:
        - access mode: a native VLAN must be selected and no allowed_vlans must be present.
        - trunk mode: at least one allowed VLAN must be present.
        - when a VLAN is selected, it must belong to the same device as the interface.

        Raises:
            ValidationError: If any validation rule is violated.
        """
        # For access mode, check that native VLAN is set and no allowed VLANs
        if self.mode == 'access':
            if not self.vlan:
                raise ValidationError("Native VLAN must be selected for access mode interfaces")
            if self.allowed_vlans.exists():
                raise ValidationError("Allowed VLANs cannot be set for access mode interfaces")
        # For trunk mode, check that at least one VLAN is allowed
        elif self.mode == 'trunk':
            if not self.allowed_vlans.exists():
                raise ValidationError("At least one VLAN must be allowed for trunk mode interfaces")

        # Check that VLAN belongs to same device (if VLAN is set)
        if self.vlan and self.vlan.device_id != self.device_id:
            raise ValidationError("The selected VLAN does not belong to the same Device")
    
    @property
    def current_isolation(self):
        """Returns the active isolation history record if the interface is
        currently isolated."""
        return self.isolation_history.filter(reinitialization_date__isnull=True).first()
    
    @property
    def isolation_count(self):
        """Returns the total number of isolation events for this interface."""
        return self.isolation_history.count()
    
    def isolate(self):
        """Manually isolate the interface with optional notes."""
        if not self.is_isolated:
            self.is_isolated = True
            self.save()
            Isolation_History.objects.create(
                interface=self,
                isolation_date=timezone.now(),
                
            )

    def reinitialize(self):
        """Manually reinitialize the interface."""
        if self.is_isolated:
            # Find the active isolation record and mark it as resolved
            active_isolation = self.current_isolation
            if active_isolation:
                active_isolation.reinitialization_date = timezone.now()
                active_isolation.save()
            
            self.is_isolated = False
            self.save()
    
    def save(self, *args, **kwargs):
        """Save the interface, creating isolation history records when status
        changes.

        Behavior:
        - On transition from not-isolated -> isolated: creates an Isolation_History record
          and persists the new state.
        - On transition from isolated -> not-isolated: marks the active Isolation_History
          record as reinitialized (sets reinitialization_date).
        - Always runs `clean()` to validate the instance before saving.

        Args:
            *args: Positional arguments forwarded to base save().
            **kwargs: Keyword arguments forwarded to base save().
                - isolation_timestamp (datetime, optional): Specific timestamp to use for isolation history.
                  If not provided, uses timezone.now().
                - reinitialization_timestamp (datetime, optional): Specific timestamp to use for reinitialization.
                  If not provided, uses timezone.now().
        """
        # Extract custom timestamps from kwargs
        isolation_timestamp = kwargs.pop('isolation_timestamp', None)
        reinitialization_timestamp = kwargs.pop('reinitialization_timestamp', None)
        
        # Check if this is an update and isolation status has changed
        if self.pk:
            old = Interfacce.objects.get(pk=self.pk)
            if not old.is_isolated and self.is_isolated:
                # Interface is being isolated
                super().save(*args, **kwargs)  # Save first to ensure we have a valid instance
                Isolation_History.objects.create(
                    interface=self,
                    isolation_date=isolation_timestamp or timezone.now()
                )
                return
            elif old.is_isolated and not self.is_isolated:
                # Interface is being reinitialized
                active_isolation = self.current_isolation
                if active_isolation:
                    active_isolation.reinitialization_date = reinitialization_timestamp or timezone.now()
                    active_isolation.save()

        # automatic validation for each creation or modification
        self.clean()
        super().save(*args, **kwargs)

class Configfile(models.Model):
    """Model representing a configuration file associated with a device.

    Attributes:
        conf_file (FileField): The uploaded configuration file. Cannot be blank or null.
        device (ForeignKey): Reference to the related Apparato device. Cannot be blank or null.
            Uses CASCADE deletion and is accessible via the 'files' related name.
    """
    conf_file = models.FileField(blank=False, null=False)
    device = models.ForeignKey("Devices.Apparato", on_delete=models.CASCADE, related_name='files',  null=False, blank=False)