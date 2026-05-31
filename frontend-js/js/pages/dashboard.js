Pages.Dashboard = (() => {
  async function render(root) {
    root.innerHTML = '<h2>Dashboard</h2>';

    if (!API.isAuthed()) {
      root.innerHTML += `
        <div class="card login-card">
          <p>Authenticate with Google to start generating AI reply drafts.</p>
          <button id="login-btn" class="btn btn-primary">Sign in with Google</button>
        </div>`;

      document.getElementById('login-btn').addEventListener('click', async () => {
        const btn = document.getElementById('login-btn');
        btn.disabled = true;
        btn.textContent = 'Redirecting…';
        try {
          const data = await API.startGoogleLogin();
          if (data && data.authorization_url) {
            location.href = data.authorization_url;
          } else {
            App.toast('error', 'No authorization URL returned.');
            btn.disabled = false;
            btn.textContent = 'Sign in with Google';
          }
        } catch (err) {
          App.toast('error', err.message);
          btn.disabled = false;
          btn.textContent = 'Sign in with Google';
        }
      });
      return;
    }

    // Authenticated — show metrics
    root.innerHTML += '<div id="metrics" class="metrics-grid"><div class="spinner"></div></div>';
    root.innerHTML += '<p class="muted" style="color:var(--muted);font-size:.88rem">Use the sidebar to manage drafts and sync activity.</p>';

    try {
      const drafts = await API.listDrafts({ limit: 100 });
      const counts = { PENDING_REVIEW: 0, APPROVED: 0, SENT: 0, FAILED: 0 };
      (Array.isArray(drafts) ? drafts : []).forEach(d => {
        if (d.status in counts) counts[d.status]++;
      });
      document.getElementById('metrics').innerHTML = `
        <div class="metric-card"><div class="metric-value">${counts.PENDING_REVIEW}</div><div class="metric-label">Pending Review</div></div>
        <div class="metric-card"><div class="metric-value">${counts.APPROVED}</div><div class="metric-label">Approved</div></div>
        <div class="metric-card"><div class="metric-value">${counts.SENT}</div><div class="metric-label">Sent</div></div>
        <div class="metric-card"><div class="metric-value">${counts.FAILED}</div><div class="metric-label">Failed</div></div>`;
    } catch (err) {
      if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
      const el = document.getElementById('metrics');
      if (el) el.innerHTML = `<p class="error-text">${err.message}</p>`;
    }
  }

  return { render };
})();
