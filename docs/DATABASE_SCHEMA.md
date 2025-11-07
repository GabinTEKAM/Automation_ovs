# Database Schema - OVS Network Management System

## Panoramica

Il database del sistema OVS Network Management utilizza Django ORM per l'astrazione del database, supportando sia SQLite (development) che PostgreSQL (production).

## Modelli Principali

### 1. Apparato (Network Device)

**Tabella**: `devices_apparato`

Rappresenta un dispositivo di rete gestito dal sistema.

```sql
CREATE TABLE devices_apparato (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_name VARCHAR(100) NOT NULL,
    ip_address VARCHAR(39) NOT NULL,
    device_type VARCHAR(50),                    -- Can be blank, choices from CLASS_MAPPER (no _telnet, _ssh suffixes)
    device_layer VARCHAR(2) DEFAULT 'L2' CHECK (device_layer IN ('L2', 'L3')),
    protocol VARCHAR(20) NOT NULL CHECK (protocol IN ('SSH', 'OpenFlow')),
    datapath_id VARCHAR(100) NULL,              -- OpenFlow datapath identifier
    ssh_username VARCHAR(100) NULL,             -- Can be null/blank
    ssh_password BLOB NULL,                     -- Encrypted with Fernet, can be null/blank
    enable_password BLOB NULL,                  -- Encrypted with Fernet, can be null/blank
    is_deleted BOOLEAN DEFAULT 0                -- Soft delete flag
);

-- Unique constraint: IP address must be unique among active (non-deleted) devices
CREATE UNIQUE INDEX unique_active_ip 
ON devices_apparato(ip_address) 
WHERE is_deleted = 0;
```

**Campi**:
- `device_name`: Nome del dispositivo (es. "Switch-Core-01") - **Required**
- `ip_address`: Indirizzo IP per gestione - **Required**
- `device_type`: Tipo compatibile Netmiko (es. "cisco_ios", "arista_eos") - **Optional**, scelte da CLASS_MAPPER escludendo suffissi '_telnet' e '_ssh'
- `device_layer`: Layer OSI (L2 per switch, L3 per router) - **Default: 'L2'**
- `protocol`: Protocollo di gestione (SSH o OpenFlow) - **Required**
- `datapath_id`: Identificatore OpenFlow (solo per dispositivi SDN) - **Optional**
- `ssh_username`: Username SSH - **Optional** (validato in clean() se protocol='SSH')
- `ssh_password`: Password SSH crittografata con Fernet - **Optional** (validato in clean() se protocol='SSH')
- `enable_password`: Enable password crittografata con Fernet - **Optional**
- `is_deleted`: Flag per soft delete - **Default: False**

**Managers**:
- `objects`: Manager standard (include tutto)
- `active`: Manager custom (solo dispositivi con is_deleted=False)
- `all_objects`: Manager esplicito per tutti i record

