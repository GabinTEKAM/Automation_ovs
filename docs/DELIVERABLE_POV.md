# Documentazione Deliverable POV - OVS Network Management System

## 3.1 Deliverable Documentali

### Introduzione
Questa sezione descrive tutta la documentazione prodotta durante la fase di prototipo del progetto OVS Network Management System, un sistema di gestione e automazione di dispositivi di rete con particolare focus sulla sicurezza e sull'isolamento di interfacce in caso di minacce.

### 3.1.1 Documentazione del Codice

Essendo un progetto network e security basato su Python/Django (non Java), la documentazione del codice segue le best practice Python utilizzando **docstrings** invece di Javadoc.

#### Tipo di Documentazione: Python Docstrings (PEP 257)

**Posizione**: Integrata direttamente nel codice sorgente

**Esempi:**

```python
# File: Devices/models.py
class Apparato(models.Model):
    """Represents a network device ("Apparato") in the system.
    
    Fields:
        device_name (CharField): Name of the device.
        ip_address (GenericIPAddressField): IP address of the device.
        device_type (CharField): Type of device, chosen from CLASS_MAPPER keys.
        device_layer (CharField): Device layer, either 'L2' or 'L3'.
        protocol (CharField): Communication protocol, either 'SSH' or 'OpenFlow'.
        ssh_username (CharField): SSH username for device access.
        ssh_password (BinaryField): Encrypted SSH password.
        enable_password (BinaryField): Encrypted enable password.
    
    Properties:
        decrypted_ssh_password (str): Returns the decrypted SSH password.
        config_complete (bool): Indicates if device configuration is complete.
    
    Methods:
        clean(): Validates required fields based on protocol.
        save(): Encrypts plaintext passwords before saving.
        with_configuration_state(): Returns queryset with configuration state.
    
    Configuration States:
        - "Interfacce Apparato non rilevate": No interfaces discovered
        - "Non Configurato": Not configured (< 2 VLANs or no VLAN assignment)
        - "Parzialmente configurato": Partial configuration
        - "Configurato": Fully configured
    """
```

#### Tool di Generazione Documentazione

**Sphinx** è il tool raccomandato per generare documentazione HTML da Python docstrings.

**Posizione documentazione auto-generata**: 
- Repository: `/docs/` 
- Web hosting: ReadTheDocs.org o GitHub Pages
- URL esempio: `https://ovs-network-mgmt.readthedocs.io`

**Comando per generare documentazione:**
```bash
cd docs/
sphinx-apidoc -o source/ ../
make html
```

### 3.1.2 Documentazione Architetturale

#### File: `ARCHITECTURE.md`

**Posizione**: `/docs/ARCHITECTURE.md`

**Contenuto**:
- Diagrammi architetturali a livelli (Presentation, Application, Business Logic, Data)
- Diagramma interazione tra moduli
- Flussi di lavoro (workflow) per operazioni principali
- Diagramma di sicurezza
- Diagramma deployment

**Formato**: Markdown con diagrammi ASCII-art

**Utilità**: Fornisce una visione d'insieme dell'architettura del sistema per sviluppatori e architetti.

### 3.1.3 Documentazione Database

#### Schema del Database

**Posizione**: `/docs/database_schema.md`

**Contenuto**:
- Modello ER (Entity-Relationship) del database
- Descrizione dettagliata di ogni tabella/modello Django:
  - **Apparato**: Dispositivi di rete (switch, router)
  - **VLAN**: Virtual LANs configurate sui dispositivi
  - **Interfacce**: Porte fisiche/logiche dei dispositivi
  - **User**: Utenti del sistema
  - **IsolationHistory**: Storico isolamenti di sicurezza

**Formato**: Markdown + SQL schema

**Esempio estratto**:
```sql
-- Modello Apparato (Simplified)
CREATE TABLE devices_apparato (
    id INTEGER PRIMARY KEY,
    device_name VARCHAR(100) NOT NULL,
    ip_address VARCHAR(39) NOT NULL,
    device_type VARCHAR(50),
    protocol VARCHAR(20),
    ssh_password BLOB,  -- Encrypted with Fernet
    enable_password BLOB,
    is_deleted BOOLEAN DEFAULT 0
);

-- Modello VLAN
CREATE TABLE devices_vlan (
    id INTEGER PRIMARY KEY,
    vlan_number INTEGER NOT NULL,
    vlan_description VARCHAR(255),
    apparato_id INTEGER,
    created_at DATETIME,
    FOREIGN KEY (apparato_id) REFERENCES devices_apparato(id)
);
```

