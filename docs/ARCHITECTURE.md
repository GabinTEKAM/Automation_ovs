# Architettura del Sistema OVS Network Management

## 1. Architettura a Livelli (Layered Architecture)

```
┌─────────────────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER (Frontend)                     │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │              Web Browser Interface                            │  │
│  │  • Bootstrap 5 Responsive UI                                  │  │
│  │  • JavaScript (Vanilla) - AJAX/Fetch API                      │  │
│  │  • Font Awesome Icons                                         │  │
│  │  • Django Templates (Jinja2 syntax)                           │  │
│  └──────────────────────────────────────────────────────────────┘  │
└────────────────────────────┬────────────────────────────────────────┘
                             │ HTTP/HTTPS
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   APPLICATION LAYER (Django)                         │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                    Django Views Layer                         │  │
│  │  ┌────────────────┐  ┌─────────────────┐  ┌───────────────┐ │  │
│  │  │ Device Views   │  │  VLAN Views     │  │  User Views   │ │  │
│  │  │ - List         │  │  - Create       │  │  - Login      │ │  │
│  │  │ - Register     │  │  - Update       │  │  - Register   │ │  │
│  │  │ - Update       │  │  - Delete       │  │  - Profile    │ │  │
│  │  │ - Delete       │  │  - List         │  │               │ │  │
│  │  └────────────────┘  └─────────────────┘  └───────────────┘ │  │
│  │                                                               │  │
│  │  ┌────────────────┐  ┌─────────────────┐                    │  │
│  │  │Interface Views │  │Isolation Views  │                    │  │
│  │  │ - Configure    │  │ - Isolate       │                    │  │
│  │  │ - Assign VLAN  │  │ - History       │                    │  │
│  │  └────────────────┘  └─────────────────┘                    │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                   Django Forms Layer                          │  │
│  │  • Data Validation                                            │  │
│  │  • CSRF Protection                                            │  │
│  │  • Field Sanitization                                         │  │
│  └──────────────────────────────────────────────────────────────┘  │
└────────────────────────────┬────────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    BUSINESS LOGIC LAYER                              │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                 Core Operation Modules                        │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  device_operation.py                                   │  │  │
│  │  │  • Device CRUD operations                              │  │  │
│  │  │  • Device discovery                                    │  │  │
│  │  │  • Configuration validation                            │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  vlan_operation.py                                     │  │  │
│  │  │  • VLAN creation/deletion                              │  │  │
│  │  │  • VLAN assignment to interfaces                       │  │  │
│  │  │  • Template rendering for VLAN configs                 │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  interface_operation.py                                │  │  │
│  │  │  • Interface configuration                             │  │  │
│  │  │  • Access/Trunk mode assignment                        │  │  │
│  │  │  • Interface status monitoring                         │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  interface_isolation.py                                │  │  │
│  │  │  • Security-based interface isolation                  │  │  │
│  │  │  • Threat mitigation workflows                         │  │  │
│  │  │  • Isolation history tracking                          │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  openflow_vlan_management.py                           │  │  │
│  │  │  • OpenFlow flow rules for VLANs                       │  │  │
│  │  │  • SDN controller integration                          │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  configfile_operation.py                               │  │  │
│  │  │  • Configuration file upload                           │  │  │
│  │  │  • Config parsing (TextFSM)                            │  │  │
│  │  │  • Configuration backup                                │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────┘  │
└────────────────────────────┬────────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                 NETWORK PROVISIONING LAYER                           │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │              Connection Management                            │  │
│  │  ┌──────────────────────┐    ┌──────────────────────┐        │  │
│  │  │  Devices_connect.py  │    │  flows_utils.py      │        │  │
│  │  │  ┌────────────────┐  │    │  ┌────────────────┐  │        │  │
│  │  │  │ SSH Handler    │  │    │  │ OpenFlow Flows │  │        │  │
│  │  │  │ - Netmiko      │  │    │  │ - Flow Rules   │  │        │  │
│  │  │  │ - Paramiko     │  │    │  │ - Match/Action │  │        │  │
│  │  │  └────────────────┘  │    │  └────────────────┘  │        │  │
│  │  └──────────────────────┘    └──────────────────────┘        │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │            Configuration Template Engine                      │  │
│  │  ┌──────────────────────────────────────────────────────────┐│  │
│  │  │              Jinja2 Templates                             ││  │
│  │  │  devices_templates/cisco_ios/                             ││  │
│  │  │  • create_vlan.j2                                         ││  │
│  │  │  • delete_vlan.j2                                         ││  │
│  │  │  • assign_vlan_access.j2                                  ││  │
│  │  │  • assign_vlan_trunk.j2                                   ││  │
│  │  │  • interface_config.j2                                    ││  │
│  │  └──────────────────────────────────────────────────────────┘│  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                      │
│                    ┌─────────────┐    ┌─────────────┐              │
│                    │  SSH/CLI    │    │  OpenFlow   │              │
│                    │  Port 22    │    │  Port 6633  │              │
│                    └──────┬──────┘    └──────┬──────┘              │
└───────────────────────────┼───────────────────┼─────────────────────┘
                            ▼                   ▼
                 ┌──────────────────────────────────────┐
                 │     NETWORK DEVICES                  │
                 │  ┌────────────┐  ┌────────────┐      │
                 │  │ Cisco IOS  │  │ OpenFlow   │      │
                 │  │ Switches   │  │ Switches   │      │
                 │  │ (L2/L3)    │  │ (SDN)      │      │
                 │  └────────────┘  └────────────┘      │
                 └──────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                       DATA PERSISTENCE LAYER                         │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                    Django ORM                                 │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │                 Data Models                            │  │  │
│  │  │  ┌──────────┐  ┌──────────┐  ┌──────────┐           │  │  │
│  │  │  │ Apparato │  │   VLAN   │  │Interfacce│           │  │  │
│  │  │  │ (Device) │  │          │  │          │           │  │  │
│  │  │  └──────────┘  └──────────┘  └──────────┘           │  │  │
│  │  │  ┌──────────┐  ┌──────────┐                         │  │  │
│  │  │  │   User   │  │Isolation │                         │  │  │
│  │  │  │          │  │ History  │                         │  │  │
│  │  │  └──────────┘  └──────────┘                         │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │              Database (SQLite/PostgreSQL)                     │  │
│  │  • Encrypted password storage (Fernet)                        │  │
│  │  • Device configurations                                      │  │
│  │  • VLAN mappings                                              │  │
│  │  • Interface states                                           │  │
│  │  • User authentication data                                   │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

## 2. Diagramma dei Moduli e Interazioni

```
┌────────────────────────────────────────────────────────────────────┐
│                         USER INTERFACE                              │
│                                                                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐            │
│  │   Device     │  │     VLAN     │  │  Interface   │            │
│  │  Management  │  │  Management  │  │  Management  │            │
│  │   Dashboard  │  │   Dashboard  │  │   Dashboard  │            │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘            │
└─────────┼──────────────────┼──────────────────┼───────────────────┘
          │                  │                  │
          ▼                  ▼                  ▼