**Properties (Python-only)**:
- `decrypted_ssh_password`: Property per leggere/scrivere password SSH in chiaro (crittografia automatica)
- `decrypted_enable_password`: Property per leggere/scrivere enable password in chiaro
- `config_complete`: Property read-only che verifica se il dispositivo è completamente configurato (ha almeno una VLAN e un'interfaccia assegnata a una VLAN)

**Vincoli**:
- IP address unico per dispositivi attivi (is_deleted = 0)
- device_type deve essere un valore valido da Netmiko CLASS_MAPPER
- Se protocol='SSH', ssh_username e ssh_password sono required (validato in clean())

**Annotazioni Queryset**:
Il metodo statico `with_configuration_state()` annota ogni dispositivo con `configuration_state`:
- "Interfacce Apparato non rilevate" - Nessuna interfaccia scoperta
- "Non Configurato" - < 2 VLAN o nessuna VLAN assegnata validamente
- "Parzialmente configurato" - ≥ 2 VLAN ma nessuna assegnazione VLAN valida
- "Configurato" - ≥ 2 VLAN e almeno un'assegnazione VLAN valida
- "Unknown" - Stato di default

---

### 2. VLAN

**Tabella**: `devices_vlan`

Rappresenta una VLAN configurata su un dispositivo.

```sql
CREATE TABLE devices_vlan (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vlan_number INTEGER NOT NULL,
    vlan_description VARCHAR(100) NOT NULL,
    device_id INTEGER NOT NULL,
    FOREIGN KEY (device_id) REFERENCES devices_apparato(id) ON DELETE CASCADE,
    CONSTRAINT vlan_number_per_device UNIQUE (device_id, vlan_number)
);

CREATE INDEX idx_vlan_device ON devices_vlan(device_id);
CREATE INDEX idx_vlan_number ON devices_vlan(vlan_number);
```

**Campi**:
- `vlan_number`: Numero VLAN - **Required** (nessun vincolo CHECK nel modello, range validato a livello applicazione)
- `vlan_description`: Descrizione testuale (max 100 caratteri) - **Required**
- `device_id`: Foreign key verso Apparato - **Required, non può essere null o blank**

**Related Name**: `vlans` (accessibile da Apparato come `apparato.vlans.all()`)

**Vincoli**:
- **UniqueConstraint**: Combinazione (device, vlan_number) deve essere unica - un dispositivo non può avere due VLAN con lo stesso numero
- **CASCADE DELETE**: Eliminando un dispositivo, si eliminano tutte le sue VLAN

**Metodo `__str__`**:
- Ritorna: `"VLAN {vlan_number} - {vlan_description}"`

---

### 3. Interfacce (Interfaces)

**Tabella**: `devices_interfacce`

Rappresenta un'interfaccia fisica o logica di un dispositivo.

```sql
CREATE TABLE devices_interfacce (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL,
    interface_name VARCHAR(100) NOT NULL,
    vlan_id INTEGER NULL,
    is_isolated BOOLEAN DEFAULT 0,
    mode VARCHAR(10) NULL CHECK (mode IN ('access', 'trunk')),
    FOREIGN KEY (device_id) REFERENCES devices_apparato(id) ON DELETE CASCADE,
    FOREIGN KEY (vlan_id) REFERENCES devices_vlan(id) ON DELETE SET NULL,
    CONSTRAINT unique_interface_per_device UNIQUE (device_id, interface_name)
);

-- Many-to-Many relationship table for allowed VLANs (trunk mode)
CREATE TABLE devices_interfacce_allowed_vlans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    interfacce_id INTEGER NOT NULL,
    vlan_id INTEGER NOT NULL,
    FOREIGN KEY (interfacce_id) REFERENCES devices_interfacce(id) ON DELETE CASCADE,
    FOREIGN KEY (vlan_id) REFERENCES devices_vlan(id) ON DELETE CASCADE,
    UNIQUE (interfacce_id, vlan_id)
);

CREATE INDEX idx_interface_device ON devices_interfacce(device_id);
CREATE INDEX idx_interface_vlan ON devices_interfacce(vlan_id);
CREATE INDEX idx_interface_isolated ON devices_interfacce(is_isolated);
CREATE INDEX idx_allowed_vlans_interface ON devices_interfacce_allowed_vlans(interfacce_id);
CREATE INDEX idx_allowed_vlans_vlan ON devices_interfacce_allowed_vlans(vlan_id);
```

**Campi**:
- `device_id`: Foreign key verso Apparato - **Required**
- `interface_name`: Nome interfaccia (es. "GigabitEthernet0/1", "Eth1/1") - **Required**
- `vlan_id`: VLAN nativa assegnata (per access) o native VLAN (per trunk) - **Optional**
- `is_isolated`: Flag per isolamento di sicurezza - **Default: False**
- `mode`: Modalità interfaccia ('access' o 'trunk') - **Optional**
- `allowed_vlans`: ManyToManyField verso VLAN (solo per trunk mode) - Relazione separata

**Related Names**:
- `interfaces` (accessibile da Apparato come `apparato.interfaces.all()`)
- `interfaces` (accessibile da VLAN come `vlan.interfaces.all()` per VLAN nativa)
- `allowed_interfaces` (accessibile da VLAN come `vlan.allowed_interfaces.all()` per trunk)

**Properties (Python-only)**:
- `current_isolation`: Ritorna il record Isolation_History attivo se l'interfaccia è attualmente isolata
- `isolation_count`: Ritorna il numero totale di eventi di isolamento per questa interfaccia

**Vincoli**:
- **UniqueConstraint**: Combinazione (device, interface_name) deve essere unica
- **CASCADE DELETE** su device: eliminando un dispositivo, si eliminano le sue interfacce
- **SET NULL** su vlan: eliminando una VLAN, le interfacce mantengono il record ma vlan_id → NULL

**Validazione (clean())**:
- **Access mode**: Deve avere vlan (native VLAN) selezionata e NON deve avere allowed_vlans
- **Trunk mode**: Deve avere almeno un allowed_vlan
- **VLAN validation**: La VLAN selezionata deve appartenere allo stesso device dell'interfaccia

**Metodi Speciali**:
- `isolate()`: Isola manualmente l'interfaccia, crea record Isolation_History
- `reinitialize()`: Reinizializza l'interfaccia, marca come risolto il record Isolation_History attivo
- `save()`: Override che gestisce automaticamente la creazione/aggiornamento di Isolation_History quando cambia is_isolated

---

### 4. Isolation_History

**Tabella**: `devices_isolation_history`

Traccia lo storico degli isolamenti di interfacce per motivi di sicurezza.

```sql
CREATE TABLE devices_isolation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    interface_id INTEGER NOT NULL,
    isolation_date DATETIME NOT NULL,
    reinitialization_date DATETIME NULL,
    FOREIGN KEY (interface_id) REFERENCES devices_interfacce(id) ON DELETE CASCADE
);

CREATE INDEX idx_isolation_interface ON devices_isolation_history(interface_id);
CREATE INDEX idx_isolation_date ON devices_isolation_history(isolation_date);
```

**Campi**:
- `interface_id`: Foreign key verso Interfacce - **Required**
- `isolation_date`: Timestamp quando l'interfaccia è stata isolata - **Required**
- `reinitialization_date`: Timestamp quando l'interfaccia è stata reinizializzata - **Optional** (NULL se ancora isolata)

**Related Name**: `isolation_history` (accessibile da Interfacce come `interfacce.isolation_history.all()`)

**Ordinamento**: Default ordering per `-isolation_date` (più recenti per primi)

**Properties (Python-only)**:
- `is_active`: Ritorna True se l'isolamento è ancora attivo (reinitialization_date è None)

**Metodo `__str__`**:
- Ritorna: `"{interface_name} - {status} ({isolation_date})"` dove status è "Active" o "Resolved"
- Esempio: `"GigabitEthernet0/5 - Active (2025-10-16 14:30)"`

**Vincoli**:
- **CASCADE DELETE**: Eliminando un'interfaccia, si elimina tutto il suo storico

**Uso**:
- Audit trail per compliance di sicurezza
- Analisi pattern di isolamento
- Ripristino configurazione precedente
- I record vengono creati/aggiornati automaticamente dal metodo `save()` di Interfacce

---

### 5. User (Django Built-in + Extension)

**Tabella**: `auth_user` (Django standard)

```sql
CREATE TABLE auth_user (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    password VARCHAR(128) NOT NULL,
    last_login TIMESTAMP NULL,
    is_superuser BOOLEAN NOT NULL DEFAULT 0,
    username VARCHAR(150) NOT NULL UNIQUE,
    first_name VARCHAR(150) NULL,
    last_name VARCHAR(150) NULL,
    email VARCHAR(254) NOT NULL,
    is_staff BOOLEAN NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    date_joined TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Note**: 
- Password hashate con PBKDF2 (Django default)
- `is_superuser`: Accesso completo sistema
- `is_staff`: Accesso Django admin

---

### 6. Configfile

**Tabella**: `devices_configfile`

Rappresenta un file di configurazione caricato associato a un dispositivo.

```sql
CREATE TABLE devices_configfile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conf_file VARCHAR(100) NOT NULL,  -- FileField path
    device_id INTEGER NOT NULL,
    FOREIGN KEY (device_id) REFERENCES devices_apparato(id) ON DELETE CASCADE
);

