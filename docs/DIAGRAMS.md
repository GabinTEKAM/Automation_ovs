# Diagrammi Architettura - OVS Network Management System

Questa pagina contiene diagrammi in formato Mermaid che vengono renderizzati automaticamente su GitHub.

## 1. Architettura a Livelli

```mermaid
graph TB
    subgraph "Presentation Layer"
        UI[Web Browser<br/>Bootstrap 5 + JavaScript]
    end
    
    subgraph "Application Layer"
        Views[Django Views]
        Forms[Django Forms]
    end
    
    subgraph "Business Logic Layer"
        DeviceOp[device_operation.py]
        VlanOp[vlan_operation.py]
        InterfaceOp[interface_operation.py]
        IsolationOp[interface_isolation.py]
        OpenFlowOp[openflow_vlan_management.py]
    end
    
    subgraph "Network Provisioning Layer"
        SSH[SSH Connection<br/>Netmiko + Paramiko]
        Templates[Jinja2 Templates]
        OpenFlow[OpenFlow Controller]
    end
    
    subgraph "Data Layer"
        ORM[Django ORM]
        DB[(Database<br/>SQLite/PostgreSQL)]
    end
    
    subgraph "Network Devices"
        CiscoSwitch[Cisco IOS Switch]
        OpenFlowSwitch[OpenFlow Switch]
    end
    
    UI --> Views
    Views --> Forms
    Views --> DeviceOp
    Views --> VlanOp
    Views --> InterfaceOp
    
    DeviceOp --> ORM
    VlanOp --> SSH
    VlanOp --> OpenFlowOp
    InterfaceOp --> SSH
    IsolationOp --> InterfaceOp
    
    SSH --> Templates
    Templates --> CiscoSwitch
    OpenFlowOp --> OpenFlow
    OpenFlow --> OpenFlowSwitch
    
    ORM --> DB
    
    style UI fill:#e1f5ff
    style Views fill:#fff4e1
    style DeviceOp fill:#ffe1f5
    style VlanOp fill:#ffe1f5
    style SSH fill:#e1ffe1
    style DB fill:#f0f0f0
```

## 2. Flusso Creazione VLAN

```mermaid
sequenceDiagram
    actor User
    participant UI as Web Interface
    participant View as Django View
    participant VlanOp as vlan_operation.py
    participant Model as VLAN Model
    participant SSH as Devices_connect.py
    participant Template as Jinja2 Template
    participant Switch as Network Device
    participant DB as Database
    
    User->>UI: Click "Aggiungi VLAN"
    UI->>User: Show form
    User->>UI: Fill VLAN ID, Description
    UI->>View: POST /vlan/create/
    View->>VlanOp: create_vlan(device, vlan_num, desc)
    
    alt SSH Device
        VlanOp->>Template: Load create_vlan.j2
        Template-->>VlanOp: Return rendered commands
        VlanOp->>SSH: Connect to device
        SSH->>Switch: Send config commands
        Switch-->>SSH: Confirmation
        SSH-->>VlanOp: Success
    else OpenFlow Device
        VlanOp->>VlanOp: Create flow rules
        VlanOp->>Switch: Install flows via controller
        Switch-->>VlanOp: Flow installed
    end
    
    VlanOp->>Model: Create VLAN object
    Model->>DB: INSERT INTO devices_vlan
    DB-->>Model: OK
    Model-->>VlanOp: VLAN saved
    VlanOp-->>View: Success response
    View-->>UI: JSON {"success": true}
    UI->>User: Show success toast
    UI->>UI: Reload VLAN list
```

## 3. Modello Dati (Entity-Relationship)

```mermaid
erDiagram
    APPARATO ||--o{ VLAN : "has"
    APPARATO ||--o{ INTERFACCE : "has"
    VLAN ||--o{ INTERFACCE : "assigned to"
    INTERFACCE ||--o{ ISOLATION_HISTORY : "has"
    
    APPARATO {
        int id PK
        string device_name
        string ip_address UK
        string device_type
        string protocol
        blob ssh_password "encrypted"
        blob enable_password "encrypted"
        boolean is_deleted
    }
    
    VLAN {
        int id PK
        int vlan_number
        string vlan_description
        int apparato_id FK
        datetime created_at
    }
    
    INTERFACCE {
        int id PK
        string interface_name
        string interface_type
        int vlan_id FK
        int apparato_id FK
        string status
        boolean is_isolated
        datetime isolated_at
    }
    
    ISOLATION_HISTORY {
        int id PK
        int interface_id FK
        string action
        string performed_by
        string reason
        int previous_vlan_id FK
        int quarantine_vlan_id FK
        datetime timestamp
    }
```

