# Guida pratica alla presentazione – Sezioni 3.1 (Deliverable Documentali) e 3.2 (Deliverable Software)

Questa guida aiuta a preparare una presentazione chiara ed efficace dei deliverable. È pensata per due audience: tecnica (architetti/network/dev) ed executive (manager/stakeholder non tecnici).

## Obiettivi della presentazione
- Spiegare cosa è stato consegnato e perché è utile (valore per il business e per l’operatività).
- Dimostrare funzionalità chiave con una demo breve e ripetibile.
- Evidenziare sicurezza, qualità del codice e scalabilità.
- Mostrare come il lavoro è documentato e mantenibile.

## Struttura consigliata (15–20 minuti)
1. Apertura (1–2 min): contesto e obiettivi.
2. 3.1 Deliverable Documentali (4–6 min): cosa c’è, come usarli, cosa dimostrano.
3. 3.2 Deliverable Software (8–10 min): demo guidata, architettura, sicurezza.
4. Conclusioni e Q&A (2–3 min): rischi, prossimi step, metriche.

Suggerimento: preparare 1 slide per 3.1 e 1 slide per 3.2 con i messaggi chiave (template in fondo).

---

## Sezione 3.1 – Deliverable Documentali: cosa enfatizzare

### Messaggi chiave
- Completezza e coerenza: i documenti sono allineati al codice reale del progetto.
- Trovabilità e navigazione: un indice unico per raggiungere rapidamente ciò che serve.
- Decisioni architetturali motivate: perché Django, perché Netmiko/Paramiko, perché crittografia lato server.
- Tracciabilità: schema DB e diagrammi aggiornati in base ai modelli di `Devices/models.py`.

### Cosa mostrare (live o slide)
- `docs/INDEX.md`: “home” della documentazione; evidenziare le sezioni principali.
- `docs/DELIVERABLE_POV.md`: versione estesa in italiano delle sezioni 3.1/3.2.
- `docs/POV_SECTIONS_3.1_3.2_BRIEF.md`: versione breve per presentazioni.
- `docs/DATABASE_SCHEMA.md`: schema allineato ai modelli reali (Apparato, VLAN, Interfacce, Isolation_History, Configfile), ER e vincoli.
- `docs/ARCHITECTURE.md` e `docs/DIAGRAMS.md`: diagrammi (Mermaid) per architettura, sequenze operative e deployment.

### Indicatori di maturità da sottolineare
- Allineamento “code → docs” effettuato e spiegato (riduce il rischio di drift documentale).
- Diagrammi e query di esempio per casi operativi frequenti.
- Sezione sicurezza nei documenti (Fernet, gestione segreti, soft delete, permessi Django).

### Rischi e mitigazioni (documentazione)
- Drift tra codice e documenti → mitigazione: processo di revisione a ogni modifica dei modelli; suggerita integrazione Sphinx/CI per rigenerare parti.
- Ridondanza tra documenti → mitigazione: `INDEX.md` come fonte di verità per i link.

---

## Sezione 3.2 – Deliverable Software: cosa enfatizzare

### Messaggi chiave
- Architettura a strati chiara: Presentazione → App/Business → Provisioning (SSH/OpenFlow) → Persistenza.
- Funzionalità dimostrabili end-to-end: gestione VLAN, isolamento interfacce, riconciliazione stato.
- Sicurezza by design: credenziali cifrate (Fernet), permessi Django, audit trail (Isolation_History).
- Estendibilità: supporto a nuovi vendor/feature via moduli e template.

### Demo script breve (5–7 minuti)
1. Mostra un “Apparato” esistente in Django Admin (senza scoprire credenziali). Spiega la cifratura con Fernet e l’uso di `python-decouple` per le chiavi.
2. Crea una VLAN su un apparato di test (UI/azione o script):
   - Mostra validazioni (unique per device) e vincoli.
   - Se trunk: associa VLAN consentite a un’interfaccia tramite M2M `allowed_vlans`.