CREATE INDEX idx_configfile_device ON devices_configfile(device_id);
```

**Campi**:
- `conf_file`: Path del file di configurazione caricato - **Required** (FileField)
- `device_id`: Foreign key verso Apparato - **Required, non può essere null o blank**

**Related Name**: `files` (accessibile da Apparato come `apparato.files.all()`)

**Vincoli**:
- **CASCADE DELETE**: Eliminando un dispositivo, si eliminano tutti i suoi file di configurazione

**Uso**:
- Storage dei file di configurazione dei dispositivi
- Backup configurazioni
- Parsing configurazioni con TextFSM

---

## Diagramma Entity-Relationship (ER)

```
┌─────────────────────────────┐
│       Apparato              │
│  (Network Device)           │
├─────────────────────────────┤
│ PK id                       │
│    device_name              │
│    ip_address (unique*)     │ * unique among active devices
│    device_type              │
│    device_layer             │
│    protocol                 │
│    datapath_id              │
│    ssh_username             │
│    ssh_password (encrypted) │
│    enable_password (enc)    │
│    is_deleted               │
└──────────┬──────────────────┘
           │
           │ 1:N (CASCADE)
           │
    ┌──────┴─────────┬────────────────────┬─────────────────┐
    │                │                    │                 │
    ▼                ▼                    ▼                 ▼
