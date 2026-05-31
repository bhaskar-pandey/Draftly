Pages.Settings = (() => {
  function esc(text) {
    return String(text || '')
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function opt(value, current, label) {
    return `<option value="${value}" ${current === value ? 'selected' : ''}>${label || value}</option>`;
  }

  async function render(root) {
    root.innerHTML = '<h2>Settings</h2><div class="spinner"></div>';

    let prefs;
    try {
      prefs = await API.getPreferences();
    } catch (err) {
      if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
      root.innerHTML = `<h2>Settings</h2><p class="error-text">${esc(err.message)}</p>`;
      return;
    }

    const domains = Array.isArray(prefs.allowed_sender_domains) ? prefs.allowed_sender_domains : [];

    root.innerHTML = `
      <h2>Settings</h2>
      <div class="card">
        <div class="form-group">
          <label for="sig">Email Signature</label>
          <textarea id="sig" rows="4" placeholder="e.g. Best regards,&#10;Your Name">${esc(prefs.signature_default)}</textarea>
        </div>

        <div class="form-group">
          <label for="tone">Preferred Tone</label>
          <select id="tone" style="max-width:220px">
            ${opt('formal',   prefs.preferred_tone)}
            ${opt('concise',  prefs.preferred_tone)}
            ${opt('friendly', prefs.preferred_tone)}
          </select>
        </div>

        <div class="form-group">
          <label for="refresh">Auto-refresh Interval</label>
          <select id="refresh" style="max-width:180px">
            ${opt('off', prefs.auto_refresh_interval)}
            ${opt('15s', prefs.auto_refresh_interval)}
            ${opt('30s', prefs.auto_refresh_interval)}
            ${opt('60s', prefs.auto_refresh_interval)}
          </select>
        </div>

        <div class="form-group">
          <label for="domains">Allowed Sender Domains</label>
          <textarea id="domains" rows="5" placeholder="example.com&#10;partner.org">${esc(domains.join('\n'))}</textarea>
          <small>One domain per line. Leave empty to allow all senders. Only emails from these domains will trigger draft generation.</small>
        </div>

        <button id="save-btn" class="btn btn-primary">Save Settings</button>
      </div>`;

    document.getElementById('save-btn').addEventListener('click', async () => {
      const btn = document.getElementById('save-btn');
      btn.disabled    = true;
      btn.textContent = 'Saving…';

      const rawDomains = document.getElementById('domains').value;
      const domainList = rawDomains.split('\n')
        .map(d => d.trim().toLowerCase())
        .filter(Boolean);

      const payload = {
        signature_default:      document.getElementById('sig').value,
        preferred_tone:         document.getElementById('tone').value,
        auto_refresh_interval:  document.getElementById('refresh').value,
        allowed_sender_domains: domainList,
      };

      try {
        await API.updatePreferences(payload);
        App.toast('success', 'Settings saved.');
      } catch (err) {
        if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
        App.toast('error', err.message);
      } finally {
        btn.disabled    = false;
        btn.textContent = 'Save Settings';
      }
    });
  }

  return { render };
})();