## 4. Interazione Moduli

```mermaid
graph LR
    subgraph "Django Apps"
        Users[users/<br/>Authentication]
        Config[OVS_Project/<br/>Configuration]
        Devices[Devices/<br/>Network Management]
    end
    
    subgraph "Devices Sub-modules"
        Models[models.py<br/>Data Models]
        DevOp[device_operation.py<br/>Device CRUD]
        VlanOp[vlan_operation.py<br/>VLAN Management]
        IntOp[interface_operation.py<br/>Interface Config]
        IsoOp[interface_isolation.py<br/>Security Isolation]
        Connect[Devices_connect.py<br/>SSH Connectivity]
        OpenFlow[openflow_vlan_management.py<br/>SDN Management]
    end
    
    subgraph "External"
        NetDev[Network Devices]
    end
    
    Users -.->|auth| Devices
    Config -.->|settings| Devices
    
    Devices --> Models
    Devices --> DevOp
    Devices --> VlanOp
    Devices --> IntOp
    
    DevOp --> Models
    VlanOp --> Models
    VlanOp --> Connect
    VlanOp --> OpenFlow
    IntOp --> Connect
    IntOp --> Models
    IsoOp --> IntOp
    
    Connect --> NetDev
    OpenFlow --> NetDev
    
    style Users fill:#ffcccc
    style Config fill:#ccccff
    style Devices fill:#ccffcc
    style NetDev fill:#ffffcc
```

## 5. Sicurezza - Crittografia Password

```mermaid
graph TD
    subgraph "Password Storage Flow"
        A[Plaintext Password] -->|User Input| B[Django Form]
        B --> C[Apparato Model]
        C -->|encrypt method| D[Fernet.encrypt]
        D --> E[Encrypted Binary]
        E --> F[(Database BLOB)]
    end
    
    subgraph "Password Retrieval Flow"
        F -->|Query| G[Apparato Object]
        G -->|decrypted_ssh_password property| H[Fernet.decrypt]
        H --> I[Plaintext Password]
        I -->|In Memory Only| J[SSH Connection]
    end
    
    subgraph "Key Management"
        K[.env file] -.->|FERNET_SECRET_KEY| D
        K -.->|FERNET_SECRET_KEY| H
    end
    
    style D fill:#ff9999
    style H fill:#99ff99
    style K fill:#ffff99
```

## 6. Deployment Architecture

```mermaid
graph TB
    Internet[Internet] --> Nginx[Nginx<br/>Reverse Proxy<br/>HTTPS/SSL]
    
    Nginx --> Gunicorn[Gunicorn<br/>WSGI Server]
    Gunicorn --> Django[Django Application]
    
    Django --> Static[Static Files<br/>CSS, JS, Images]
    Django --> DB[(PostgreSQL<br/>Database)]
    Django --> Devices[Network Devices<br/>via SSH/OpenFlow]
    
    Nginx -.->|serve| Static
    
    subgraph "Future Integration"
        Django -.->|webhooks| N8N[n8n<br/>SOAR Platform]
        Django -.->|events| SIEM[SIEM<br/>Splunk/ELK]
    end
    
    style Internet fill:#e1f5ff
    style Nginx fill:#fff4e1
    style Django fill:#ffe1f5
    style DB fill:#e1ffe1
    style Devices fill:#f0f0f0
    style N8N fill:#ffffcc
    style SIEM fill:#ffffcc
```

## 7. Workflow Isolamento Interfaccia (Security Feature)

```mermaid
sequenceDiagram
    actor Admin
    participant UI as Web Dashboard
    participant View as isolation_view
    participant IsoLogic as interface_isolation.py
    participant IntOp as interface_operation.py
    participant Device as Network Switch
    participant DB as Database
    participant History as IsolationHistory
    
    Admin->>UI: Select interface to isolate
    Admin->>UI: Specify reason
    UI->>View: POST /isolate/
    View->>IsoLogic: isolate_interface(interface_id, reason)
    
    IsoLogic->>DB: Get interface current VLAN
    DB-->>IsoLogic: VLAN 10 (Production)
    
    IsoLogic->>IntOp: Change VLAN to 999 (Quarantine)
    IntOp->>Device: SSH commands to reassign VLAN
    Device-->>IntOp: Configuration applied
    IntOp-->>IsoLogic: Success
    
    IsoLogic->>DB: Update interface.is_isolated = True
    IsoLogic->>History: Create isolation record
    History->>DB: Save isolation event
    
    IsoLogic-->>View: Isolation complete
    View-->>UI: JSON response
    UI->>Admin: Show success notification
    
    Note over Admin,History: Interface now isolated in quarantine VLAN
```