┌─────────┐  ┌──────────────┐   ┌────────────────┐  ┌─────────────┐
│  VLAN   │  │ Interfacce   │   │      User      │  │ Configfile  │
├─────────┤  │ (Interface)  │   ├────────────────┤  ├─────────────┤
│ PK id   │  ├──────────────┤   │ PK id          │  │ PK id       │
│ vlan_#  │  │ PK id        │   │ username       │  │ conf_file   │
│ desc    │  │ name         │   │ password (hash)│  │FK device_id │
│FK device│  │ mode (a/t)   │   │ email          │  └─────────────┘
└────┬────┘  │FK vlan_id    │   │ is_staff       │
     │       │FK device_id  │   │ is_superuser   │
     │       │is_isolated   │   └────────────────┘
     │       └──────┬───────┘
     │              │
     │              │ 1:N (CASCADE)
     │              │
     │              ▼
     │       ┌──────────────────────┐
     │       │ Isolation_History    │
     │       ├──────────────────────┤
     │       │ PK id                │
     │       │ FK interface_id      │
     │       │ isolation_date       │
     │       │ reinitialization_date│
     │       └──────────────────────┘
     │
     │  M:N (for trunk mode - allowed VLANs)
     │
     └──────────────────────┐
                            │
     ┌──────────────────────┘
     │
     ▼
┌────────────────────────────────┐
│ Interfacce_allowed_vlans       │
│ (Many-to-Many Junction Table) │
├────────────────────────────────┤
│ PK id                          │
│ FK interfacce_id               │
│ FK vlan_id                     │
│ UNIQUE(interfacce_id, vlan_id) │
└────────────────────────────────┘
```

## Relazioni

### One-to-Many (1:N)

1. **Apparato → VLAN**
   - Un dispositivo può avere molte VLAN
   - Una VLAN appartiene a un solo dispositivo
   - Related name: `vlans`
   - **Cascading delete**: eliminando dispositivo, si eliminano le sue VLAN
   - Constraint: UNIQUE (device, vlan_number)

2. **Apparato → Interfacce**
   - Un dispositivo può avere molte interfacce
   - Un'interfaccia appartiene a un solo dispositivo
   - Related name: `interfaces`
   - **Cascading delete**: eliminando dispositivo, si eliminano le sue interfacce
   - Constraint: UNIQUE (device, interface_name)

3. **VLAN → Interfacce** (VLAN nativa)
   - Una VLAN può essere la VLAN nativa di molte interfacce
   - Un'interfaccia può avere una sola VLAN nativa (campo `vlan`)
   - Related name: `interfaces`
   - **SET NULL on delete**: eliminando VLAN, le interfacce mantengono il record ma vlan_id → NULL

4. **Interfacce → Isolation_History**
   - Un'interfaccia può avere molti record di isolamento
   - Ogni record si riferisce a una sola interfaccia
   - Related name: `isolation_history`
   - **Cascading delete**: eliminando interfaccia, si elimina tutto il suo storico
   - Default ordering: `-isolation_date` (più recenti per primi)

5. **Apparato → Configfile**
   - Un dispositivo può avere molti file di configurazione
   - Ogni file appartiene a un solo dispositivo
   - Related name: `files`
   - **Cascading delete**: eliminando dispositivo, si eliminano i suoi file di configurazione

### Many-to-Many (M:N)

1. **VLAN ↔ Interfacce** (Allowed VLANs per Trunk)
   - Una VLAN può essere permessa su molte interfacce trunk
   - Un'interfaccia trunk può permettere molte VLAN
   - Campo: `allowed_vlans` (ManyToManyField)
   - Related name: `allowed_interfaces`
   - Tabella junction: `devices_interfacce_allowed_vlans`
   - **Cascading delete**: eliminando VLAN o interfaccia, si elimina la relazione
   - Constraint: UNIQUE (interfacce_id, vlan_id)
   - **Validazione**: Solo interfacce in modalità 'trunk' possono avere allowed_vlans

## Query Comuni

### 1. Ottenere tutti i dispositivi attivi con il conteggio delle VLAN

```sql
SELECT 
    a.id,
    a.device_name,
    a.ip_address,
    a.protocol,
    COUNT(v.id) as vlan_count
FROM devices_apparato a
LEFT JOIN devices_vlan v ON a.id = v.device_id
WHERE a.is_deleted = 0
GROUP BY a.id, a.device_name, a.ip_address, a.protocol
ORDER BY a.device_name;
```

**Django ORM**:
```python
from django.db.models import Count

devices = Apparato.active.annotate(
    vlan_count=Count('vlans')
).values('id', 'device_name', 'ip_address', 'protocol', 'vlan_count')
```

### 2. Interfacce non configurate (senza VLAN nativa e modalità)

```sql
SELECT 
    i.interface_name,
    a.device_name,
    i.mode