### 3.1.4 Documentazione Template di Rete

#### Jinja2 Templates per Configurazioni Cisco

**Posizione**: `/Devices/devices_templates/cisco_ios/`

**File disponibili**:
- `create_vlan.j2` - Template per creazione VLAN
- `delete_vlan.j2` - Template per eliminazione VLAN
- `assign_vlan_access.j2` - Assegnazione VLAN in modalità access
- `assign_vlan_trunk.j2` - Assegnazione VLAN in modalità trunk
- `interface_config.j2` - Configurazione interfacce generica
- `discovery.j2` - Comandi per discovery dispositivo

**Esempio template** (`create_vlan.j2`):
```jinja2
configure terminal
vlan {{ vlan_number }}
name {{ vlan_description }}
end
write memory
```

**Documentazione**: Ogni template è documentato con commenti che spiegano i parametri richiesti.

### 3.1.5 Documentazione API (Future)

**Posizione**: `/docs/api/` (quando implementata con Django REST Framework)

**Formato**: OpenAPI/Swagger specification

**Endpoint previsti**:
- `/api/devices/` - CRUD dispositivi
- `/api/vlans/` - CRUD VLANs
- `/api/interfaces/` - CRUD interfacce
- `/api/isolation/` - Gestione isolamenti

### 3.1.6 Guida Installazione e Setup

#### File: `README.md`

**Posizione**: Root del repository `/README.md`

**Contenuto**:
- Descrizione progetto e caratteristiche
- Requisiti di sistema
- Procedura di installazione passo-passo
- Configurazione variabili d'ambiente (.env)
- Comandi per avvio applicazione
- Esempi d'uso
- Troubleshooting comune
- Roadmap e changelog

**Target audience**: Sviluppatori, DevOps, system administrators

### 3.1.7 Documentazione di Sicurezza

#### File: `SECURITY.md`

**Posizione**: `/docs/SECURITY.md`

**Contenuto**:
- Meccanismo di crittografia credenziali (Fernet)
- Gestione chiavi di crittografia
- Best practice per deployment sicuro
- Procedura per rotazione password
- Politiche di accesso e autenticazione
- Audit logging per operazioni critiche

**Esempio estratto**:
```markdown
## Crittografia Password SSH

Il sistema utilizza crittografia simmetrica Fernet (parte di cryptography library)
per proteggere le password SSH salvate nel database.

### Generazione chiave Fernet:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

### Storage sicuro:
- Chiave salvata in variabile d'ambiente (FERNET_SECRET_KEY)
- Mai committare chiavi nel repository Git
- Utilizzo di .env file (escluso da Git con .gitignore)
```

### 3.1.8 Manuale Utente

#### File: `USER_MANUAL.md`

**Posizione**: `/docs/USER_MANUAL.md`

**Contenuto**:
- Guida interfaccia web
- Procedura registrazione dispositivi
- Gestione VLAN step-by-step con screenshot
- Configurazione interfacce
- Utilizzo funzionalità di isolamento
- FAQ

**Formato**: Markdown con screenshot embedded

### 3.1.9 Tabella Riepilogativa Documenti

| Documento | Posizione | Formato | Descrizione |
|-----------|-----------|---------|-------------|
| **README.md** | `/README.md` | Markdown | Guida installazione e panoramica progetto |
| **ARCHITECTURE.md** | `/docs/ARCHITECTURE.md` | Markdown | Diagrammi architetturali e flussi |
| **API Documentation** | `/docs/api/` (auto-generated) | HTML/Sphinx | Documentazione API Python (docstrings) |
| **Database Schema** | `/docs/database_schema.md` | Markdown + SQL | Schema DB e modelli Django |
| **Security Guide** | `/docs/SECURITY.md` | Markdown | Best practice sicurezza |
| **User Manual** | `/docs/USER_MANUAL.md` | Markdown | Guida utente interfaccia web |
| **Template Docs** | `/Devices/devices_templates/` | Jinja2 + Comments | Template configurazioni Cisco |
| **Changelog** | `/CHANGELOG.md` | Markdown | Storia versioni e modifiche |
| **Contributing Guide** | `/CONTRIBUTING.md` | Markdown | Linee guida per contributors |

