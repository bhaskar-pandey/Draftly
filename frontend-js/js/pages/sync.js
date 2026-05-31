Pages.Sync = (() => {
  let _pollTimer = null;

  function clearPoll() {
    if (_pollTimer) { clearInterval(_pollTimer); _pollTimer = null; }
  }

  function esc(text) {
    return String(text || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function pollTask(taskId, stateEl) {
    let attempts = 0;
    _pollTimer = setInterval(async () => {
      attempts++;
      if (attempts > 40) { clearPoll(); stateEl.textContent = 'Polling timed out.'; return; }
      try {
        const status = await API.getTaskStatus(taskId);
        // The element may have been replaced if user navigated away
        const el = document.getElementById('task-state');
        if (!el) { clearPoll(); return; }
        el.textContent = `Task state: ${status.state}`;
        if (status.is_ready) {
          clearPoll();
          if (status.is_successful) {
            el.textContent = 'Task state: SUCCESS ✓';
            App.toast('success', 'Email sync completed successfully.');
          } else {
            el.textContent = `Task state: FAILED — ${status.details || status.result || ''}`;
            App.toast('error', `Sync failed: ${status.details || 'unknown error'}`);
          }
        }
      } catch (_) { clearPoll(); }
    }, 3000);
  }

  async function render(root) {
    clearPoll();

    const lastTaskId = localStorage.getItem('last_task_id');
    const lastSyncAt = localStorage.getItem('last_sync_at');

    root.innerHTML = `
      <h2>Sync &amp; Activity</h2>
      <div class="card">
        <p style="margin-bottom:14px;color:var(--muted);font-size:.9rem">
          Fetch recent unread emails from Gmail and queue AI draft generation for each one.
        </p>
        <button id="sync-btn" class="btn btn-primary">⟳ Sync Emails</button>

        <div id="sync-status" class="sync-status">
          ${lastTaskId ? `
            <p>Last task ID: <code>${esc(lastTaskId)}</code></p>
            <p>Last sync: ${esc(lastSyncAt || '—')}</p>
            <p id="task-state">Checking…</p>` : ''}
        </div>
      </div>`;

    const syncBtn  = document.getElementById('sync-btn');
    const statusEl = document.getElementById('sync-status');

    // Resume polling for the last known task
    if (lastTaskId) {
      const stateEl = document.getElementById('task-state');
      pollTask(lastTaskId, stateEl);
    }

    syncBtn.addEventListener('click', async () => {
      clearPoll();
      syncBtn.disabled    = true;
      syncBtn.textContent = 'Syncing…';

      try {
        const result = await API.syncEmails();
        const taskId = result.task_id;
        const now    = new Date().toLocaleString();
        localStorage.setItem('last_task_id', taskId);
        localStorage.setItem('last_sync_at', now);

        App.toast('success', result.message || 'Email sync queued.');

        statusEl.innerHTML = `
          <p>Task ID: <code>${esc(taskId)}</code></p>
          <p>Started: ${esc(now)}</p>
          <p id="task-state">Waiting for task…</p>`;

        pollTask(taskId, document.getElementById('task-state'));
      } catch (err) {
        if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
        App.toast('error', err.message);
      } finally {
        syncBtn.disabled    = false;
        syncBtn.textContent = '⟳ Sync Emails';
      }
    });

    // Stop polling when user navigates away
    window.addEventListener('hashchange', clearPoll, { once: true });
  }

  return { render };
})();