FROM devices_interfacce i
JOIN devices_apparato a ON i.device_id = a.id
WHERE i.vlan_id IS NULL
  AND i.mode IS NULL
  AND a.is_deleted = 0
ORDER BY a.device_name, i.interface_name;
```

**Django ORM**:
```python
unconfigured = Interfacce.objects.filter(
    vlan__isnull=True,
    mode__isnull=True,
    device__is_deleted=False
).select_related('device').values(
    'interface_name', 
    'device__device_name'
)
```

### 3. Storico isolamenti attivi (non ancora reinizializzati)

```sql
SELECT 
    ih.isolation_date,
    a.device_name,
    i.interface_name,
    i.is_isolated
FROM devices_isolation_history ih
JOIN devices_interfacce i ON ih.interface_id = i.id
JOIN devices_apparato a ON i.device_id = a.id
WHERE ih.reinitialization_date IS NULL
ORDER BY ih.isolation_date DESC;
```

**Django ORM**:
```python
active_isolations = Isolation_History.objects.filter(
    reinitialization_date__isnull=True
).select_related('interface__device').values(
    'isolation_date',
    'interface__device__device_name',
    'interface__interface_name',
    'interface__is_isolated'
)
```

### 4. Interfacce trunk con le loro VLAN permesse

```sql
SELECT 
    i.interface_name,
    a.device_name,
    v.vlan_number,
    v.vlan_description
FROM devices_interfacce i
JOIN devices_apparato a ON i.device_id = a.id
JOIN devices_interfacce_allowed_vlans iav ON i.id = iav.interfacce_id
JOIN devices_vlan v ON iav.vlan_id = v.id
WHERE i.mode = 'trunk'
  AND a.is_deleted = 0
ORDER BY a.device_name, i.interface_name, v.vlan_number;
```

**Django ORM**:
```python
trunk_interfaces = Interfacce.objects.filter(
    mode='trunk',
    device__is_deleted=False
).prefetch_related('allowed_vlans').select_related('device')

# Per stampare:
for interface in trunk_interfaces:
    print(f"{interface.device.device_name} - {interface.interface_name}")
    for vlan in interface.allowed_vlans.all():
        print(f"  VLAN {vlan.vlan_number}: {vlan.vlan_description}")
```

### 5. Stato configurazione dispositivi (con annotazione)

**Django ORM** (usando il metodo statico `with_configuration_state()`):
```python
from django.db.models import Count, Q, Case, When, Value, CharField, Exists, OuterRef

devices = Apparato.with_configuration_state()

for device in devices:
    print(f"{device.device_name}: {device.configuration_state}")
    print(f"  - Interfaces: {device.interface_count}")
    print(f"  - VLANs: {device.vlan_count}")
```

**Stati possibili**:
- "Interfacce Apparato non rilevate" - 0 interfacce
- "Non Configurato" - < 2 VLAN o nessuna VLAN assegnata validamente
- "Parzialmente configurato" - ≥ 2 VLAN ma nessuna assegnazione VLAN valida
- "Configurato" - ≥ 2 VLAN e almeno un'assegnazione VLAN valida

### 6. Dispositivi SSH con password decriptate (solo Python)

```python
# Le password vengono automaticamente decriptate via property
ssh_devices = Apparato.active.filter(protocol='SSH')

for device in ssh_devices:
    # Accesso sicuro alle password decriptate
    ssh_pass = device.decrypted_ssh_password
    enable_pass = device.decrypted_enable_password
    print(f"{device.device_name}: user={device.ssh_username}")
    # Non stampare mai le password in produzione!
```

### 7. Conteggio isolamenti per dispositivo

```sql
SELECT 
    a.device_name,
    COUNT(DISTINCT i.id) as total_interfaces,
    COUNT(DISTINCT CASE WHEN i.is_isolated = 1 THEN i.id END) as isolated_interfaces,
    COUNT(ih.id) as total_isolation_events
FROM devices_apparato a
LEFT JOIN devices_interfacce i ON a.id = i.device_id
LEFT JOIN devices_isolation_history ih ON i.id = ih.interface_id
WHERE a.is_deleted = 0
GROUP BY a.id, a.device_name
ORDER BY total_isolation_events DESC;
```

**Django ORM**:
```python
from django.db.models import Count, Q

