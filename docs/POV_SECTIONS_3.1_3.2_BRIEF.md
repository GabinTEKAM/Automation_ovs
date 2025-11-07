# Sezioni 3.1 e 3.2 - Versione Sintetica per Presentazione POV

## 3.1 DELIVERABLE DOCUMENTALI

### Documentazione del Codice

Trattandosi di un progetto **Python/Django** per network automation e security (non Java), la documentazione segue le best practice Python:

**Formato utilizzato**: **Python Docstrings (PEP 257)** invece di Javadoc

**Tool di generazione**: **Sphinx** - equivalente Python di Javadoc per generare documentazione HTML da docstrings

**Esempio dalla codebase** (`Devices/models.py`):
```python
class Apparato(models.Model):
    """Represents a network device in the system.
    
    Fields:
        device_name: Name of the device
        ip_address: Management IP address
        device_type: Netmiko device type (cisco_ios, etc.)
        protocol: SSH or OpenFlow
        ssh_password: Encrypted with Fernet
        
    Methods:
        clean(): Validates required fields
        save(): Encrypts passwords before saving
        with_configuration_state(): Returns annotated queryset
    """
```

### Elenco Documenti Prodotti

| Documento | Posizione | Tipo | Scopo |
|-----------|-----------|------|-------|
| **Documentazione API** | `/docs/api/` (generata) | HTML (Sphinx) | Docs auto-generata da docstrings |
| **Architettura Sistema** | `/docs/ARCHITECTURE.md` | Markdown | Diagrammi architettura, flussi, deployment |
| **Schema Database** | `/docs/DATABASE_SCHEMA.md` | Markdown+SQL | Modelli, relazioni, query |
| **Guida Installazione** | `/README.md` | Markdown | Setup, configurazione, utilizzo |
| **Template di Rete** | `/Devices/devices_templates/` | Jinja2 | Configurazioni Cisco IOS |
| **Security Guide** | `/docs/SECURITY.md` | Markdown | Crittografia, best practice |
| **Manuale Utente** | `/docs/USER_MANUAL.md` | Markdown | Guida interfaccia web |

**Accesso documentazione**:
- Repository: `/docs/` folder
- Web: `https://ovs-project.readthedocs.io` (hosting online)
- Generazione locale: `sphinx-apidoc -o docs/source/ . && cd docs && make html`

---

## 3.2 DELIVERABLE SOFTWARE

### Organizzazione Repository

**URL Repository**: [GitHub/GitLab URL]

**Struttura principale**:
```
OVS_Project/
├── OVS_Project/          # Django project configuration
│   ├── settings.py       # Configurazione globale
│   └── urls.py          # URL routing
│
├── Devices/             # App principale - Network Management
│   ├── models.py        # Modelli: Apparato, VLAN, Interfacce
│   ├── device_operation.py      # CRUD dispositivi
│   ├── vlan_operation.py        # Gestione VLAN
│   ├── interface_operation.py   # Config interfacce
│   ├── interface_isolation.py   # Isolamento sicurezza
│   ├── Devices_connect.py       # SSH connectivity (Netmiko)
│   ├── openflow_vlan_management.py  # SDN/OpenFlow
│   └── devices_templates/       # Template Jinja2 Cisco
│
├── users/               # Autenticazione e autorizzazione
│
├── static/              # Frontend assets (CSS, JS)
├── templates/           # Template HTML Django
└── docs/               # Documentazione completa
```

### Moduli Software e Interazioni

#### Schema Architettura a Livelli