## 8. Stack Tecnologico

```mermaid
graph LR
    subgraph "Frontend"
        HTML[HTML5]
        CSS[Bootstrap 5 CSS]
        JS[JavaScript ES6+]
        FA[Font Awesome]
    end
    
    subgraph "Backend"
        Django[Django 5.2.1]
        DRF[Django REST Framework]
        Netmiko[Netmiko 4.5.0]
        Jinja2[Jinja2 3.1.6]
        Crypto[Cryptography 44.0.2]
    end
    
    subgraph "Database"
        SQLite[SQLite - Dev]
        PostgreSQL[PostgreSQL - Prod]
    end
    
    subgraph "Network"
        SSH[SSH Protocol]
        OpenFlow[OpenFlow Protocol]
    end
    
    subgraph "DevOps"
        Git[Git Version Control]
        Gunicorn[Gunicorn WSGI]
        Nginx[Nginx Web Server]
    end
    
    HTML --> Django
    CSS --> Django
    JS --> Django
    
    Django --> Netmiko
    Django --> Jinja2
    Django --> Crypto
    Django --> SQLite
    Django --> PostgreSQL
    
    Netmiko --> SSH
    Django --> OpenFlow
    
    Django --> Gunicorn
    Gunicorn --> Nginx
    
    style Django fill:#44bb44
    style Netmiko fill:#4444bb
    style PostgreSQL fill:#bb4444
```

## 9. VLAN Management - Stati e Transizioni

```mermaid
stateDiagram-v2
    [*] --> NoVLAN: Device Registered
    NoVLAN --> VLANCreated: Create VLAN
    VLANCreated --> VLANAssigned: Assign to Interface
    VLANAssigned --> InterfaceConfigured: Configure Interface
    
    VLANCreated --> VLANUpdated: Update VLAN
    VLANUpdated --> VLANCreated: Save Changes
    
    VLANCreated --> VLANDeleted: Delete VLAN
    VLANDeleted --> NoVLAN: Confirm Delete
    
    InterfaceConfigured --> Isolated: Security Threat
    Isolated --> InterfaceConfigured: Restore Interface
    
    state VLANCreated {
        [*] --> Pending
        Pending --> Applied: Config Pushed to Device
        Applied --> Verified: Verification OK
    }
    
    state Isolated {
        [*] --> QuarantineVLAN
        QuarantineVLAN --> LogEvent
    }
```

## 10. CI/CD Pipeline (Futuro)

```mermaid
graph LR
    A[Git Push] --> B{Branch?}
    B -->|develop| C[Run Tests]
    B -->|main| C
    B -->|feature/*| C
    
    C --> D{Tests Pass?}
    D -->|Yes| E[Code Quality Check]
    D -->|No| F[Notify Developer]
    
    E --> G{Quality OK?}
    G -->|Yes| H[Security Scan]
    G -->|No| F
    
    H --> I{Vulnerabilities?}
    I -->|No| J{Branch?}
    I -->|Yes| F
    
    J -->|develop| K[Deploy to Staging]
    J -->|main| L[Deploy to Production]
    J -->|feature/*| M[Build Only]
    
    K --> N[Run Integration Tests]
    L --> O[Health Check]
    
    N --> P{Tests Pass?}
    P -->|Yes| Q[Notify Team]
    P -->|No| F
    
    O --> R{Healthy?}
    R -->|Yes| Q
    R -->|No| S[Rollback]
    S --> F
    
    style C fill:#e1f5ff
    style E fill:#fff4e1
    style H fill:#ffe1e1
    style K fill:#e1ffe1
    style L fill:#e1ffe1
```

---

## Come Visualizzare Questi Diagrammi

### Su GitHub
I diagrammi Mermaid vengono renderizzati automaticamente quando visualizzi questo file su GitHub.

### Su VS Code
Installare l'estensione "Markdown Preview Mermaid Support":
1. Apri VS Code
2. Vai su Extensions (Ctrl+Shift+X)
3. Cerca "Markdown Preview Mermaid Support"
4. Installa e ricarica
5. Apri questo file e premi Ctrl+Shift+V per preview

### Convertire in Immagini
Usa Mermaid Live Editor:
1. Vai su https://mermaid.live
2. Copia/incolla il codice del diagramma
3. Esporta come PNG/SVG

### In Documentazione Sphinx
Aggiungi estensione `sphinxcontrib-mermaid`:
```bash
pip install sphinxcontrib-mermaid
```

Nel `conf.py`:
```python
extensions = ['sphinxcontrib.mermaid']
```

---

**Data**: Ottobre 2025  
**Progetto**: OVS Network Management System  
**Formato**: Mermaid.js Diagrams