devices_with_isolation_stats = Apparato.active.annotate(
    total_interfaces=Count('interfaces', distinct=True),
    isolated_interfaces=Count('interfaces', filter=Q(interfaces__is_isolated=True), distinct=True),
    total_isolation_events=Count('interfaces__isolation_history')
).values('device_name', 'total_interfaces', 'isolated_interfaces', 'total_isolation_events')
```

## Migrazione e Versionamento

### Django Migrations

Le migrazioni del database sono gestite da Django:

```bash
# Creare nuova migrazione
python manage.py makemigrations

# Applicare migrazioni
python manage.py migrate

# Vedere migrazioni applicate
python manage.py showmigrations
```

### File Migrazione Esistenti

- `0001_initial.py` - Creazione iniziale modelli
- `0002_alter_interfacce_options_and_more.py` - Modifiche interfacce
- `0003_apparato_is_deleted.py` - Aggiunta soft delete
- `0004_apparato_unique_active_ip.py` - Vincolo unicità IP

## Backup e Restore

### SQLite (Development)

```bash
# Backup
sqlite3 db.sqlite3 ".backup 'backup.db'"

# Restore
cp backup.db db.sqlite3
```

### PostgreSQL (Production)

```bash
# Backup
pg_dump -U postgres ovs_db > backup.sql

# Restore
psql -U postgres ovs_db < backup.sql
```

## Considerazioni Sicurezza

### 1. Password Encryption (Fernet)

Le password SSH e enable sono crittografate con Fernet prima del salvataggio nel database:

```python
from cryptography.fernet import Fernet
from django.conf import settings

fernet = Fernet(settings.FERNET_SECRET_KEY)

# Nel modello Apparato:
def _encrypt(self, value):
    """Crittografa una stringa plaintext usando Fernet."""
    return fernet.encrypt(value.encode()) if value else None

def _decrypt(self, value):
    """Decrittografa un valore crittografato usando Fernet."""
    try:
        if isinstance(value, memoryview):
            value = bytes(value)
        return fernet.decrypt(value).decode() if value else None
    except InvalidToken:
        return None

# Utilizzo tramite properties:
device.decrypted_ssh_password = "my_password"  # Automaticamente crittografata
password = device.decrypted_ssh_password        # Automaticamente decrittografata
```

**Storage**:
- Chiave Fernet salvata in variabile d'ambiente (`FERNET_SECRET_KEY` in `.env`)
- Mai committare la chiave nel repository
- Le password sono salvate come BLOB nel database

**Generazione chiave**:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. Soft Delete

Il campo `is_deleted` nel modello Apparato permette soft delete:

```python
# Soft delete
device.is_deleted = True
device.save()

# Manager custom per query automatiche
active_devices = Apparato.active.all()      # Solo dispositivi attivi (is_deleted=False)
all_devices = Apparato.all_objects.all()    # Tutti i dispositivi inclusi quelli eliminati

# Constraint: IP unico solo tra dispositivi attivi
# Permette riutilizzo IP dopo soft delete
```

### 3. SQL Injection Prevention

Django ORM sanitizza automaticamente tutte le query, prevenendo SQL injection:

```python
# SICURO - Django ORM escapa automaticamente
vlans = VLAN.objects.filter(vlan_number=user_input)

# PERICOLOSO - Evitare raw SQL con input utente
# cursor.execute(f"SELECT * FROM vlan WHERE vlan_number = {user_input}")  # ❌ NO!

# Se necessario raw SQL, usare parametri:
cursor.execute("SELECT * FROM vlan WHERE vlan_number = %s", [user_input])  # ✅ OK
```

### 4. Validation (clean method)

Tutti i modelli validano i dati prima del salvataggio:

```python
# Apparato: valida campi richiesti in base al protocollo
if protocol == 'SSH':
    # ssh_username e ssh_password richiesti

# Interfacce: valida configurazione access/trunk
if mode == 'access':
    # Deve avere vlan (native VLAN)
    # Non deve avere allowed_vlans
elif mode == 'trunk':
    # Deve avere almeno un allowed_vlan

# VLAN deve appartenere allo stesso device dell'interfaccia
```

## Performance Optimization

### Indici Implementati

```sql
-- Apparato
CREATE UNIQUE INDEX unique_active_ip ON devices_apparato(ip_address) WHERE is_deleted = 0;

-- VLAN
CREATE INDEX idx_vlan_device ON devices_vlan(device_id);
CREATE INDEX idx_vlan_number ON devices_vlan(vlan_number);

-- Interfacce
CREATE INDEX idx_interface_device ON devices_interfacce(device_id);
CREATE INDEX idx_interface_vlan ON devices_interfacce(vlan_id);
CREATE INDEX idx_interface_isolated ON devices_interfacce(is_isolated);

