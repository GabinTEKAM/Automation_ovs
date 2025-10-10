document.addEventListener('DOMContentLoaded', function() {
    // Prevent PerfectScrollbar initialization errors by ensuring elements exist
    try {
        // Override global PerfectScrollbar errors if they occur
        const originalConsoleError = console.error;
        console.error = function(...args) {
            const message = args[0];
            if (typeof message === 'string' && message.includes('PerfectScrollbar')) {
                console.warn('PerfectScrollbar initialization skipped - element not found');
                return;
            }
            originalConsoleError.apply(console, args);
        };
        
        // ================================
        // 🔹 INITIALIZATION
        // ================================
        const elements = initializeElements();
        const state = initializeState();
        const modals = initializeModals();

    // Event listeners
    setupEventListeners();

    // Initialize tooltips
    initializeTooltips();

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

    function initializeTooltips() {
        // Initialize Bootstrap tooltips
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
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
        
        showLoadingOverlay("Verifica raggiungibilità del dispositivo...", "Attendere mentre la connessione viene verificata...");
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
        const { deviceSelect } = elements;
        state.currentDevice = deviceSelect.value;

        try {
            showLoadingOverlay("Caricamento interfacce...", "Attendere mentre le interfacce vengono caricate...");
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
            showLoadingOverlay("Rilevamento interfacce...", "Attendere mentre le interfacce vengono rilevate...");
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
            const isAccess = intf.mode === 'access';

            return `
                <tr data-interface-id="${intf.id}" class="${isTrunk ? 'trunk-configuration' : ''}">
                    <td class="fw-bold">${intf.interface_name}</td>
                    <td>
                        <select class="form-select mode-select compact-select" id ="modeSelect_${intf.id}" name="mode_${intf.id}">
                            <option value="">-- Seleziona Mode --</option>
                            <option value="access" ${intf.mode === 'access' ? 'selected' : ''}>Access</option>
                            <option value="trunk" ${intf.mode === 'trunk' ? 'selected' : ''}>Trunk</option>
                        </select>
                    </td>
                    <td>${isAccess ? 
                        `<select class="form-select native-vlan-select compact-select" id="nativeVlanSelect_${intf.id}" name="native_vlan_${intf.id}">
                            <option value="">--Seleziona una VLAN--</option>
                            ${generateVlanOptions(currentVlan)}
                        </select>` : 
                        `<div class="access-mode-display">
                            <span class="text-muted">
                                <i class="fas fa-ban me-1"></i>
                                Non applicabile
                            </span>
                        </div>`
                    }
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
            const isSelected = allowedVlans.includes(Number(key));
            const isNative = currentVlan === String(key);
            const uniqueId = `vlan-${interfaceId}-${key}`;
            
            return `
                <div class="vlan-checkbox-item ${isNative ? 'native-vlan-item' : ''}">
                    <input class="vlan-checkbox" type="checkbox" name="vlan_${interfaceId}_${key}"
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
                    <td>${intf.device_name || ''}</td>
                    <td>${intf.device_ip || ''}</td>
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
                const isAccess = this.value === 'access';
                const allowedCell = row.querySelector('td:nth-child(4)');
                const nativeCell = row.querySelector('td:nth-child(3)');
                const nativeSelect = row.querySelector('.native-vlan-select');
                const interfaceId = row.getAttribute('data-interface-id');
                
                // Update the interface state immediately with new mode
                const interfaceIndex = state.interfaces.findIndex(intf => intf.id == interfaceId);
                if (interfaceIndex !== -1) {
                    state.interfaces[interfaceIndex].mode = this.value;
                    state.interfaces[interfaceIndex].modified = true;
                    
                    if (!this.value || this.value === '') {
                        // Reset mode: clear both native VLAN and allowed VLANs
                        state.interfaces[interfaceIndex].vlan = '';
                        state.interfaces[interfaceIndex].allowed_vlans = [];
                    } else if (!isTrunk) {
                        // Access mode: clear allowed VLANs
                        state.interfaces[interfaceIndex].allowed_vlans = [];
                    } else {
                        // Trunk mode: clear native VLAN
                        state.interfaces[interfaceIndex].vlan = '';
                    }
                }
                
                // Update native VLAN cell (3rd column) based on mode
                if (isAccess) {
                    // Access mode: show VLAN select
                    const interface = state.interfaces.find(intf => intf.id == interfaceId);
                    const currentVlan = interface?.vlan ? String(interface.vlan) : '';
                    
                    nativeCell.innerHTML = `
                        <select class="form-select native-vlan-select compact-select" id="nativeVlanSelect_${interfaceId}" name="native_vlan_${interfaceId}">
                            <option value="">--Seleziona una VLAN--</option>
                            ${generateVlanOptions(currentVlan)}
                        </select>
                    `;
                    
                    // Reattach event listeners for the new select
                    const newSelect = nativeCell.querySelector('.native-vlan-select');
                    if (newSelect) {
                        newSelect.addEventListener('change', function() {
                            const row = this.closest('tr');
                            const interfaceId = row.getAttribute('data-interface-id');
                            const interfaceIndex = state.interfaces.findIndex(intf => intf.id == interfaceId);
                            if (interfaceIndex !== -1) {
                                state.interfaces[interfaceIndex].vlan = this.value;
                                state.interfaces[interfaceIndex].modified = true;
                            }
                            updateRowStatus(row);
                        });
                    }
                } else {
                    // Trunk or no mode: show "Non applicabile"
                    nativeCell.innerHTML = `
                        <div class="access-mode-display">
                            <span class="text-muted">
                                <i class="fas fa-ban me-1"></i>
                                Non applicabile
                            </span>
                        </div>
                    `;
                }
                
                // Handle native VLAN select based on mode (for existing selects)
                if (nativeSelect) {
                    if (isTrunk) {
                        // Trunk mode: disable and clear native VLAN
                        nativeSelect.disabled = true;
                        nativeSelect.value = '';
                    } else if (!this.value || this.value === '') {
                        // No mode selected: disable and clear native VLAN
                        nativeSelect.disabled = true;
                        nativeSelect.value = '';
                    } else {
                        // Access mode: enable native VLAN
                        nativeSelect.disabled = false;
                    }
                }
                
                // Update row styling
                row.classList.toggle('trunk-configuration', isTrunk);
                
                if (isTrunk) {
                    // Switch to dropdown for trunk mode
                    const interface = state.interfaces.find(intf => intf.id == interfaceId);
                    const currentVlan = ''; // No native VLAN for trunk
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
                    
                    // Initialize allowed VLANs for trunk if none exist
                    if (allowedVlans.length === 0) {
                        // Only auto-configure if switching from a mode with no VLANs
                        const prevInterface = state.interfaces.find(intf => intf.id == interfaceId);
                        if (!prevInterface?.allowed_vlans || prevInterface.allowed_vlans.length === 0) {
                            autoConfigureTrunkVlans(row);
                        }
                    } else {
                        // Update the interface state with existing VLANs
                        updateInterfaceState(row);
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
                        </div>
                    `;
                }
                
                // Force update the row status after all changes
                setTimeout(() => {
                    updateRowStatus(row);
                }, 10);
            });
        });
    }

    function attachVlanSelectListeners() {
        document.querySelectorAll('.native-vlan-select').forEach(select => {
            select.addEventListener('change', function() {
                const row = this.closest('tr');
                const isTrunk = row.querySelector('.mode-select').value === 'trunk';
                const interfaceId = row.getAttribute('data-interface-id');
                
                // Skip processing for trunk interfaces (native VLAN should be disabled)
                if (isTrunk) {
                    return;
                }
                
                // Update interface state with new native VLAN
                const interfaceIndex = state.interfaces.findIndex(intf => intf.id == interfaceId);
                if (interfaceIndex !== -1) {
                    state.interfaces[interfaceIndex].vlan = this.value;
                    state.interfaces[interfaceIndex].modified = true;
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

    // Global function for dropdown toggle (anchored absolute; dynamic up/center/down; safe fallback)
    window.toggleDropdown = function (button) {
        const menu = button.nextElementSibling;
        if (!menu || !menu.classList.contains('vlan-checkbox-dropdown')) return;

        // Toggle close if the same menu is open
        if (menu.style.display === 'block') {
            menu.style.display = 'none';
            const row0 = button.closest('tr');
            if (row0) row0.classList.remove('row-has-open-dropdown');
            return;
        }

        // Close others
        closeAllDropdowns();

        // Open (but invisible) so we can measure its height
        menu.style.display = 'block';
        menu.style.visibility = 'hidden';
        
        // Reset any previous height constraints before measuring
        menu.style.maxHeight = '';
        menu.style.overflowY = '';

        // Ensure we're anchored to the button container (absolute)
        menu.style.position = 'absolute';
        menu.style.left = '0px';   // align with button
        menu.style.bottom = '';    // clear any leftovers
        menu.style.top = '';       // we'll set a numeric top

        // Measurements
        const vh   = window.innerHeight;
        const btnR = button.getBoundingClientRect();
        const menuH = menu.offsetHeight;
        const btnH  = button.offsetHeight;

        // Decide vertical mode by viewport thirds
        const midY = (btnR.top + btnR.bottom) / 2;
        const topThird = vh / 3, bottomThird = 2 * vh / 3;

        let topPx; // top relative to the .dropdown container (button’s parent)
        if (midY < topThird) {
            // Check if there's enough space below
            const spaceBelow = vh - btnR.bottom;
            if (spaceBelow >= menuH + 10) {
                // open DOWN
                topPx = btnH + 4;                 // ~ top:100% + 4px
            } else {
                // Limited space - constrain height and open down
                topPx = btnH + 4;
                const maxHeight = Math.max(spaceBelow - 20, 200);
                menu.style.maxHeight = `${maxHeight}px`;
                menu.style.overflowY = 'auto';
            }
        } else if (midY > bottomThird) {
            // Check if there's enough space above
            const spaceAbove = btnR.top;
            if (spaceAbove >= menuH + 10) {
                // open UP
                topPx = -menuH - 4;               // menu sits above the button
            } else {
                // Limited space - constrain height and open up
                const maxHeight = Math.max(spaceAbove - 20, 200);
                menu.style.maxHeight = `${maxHeight}px`;
                menu.style.overflowY = 'auto';
                topPx = -maxHeight - 4;
            }
        } else {
            // CENTER around the button - check available space
            const spaceAbove = btnR.top;
            const spaceBelow = vh - btnR.bottom;
            
            if (spaceBelow >= menuH + 10) {
                topPx = btnH + 4;
            } else if (spaceAbove >= menuH + 10) {
                topPx = -menuH - 4;
            } else if (spaceBelow > spaceAbove) {
                // More space below
                topPx = btnH + 4;
                const maxHeight = Math.max(spaceBelow - 20, 200);
                menu.style.maxHeight = `${maxHeight}px`;
                menu.style.overflowY = 'auto';
            } else {
                // More space above
                const maxHeight = Math.max(spaceAbove - 20, 200);
                menu.style.maxHeight = `${maxHeight}px`;
                menu.style.overflowY = 'auto';
                topPx = -maxHeight - 4;
            }
        }

        // Apply absolute coordinates
        menu.style.top = `${topPx}px`;
        menu.style.visibility = 'visible';

        // Raise the row (visual)
        const row = button.closest('tr');
        if (row) row.classList.add('row-has-open-dropdown');

        // If a scrollable ancestor clips the menu, fall back to fixed just for this open
        const rect = menu.getBoundingClientRect();
        const clipped = rect.top < 8 || rect.bottom > (vh - 8);
        const hasClippingAncestor = (function () {
            let el = menu.parentElement;
            while (el && el !== document.body) {
            const cs = getComputedStyle(el);
            if (/(auto|hidden|scroll)/.test(cs.overflow + cs.overflowY + cs.overflowX)) return true;
            el = el.parentElement;
            }
            return false;
        })();

        if (clipped && hasClippingAncestor) {
            // Switch to fixed so it can escape the clipping container
            menu.style.position = 'fixed';
            // Compute viewport coords (down/up/center) similarly
            let targetTop;
            if (midY < topThird) {
            targetTop = btnR.bottom + 4;
            if (targetTop + menuH > vh - 8) targetTop = Math.max(8, btnR.top - menuH - 4);
            } else if (midY > bottomThird) {
            targetTop = Math.max(8, btnR.top - menuH - 4);
            if (targetTop < 8) targetTop = Math.min(vh - menuH - 8, btnR.bottom + 4);
            } else {
            targetTop = Math.max(8, Math.min((vh - menuH) / 2, vh - menuH - 8));
            }
            menu.style.top = `${Math.round(targetTop)}px`;

            // Keep it visually aligned with the button (clamp inside viewport)
            let left = btnR.left;
            const menuW = menu.offsetWidth, vw = window.innerWidth;
            if (left + menuW > vw - 8) left = vw - menuW - 8;
            if (left < 8) left = 8;
            menu.style.left = `${Math.round(left)}px`;
        }

        // Cap list height at ~6 items (no page jump)
        const list = menu.querySelector('.vlan-checkbox-list');
        if (list) {
            const items = list.querySelectorAll('.vlan-checkbox-item').length;
            if (items > 6) {
            const rowH = 36; // adjust if your row height differs
            list.style.maxHeight = `${rowH * 6 + 8}px`;
            list.style.overflowY = 'auto';
            } else {
            list.style.maxHeight = '';
            list.style.overflowY = '';
            }
        }
    };


    // Enhanced close function
    function closeAllDropdowns() {
        document.querySelectorAll('.vlan-checkbox-dropdown').forEach(dropdown => {
            dropdown.style.display = 'none';
            // Reset any height constraints that were applied
            dropdown.style.maxHeight = '';
            dropdown.style.overflowY = '';
        });
        document.querySelectorAll('#interfaceTable tbody tr').forEach(tr => {
            tr.classList.remove('row-has-open-dropdown');
        });
    }

    // Update the existing closeAllDropdowns function
    window.closeAllDropdowns = closeAllDropdowns;
    window.addEventListener('scroll', closeAllDropdowns, true);
    window.addEventListener('resize', closeAllDropdowns);


    // ================================
    // 🔹 UTILITY FUNCTIONS
    // ================================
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
        const dropdown = row.querySelector('.dropdown');
        const checkboxes = dropdown.querySelectorAll('.vlan-checkbox');
        
        // Select all VLANs for trunk mode (no native VLAN restrictions)
        checkboxes.forEach(checkbox => {
            checkbox.checked = true;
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
                    allowedVlans = Array.from(checkboxes).map(cb => Number(cb.value));
                }
            }
            
            // Update native VLAN from select, but clear it for trunk mode
            let currentNativeVlan = '';
            if (modeSelect.value === 'access' && nativeVlanSelect) {
                currentNativeVlan = nativeVlanSelect.value;
            }
            // For trunk mode or no mode, native VLAN should be empty
            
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
        
        // Get interface state from the interfaces array
        const interface = state.interfaces.find(intf => intf.id == interfaceId);
        const isModified = interface?.modified;
        
        // Get VLAN value based on mode
        let vlan = '';
        if (mode === 'access' && nativeVlanSelect) {
            vlan = nativeVlanSelect.value;
        } else if (mode === 'access' && interface?.vlan) {
            vlan = interface.vlan;
        }
        
        let statusHTML = '';
        
        if (!mode) {
            if (isModified) {
                statusHTML = '<span class="badge bg-info">Reset - Interfaccia verrà resettata</span>';
            } else {
                statusHTML = '<span class="badge bg-secondary">Non configurato</span>';
            }
        } else if (mode === 'access') {
            if (vlan) {
                const badgeClass = isModified ? 'bg-info' : 'bg-success';
                statusHTML = `<span class="badge ${badgeClass}">Access (VLAN ${state.vlans[vlan]})</span>`;
            } else {
                statusHTML = '<span class="badge bg-warning">Access - Seleziona VLAN</span>';
            }
        } else if (mode === 'trunk') {
            // Get allowed VLANs count from state
            const allowedCount = interface?.allowed_vlans?.length || 0;
            
            if (allowedCount > 0) {
                const badgeClass = isModified ? 'bg-info' : 'bg-success';
                const allowedInfo = ` - ${allowedCount} consentite`;
                statusHTML = `<span class="badge ${badgeClass}">Trunk${allowedInfo}</span>`;
            } else {
                statusHTML = '<span class="badge bg-warning">Trunk - Seleziona VLAN consentite</span>';
            }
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
            message: `Sei sicuro di voler salvare le assegnazioni su questo apparato?`,
            buttons: [
                { text: 'Cancella', class: 'btn-secondary', dismiss: true },
                { text: 'Si, Salva', class: 'btn-primary' }
            ]
        });

        if (modal.dismissed || modal.buttonIndex !== 1) return;

        const config = buildConfiguration(); 
        console.log("Applying configuration:", config);

        try {
            showLoadingOverlay("Applicazione configurazione...", "Attendere mentre le interfacce vengono configurate...");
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
                showToast(`Configurazione applicata con successo!`, 'success');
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
                // Get the interface state to check if it's modified
                const interfaceState = state.interfaces.find(intf => intf.id == i.id);
                const isModified = interfaceState?.modified || false;
                
                // Include modified interfaces with no mode (for reset)
                if (!i.mode || i.mode === '') {
                    return isModified; // Include only if modified
                }
                
                // Filter valid configured interfaces
                if (i.mode === 'access') {
                    return i.vlan; // Must have native VLAN
                } else if (i.mode === 'trunk') {
                    return i.allowed_vlans.length > 0; // Must have at least one allowed VLAN (no native VLAN required)
                }
                
                return false;
            });
        console.log("Valid interfaces to apply:", validInterfaces);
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
                // For trunk mode, only check that at least one VLAN is allowed (no native VLAN required)
                if (intf.allowed_vlans && intf.allowed_vlans.length > 0) {
                    validRows++;
                } else {
                    errors.push(`Interfaccia ${intf.interface_name}: Seleziona almeno una VLAN consentita per modalità Trunk`);
                }
            } else if ((!intf.mode || intf.mode === '') && intf.modified) {
                // Reset interfaces (modified but no mode) are valid
                validRows++;
            }
        });

        return { errors, validRows };
    }

    // ================================
    // 🔹 UTILITY FUNCTIONS
    // ================================
    function getInterfaceStatus(interface) {
        if (!interface.mode) {
            if (interface.modified) {
                return '<span class="badge bg-info">Reset - Interfaccia verrà resettata</span>';
            }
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
            
            if (allowedCount > 0) {
                const badgeClass = interface.modified ? 'bg-info' : 'bg-success';
                const allowedInfo = ` - ${allowedCount} consentite`;
                let status = `<span class="badge ${badgeClass}">Trunk${allowedInfo}</span>`;
                if (interface.modified) {
                    status += ' <i class="fas fa-edit text-warning ms-1" title="Modificato"></i>';
                }
                return status;
            } else {
                return '<span class="badge bg-warning">Trunk - Seleziona VLAN consentite</span>';
            }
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
            modal.setAttribute('role', 'dialog');
            modal.setAttribute('aria-labelledby', 'modalTitle');
            modal.setAttribute('aria-describedby', 'modalBody');
            modal.innerHTML = `
                <div class="modal-dialog">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title" id="modalTitle">${title}</h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
                        </div>
                        <div class="modal-body" id="modalBody">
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
            const bsModal = new bootstrap.Modal(modal, {
                backdrop: 'static',
                keyboard: true,
                focus: true
            });
            
            // Resolve aria-hidden focus issue
            modal.addEventListener('shown.bs.modal', () => {
                const firstButton = modal.querySelector('.modal-footer .btn:last-child');
                if (firstButton) {
                    firstButton.focus();
                }
            });
            
            bsModal.show();

            modal.addEventListener('click', (e) => {
                const button = e.target.closest('[data-btn-index]');
                if (button) {
                    const index = parseInt(button.getAttribute('data-btn-index'));
                    modal.resolved = true;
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
                if (!modal.resolved) {
                    resolve({ dismissed: true });
                }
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

    function showLoadingOverlay(title = "Verifica raggiungibilità del dispositivo...", message = "Attendere mentre la connessione viene verificata...") {
        if (window.showGlobalLoading) {
            window.showGlobalLoading(title, message);
        }
    }

    function hideLoadingOverlay() {
        if (window.hideGlobalLoading) {
            window.hideGlobalLoading();
        }
    }
    
    } catch (error) {
        console.error('Error initializing interfaces manager:', error);
    }
});