3. Isola un’interfaccia (“interfaccia_isolata = true”): verifica che l’azione generi una voce in `Isolation_History`.
4. Evidenzia i log/feedback dell’operazione (anche simulati o dry-run se non connessi all’hardware).
5. Apri `docs/DATABASE_SCHEMA.md`: evidenzia come i vincoli nel DB riflettono i modelli.

Suggerimenti pratici:
- Prepara dati di test e un apparato “mock” o un lab sicuro (no produzione).
- Se non c’è connettività verso device reali, mostra percorsi di codice e output atteso (log o console).

### Metriche/KPI da citare
- Tempo medio di provisioning di una VLAN/interfaccia (lab).
- Tasso di successo/rollback documentato nei log.
- Complessità di estensione (es. “aggiungere un nuovo vendor richiede X file/step”).
- Sicurezza: dove sono i segreti, come sono cifrati, chi può accedervi.

### Rischi e mitigazioni (software)
- Credenziali/chiavi esposte → `.env` + variabili d’ambiente + rotazione chiavi.
- Config drift tra desiderato e reale → funzioni di riconciliazione e report.
- Gestione errori di rete/SSH → retry/backoff, idempotenza, dry-run.
- Concorrenza e lock su apparati → coda operazioni per device, timeouts.

---

## Differenziazione per audience
- Executive:
  - Focus su valore: riduzione tempi operativi, minori errori manuali, auditabilità.
  - Slide pulite, pochi dettagli tecnici, 1–2 KPI chiave.
- Tecnica:
  - Focus su architettura, modelli, vincoli, sicurezza.
  - Diagrammi, code path, esempi di query/ORM.

---

## Domande frequenti (Q&A) preparate
- Perché Django e non Ansible/Python puro?
  - Django offre admin, auth/permessi, ORM e scalabilità web; può integrare Ansible o librerie di automazione ove utile.
- Come si aggiunge un nuovo vendor?
  - Modulo dedicato + template Jinja + test di parsing/command set + mapping nel layer provisioning.
- Come sono gestite le credenziali?
  - Cifrate con Fernet; chiavi fuori dal repo; accesso tramite variabili d’ambiente e rotation pianificata.
- Cosa succede se il comando fallisce a metà?
  - Operazioni idempotenti ove possibile; logging e rollback manuale/assistito; proposta di job queue.
- Il DB riflette davvero i modelli?
  - Sì: `docs/DATABASE_SCHEMA.md` è stato aggiornato per corrispondere ai modelli di `Devices/models.py` (vincoli e relazioni inclusi).

---

## One-slide templates (copiabili)

### Slide 3.1 – Deliverable Documentali
- Cosa: README, Architettura, Schema DB, Diagrammi, POV (esteso+breve)
- Perché: onboarding rapido, riduzione rischi, decisioni tracciate
- Prova di maturità: ER allineato al codice, query d’esempio, sicurezza documentata
- Link rapidi: INDEX.md → tutti i documenti

### Slide 3.2 – Deliverable Software
- Cosa: gestione VLAN, isolamento interfacce, history e vincoli
- Architettura: Presentazione → Business → Provisioning → DB
- Sicurezza: Fernet, permessi Django, audit trail
- Demo: crea VLAN, isola interfaccia, verifica history

---

## Riferimenti rapidi
- `docs/INDEX.md` – Indice generale e navigazione
- `docs/DELIVERABLE_POV.md` – Sezioni 3.1/3.2 dettagliate (IT)
- `docs/POV_SECTIONS_3.1_3.2_BRIEF.md` – Versione breve per presentazioni (IT)
- `docs/DATABASE_SCHEMA.md` – Schema DB allineato ai modelli
- `docs/ARCHITECTURE.md`, `docs/DIAGRAMS.md` – Architettura e diagrammi
- `README.md` – Guida progetto, installazione, sicurezza