┌────────────────────────────────────────────────────────────────────┐
│                      DJANGO URL ROUTING                             │
│         urls.py (OVS_Project) → urls.py (Devices)                  │
└────────────────────────────┬───────────────────────────────────────┘
                             ▼
┌────────────────────────────────────────────────────────────────────┐
│                        VIEWS DISPATCHER                             │
│                         views.py                                    │
│                             │                                       │
│     ┌───────────────────────┼───────────────────────┐              │
│     ▼                       ▼                       ▼              │
│  device_operation.py   vlan_operation.py   interface_operation.py  │
└─────┬───────────────────────┬───────────────────────┬──────────────┘
      │                       │                       │
      │                       │                       │
      ▼                       ▼                       ▼
┌──────────────────────────────────────────────────────────────────┐
│                   BUSINESS LOGIC MODULES                          │
│                                                                   │
│  ┌────────────────────┐      ┌──────────────────────┐            │
│  │ Device Operations  │◄────►│ VLAN Operations      │            │
│  │                    │      │                      │            │
│  │ • Register device  │      │ • Create VLAN        │            │
│  │ • Update device    │      │ • Update VLAN        │            │
│  │ • Delete device    │      │ • Delete VLAN        │            │
│  │ • Device discovery │      │ • List VLANs         │            │
│  └─────────┬──────────┘      └───────────┬──────────┘            │
│            │                             │                       │
│            │         ┌───────────────────┘                       │
│            │         │                                           │
│            ▼         ▼                                           │
│  ┌───────────────────────────────┐                               │
│  │  Interface Operations         │                               │
│  │                               │                               │
│  │  • Configure interfaces       │                               │
│  │  • Assign VLANs (access/trunk)│                               │
│  │  • Monitor interface status   │                               │
│  └─────────────┬─────────────────┘                               │
│                │                                                  │
│                ▼                                                  │
│  ┌─────────────────────────────┐                                 │
│  │  Interface Isolation        │                                 │
│  │                             │                                 │
│  │  • Security-based isolation │                                 │
│  │  • Threat mitigation        │                                 │
│  │  • Isolation history        │                                 │
│  └─────────────┬───────────────┘                                 │
│                │                                                  │
└────────────────┼──────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────────────────┐
│                  NETWORK PROVISIONING LAYER                         │
│                                                                     │
│  ┌──────────────────────────┐    ┌───────────────────────────┐    │
│  │  SSH Provisioning        │    │  OpenFlow Provisioning    │    │
│  │  (Traditional Networks)  │    │  (SDN Networks)           │    │
│  │                          │    │                           │    │
│  │ ┌──────────────────────┐ │    │ ┌───────────────────────┐│    │
│  │ │ Devices_connect.py   │ │    │ │openflow_vlan_mgmt.py  ││    │
│  │ │                      │ │    │ │                       ││    │
│  │ │ • Netmiko connector  │ │    │ │ • Flow rule creation  ││    │
│  │ │ • SSH session mgmt   │ │    │ │ • VLAN tagging flows  ││    │
│  │ │ • Command execution  │ │    │ │ • Flow modification   ││    │
│  │ └──────────────────────┘ │    │ └───────────────────────┘│    │
│  │           │              │    │            │              │    │
│  │           ▼              │    │            ▼              │    │
│  │ ┌──────────────────────┐ │    │ ┌───────────────────────┐│    │
│  │ │ Template Engine      │ │    │ │ flows_utils.py        ││    │
│  │ │ (Jinja2)             │ │    │ │                       ││    │
│  │ │                      │ │    │ │ • Flow utilities      ││    │
│  │ │ • VLAN templates     │ │    │ │ • Match/Action helper ││    │
│  │ │ • Interface templates│ │    │ └───────────────────────┘│    │
│  │ └──────────────────────┘ │    │                           │    │
│  └────────────┬─────────────┘    └─────────────┬─────────────┘    │
│               │                                 │                  │
│               ▼                                 ▼                  │
│         [Cisco IOS CLI]                   [OpenFlow API]           │
└────────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────┐
│                       DATA PERSISTENCE                              │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                      Django Models                            │  │
│  │                                                               │  │
│  │   ┌─────────────┐                                            │  │
│  │   │  Apparato   │                                            │  │
│  │   │  (Device)   │                                            │  │
│  │   │             │                                            │  │
│  │   │  • name     │                                            │  │
│  │   │  • ip       │◄──┐                                        │  │
│  │   │  • type     │   │ 1:N                                    │  │
│  │   │  • protocol │   │                                        │  │
│  │   │  • creds    │   │                                        │  │
│  │   └─────────────┘   │                                        │  │
│  │                     │                                        │  │
│  │                     ├────────┐                               │  │
│  │                     │        │                               │  │
│  │          ┌──────────▼─────┐  │                               │  │
│  │          │     VLAN       │  │                               │  │
│  │          │                │  │                               │  │
│  │          │  • vlan_number │  │                               │  │
│  │          │  • description │  │ 1:N                           │  │
│  │          │  • apparato_id │  │                               │  │
│  │          └────────────────┘  │                               │  │
│  │                              │                               │  │
│  │                   ┌──────────▼─────────┐                     │  │
│  │                   │    Interfacce      │                     │  │
│  │                   │                    │                     │  │
│  │                   │  • interface_name  │                     │  │
│  │                   │  • type (acc/trunk)│                     │  │
│  │                   │  • vlan_id         │                     │  │
│  │                   │  • apparato_id     │                     │  │
│  │                   │  • is_isolated     │                     │  │
│  │                   └────────────────────┘                     │  │
│  │                                                               │  │
│  │   ┌──────────────────┐        ┌──────────────────┐          │  │
│  │   │      User        │        │ IsolationHistory │          │  │
│  │   │                  │        │                  │          │  │
│  │   │  • username      │        │  • interface_id  │          │  │
│  │   │  • password      │        │  • isolated_at   │          │  │
│  │   │  • permissions   │        │  • reason        │          │  │
│  │   └──────────────────┘        └──────────────────┘          │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                     │
│                              ▼                                      │
│                  ┌─────────────────────────┐                        │
│                  │  Database Engine        │                        │
│                  │  (SQLite/PostgreSQL)    │                        │
│                  └─────────────────────────┘                        │
└────────────────────────────────────────────────────────────────────┘
```

## 3. Flusso di Lavoro - Creazione VLAN

```
┌──────────┐
│  USER    │
└────┬─────┘
     │
     │ 1. Seleziona dispositivo e clicca "Aggiungi VLAN"
     ▼