```
┌──────────────────────────────────┐
│   WEB INTERFACE (Bootstrap 5)    │
│   JavaScript + AJAX              │
└────────────┬─────────────────────┘
             ▼
┌──────────────────────────────────┐
│   DJANGO VIEWS                   │
│   (URL routing, Form validation) │
└────────────┬─────────────────────┘
             ▼
┌──────────────────────────────────────────────────┐
│   BUSINESS LOGIC LAYER                           │
│   ┌────────────────┐  ┌──────────────────┐      │
│   │Device Operation│  │  VLAN Operation  │      │
│   │Interface Op.   │  │  Isolation Logic │      │
│   └────────────────┘  └──────────────────┘      │
└────────────┬─────────────────────────────────────┘
             ▼
┌──────────────────────────────────────────────────┐
│   NETWORK PROVISIONING LAYER                     │
│   ┌───────────────┐      ┌──────────────────┐   │
│   │ SSH (Netmiko) │      │ OpenFlow (SDN)   │   │
│   │ + Jinja2      │      │ + Flow Rules     │   │
│   └───────┬───────┘      └────────┬─────────┘   │
└───────────┼──────────────────────┼──────────────┘
            ▼                      ▼
   [Cisco IOS Switches]    [OpenFlow Switches]
```

#### Interazione Moduli - Esempio Flusso "Crea VLAN"

1. **User** → Clicca "Aggiungi VLAN" (Web UI)
2. **Django View** → Riceve richiesta POST
3. **vlan_operation.py** → Valida dati, crea record DB
4. **Determina protocollo** dispositivo (SSH o OpenFlow)
   - Se **SSH**: 
     - `Devices_connect.py` → Connessione SSH
     - Template `create_vlan.j2` → Genera comandi Cisco
     - Esegue comandi su switch
   - Se **OpenFlow**:
     - `openflow_vlan_management.py` → Crea flow rules
     - Invia a controller OpenFlow
5. **Response** → Conferma successo/errore
6. **Frontend** → Mostra notifica toast + ricarica lista

### Stack Tecnologico

**Backend**:
- Django 5.2.1 - Web framework
- Netmiko 4.5.0 - SSH automation multi-vendor
- Cryptography 44.0.2 - Fernet encryption per password
- Jinja2 3.1.6 - Template engine per configurazioni
- PostgreSQL/SQLite - Database

**Frontend**:
- Bootstrap 5 - UI framework responsive
- JavaScript Vanilla - AJAX, DOM manipulation
- Font Awesome - Icons

**Network**:
- SSH protocol (Cisco, Arista, Juniper, ecc.)
- OpenFlow protocol (SDN switches)

**Security**:
- Fernet symmetric encryption (password SSH)
- Django authentication system
- CSRF protection, XSS prevention

### Provisioning Layer - Dettaglio

#### 1. SSH-based (Dispositivi Tradizionali)

**Tecnologie**: Netmiko + Jinja2 Templates

**Workflow**:
```python
# Esempio da vlan_operation.py
def create_vlan(device, vlan_number, description):
    # 1. Carica template Jinja2
    template = env.get_template('cisco_ios/create_vlan.j2')
    commands = template.render(
        vlan_number=vlan_number,
        vlan_description=description
    )
    
    # 2. Connessione SSH
    connection = ssh_connect(device)
    
    # 3. Esegui comandi
    output = connection.send_config_set(commands.split('\n'))
    
    # 4. Salva su DB
    VLAN.objects.create(apparato=device, ...)
```

**Template esempio** (`create_vlan.j2`):
```jinja2
configure terminal
vlan {{ vlan_number }}
name {{ vlan_description }}
end
write memory
```

#### 2. OpenFlow-based (SDN)

**Tecnologie**: OpenFlow protocol + Flow utilities

**Workflow**:
```python
def create_openflow_vlan(device, vlan_id):
    # 1. Crea flow rules per VLAN tagging
    flows = create_vlan_flows(vlan_id)
    
    # 2. Invia a OpenFlow controller
    install_flows(device.datapath_id, flows)
    
    # 3. Salva su DB
    VLAN.objects.create(...)
```

### Integrazione SIEM/SOAR

**Architettura predisposta per**:
- **n8n** (SOAR automation platform)
- **SIEM** (Splunk, ELK Stack)