---

## 3.2 Deliverable Software

### Introduzione
Questa sezione descrive l'organizzazione del codice sorgente, la struttura dei moduli software e le loro interazioni nel contesto del progetto OVS Network Management System.

### 3.2.1 Organizzazione Repository Git

#### Struttura Repository

**URL Repository**: [Inserire URL GitHub/GitLab]

**Branching Strategy**:
- `main` - Branch principale (codice stabile/production-ready)
- `develop` - Branch di sviluppo (integrazione features)
- `feature/*` - Branch per nuove funzionalità
- `hotfix/*` - Branch per fix urgenti
- `release/*` - Branch per preparazione release

**Struttura Directory Root**:
```
OVS_Project/
├── .git/                    # Git version control
├── .env                     # Environment variables (NON versionato)
├── .gitignore              # File esclusi da Git
├── manage.py               # Django CLI management
├── req.txt                 # Python dependencies
├── db.sqlite3              # Database (NON versionato in prod)
├── README.md               # Documentazione principale
├── CHANGELOG.md            # Storia modifiche
│
├── OVS_Project/            # Django project configuration
├── Devices/                # App principale - Gestione dispositivi
├── users/                  # App - Gestione utenti
├── static/                 # Asset statici (CSS, JS, images)
├── templates/              # Template HTML globali
├── docs/                   # Documentazione progetto
└── removed-assets/         # Asset obsoleti (pulizia futura)
```

### 3.2.2 Descrizione Package Principali

#### Package 1: `OVS_Project/` (Django Project Configuration)

**Tipo**: Package di configurazione Django

**Responsabilità**:
- Configurazione generale del progetto
- URL routing principale
- Settings (database, security, installed apps)
- WSGI/ASGI deployment configuration

**File principali**:
- `settings.py` - Configurazione Django (database, middleware, apps)
- `urls.py` - URL routing di primo livello
- `wsgi.py` - Entry point per deployment WSGI
- `asgi.py` - Entry point per deployment ASGI (async)

**Dipendenze**: Django 5.2.1

---

#### Package 2: `Devices/` (Network Device Management)

**Tipo**: Django App - Modulo principale del sistema

**Responsabilità**:
- Gestione completa del ciclo di vita dei dispositivi di rete
- Automazione configurazione VLAN
- Gestione interfacce di rete
- Isolamento di sicurezza
- Supporto OpenFlow per SDN

**Sub-moduli**:

##### 2.1 Data Layer (`models.py`)

**Modelli Django**:
- `Apparato` - Rappresenta dispositivi di rete
- `VLAN` - Virtual LANs
- `Interfacce` - Porte/interfacce dei dispositivi
- `IsolationHistory` - Storico isolamenti

**Features**:
- Crittografia automatica password (Fernet)
- Validazione dati
- Query annotate per stato configurazione

##### 2.2 Business Logic Layer

**File**: `device_operation.py`
- Funzioni: `register_device()`, `update_device()`, `delete_device()`, `device_discovery()`
- Interazioni: Connessione SSH, validazione input, salvataggio DB

**File**: `vlan_operation.py`
- Funzioni: `create_vlan()`, `update_vlan()`, `delete_vlan()`, `list_vlans()`
- Interazioni: Template engine, device connection, DB operations

**File**: `interface_operation.py`
- Funzioni: `configure_interface()`, `assign_vlan_access()`, `assign_vlan_trunk()`
- Interazioni: Device connection, VLAN validation

**File**: `interface_isolation.py`
- Funzioni: `isolate_interface()`, `restore_interface()`, `get_isolation_history()`
- Interazioni: Security logic, VLAN reassignment, logging

**File**: `openflow_vlan_management.py`
- Funzioni: `create_openflow_vlan()`, `install_flow_rules()`
- Interazioni: OpenFlow controller API, flow utilities