-- Interfacce allowed VLANs (M2M)
CREATE INDEX idx_allowed_vlans_interface ON devices_interfacce_allowed_vlans(interfacce_id);
CREATE INDEX idx_allowed_vlans_vlan ON devices_interfacce_allowed_vlans(vlan_id);

-- Isolation History
CREATE INDEX idx_isolation_interface ON devices_isolation_history(interface_id);
CREATE INDEX idx_isolation_date ON devices_isolation_history(isolation_date);

-- Configfile
CREATE INDEX idx_configfile_device ON devices_configfile(device_id);
```

### Query Optimization Tips

1. **Usare `select_related()` per ForeignKey** (1:N - reverse):
```python
# ❌ BAD - Genera N+1 queries
interfaces = Interfacce.objects.all()
for i in interfaces:
    print(i.device.device_name)  # Query per ogni iterazione!

# ✅ GOOD - Una sola query con JOIN
interfaces = Interfacce.objects.select_related('device', 'vlan').all()
for i in interfaces:
    print(i.device.device_name)  # Nessuna query aggiuntiva
```

2. **Usare `prefetch_related()` per ManyToMany e reverse ForeignKey**:
```python
# ❌ BAD - N+1 queries
devices = Apparato.active.all()
for d in devices:
    print(d.vlans.count())  # Query per ogni dispositivo!

# ✅ GOOD - Query ottimizzata
devices = Apparato.active.prefetch_related('vlans', 'interfaces').all()
for d in devices:
    print(d.vlans.count())  # Dati già caricati
```

3. **Usare `.only()` per limitare i campi** (quando servono pochi campi):
```python
# ❌ Carica tutti i campi (inclusi BLOB delle password)
devices = Apparato.active.all()

# ✅ Carica solo campi necessari
devices = Apparato.active.only('id', 'device_name', 'ip_address')
```

4. **Usare `.defer()` per escludere campi pesanti**:
```python
# Esclude password crittografate (BLOB) dal caricamento iniziale
devices = Apparato.active.defer('ssh_password', 'enable_password')
```

5. **Annotazioni per aggregati**:
```python
# ✅ Una query con aggregazione invece di cicli
devices = Apparato.active.annotate(
    vlan_count=Count('vlans'),
    interface_count=Count('interfaces')
)
```

### Caching con Properties

Il modello Apparato usa caching interno per `config_complete`:

```python
@property
def config_complete(self) -> bool:
    """Cache il risultato per evitare calcoli ripetuti"""
    if not hasattr(self, '_config_complete_cache'):
        self._config_complete_cache = self._compute_config_complete()
    return self._config_complete_cache
```

---

## Caratteristiche Speciali dei Modelli

### Apparato

**Custom Managers**:
- `objects` - Manager default (tutti i record)
- `active` - Solo dispositivi non eliminati (is_deleted=False)
- `all_objects` - Alias esplicito per tutti i record

**Inizializzazione con Password**:
```python
# Accetta password plaintext in __init__
device = Apparato(
    device_name="Switch01",
    ip_address="192.168.1.10",
    protocol='SSH',
    ssh_username='admin',
    plaintext_ssh_password='secret123',  # Crittografata in save()
    plaintext_enable_password='enable123'
)
device.save()  # Password crittografate automaticamente
```

**Metodo Statico per Annotazioni**:
```python
# Aggiunge campo 'configuration_state' a ogni queryset
devices = Apparato.with_configuration_state()
for device in devices:
    print(device.configuration_state)  # "Configurato", "Non Configurato", etc.
```

### VLAN

**Constraint Unico**:
- Un dispositivo non può avere due VLAN con lo stesso numero
- Constraint name: `vlan_number_per_device`

**Related Names**:
- `device.vlans.all()` - Tutte le VLAN del dispositivo
- `vlan.interfaces.all()` - Interfacce con questa VLAN come nativa
- `vlan.allowed_interfaces.all()` - Interfacce trunk che permettono questa VLAN

### Interfacce

**Validazione Automatica**:
```python
# Il metodo save() chiama clean() automaticamente
interface.mode = 'access'
interface.vlan = None  # ❌ Errore!
interface.save()  # ValidationError: "Native VLAN must be selected for access mode"
```

**Gestione Automatica Isolation History**:
```python
# Cambiando is_isolated, viene creato/aggiornato Isolation_History
interface.is_isolated = True
interface.save()  # Crea automaticamente Isolation_History record

interface.is_isolated = False
interface.save()  # Marca il record come risolto (reinitialization_date)
```

**Metodi Helper**:
```python
# Isolamento manuale con creazione storico
interface.isolate()