┌─────────────────────────┐
│  vlan_list.html         │
│  (Template)             │
└────┬────────────────────┘
     │
     │ 2. Compila form (VLAN ID, descrizione)
     │
     ▼
┌─────────────────────────┐
│  Django Form Validation │
│  (forms.py)             │
└────┬────────────────────┘
     │
     │ 3. POST request → /vlan/create/<device_id>/
     │
     ▼
┌─────────────────────────┐
│  vlan_operation.py      │
│  create_vlan_view()     │
└────┬────────────────────┘
     │
     │ 4. Valida dati e crea oggetto VLAN nel DB
     │
     ▼
┌─────────────────────────┐
│  models.py              │
│  VLAN.objects.create()  │
└────┬────────────────────┘
     │
     │ 5. Determina tipo protocollo del dispositivo
     │
     ├──────────────────────────────────┬─────────────────────┐
     │                                  │                     │
     ▼ SSH                              ▼ OpenFlow           │
┌──────────────────────┐      ┌─────────────────────────┐   │
│ Devices_connect.py   │      │openflow_vlan_mgmt.py    │   │
│                      │      │                         │   │
│ • Connessione SSH    │      │ • Crea flow rules       │   │
│ • Carica template    │      │ • Invia a controller    │   │
└──────┬───────────────┘      └─────┬───────────────────┘   │
       │                            │                       │
       ▼                            │                       │
