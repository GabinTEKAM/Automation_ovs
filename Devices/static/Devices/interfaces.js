
document.addEventListener('DOMContentLoaded', function() {
    // Initialize components
    const deviceSelect = document.getElementById('deviceSelect');
    // const csvImportForm = document.getElementById('csvImportForm');
    const csvCard = document.getElementById('csvCard');
    const interfaceConfigCard = document.getElementById('interfaceConfigCard');
    const interfaceIsolatedCard = document.getElementById('interfaceIsolatedCard');
    const interfacesIsolated = document.getElementById('interfacesIsolated');
    const interfaceTableBody = document.getElementById('interfaceTableBody');
    const deviceStatusCard = document.getElementById('deviceStatusCard');
    const applyConfigBtn = document.getElementById('applyConfigBtn');
    const csvPreviewModal = new bootstrap.Modal('#csvPreviewModal');
    const statusToast = new bootstrap.Toast('#statusToast');
    const loadingOverlay = document.getElementById('loadingOverlay');
    const statusUrlTemplate = deviceSelect.dataset.statusUrlTemplate;
    const interfaceUrlTemplate = deviceSelect.dataset.interfaceUrlTemplate;
    // Application state
    const state = {
        currentDevice: null,
        interfaces: [],
        vlans: {},
        csvData: []
    };


    // csvImportForm.addEventListener('submit', handleCsvImport);
    applyConfigBtn.addEventListener('click', applyConfiguration);
    document.getElementById('applyCsvBtn').addEventListener('click', applyValidCsvEntries);
    // document.getElementById('resetConfigBtn').addEventListener('click', resetInterfaceConfig);
    

    // Prevent default form submission
    deviceSelectForm.addEventListener('submit', function(e) {
        e.preventDefault();
    });
    // Main functions
    async function loadDeviceInterfaces() {
        state.currentDevice = deviceSelect.value;
        

        try {
            showLoadingOverlay();
            const response = await fetch(`/api/device-config-api/?device_id=${state.currentDevice}`);
            const data = await response.json();
            
            if (data.status === 'success') {
                state.interfaces = data.interfaces || [];
                state.vlans = data.vlans || {};
                state.interfaces_isolated = data.interfaces_isolated || {};

                
                // Remove any existing "no interfaces" card
                document.getElementById('noInterfacesCard')?.remove();
                
                if (state.interfaces.length > 0) {
                    renderInterfaceTable();
                    interfaceConfigCard.style.display = 'block';
                    // Show CSV import section since we have interfaces
                    // document.querySelector('.csv-import-card').style.display = 'block';
                } else {
                    // Hide the interface config card and show "no interfaces" message
                    interfaceConfigCard.style.display = 'none';
                    // Hide CSV import section when no interfaces
                    // document.querySelector('.csv-import-card').style.display = 'none';
                    
                    // Create and show the "no interfaces" card
                    const noInterfacesCard = document.createElement('div');
                    noInterfacesCard.id = 'noInterfacesCard';
                    noInterfacesCard.className = 'card mt-3';
                    noInterfacesCard.innerHTML = `
                        <div class="card-header bg-warning text-white">
                            <h5><i class="fas fa-exclamation-triangle"></i> Interfacce Apparato  non rilevate </h5>
                        </div>
                        <div class="card-body">
                            <button id="discoverInterfacesBtn" class="btn btn-primary">
                                <i class="fas fa-search"></i> Esegui Discovery Interfacce 
                            </button>
                        </div>
                    `;
                    
                    // Insert after the device selection card
                    document.querySelector('.device-selection-card').after(noInterfacesCard);
                    
                    // Add event listener to the discover button
                    document.getElementById('discoverInterfacesBtn')?.addEventListener('click', discoverInterfaces);
                }
                if (state.interfaces_isolated.length > 0) {
                    renderIsolatedInterfacesTable()
                    interfaceIsolatedCard.style.display = "block";
                }
                else interfaceIsolatedCard.style.display = "none";

            } else {
                showToast(data.message || 'Caricamento Dati Apparato Fallito', 'danger');
            }
        } catch (error) {
            showToast(`Network error: ${error.message}`, 'danger');
        } finally {
            hideLoadingOverlay();
        }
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
            console.log('Discovery response status:', response.status);
            console.log('Full response:', response);

            if (response.ok) {
                console.log('Discovery successful:', response);

                showToast('Interfacce rilevate con successo!', 'success');
                // Reload interfaces after a short delay to allow discovery to complete
                setTimeout(loadDeviceInterfaces, 2000);
            } else {

                showToast(`Rilevamento delle interfacce fallito: ${response.message}`, 'danger');
            }
        } catch (error) {
            console.log('Network error:', error);
            console.log('Full error details:', error);
            showToast(`Network error: ${error.message}`, 'danger');
        } finally {
            console.log('Discovery process completed');
            hideLoadingOverlay();
        }
    }

    function renderInterfaceTable() {
        interfaceTableBody.innerHTML = state.interfaces.map(intf =>{ 
            // Find current VLAN selection
            const currentVlan = intf.vlan ? String(intf.vlan) : '';
            return( 
            `<tr data-interface-id="${intf.id}">
                <td>${intf.interface_name}</td>
                <td>
                    <select class="form-select mode-select">
                        <option value="">-- Select Mode --</option>
                        <option value="access" ${intf.mode === 'access' ? 'selected' : ''} ${'selected'}>Access</option>
                        <option value="trunk" ${intf.mode === 'trunk' ? 'selected' : ''}>Trunk</option>
                    </select>
                </td>
                <td>
                    <select class="form-select vlan-select">
                        <option value="">-- Select VLAN --</option>
                        ${Object.entries(state.vlans).map(([key, value]) => `
                            <option value="${key}" 
                                ${currentVlan === String(key) ? 'selected' : ''}>
                                    ${value}
                            </option>
                        `).join('')}
                    </select>
                </td>
                
                <td class="status-cell">
                    ${intf.vlan && intf.mode ? 
                        `<span class="badge bg-success">${intf.mode} (VLAN ${state.vlans[intf.vlan]})</span>` : 
                        '<span class="badge bg-secondary">Non configurato</span>'}
                </td>
            </tr>`)
        }).join('');

        // Add event listeners for real-time updates
        document.querySelectorAll('.vlan-select, .mode-select').forEach(select => {
            select.addEventListener('change', updateRowStatus);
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

    function updateRowStatus(event) {
        const row = event.target.closest('tr');
        const vlanSelect = row.querySelector('.vlan-select');
        const modeSelect = row.querySelector('.mode-select');
        
        if (vlanSelect.value && modeSelect.value) {
            row.querySelector('.status-cell').innerHTML = `
                <span class="badge bg-info">
                    <i class="fas fa-pencil-alt"></i> Pending
                </span>
              ${modeSelect.value === "access" ?  `<div class="small text-muted">${modeSelect.value} - VLAN ${vlanSelect.options[vlanSelect.selectedIndex].text}</div>` : ''}
            `;
        } else {
            row.querySelector('.status-cell').innerHTML = `
                <span class="badge bg-warning">
                    <i class="fas fa-exclamation-triangle"></i> Incomplete
                </span>
            `;
        }
    }

    function renderIsolatedInterfacesTable() {
        if (!interfacesIsolated) return;
        interfacesIsolated.innerHTML = state.interfaces_isolated
            .map(intf => {
                return `
                <tr>
                    <td>${intf.device__device_name || ''}</td>
                    <td>${intf.device__ip_address || ''}</td>
                    <td>${intf.interface_name || ''}</td>
                    <td>${formatDate(intf.isolation_date) || ''}</td>
                </tr>`;
            }).join('');
    }

    // Helper function to format date (you might need to adjust this based on your date format)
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

    async function handleCsvImport(event) {
        event.preventDefault();
        
        if (!state.currentDevice) {
            showToast('Seleziona prima un apparato', 'warning');
            return;
        }

        const csvFile = document.getElementById('csvFile').files[0];
        if (!csvFile) {
            showToast('Seleziona un file CSV', 'warning');
            return;
        }

        try {
            showLoadingOverlay();
            const formData = new FormData();
            formData.append('device_id', state.currentDevice);
            formData.append('csv_file', csvFile);

            const response = await fetch('/api/csv-import/', {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': getCookie('csrftoken')
                }
            });

            const data = await response.json();
            if (data.status === 'success') {
                state.csvData = data.results;
                showCsvPreview();
            } else {
                showToast(data.message || "Errore durante l'elaborazione del CSV", 'danger');
            }
        } catch (error) {
            showToast(`Importazione CSV fallita: ${error.message}`, 'danger');
        } finally {
            hideLoadingOverlay();
        }
    } 

    function showCsvPreview() {
        const previewBody = document.getElementById('csvPreviewBody');
        
        previewBody.innerHTML = state.csvData.map(item => {
            // Skip error rows (they'll be handled separately)
            if (item.error) {
                return `
                <tr class="table-danger">
                    <td colspan="5">
                        <i class="fas fa-exclamation-triangle"></i> 
                        Error in row ${item.row_num}: ${item.error}
                        <pre>${JSON.stringify(item.raw_data, null, 2)}</pre>
                    </td>
                </tr>`;
            }

            // Build interface display
            const intfDisplay = item.interface_match ? 
                `${item.interface_match.interface_name} ✅` : 
                'No match ❌';
            
            // Build VLAN display
            const vlanDisplay = item.vlan.valid ? 
                `${item.vlan.display_value} ✅` : 
                `${item.vlan.input} ❌ (Invalid VLAN)`;
            
            // Build mode display
            const modeDisplay = item.mode ? 
                `${item.mode} ✅` : 
                'Invalid ❌';
            
            return `
            <tr class="${item.valid ? '' : 'table-warning'}">
                <td>${item.raw_interface}</td>
                <td>${intfDisplay}</td>
                <td class="${item.vlan.valid ? '' : 'text-danger'}">
                    ${vlanDisplay}
                </td>
                <td class="${item.mode ? '' : 'text-danger'}">
                    ${modeDisplay}
                </td>
                <td>
                    ${item.valid ? 
                        '<span class="badge bg-success">Valid</span>' : 
                        '<span class="badge bg-danger">Invalid</span>'}
                </td>
            </tr>`;
        }).join('');

        // Show the modal
        new bootstrap.Modal(document.getElementById('csvPreviewModal')).show();
    }


    function applyValidCsvEntries() {
        const validEntries = state.csvData.filter(item => 
            item.valid && 
            item.interface_match && 
            item.interface_match.id
        );
        
        if (validEntries.length === 0) {
            showToast('Nessuna voce valida da applicare', 'warning');
            return;
        }

        validEntries.forEach(item => {
            const row = document.querySelector(`tr[data-interface-id="${item.interface_match.id}"]`);
            if (row) {
                const vlanSelect = row.querySelector('.vlan-select');
                const modeSelect = row.querySelector('.mode-select');
                
                if (vlanSelect && modeSelect) {
                    vlanSelect.value = item.vlan.id;  // Using the VLAN ID for the select
                    modeSelect.value = item.mode;
                    
                    // Update status display
                    row.querySelector('.status-cell').innerHTML = `
                        <span class="badge bg-info">
                            <i class="fas fa-pencil-alt"></i> ${item.mode} (VLAN ${item.vlan.display_value})
                        </span>
                    `;
                }
            }
        });

        showToast(`Applicate ${validEntries.length} configurazioni`, 'success');
        bootstrap.Modal.getInstance('#csvPreviewModal').hide();
    }

    // async function applyConfiguration() {
    //     if (!confirm('Are you sure you want to apply this configuration to the device?')) {
    //         return;
    //     }

    //     const config = {
    //         device_id: state.currentDevice,
    //         interfaces: Array.from(document.querySelectorAll('#interfaceTableBody tr'))
    //             .map(row => ({
    //                 id: row.dataset.interfaceId,
    //                 interface_name: row.cells[0].textContent,
    //                 vlan: row.querySelector('.vlan-select').value,
    //                 mode: row.querySelector('.mode-select').value
    //             }))
    //             .filter(i => i.vlan && i.mode)
    //     };

    //     if (config.interfaces.length === 0) {
    //         showToast('No valid configurations to apply', 'warning');
    //         return;
    //     }

    //     try {
    //         showLoading();
    //         const response = await fetch('/api/device-config-api/', {
    //             method: 'POST',
    //             headers: {
    //                 'Content-Type': 'application/json',
    //                 'X-CSRFToken': getCookie('csrftoken')
    //             },
    //             body: JSON.stringify(config)
    //         });

    //         const result = await response.json();
    //         if (result.status === 'success') {
    //             showToast('Configuration applied successfully!', 'success');
    //             // Reload interfaces to show current state
    //             loadDeviceInterfaces();
    //         } else {
    //             showToast(`Configuration failed: ${result.message}`, 'danger');
    //         }
    //     } catch (error) {
    //         showToast(`Network error: ${error.message}`, 'danger');
    //     } finally {
    //         hideLoading();
    //     }
    // }

    async function applyConfiguration() {
    // Create and show a modal dialog
    const modal = await showModalDialog({
        title: 'Confirm Assegnazzione  Interfacce/VLAN',
        message: 'Sei Sicuro di voler salvare le assegnazione su questo apparato?',
        buttons: [
            { text: 'Cancella', class: 'btn-secondary', dismiss: true },
            { text: 'Si,Salva', class: 'btn-primary' }
        ]
    });

    // If user didn't click "Apply", return
    if (modal.dismissed || modal.buttonIndex !== 1) {
        return;
    }

    const config = {
        device_id: state.currentDevice,
        interfaces: Array.from(document.querySelectorAll('#interfaceTableBody tr'))
            .map(row => ({
                id: row.dataset.interfaceId,
                interface_name: row.cells[0].textContent,
                vlan: row.querySelector('.vlan-select').value,
                mode: row.querySelector('.mode-select').value
            }))
            .filter(i => i.vlan && i.mode)
    };

    if (config.interfaces.length === 0) {
        showToast('Nessuna configurazione valida da applicare', 'warning');
        return;
    }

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
            showToast('Configurazione applicata con successo!', 'success');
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

    // Helper function to show a modal dialog
    // Returns a promise that resolves when the user interacts with the modal
    function showModalDialog({ title, message, buttons }) {
        return new Promise((resolve) => {
            // Create modal elements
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

            // Add to DOM
            document.body.appendChild(modal);
            
            // Initialize Bootstrap modal
            const bsModal = new bootstrap.Modal(modal);
            bsModal.show();

            // Handle button clicks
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

            // Handle modal dismissal
            modal.addEventListener('hidden.bs.modal', () => {
                document.body.removeChild(modal);
                resolve({
                    dismissed: true
                });
            });
        });
    }

    // function resetInterfaceConfig() {
    //     if (confirm("Discard all unsaved changes?")) {
    //         loadDeviceInterfaces(); // Reload from server
    //         showToast("Configuration reset", "info");
    //     }
    // }

    interfaceTableBody.addEventListener('change', function(event) {
        if (event.target.classList.contains('mode-select')) {
            const  mode = event.target;
            const  row = mode.closest('tr');
            const  vlanSelect = row.querySelector('.vlan-select');

            // check if 'Trunk' is selected
            if (mode.value === 'trunk') {
                // disable the VLAN select
                vlanSelect.selectedIndex=1; 
                vlanSelect.disabled = true;
            } else {
                // enable the VLAN select
                vlanSelect.disabled = false;
            }
            updateRowStatus(event);
        }
    });
    
    function loadTrunkInterfaces() { 
        const modeSelects = interfaceTableBody.querySelectorAll('.mode-select');
        modeSelects.forEach(mode => {
            console.log("Processing mode select:", mode);
            const row = mode.closest('tr');
            const vlanSelect = row.querySelector('.vlan-select');   
            if (mode.value === 'trunk') {
                // vlanSelect.selectedIndex=1; 
                vlanSelect.disabled = true;
            }
        });
    }

    loadTrunkInterfaces();

    
    // Utility functions
    function showToast(message, type = 'info') {
        const toastEl = document.getElementById('statusToast');
        const toastBody = toastEl.querySelector('.toast-body');
        const toastInstance = new bootstrap.Toast(toastEl);
        
        // Set background based on type but keep text white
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
        toastBody.style.color = 'white'; // Force white text
        toastInstance.show();
    }

    // Show loading overlay
    function showLoadingOverlay() {
        loadingOverlay.classList.add('active');
    }
    // Hide loading overlay
    function hideLoadingOverlay() {
        loadingOverlay.classList.remove('active');
    }
    
    // ================================
    // 🔹 DEVICE STATUS LOGIC (global)
    // ================================
    
    async function fetchDeviceStatus(deviceId) {
        try {
            const statusURL = statusUrlTemplate.replace("0", deviceId);
            console.log("Fetching device status from:", statusURL);
            const response = await fetch(statusURL);
            return await response.json();
        } catch (error) {
            console.error("Error fetching device status:", error);
            showToast("Impossibile recuperare lo stato dell'apparato", "danger");
            return null;
        }
    }

    // Device select change → check status → submit
    console.log("Device select element:", deviceSelect);
    if (deviceSelect) {


        deviceSelect.addEventListener('change', async function() {
            const deviceId = this.value;
            if (!deviceId) return;
            console.log("Selected device ID:", deviceId);
            // Update the form action to include the device ID in the path
            const newAction = interfaceUrlTemplate.replace("0", deviceId);
            deviceSelectForm.setAttribute('action', newAction);

            showLoadingOverlay();
            const status = await fetchDeviceStatus(deviceId);
            hideLoadingOverlay();
            // ✅ Update the URL in the address bar WITHOUT reloading the page
            window.history.pushState({}, '', newAction);

            if (!status) return;

            if (status[0].status === 'up') {
                console.log("Device is up");
                // Redirect to the correct URL with device ID
                
                interfaceConfigCard.style.display = 'block';
                interfaceIsolatedCard.style.display= "block";
                document.querySelector('.device-down-card').style.display = 'none';
                await loadDeviceInterfaces();
                loadTrunkInterfaces();
                
            } else {
                // Redirect to the correct URL with device ID
                console.log("Device is down");
                interfaceConfigCard.style.display = 'none';
                interfaceIsolatedCard.style.display= 'none';
                document.querySelector('.device-down-card').style.display = 'block';
            }
        });

        // On load with preselected device → check status once
        if (deviceSelect.value) {
            const deviceId = deviceSelect.value;
            
            (async () => {
                showLoadingOverlay();
                const status = await fetchDeviceStatus(deviceSelect.value);
                if (!status) return hideLoadingOverlay(); 
                

                if (status[0].status === 'up') {
                    hideLoadingOverlay();
                    interfaceConfigCard.style.display = 'block';
                    interfaceIsolatedCard.style.display= "block";
                    document.querySelector('.device-down-card').style.display = 'none';
                    await loadDeviceInterfaces();
                    loadTrunkInterfaces();
                } else {
                    hideLoadingOverlay();
                    interfaceConfigCard.style.display = 'none';
                    interfaceIsolatedCard.style.display= 'none';
                    document.querySelector('.device-down-card').style.display = 'block';
                }
            })();
        }
    }

});