**Webhook endpoints** (future):
- `/api/webhook/isolation-event/` - Evento isolamento interfaccia
- `/api/webhook/device-change/` - Cambio configurazione
- `/api/webhook/vlan-modified/` - Modifica VLAN

**Payload esempio**:
```json
{
  "event_type": "interface_isolated",
  "timestamp": "2025-10-16T14:30:00Z",
  "device": {"name": "Switch-01", "ip": "192.168.1.10"},
  "interface": "GigabitEthernet0/5",
  "reason": "Security threat detected",
  "quarantine_vlan": 999
}
```

**Workflow n8n esempio**:
```
OVS Event → Log to SIEM → Create Ticket → Send Alert (Slack/Email)
```

### Accesso alle Risorse

**Repository Git**:
- Clone: `git clone [URL]`
- Branch: `main` (production), `develop` (development)

**Setup locale**:
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r req.txt
python manage.py migrate
python manage.py runserver
```

**Ambiente Production**:
- URL: `https://ovs-mgmt.example.com`
- Deploy: Gunicorn + Nginx + PostgreSQL
- Documentazione: `https://ovs-project.readthedocs.io`

### Riepilogo Deliverable Software

| Componente | Tipo | Descrizione |
|------------|------|-------------|
| **OVS_Project/** | Django Config | Settings, URL routing, WSGI |
| **Devices/** | Django App | Network management (VLAN, interfaces, isolation) |
| **users/** | Django App | Authentication & authorization |
| **devices_templates/** | Jinja2 | Cisco IOS configuration templates |
| **static/** | CSS/JS | Frontend assets (Bootstrap, JS) |
| **Database** | SQLite/PostgreSQL | Encrypted credentials, config data |
| **req.txt** | Python deps | All dependencies |
| **docs/** | Markdown | Complete documentation |

---

## Schema Riassuntivo Moduli (Diagramma)

```
┌─────────────────────────────────────────────────┐
│               DJANGO APPLICATION                 │
│                                                  │
│  ┌─────────┐        ┌──────────────────────┐   │
│  │ users/  │───────►│  OVS_Project/        │   │
│  │ (Auth)  │ perms  │  (Config, Routing)   │   │
│  └─────────┘        └──────────┬───────────┘   │
│                                 │               │
│                                 ▼               │
│                        ┌──────────────┐         │
│                        │   Devices/   │         │
│                        │              │         │
│                        │ • models     │         │
│                        │ • device_op  │         │
│                        │ • vlan_op    │         │
│                        │ • interface  │         │
│                        │ • isolation  │         │
│                        │ • openflow   │         │
│                        │ • templates  │         │
│                        └──────┬───────┘         │
└───────────────────────────────┼─────────────────┘
                                │
                    ┌───────────┼──────────┐
                    ▼                      ▼
            ┌──────────────┐      ┌──────────────┐
            │ SSH/Netmiko  │      │  OpenFlow    │
            │ (Traditional)│      │  (SDN)       │
            └──────┬───────┘      └──────┬───────┘
                   ▼                     ▼
           [Network Devices]     [OpenFlow Switches]
```

---

## Punti Chiave da Evidenziare nella Presentazione

### Per Sezione 3.1:
✅ **Non Javadoc ma Python Docstrings** (standard Python)  
✅ **Sphinx come tool di generazione** (equivalente Javadoc)  
✅ **7 tipologie di documenti** prodotti  
✅ **Documentazione online** su ReadTheDocs  

### Per Sezione 3.2:
✅ **3 package principali** ben organizzati  
✅ **Architettura a livelli** chiara e scalabile  
✅ **Dual provisioning** (SSH tradizionale + OpenFlow SDN)  
✅ **Template-based configuration** (Jinja2)  
✅ **Crittografia credenziali** (Fernet)  
✅ **Integrazione SIEM/SOAR** predisposta (n8n)  
✅ **Repository Git** con branching strategy  

---

**Versione**: Sintetica per Presentazione  
**Data**: Ottobre 2025  
**Progetto**: OVS Network Management System POV
