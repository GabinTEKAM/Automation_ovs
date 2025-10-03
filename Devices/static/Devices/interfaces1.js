document.addEventListener('DOMContentLoaded', function() {
    // ================================
    // 🔹 INITIALIZATION
    // ================================
    const elements = initializeElements();
    const state = initializeState();
    const modals = initializeModals();

    // Event listeners
    setupEventListeners();

    // Initial load if device is preselected
    initializeDevice();

    // ================================
    // 🔹 ELEMENT INITIALIZATION
    // ================================
    function initializeElements() {
        return {
            deviceSelect: document.getElementById('deviceSelect'),
            deviceSelectForm: document.getElementById('deviceSelectForm'),
            interfaceConfigCard: document.getElementById('interfaceConfigCard'),
            interfaceIsolatedCard: document.getElementById('interfaceIsolatedCard'),
            interfacesIsolated: document.getElementById('interfacesIsolated'),
            interfaceTableBody: document.getElementById('interfaceTableBody'),
            applyConfigBtn: document.getElementById('applyConfigBtn'),
            loadingOverlay: document.getElementById('loadingOverlay'),
            statusUrlTemplate: document.getElementById('deviceSelect')?.dataset.statusUrlTemplate,
            interfaceUrlTemplate: document.getElementById('deviceSelect')?.dataset.interfaceUrlTemplate
        };
    }

    function initializeState() {
        return {
            currentDevice: null,
            interfaces: [],
            vlans: {},
            interfaces_isolated: [],
            csvData: []
        };
    }

    function initializeModals() {
        return {
            csvPreviewModal: new bootstrap.Modal('#csvPreviewModal'),
            statusToast: new bootstrap.Toast('#statusToast')
        };
    }

    function setupEventListeners() {
        const { deviceSelect, deviceSelectForm, applyConfigBtn } = elements;

        deviceSelectForm?.addEventListener('submit', e => e.preventDefault());
        applyConfigBtn?.addEventListener('click', applyConfiguration);
        deviceSelect?.addEventListener('change', handleDeviceChange);
        
        // Close dropdown when clicking outside
        document.addEventListener('click', function(e) {
            if (!e.target.closest('.vlan-checkbox-dropdown') && !e.target.closest('.dropdown-toggle')) {
                closeAllDropdowns();
            }
        });
    }

    function closeAllDropdowns() {
        document.querySelectorAll('.vlan-checkbox-dropdown').forEach(dropdown => {
            dropdown.style.display = 'none';
        });
    }

    // ================================
    // 🔹 DEVICE MANAGEMENT
    // ================================
    async function initializeDevice() {
        const { deviceSelect } = elements;
        if (deviceSelect?.value) {
            await handleDeviceStatusCheck(deviceSelect.value);
        }
    }

    async function handleDeviceChange() {
        const deviceId = this.value;
        if (!deviceId) return;

        await handleDeviceStatusCheck(deviceId);
    }

    async function handleDeviceStatusCheck(deviceId) {
        const { interfaceConfigCard, interfaceIsolatedCard, interfaceUrlTemplate } = elements;
        
        showLoadingOverlay();
        const status = await fetchDeviceStatus(deviceId);
        hideLoadingOverlay();

        if (!status) return;

        // Update URL without page reload
        const newAction = interfaceUrlTemplate.replace("0", deviceId);
        window.history.pushState({}, '', newAction);

        const deviceDownCard = document.querySelector('.device-down-card');
        
        if (status[0]?.status === 'up') {
            interfaceConfigCard.style.display = 'block';
            interfaceIsolatedCard.style.display = 'block';
            if (deviceDownCard) deviceDownCard.style.display = 'none';
            await loadDeviceInterfaces();
        } else {
            interfaceConfigCard.style.display = 'none';
            interfaceIsolatedCard.style.display = 'none';
            if (deviceDownCard) deviceDownCard.style.display = 'block';
        }
    }

    async function fetchDeviceStatus(deviceId) {
        const { statusUrlTemplate } = elements;
        try {
            const statusURL = statusUrlTemplate.replace("0", deviceId);
            const response = await fetch(statusURL);
            return await response.json();
        } catch (error) {
            console.error("Error fetching device status:", error);
            showToast("Impossibile recuperare lo stato dell'apparato", "danger");
            return null;
        }
    }

    // ================================
    // 🔹 INTERFACE MANAGEMENT
    // ================================
    async function loadDeviceInterfaces() {
        const { deviceSelect, interfaceConfigCard, interfaceIsolatedCard } = elements;
        state.currentDevice = deviceSelect.value;

        try {
            showLoadingOverlay();
            const response = await fetch(`/api/device-config-api/?device_id=${state.currentDevice}`);
            const data = await response.json();

            if (data.status === 'success') {
                state.interfaces = data.interfaces || [];
                state.vlans = data.vlans || {};
                state.interfaces_isolated = data.interfaces_isolated || [];

                updateInterfaceDisplay();
            } else {
                showToast(data.message || 'Caricamento Dati Apparato Fallito', 'danger');
            }
        } catch (error) {
            showToast(`Network error: ${error.message}`, 'danger');
        } finally {
            hideLoadingOverlay();
        }
    }

    function updateInterfaceDisplay() {
        const { interfaceConfigCard, interfaceIsolatedCard } = elements;
        
        // Handle main interfaces
        if (state.interfaces.length > 0) {
            renderInterfaceTable();
            interfaceConfigCard.style.display = 'block';
        } else {
            interfaceConfigCard.style.display = 'none';
            showNoInterfacesCard();
        }

        // Handle isolated interfaces
        if (state.interfaces_isolated.length > 0) {
            renderIsolatedInterfacesTable();
            interfaceIsolatedCard.style.display = "block";
        } else {
            interfaceIsolatedCard.style.display = "none";
        }
    }

    function showNoInterfacesCard() {
        document.getElementById('noInterfacesCard')?.remove();

        const noInterfacesCard = document.createElement('div');
        noInterfacesCard.id = 'noInterfacesCard';
        noInterfacesCard.className = 'card mt-3';
        noInterfacesCard.innerHTML = `
            <div class="card-header bg-warning text-white">
                <h5><i class="fas fa-exclamation-triangle"></i> Interfacce Apparato non rilevate</h5>
            </div>
            <div class="card-body">
                <button id="discoverInterfacesBtn" class="btn btn-primary">
                    <i class="fas fa-search"></i> Esegui Discovery Interfacce
                </button>
            </div>
        `;

        document.querySelector('.device-selection-card')?.after(noInterfacesCard);
        document.getElementById('discoverInterfacesBtn')?.addEventListener('click', discoverInterfaces);
    }

    async function discoverInterfaces() {
        if (!state.currentDevice) return;

        try {
            showLoadingOverlay();
            const response = await fetch(`/api/interface-discovery/?device_id=${state.currentDevice}`, {
                method: 'GET',
                headers: {
                    'X-CSRFToken': getCookie('csrftoken'),
                    'Content-Type': 'application/json'
                }
            });

            if (response.ok) {
                showToast('Interfacce rilevate con successo!', 'success');
                setTimeout(loadDeviceInterfaces, 2000);
            } else {
                showToast('Rilevamento delle interfacce fallito', 'danger');
            }
        } catch (error) {
            showToast(`Network error: ${error.message}`, 'danger');
        } finally {
            hideLoadingOverlay();
        }
    }

    // ================================
    // 🔹 RENDERING FUNCTIONS
    // ================================
    function renderInterfaceTable() {
        const { interfaceTableBody } = elements;
        
        interfaceTableBody.innerHTML = state.interfaces.map(intf => {
            const currentVlan = intf.vlan ? String(intf.vlan) : '';
            const allowedVlans = intf.allowed_vlans || [];
            const isTrunk = intf.mode === 'trunk';

            return `
                <tr data-interface-id="${intf.id}" class="${isTrunk ? 'trunk-configuration' : ''}">
                    <td class="fw-bold">${intf.interface_name}</td>
                    <td>
                        <select class="form-select mode-select compact-select">
                            <option value="">-- Seleziona Mode --</option>
                            <option value="access" ${intf.mode === 'access' ? 'selected' : ''}>Access</option>
                            <option value="trunk" ${intf.mode === 'trunk' ? 'selected' : ''}>Trunk</option>
                        </select>
                    </td>
                    <td>
                        <select class="form-select native-vlan-select compact-select">
                            <option value="">-- VLAN Nativa --</option>
                            ${generateVlanOptions(currentVlan)}
                        </select>
                    </td>
                    <td>
                        ${isTrunk ? 
                            // Trunk mode: Show dropdown
                            `<div class="dropdown">
                                <button class="btn btn-outline-secondary dropdown-toggle compact-select" 
                                        type="button" onclick="toggleDropdown(this)">
                                    <span class="selected-count">${allowedVlans.length} VLAN selezionate</span>
                                </button>
                                <div class="dropdown-menu vlan-checkbox-dropdown p-3" style="display: none;">
                                    <div class="vlan-checkbox-header mb-2">
                                        <h6 class="mb-1">Seleziona VLAN Consentite</h6>
                                        <div class="d-flex gap-1">
                                            <button type="button" class="btn btn-sm btn-outline-primary select-all-vlans">
                                                <i class="fas fa-check"></i> Tutto
                                            </button>
                                            <button type="button" class="btn btn-sm btn-outline-secondary deselect-all-vlans">
                                                <i class="fas fa-times"></i> Nessuna
                                            </button>
                                        </div>
                                    </div>
                                    <div class="vlan-checkbox-list">
                                        ${generateVlanCheckboxes(intf.id, currentVlan, allowedVlans)}
                                    </div>
                                </div>
                            </div>` :
                            // Access mode: Show static text
                            `<div class="access-mode-display">
                                <span class="text-muted">
                                    <i class="fas fa-ban me-1"></i>
                                    Non applicabile
                                </span>
                            </div>`
                        }
                    </td>
                    <td class="status-cell">
                        ${getInterfaceStatus(intf)}
                    </td>
                </tr>`;
        }).join('');

        attachEventListeners();
    }

    function generateVlanOptions(currentVlan) {
        return Object.entries(state.vlans).map(([key, value]) => `
            <option value="${key}" ${currentVlan === String(key) ? 'selected' : ''}>
                ${value}
            </option>
        `).join('');
    }

    function generateVlanCheckboxes(interfaceId, currentVlan, allowedVlans) {
        return Object.entries(state.vlans).map(([key, value]) => {
            const isSelected = allowedVlans.includes(key);
            const isNative = currentVlan === String(key);
            const uniqueId = `vlan-${interfaceId}-${key}`;
            
            return `
                <div class="vlan-checkbox-item ${isNative ? 'native-vlan-item' : ''}">
                    <input class="vlan-checkbox" type="checkbox" 
                           value="${key}" id="${uniqueId}" ${isSelected ? 'checked' : ''}
                           >
                    <label class="vlan-checkbox-label" for="${uniqueId}" onclick="event.stopPropagation()">
                        <span class="checkbox-custom"></span>
                        <span class="vlan-info">
                            <span class="vlan-name">${value}</span>
                            ${isNative ? '<span class="native-badge">⭐ Nativa</span>' : ''}
                        </span>
                    </label>
                </div>`;
        }).join('');
    }

    function renderIsolatedInterfacesTable() {
        const { interfacesIsolated } = elements;
        if (!interfacesIsolated) return;

        interfacesIsolated.innerHTML = state.interfaces_isolated
            .map(intf => `
                <tr>
                    <td>${intf.device__device_name || ''}</td>
                    <td>${intf.device__ip_address || ''}</td>
                    <td>${intf.interface_name || ''}</td>
                    <td>${formatDate(intf.isolation_date) || ''}</td>
                </tr>`
            ).join('');
    }

    // ================================
    // 🔹 EVENT HANDLERS
    // ================================
    function attachEventListeners() {
        attachModeSelectListeners();
        attachVlanSelectListeners();
        attachDropdownListeners();
    }

    function attachModeSelectListeners() {
        document.querySelectorAll('.mode-select').forEach(select => {
            select.addEventListener('change', function() {
                const row = this.closest('tr');
                const isTrunk = this.value === 'trunk';
                const allowedCell = row.querySelector('td:nth-child(4)');
                const nativeSelect = row.querySelector('.native-vlan-select');
                const interfaceId = row.getAttribute('data-interface-id');
                
                // Update the interface state immediately with new mode
                const interfaceIndex = state.interfaces.findIndex(intf => intf.id == interfaceId);
                if (interfaceIndex !== -1) {
                    state.interfaces[interfaceIndex].mode = this.value;
                    state.interfaces[interfaceIndex].modified = true;
                    
                    // Clear allowed VLANs when switching to access
                    if (!isTrunk) {
                        state.interfaces[interfaceIndex].allowed_vlans = [];
                    }
                }
                
                // Update row styling
                row.classList.toggle('trunk-configuration', isTrunk);
                
                if (isTrunk) {
                    // Switch to dropdown for trunk mode
                    const interface = state.interfaces.find(intf => intf.id == interfaceId);
                    const currentVlan = nativeSelect.value || (interface?.vlan ? String(interface.vlan) : '');
                    const allowedVlans = interface?.allowed_vlans || [];
                    
                    allowedCell.innerHTML = `
                        <div class="dropdown">
                            <button class="btn btn-outline-secondary dropdown-toggle compact-select" 
                                    type="button" onclick="toggleDropdown(this)">
                                <span class="selected-count">${allowedVlans.length} VLAN selezionate</span>
                            </button>
                            <div class="dropdown-menu vlan-checkbox-dropdown p-3" style="display: none;">
                                <div class="vlan-checkbox-header mb-2">
                                    <h6 class="mb-1">Seleziona VLAN Consentite</h6>
                                    <div class="d-flex gap-1">
                                        <button type="button" class="btn btn-sm btn-outline-primary select-all-vlans">
                                            <i class="fas fa-check"></i> Tutto
                                        </button>
                                        <button type="button" class="btn btn-sm btn-outline-secondary deselect-all-vlans">
                                            <i class="fas fa-times"></i> Nessuna
                                        </button>
                                    </div>
                                </div>
                                <div class="vlan-checkbox-list">
                                    ${generateVlanCheckboxes(interfaceId, currentVlan, allowedVlans)}
                                </div>
                            </div>
                        </div>
                    `;
                    
                    // Auto-configure allowed VLANs for trunk
                    if (nativeSelect.value) {
                        autoConfigureTrunkVlans(row);
                    }
                    
                    // Reattach event listeners for the new dropdown
                    attachDropdownListenersToRow(row);
                } else {
                    // Switch to static display for access mode
                    allowedCell.innerHTML = `
                        <div class="access-mode-display">
                            <span class="text-muted">
                                <i class="fas fa-ban me-1"></i>
                                Non applicabile
                            </span>
                            <div class="small text-muted">Modalità Access</div>
                        </div>
                    `;
                }
                
                // Force update the row status
                updateRowStatus(row);
            });
        });
    }

    function attachVlanSelectListeners() {
        document.querySelectorAll('.native-vlan-select').forEach(select => {
            select.addEventListener('change', function() {
                const row = this.closest('tr');
                const isTrunk = row.querySelector('.mode-select').value === 'trunk';
                const interfaceId = row.getAttribute('data-interface-id');
                
                // Update interface state with new native VLAN
                const interfaceIndex = state.interfaces.findIndex(intf => intf.id == interfaceId);
                if (interfaceIndex !== -1) {
                    state.interfaces[interfaceIndex].vlan = this.value;
                    state.interfaces[interfaceIndex].modified = true;
                }
                
                if (isTrunk) {
                    updateVlanCheckboxes(row);
                }
                
                updateRowStatus(row);
            });
        });
    }

    function attachDropdownListeners() {
        // Select All button
        document.querySelectorAll('.select-all-vlans').forEach(btn => {
            btn.addEventListener('click', function(e) {
                e.stopPropagation();
                const dropdown = this.closest('.vlan-checkbox-dropdown');
                const checkboxes = dropdown.querySelectorAll('.vlan-checkbox:not(:disabled)');
                checkboxes.forEach(checkbox => checkbox.checked = true);
                updateSelectedCount(this);
                updateInterfaceStateFromDropdown(this);
            });
        });

        // Deselect All button
        document.querySelectorAll('.deselect-all-vlans').forEach(btn => {
            btn.addEventListener('click', function(e) {
                e.stopPropagation();
                const dropdown = this.closest('.vlan-checkbox-dropdown');
                const checkboxes = dropdown.querySelectorAll('.vlan-checkbox:not(:disabled)');
                checkboxes.forEach(checkbox => checkbox.checked = false);
                updateSelectedCount(this);
                updateInterfaceStateFromDropdown(this);
            });
        });

        // Checkbox changes
        document.addEventListener('change', function(e) {
            if (e.target.classList.contains('vlan-checkbox')) {
                updateSelectedCount(e.target);
                updateInterfaceStateFromDropdown(e.target);
            }
        });
    }

    function attachDropdownListenersToRow(row) {
        const dropdown = row.querySelector('.dropdown');
        if (!dropdown) return;

        // Select All button
        const selectAllBtn = dropdown.querySelector('.select-all-vlans');
        if (selectAllBtn) {
            selectAllBtn.addEventListener('click', function(e) {
                e.stopPropagation();
                const dropdownMenu = this.closest('.vlan-checkbox-dropdown');
                const checkboxes = dropdownMenu.querySelectorAll('.vlan-checkbox:not(:disabled)');
                checkboxes.forEach(checkbox => checkbox.checked = true);
                updateSelectedCount(this);
                updateInterfaceStateFromDropdown(this);
            });
        }

        // Deselect All button
        const deselectAllBtn = dropdown.querySelector('.deselect-all-vlans');
        if (deselectAllBtn) {
            deselectAllBtn.addEventListener('click', function(e) {
                e.stopPropagation();
                const dropdownMenu = this.closest('.vlan-checkbox-dropdown');
                const checkboxes = dropdownMenu.querySelectorAll('.vlan-checkbox:not(:disabled)');
                checkboxes.forEach(checkbox => checkbox.checked = false);
                updateSelectedCount(this);
                updateInterfaceStateFromDropdown(this);
            });
        }
    }

    // Global function for dropdown toggle
    window.toggleDropdown = function(button) {
        closeAllDropdowns();
        const dropdown = button.nextElementSibling;
        if (dropdown && dropdown.classList.contains('vlan-checkbox-dropdown')) {
            dropdown.style.display = dropdown.style.display === 'none' ? 'block' : 'none';
        }
    };

    // Close when clicking outside
    document.addEventListener("click", function(event) {
        if (!event.target.closest(".dropdown")) {
            document.querySelectorAll('.vlan-checkbox-dropdown').forEach(dd => {
                dd.style.display = "none";
            });
        }
    });
    function updateSelectedCount(element) {
        const dropdown = element.closest('.dropdown');
        const checkboxes = dropdown.querySelectorAll('.vlan-checkbox:checked');
        const countSpan = dropdown.querySelector('.selected-count');
        countSpan.textContent = `${checkboxes.length} VLAN selezionate`;
    }

    function updateInterfaceStateFromDropdown(element) {
        const row = element.closest('tr');
        updateInterfaceState(row);
        updateRowStatus(row);
    }

    function autoConfigureTrunkVlans(row) {
        const nativeSelect = row.querySelector('.native-vlan-select');
        const nativeVlan = nativeSelect.value;
        const dropdown = row.querySelector('.dropdown');
        const checkboxes = dropdown.querySelectorAll('.vlan-checkbox');
        
        // Select all VLANs except the native one
        checkboxes.forEach(checkbox => {
            checkbox.checked = checkbox.value !== nativeVlan;
        });
        
        updateSelectedCount(dropdown.querySelector('.dropdown-toggle'));
        updateInterfaceState(row);
        updateRowStatus(row);
    }

    function updateVlanCheckboxes(row) {
        const nativeSelect = row.querySelector('.native-vlan-select');
        const nativeVlan = nativeSelect.value;
        const dropdown = row.querySelector('.dropdown');
        const checkboxes = dropdown.querySelectorAll('.vlan-checkbox');
        const checkboxItems = dropdown.querySelectorAll('.vlan-checkbox-item');
        
        // Update disabled state and styling
        checkboxes.forEach((checkbox, index) => {
            const isNative = checkbox.value === nativeVlan;
            // checkbox.disabled = isNative;
            // checkboxItems[index].classList.toggle('native-vlan-item', isNative);
            
            // Update the native badge in the label
            const label = checkboxItems[index].querySelector('.vlan-checkbox-label');
            const nativeBadge = label.querySelector('.native-badge');
            if (isNative && !nativeBadge) {
                label.querySelector('.vlan-info').innerHTML += '<span class="native-badge">⭐ Nativa</span>';
            } else if (!isNative && nativeBadge) {
                nativeBadge.remove();
            }
            
            // Deselect native VLAN if it was selected
            if (isNative) {
                checkbox.checked = false;
            }
        });
        
        updateSelectedCount(dropdown.querySelector('.dropdown-toggle'));
        updateInterfaceState(row);
        updateRowStatus(row);
    }

    function updateInterfaceState(row) {
        const interfaceId = row.getAttribute('data-interface-id');
        const modeSelect = row.querySelector('.mode-select');
        const nativeVlanSelect = row.querySelector('.native-vlan-select');
        
        const interfaceIndex = state.interfaces.findIndex(intf => intf.id == interfaceId);
        if (interfaceIndex !== -1) {
            let allowedVlans = [];
            
            // Only get allowed VLANs if in trunk mode
            if (modeSelect.value === 'trunk') {
                const dropdown = row.querySelector('.dropdown');
                if (dropdown) {
                    const checkboxes = dropdown.querySelectorAll('.vlan-checkbox:checked');
                    allowedVlans = Array.from(checkboxes).map(cb => cb.value);
                }
            }
            
            // Update native VLAN from select, not from DB
            const currentNativeVlan = nativeVlanSelect.value;
            
            state.interfaces[interfaceIndex].mode = modeSelect.value;
            state.interfaces[interfaceIndex].vlan = currentNativeVlan;
            state.interfaces[interfaceIndex].allowed_vlans = allowedVlans;
            
            // Mark as modified
            state.interfaces[interfaceIndex].modified = true;
            
            // Update the selected count display if in trunk mode
            if (modeSelect.value === 'trunk') {
                const dropdownToggle = row.querySelector('.dropdown-toggle');
                if (dropdownToggle) {
                    updateSelectedCount(dropdownToggle);
                }
            }
        }
    }

    function updateRowStatus(row) {
        const modeSelect = row.querySelector('.mode-select');
        const nativeVlanSelect = row.querySelector('.native-vlan-select');
        const statusCell = row.querySelector('.status-cell');
        const interfaceId = row.getAttribute('data-interface-id');
        
        const mode = modeSelect.value;
        const vlan = nativeVlanSelect.value;
        
        const interface = state.interfaces.find(intf => intf.id == interfaceId);
        const isModified = interface?.modified;
        
        let statusHTML = '';
        
        if (!mode) {
            statusHTML = '<span class="badge bg-secondary">Non configurato</span>';
        } else if (mode === 'access') {
            if (vlan) {
                const badgeClass = isModified ? 'bg-info' : 'bg-success';
                statusHTML = `<span class="badge ${badgeClass}">Access (VLAN ${state.vlans[vlan]})</span>`;
            } else {
                statusHTML = '<span class="badge bg-warning">Access - Seleziona VLAN</span>';
            }
        } else if (mode === 'trunk') {
            const badgeClass = isModified ? 'bg-info' : 'bg-primary';
            const nativeInfo = vlan ? ` - Nativa: ${state.vlans[vlan]}` : '';
            
            // Get allowed VLANs count from state
            const allowedCount = interface?.allowed_vlans?.length || 0;
            const allowedInfo = allowedCount > 0 ? ` - ${allowedCount} consentite` : ' - Nessuna VLAN consentita';
            
            statusHTML = `<span class="badge ${badgeClass}">Trunk${nativeInfo}${allowedInfo}</span>`;
        }
        
        // Add modification indicator
        if (isModified) {
            statusHTML += ' <i class="fas fa-edit text-warning ms-1" title="Modificato"></i>';
        }
        
        statusCell.innerHTML = statusHTML;
    }

    // ================================
    // 🔹 CONFIGURATION MANAGEMENT
    // ================================
    async function applyConfiguration() {
        const { errors, validRows } = validateConfiguration();
        if (errors.length > 0) {
            showToast('Errori di configurazione:\n' + errors.join('\n'), 'danger');
            return;
        }

        if (validRows === 0) {
            showToast('Nessuna configurazione valida da applicare', 'warning');
            return;
        }

        const modal = await showModalDialog({
            title: 'Conferma Assegnazione Interfacce/VLAN',
            message: `Sei sicuro di voler salvare le assegnazioni su questo apparato? ${validRows} interfacce valide verranno configurate.`,
            buttons: [
                { text: 'Cancella', class: 'btn-secondary', dismiss: true },
                { text: 'Si, Salva', class: 'btn-primary' }
            ]
        });

        if (modal.dismissed || modal.buttonIndex !== 1) return;

        const config = buildConfiguration();

        try {
            showLoadingOverlay();
            const response = await fetch('/api/device-config-api/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                },
                body: JSON.stringify(config)
            });

            const result = await response.json();
            if (result.status === 'success') {
                showToast(`Configurazione applicata con successo! ${validRows} interfacce configurate.`, 'success');
                loadDeviceInterfaces();
            } else {
                showToast(`Configurazione fallita: ${result.message}`, 'danger');
            }
        } catch (error) {
            showToast(`Errore di rete: ${error.message}`, 'danger');
        } finally {
            hideLoadingOverlay();
        }
    }

    function buildConfiguration() {
        const validInterfaces = Array.from(document.querySelectorAll('#interfaceTableBody tr'))
            .map(row => {
                const dropdown = row.querySelector('.dropdown');
                const checkboxes = dropdown ? dropdown.querySelectorAll('.vlan-checkbox:checked') : [];
                const allowedVlans = Array.from(checkboxes).map(cb => cb.value);
                
                return {
                    id: row.dataset.interfaceId,
                    interface_name: row.cells[0].textContent,
                    vlan: row.querySelector('.native-vlan-select')?.value,
                    mode: row.querySelector('.mode-select')?.value,
                    allowed_vlans: allowedVlans
                };
            })
            .filter(i => {
                // Filter only valid rows based on mode
                if (i.mode === 'access') {
                    return i.vlan; // Must have native VLAN
                } else if (i.mode === 'trunk') {
                    return i.vlan && i.allowed_vlans.length > 0; // Must have native VLAN and at least one allowed VLAN
                }
                return false;
            });

        return {
            device_id: state.currentDevice,
            interfaces: validInterfaces
        };
    }

    function validateConfiguration() {
        const errors = [];
        let validRows = 0;

        state.interfaces.forEach(intf => {
            if (intf.mode === 'access') {
                if (intf.vlan) {
                    validRows++;
                } else {
                    errors.push(`Interfaccia ${intf.interface_name}: Seleziona una VLAN nativa per modalità Access`);
                }
            } else if (intf.mode === 'trunk') {
                if (intf.vlan && intf.allowed_vlans && intf.allowed_vlans.length > 0) {
                    validRows++;
                } else {
                    if (!intf.vlan) {
                        errors.push(`Interfaccia ${intf.interface_name}: Seleziona una VLAN nativa per modalità Trunk`);
                    }
                    if (!intf.allowed_vlans || intf.allowed_vlans.length === 0) {
                        errors.push(`Interfaccia ${intf.interface_name}: Seleziona almeno una VLAN consentita per modalità Trunk`);
                    }
                }
            }
        });

        return { errors, validRows };
    }

    // ================================
    // 🔹 UTILITY FUNCTIONS
    // ================================
    function getInterfaceStatus(interface) {
        if (!interface.mode) {
            return '<span class="badge bg-secondary">Non configurato</span>';
        }
        
        if (interface.mode === 'access') {
            if (interface.vlan) {
                const badgeClass = interface.modified ? 'bg-info' : 'bg-success';
                return `<span class="badge ${badgeClass}">Access (VLAN ${state.vlans[interface.vlan]})</span>`;
            } else {
                return '<span class="badge bg-warning">Access - Seleziona VLAN</span>';
            }
        }
        
        if (interface.mode === 'trunk') {
            const allowedCount = interface.allowed_vlans ? interface.allowed_vlans.length : 0;
            const nativeInfo = interface.vlan ? ` - Nativa: ${state.vlans[interface.vlan]}` : '';
            const allowedInfo = allowedCount > 0 ? ` - ${allowedCount} consentite` : ' - Nessuna VLAN consentita';
            const badgeClass = interface.modified ? 'bg-info' : 'bg-primary';
            
            let status = `<span class="badge ${badgeClass}">Trunk${nativeInfo}${allowedInfo}</span>`;
            if (interface.modified) {
                status += ' <i class="fas fa-edit text-warning ms-1" title="Modificato"></i>';
            }
            return status;
        }
        
        return '<span class="badge bg-secondary">Non configurato</span>';
    }

    function formatDate(dateString) {
        if (!dateString) return '';
        const date = new Date(dateString);
        return date.toLocaleString('it-IT', {
            day: '2-digit',
            month: 'short',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit'
        });
    }

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    function showModalDialog({ title, message, buttons }) {
        return new Promise((resolve) => {
            const modal = document.createElement('div');
            modal.className = 'modal fade';
            modal.tabIndex = -1;
            modal.innerHTML = `
                <div class="modal-dialog">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title">${title}</h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
                        </div>
                        <div class="modal-body">
                            <p>${message}</p>
                        </div>
                        <div class="modal-footer">
                            ${buttons.map((btn, index) => 
                                `<button type="button" class="btn ${btn.class || 'btn-secondary'}" 
                                    ${btn.dismiss ? 'data-bs-dismiss="modal"' : ''}
                                    data-btn-index="${index}">
                                    ${btn.text}
                                </button>`
                            ).join('')}
                        </div>
                    </div>
                </div>
            `;

            document.body.appendChild(modal);
            const bsModal = new bootstrap.Modal(modal);
            bsModal.show();

            modal.addEventListener('click', (e) => {
                const button = e.target.closest('[data-btn-index]');
                if (button) {
                    const index = parseInt(button.getAttribute('data-btn-index'));
                    bsModal.hide();
                    resolve({
                        buttonIndex: index,
                        buttonText: buttons[index].text,
                        dismissed: false
                    });
                }
            });

            modal.addEventListener('hidden.bs.modal', () => {
                document.body.removeChild(modal);
                resolve({ dismissed: true });
            });
        });
    }

    function showToast(message, type = 'info') {
        const toastEl = document.getElementById('statusToast');
        const toastBody = toastEl.querySelector('.toast-body');
        const toastInstance = new bootstrap.Toast(toastEl);
        
        toastEl.className = 'toast';
        if (type === 'success') {
            toastEl.style.background = 'linear-gradient(135deg, #28a745, #20c997)';
        } else if (type === 'danger') {
            toastEl.style.background = 'linear-gradient(135deg, #dc3545, #e83e8c)';
        } else if (type === 'warning') {
            toastEl.style.background = 'linear-gradient(135deg, #ffc107, #fd7e14)';
        } else {
            toastEl.style.background = 'var(--primary-gradient)';
        }
        
        toastBody.textContent = message;
        toastBody.style.color = 'white';
        toastInstance.show();
    }

    function showLoadingOverlay() {
        elements.loadingOverlay?.classList.add('active');
    }

    function hideLoadingOverlay() {
        elements.loadingOverlay?.classList.remove('active');
    }
});