**File**: `configfile_operation.py`
- Funzioni: `upload_config()`, `parse_config()`, `backup_config()`
- Interazioni: TextFSM parsing, file storage

##### 2.3 Network Provisioning Layer

**File**: `Devices_connect.py`
- Tecnologia: Netmiko 4.5.0
- Funzioni: `ssh_connect()`, `send_commands()`, `disconnect()`
- Protocolli: SSH
- Vendor support: Cisco IOS, potential others

**File**: `flows_utils.py`
- Funzioni: Utility per creazione OpenFlow flows
- Match/Action helpers

**File**: `threadflow.py`
- Funzioni: Threading per operazioni lunghe
- Async task management

##### 2.4 Template Engine

**Directory**: `devices_templates/cisco_ios/`

**Template Jinja2**:
- `create_vlan.j2`
- `delete_vlan.j2`
- `assign_vlan_access.j2`
- `assign_vlan_trunk.j2`
- `interface_config.j2`

**Rendering**: Jinja2 3.1.6

##### 2.5 Presentation Layer

**Directory**: `templates/Devices/`

**Template HTML**:
- `device_list.html` - Lista dispositivi
- `device_registration.html` - Form registrazione
- `vlan_list.html` - Gestione VLAN
- `interfaces_manager.html` - Configurazione interfacce
- `interfaces_isolated.html` - Dashboard isolamento

**Directory**: `static/devices/`

**Asset JavaScript**:
- `interfaces.js` - Logica gestione interfacce
- `interfaces_isolated.js` - Logica isolamento

**CSS**:
- `interfaces.css` - Styling

---

#### Package 3: `users/` (User Management)

**Tipo**: Django App

**Responsabilità**:
- Autenticazione utenti
- Registrazione nuovi utenti
- Gestione profili
- Password management

**File principali**:
- `models.py` - Estensione User model Django
- `views.py` - Login, logout, register, profile
- `forms.py` - Form autenticazione
- `registration.py` - Logica registrazione

**Template**:
- `login.html`
- `register.html`
- `profile.html`
- `password_change.html`

---

### 3.2.3 Schema Interazione Moduli

#### Diagramma Flusso Operativo

```
┌─────────────────────────────────────────────────────────────┐
│                    DJANGO APPLICATION                        │
│                                                              │
│  ┌────────────┐         ┌──────────────┐                   │
│  │   users/   │◄───────►│ OVS_Project/ │                   │
│  │            │  auth   │  (settings)  │                   │
│  └────────────┘         └──────┬───────┘                   │
│       │                        │                            │
│       │                        ▼                            │
│       │                 ┌──────────────┐                   │
│       └────────────────►│   Devices/   │                   │
│         permissions     │              │                   │
│                         └──────┬───────┘                   │
└────────────────────────────────┼────────────────────────────┘
                                 │
                    ┌────────────┼────────────┐
                    │            │            │
                    ▼            ▼            ▼
            ┌──────────┐  ┌──────────┐  ┌──────────┐
            │  Models  │  │ Business │  │ Network  │
            │   (DB)   │  │  Logic   │  │Provision │
            └──────────┘  └────┬─────┘  └────┬─────┘
                               │             │
                               ▼             ▼
                        ┌─────────────────────────┐
                        │   Network Devices       │
                        │ (Cisco, OpenFlow, etc.) │
                        └─────────────────────────┘
```

#### Matrice Dipendenze tra Moduli

| Modulo Chiamante | Modulo Chiamato | Tipo Interazione | Scopo |
|------------------|-----------------|------------------|-------|
| `views.py` | `device_operation.py` | Function call | CRUD dispositivi |
| `views.py` | `vlan_operation.py` | Function call | Gestione VLAN |
| `views.py` | `interface_operation.py` | Function call | Config interfacce |
| `vlan_operation.py` | `Devices_connect.py` | Function call | Connessione SSH |
| `vlan_operation.py` | `openflow_vlan_management.py` | Function call | OpenFlow ops |
| `Devices_connect.py` | `devices_templates/` | Template render | Config generation |
| `interface_isolation.py` | `interface_operation.py` | Function call | VLAN reassignment |
| `device_operation.py` | `models.py` | ORM queries | DB operations |
| All modules | `settings.py` | Import | Configuration |