┌──────────────────────┐            │                       │
│ create_vlan.j2       │            │                       │
│                      │            │                       │
│ config t             │            │                       │
│ vlan {{ vlan_id }}   │            │                       │
│ name {{ desc }}      │            │                       │
│ end                  │            │                       │
└──────┬───────────────┘            │                       │
       │                            │                       │
       ▼                            ▼                       │
  [Cisco Switch]            [OpenFlow Switch]              │
       │                            │                       │
       └────────────────┬───────────┘                       │
                        │                                   │
                        │ 6. Conferma operazione            │
                        │                                   │
                        ▼                                   │
                ┌────────────────┐                          │
                │ Response JSON  │                          │
                │ {"success":true}                          │
                └────────┬───────┘                          │
                         │                                  │
                         │ 7. Mostra messaggio successo     │
                         │                                  │
                         ▼                                  │
                    ┌─────────────┐                         │
                    │  Toast       │                        │
                    │  Notification│                        │
                    └──────────────┘                        │
                                                            │
                    8. Ricarica pagina con VLAN aggiornate  │
                    ◄───────────────────────────────────────┘
```

## 4. Diagramma di Sicurezza

```
┌────────────────────────────────────────────────────────────────┐
│                    SECURITY LAYERS                              │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Layer 1: Web Application Security                       │  │
│  │                                                           │  │
│  │  • CSRF Protection (Django middleware)                   │  │
│  │  • XSS Prevention (template auto-escaping)               │  │
│  │  • SQL Injection Prevention (Django ORM)                 │  │
│  │  • Session Security                                      │  │
│  │  • HTTPS enforcement (production)                        │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Layer 2: Authentication & Authorization                 │  │
│  │                                                           │  │
│  │  • User authentication (Django Auth)                     │  │
│  │  • Password hashing (PBKDF2)                             │  │
│  │  • Permission-based access control                       │  │
│  │  • Login throttling                                      │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Layer 3: Credential Encryption                          │  │
│  │                                                           │  │
│  │  ┌────────────────────────────────────────────────────┐  │  │
│  │  │  Fernet Symmetric Encryption                       │  │  │
│  │  │                                                     │  │  │
│  │  │  Plaintext Password                                │  │  │
│  │  │         ▼                                          │  │  │
│  │  │  ┌──────────────┐                                  │  │  │
│  │  │  │ Fernet.encrypt()                               │  │  │
│  │  │  │ (key from .env)                                │  │  │
│  │  │  └──────┬───────┘                                  │  │  │
│  │  │         ▼                                          │  │  │
│  │  │  Encrypted Binary                                  │  │  │
│  │  │         ▼                                          │  │  │
│  │  │  [Database Storage]                                │  │  │
│  │  │         ▼                                          │  │  │
│  │  │  ┌──────────────┐                                  │  │  │
│  │  │  │ Fernet.decrypt()                               │  │  │
│  │  │  │ (when needed)                                  │  │  │
│  │  │  └──────┬───────┘                                  │  │  │
│  │  │         ▼                                          │  │  │
│  │  │  Plaintext Password                                │  │  │
│  │  │  (in memory only)                                  │  │  │
│  │  └────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Layer 4: Network Security                               │  │
│  │                                                           │  │
│  │  • SSH key-based authentication (optional)               │  │
│  │  • Encrypted SSH connections to devices                  │  │
│  │  • Network segregation                                   │  │
│  │  • Firewall rules                                        │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Layer 5: Interface Isolation (Security Feature)         │  │
│  │                                                           │  │
│  │  • Automatic port isolation on threat detection          │  │
│  │  • VLAN isolation for infected devices                   │  │
│  │  • Quarantine VLAN assignment                            │  │
│  │  • Audit trail of isolation events                       │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