# Reinizializzazione con update storico
interface.reinitialize()

# Properties
print(interface.current_isolation)  # Isolation_History attivo o None
print(interface.isolation_count)    # Numero totale eventi isolamento
```

### Isolation_History

**Ordering Automatico**:
- Default: `-isolation_date` (più recenti per primi)

**Property `is_active`**:
```python
history = Isolation_History.objects.first()
if history.is_active:
    print("Isolamento ancora attivo")
else:
    print(f"Risolto il {history.reinitialization_date}")
```

**Metodo `__str__` Informativo**:
```python
print(history)  # "GigabitEthernet0/5 - Active (2025-10-16 14:30)"
```

---

## Workflow Tipici

### 1. Registrazione Nuovo Dispositivo

```python
from Devices.models import Apparato

device = Apparato(
    device_name="Core-Switch-01",
    ip_address="192.168.1.1",
    device_type="cisco_ios",
    device_layer="L2",
    protocol="SSH",
    ssh_username="admin",
    plaintext_ssh_password="cisco123",
    plaintext_enable_password="enable123"
)
device.full_clean()  # Valida
device.save()        # Salva con password crittografate
```

### 2. Creazione VLAN

```python
from Devices.models import VLAN

vlan = VLAN(
    device=device,
    vlan_number=10,
    vlan_description="Production Network"
)
vlan.save()
```

### 3. Configurazione Interfaccia Access

```python
from Devices.models import Interfacce

interface = Interfacce(
    device=device,
    interface_name="GigabitEthernet0/1",
    mode="access",
    vlan=vlan  # VLAN nativa
)
interface.save()  # Valida automaticamente
```

### 4. Configurazione Interfaccia Trunk

```python
# Creazione interfaccia trunk
trunk = Interfacce(
    device=device,
    interface_name="GigabitEthernet0/24",
    mode="trunk"
)
trunk.save()

# Aggiunta VLAN permesse
trunk.allowed_vlans.add(vlan)
trunk.allowed_vlans.add(vlan2, vlan3)  # Aggiunge multiple VLAN
```

### 5. Isolamento Interfaccia per Sicurezza

```python
# Metodo 1: Manuale
interface.isolate()

# Metodo 2: Diretto
interface.is_isolated = True
interface.save()

# Query interfacce isolate
isolated = Interfacce.objects.filter(is_isolated=True)

# Query isolamenti attivi
active_isolations = Isolation_History.objects.filter(
    reinitialization_date__isnull=True
)
```

### 6. Reinizializzazione Interfaccia

```python
# Metodo 1: Manuale
interface.reinitialize()

# Metodo 2: Diretto
interface.is_isolated = False
interface.save()

# Lo storico viene automaticamente aggiornato
history = interface.current_isolation
print(history)  # None (nessun isolamento attivo)
```

---

## Riepilogo Modelli

| Modello | Tabella | Campi Principali | Relazioni | Features Speciali |
|---------|---------|------------------|-----------|-------------------|
| **Apparato** | devices_apparato | device_name, ip_address, protocol, is_deleted | → VLAN (1:N)<br>→ Interfacce (1:N)<br>→ Configfile (1:N) | • Custom managers (active/all_objects)<br>• Password encryption (Fernet)<br>• Soft delete<br>• Configuration state annotation |
| **VLAN** | devices_vlan | vlan_number, vlan_description, device_id | ← Apparato (N:1)<br>→ Interfacce (1:N native)<br>↔ Interfacce (M:N allowed) | • Unique per device<br>• Cascade delete |
| **Interfacce** | devices_interfacce | interface_name, mode, vlan_id, is_isolated | ← Apparato (N:1)<br>← VLAN (N:1 native)<br>↔ VLAN (M:N allowed)<br>→ Isolation_History (1:N) | • Access/Trunk validation<br>• Auto isolation history<br>• isolate()/reinitialize() methods<br>• Properties (current_isolation, count) |
| **Isolation_History** | devices_isolation_history | interface_id, isolation_date, reinitialization_date | ← Interfacce (N:1) | • Auto-created on isolation<br>• is_active property<br>• Ordered by date DESC |
| **Configfile** | devices_configfile | conf_file, device_id | ← Apparato (N:1) | • FileField storage<br>• Cascade delete |

---

**Versione Database Schema**: 2.0 (Aggiornato secondo models.py effettivi)  
**Data**: Ottobre 2025  
**Compatibilità**: Django 5.2.1, SQLite 3.x, PostgreSQL 12+  
**Modelli Devices Package**: Apparato, VLAN, Interfacce, Isolation_History, Configfile