### 3.2.4 Stack Tecnologico Dettagliato

#### Backend Framework
- **Django 5.2.1**: Web framework principale
- **Django ORM**: Database abstraction
- **Django Templates**: HTML rendering

#### Network Automation
- **Netmiko 4.5.0**: Multi-vendor SSH library
- **Paramiko 3.5.1**: Low-level SSH implementation
- **TextFSM 1.1.3**: Config parsing
- **NTC Templates 7.8.0**: Pre-built parsing templates

#### Template Engine
- **Jinja2 3.1.6**: Network config templates

#### Security
- **Cryptography 44.0.2**: Fernet encryption
- **python-decouple 3.8**: Environment variable management
- **Django Auth**: Built-in authentication

#### Database
- **SQLite**: Development
- **PostgreSQL 2.9.10** (psycopg2): Production-ready

#### Frontend
- **Bootstrap 5**: UI framework
- **JavaScript (Vanilla)**: Client-side logic
- **Font Awesome 6.4.0**: Icons
- **Fetch API**: AJAX requests

### 3.2.5 Provisioning Layer - Dettaglio Tecnico

#### Gestione Dispositivi Tradizionali (SSH)

**Workflow**:
1. User richiede operazione (es. crea VLAN)
2. Django view chiama `vlan_operation.create_vlan()`
3. Function determina tipo dispositivo
4. Carica template Jinja2 appropriato (`create_vlan.j2`)
5. Renderizza template con parametri (vlan_id, description)
6. `Devices_connect.py` stabilisce connessione SSH
7. Invia comandi al dispositivo
8. Riceve output e verifica successo
9. Aggiorna database con stato
10. Ritorna response a view

**Codice esempio**:
```python
# vlan_operation.py (simplified)
def create_vlan(device_id, vlan_number, description):
    device = Apparato.objects.get(id=device_id)
    
    if device.protocol == 'SSH':
        # Load Jinja2 template
        template = env.get_template('cisco_ios/create_vlan.j2')
        commands = template.render(
            vlan_number=vlan_number,
            vlan_description=description
        )
        
        # Connect and execute
        connection = ssh_connect(device)
        output = connection.send_config_set(commands.split('\n'))
        connection.disconnect()
        
        # Save to DB
        VLAN.objects.create(
            apparato=device,
            vlan_number=vlan_number,
            vlan_description=description
        )
```

#### Gestione Dispositivi SDN (OpenFlow)

**Workflow**:
1. User richiede operazione
2. `openflow_vlan_management.py` crea flow rules
3. Comunica con OpenFlow controller
4. Installa flows su switch
5. Aggiorna database

### 3.2.6 Integrazione SIEM/SOAR (Future Development)

#### Piano di Integrazione

**Tool target**: n8n (SOAR/automation platform)

**Webhook endpoints** (da implementare):
- `/api/webhook/device-change/` - Notifica cambio configurazione
- `/api/webhook/isolation-event/` - Evento isolamento interfaccia
- `/api/webhook/vlan-modified/` - Modifica VLAN

**Workflow n8n example**:
```
Trigger: OVS isolation event
  ↓
Action 1: Log to SIEM (Splunk/ELK)
  ↓
Action 2: Create ticket (ServiceNow)
  ↓
Action 3: Send alert (Slack/Email)
  ↓
Action 4: Update CMDB
```

**Event payload example**:
```json
{
  "event_type": "interface_isolated",
  "timestamp": "2025-10-16T14:30:00Z",
  "device": {
    "name": "Switch-Core-01",
    "ip": "192.168.1.10"
  },
  "interface": "GigabitEthernet0/5",
  "reason": "Security threat detected",
  "isolated_by": "admin",
  "quarantine_vlan": 999
}
```

### 3.2.7 Deploy e Accesso alle Risorse

#### Repository Git

**Hosting**: GitHub / GitLab  
**URL**: `https://github.com/[organization]/OVS_Project`  
**Access**: Private repository (credenziali fornite al team)

**Clone**:
```bash
git clone https://github.com/[organization]/OVS_Project.git
cd OVS_Project
```

#### Ambiente di Sviluppo

**Setup locale**:
```bash
# Creare virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac

# Installare dipendenze
pip install -r req.txt

# Setup database
python manage.py migrate

# Creare superuser
python manage.py createsuperuser

# Avviare server dev
python manage.py runserver
```

