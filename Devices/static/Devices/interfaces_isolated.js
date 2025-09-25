
document.addEventListener('DOMContentLoaded', () => {
  const buttons = document.querySelectorAll('.applyConfigBtn');
  buttons.forEach(button => {
    button.addEventListener('click', () => {
      const interfaceId = button.getAttribute('data-interface');
      console.log(interfaceId)
      // Build the payload to send
      const payload = { interface_id: interfaceId };

      // Send POST request securely
      fetch(interfaceUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCSRFToken() // Required if you're using Django
        },
        body: JSON.stringify(payload)
      })
      .then(response => {
        if (!response.ok) throw new Error('Request failed');
        return response.json();
      })
      .then(() => {
        showToast('Configurazione applicata con successo!', 'success');
        location.reload(); // Reload the page to reflect changes
      })
      .catch(error => {
        showToast(`Configurazione fallita: ${error.message}`, 'danger');
          });
    });
  });

  // CSRF token helper for Django
  function getCSRFToken() {
    const name = 'csrftoken';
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
});