## 5. Diagramma Deployment

```
                    INTERNET
                       │
                       ▼
              ┌─────────────────┐
              │   Reverse Proxy  │
              │   (Nginx/Apache) │
              │   - HTTPS/SSL    │
              │   - Load Balance │
              └────────┬─────────┘
                       │
                       ▼
              ┌─────────────────────┐
              │  WSGI Server        │
              │  (Gunicorn/uWSGI)   │
              │                     │
              │  Django Application │
              └─────────┬───────────┘
                        │
         ┌──────────────┼──────────────┐
         │              │              │
         ▼              ▼              ▼
  ┌───────────┐  ┌───────────┐  ┌──────────────┐
  │ Static    │  │ Database  │  │ Network      │
  │ Files     │  │ (PostgreSQL│  │ Devices      │
  │ (Nginx)   │  │ /SQLite)  │  │ (SSH/OpenFlow│
  └───────────┘  └───────────┘  └──────────────┘
```

---

## 6. Legenda Componenti

### Application Layer
- **views.py**: Entry point per tutte le richieste HTTP
- **device_operation.py**: Logica CRUD per dispositivi di rete
- **vlan_operation.py**: Gestione VLAN (creazione, modifica, eliminazione)
- **interface_operation.py**: Configurazione interfacce di rete
- **interface_isolation.py**: Funzionalità di sicurezza per isolamento interfacce

### Network Provisioning Layer
- **Devices_connect.py**: Gestione connessioni SSH tramite Netmiko
- **openflow_vlan_management.py**: Gestione VLAN su switch OpenFlow/SDN
- **Template Engine**: Jinja2 per generazione configurazioni standardizzate

### Data Layer
- **models.py**: Definizione modelli Django (Apparato, VLAN, Interfacce)
- **Django ORM**: Astrazione per operazioni database
- **Database**: SQLite (dev) o PostgreSQL (prod)

### Security Components
- **Fernet Encryption**: Crittografia simmetrica per password SSH
- **Django Auth**: Sistema autenticazione e autorizzazione
- **CSRF Protection**: Protezione contro attacchi CSRF