**Accesso**: `http://127.0.0.1:8000`

#### Ambiente di Staging/Production

**Server**: [Specificare server/cloud provider]  
**URL**: `https://ovs-mgmt.example.com`  
**Deployment**: Gunicorn + Nginx  
**Database**: PostgreSQL  

**Accesso SSH server**:
```bash
ssh deploy@server-ip
cd /var/www/OVS_Project
```

#### Continuous Integration/Deployment (Future)

**Pipeline CI/CD** (GitHub Actions / GitLab CI):
1. Trigger on push to `develop` or `main`
2. Run tests (`python manage.py test`)
3. Code quality checks (flake8, pylint)
4. Security scan (bandit)
5. Build Docker image (optional)
6. Deploy to staging/production

### 3.2.8 Dipendenze Esterne

#### Python Packages

Vedere file `req.txt` per lista completa. Principali:

```
Django==5.2.1           # Web framework
netmiko==4.5.0          # Network automation
cryptography==44.0.2    # Encryption
Jinja2==3.1.6          # Templating
psycopg2==2.9.10       # PostgreSQL adapter
```

#### Servizi Esterni (Opzionali)

- **PostgreSQL Database**: Per production
- **Redis**: Per caching e Celery tasks (future)
- **OpenFlow Controller**: Per SDN integration (es. ONOS, OpenDaylight)
- **SIEM**: Splunk, ELK Stack (integrazione futura)
- **n8n**: SOAR platform (integrazione futura)

### 3.2.9 Testing e Quality Assurance

#### Test Suite

**Location**: `*/tests.py` in ogni app

**Esecuzione**:
```bash
# Tutti i test
python manage.py test

# Test specifici
python manage.py test Devices.tests.DeviceOperationTests
```

**Coverage**:
```bash
pip install coverage
coverage run --source='.' manage.py test
coverage report
coverage html  # Genera report HTML
```

#### Linting e Code Quality

```bash
# PEP 8 compliance
flake8 .

# Code analysis
pylint Devices/ users/

# Security checks
bandit -r Devices/ users/
```

### 3.2.10 Tabella Riepilogativa Software Deliverable

| Componente | Tipo | Posizione | Descrizione |
|------------|------|-----------|-------------|
| **Django Project** | Framework config | `/OVS_Project/` | Configurazione principale |
| **Devices App** | Django App | `/Devices/` | Gestione dispositivi e reti |
| **Users App** | Django App | `/users/` | Autenticazione utenti |
| **Network Templates** | Jinja2 | `/Devices/devices_templates/` | Config templates Cisco |
| **Database** | SQLite/PostgreSQL | `/db.sqlite3` (dev) | Data persistence |
| **Static Assets** | CSS/JS | `/static/` | Frontend resources |
| **Dependencies** | Python packages | `/req.txt` | Package requirements |
| **Tests** | Python unittest | `*/tests.py` | Test suite |
| **Documentation** | Markdown | `/docs/` | Documentazione tecnica |

---

## 3.3 Conclusioni

### Riepilogo Deliverable

Il progetto OVS Network Management System fornisce:

**Documentali**:
- Documentazione codice completa (Python docstrings)
- Architettura dettagliata con diagrammi
- Guide installazione e deployment
- Manuale utente e API docs
- Documentazione sicurezza

**Software**:
- Applicazione Django modulare e manutenibile
- 3 package principali (OVS_Project, Devices, users)
- Sistema di provisioning multi-protocollo (SSH, OpenFlow)
- Template-based configuration management
- Security features (encryption, isolation)
- Fondamenta per integrazione SIEM/SOAR

### Estensibilità

Il sistema è progettato per:
- Supportare nuovi vendor (Juniper, Aruba, HP, etc.)
- Integrarsi con sistemi SIEM/SOAR via API/webhooks
- Scalare a gestione multi-tenant
- Evolvere verso architettura microservizi
- Implementare CI/CD completo

---

**Data**: Ottobre 2025  
**Versione**: 1.0 (Prototipo POV)  
**Autore**: [Nome Team/Sviluppatore]  
**Contatto**: [Email]
