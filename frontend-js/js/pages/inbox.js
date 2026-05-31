Pages.Inbox = (() => {
  const ALL_STATUSES = ['PENDING_REVIEW', 'APPROVED', 'EDITED', 'REJECTED', 'SENT', 'FAILED'];
  const ALL_TONES    = ['formal', 'concise', 'friendly'];

  const BADGE_CLASS = {
    PENDING_REVIEW: 'badge-yellow',
    APPROVED:       'badge-green',
    EDITED:         'badge-blue',
    SENT:           'badge-teal',
    REJECTED:       'badge-red',
    FAILED:         'badge-red',
  };

  function esc(text) {
    return String(text)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function fmtDate(iso) { return iso ? new Date(iso).toLocaleString() : '—'; }

  function badge(status) {
    return `<span class="badge ${BADGE_CLASS[status] || 'badge-gray'}">${esc(status)}</span>`;
  }

  function getParams() {
    const checked = [...document.querySelectorAll('#status-filters input:checked')].map(i => i.value);
    const tone    = document.getElementById('tone-filter').value;
    const search  = document.getElementById('search-input').value.trim();
    const p = { limit: 50, sort_by: 'updated_at', sort_order: 'desc' };
    if (checked.length) p.status = checked;
    if (tone)   p.tone   = tone;
    if (search) p.search = search;
    return p;
  }

  async function loadDrafts(listEl) {
    listEl.innerHTML = '<div class="spinner"></div>';
    try {
      const drafts = await API.listDrafts(getParams());
      if (!drafts || !drafts.length) {
        listEl.innerHTML = '<p>No drafts found. Trigger an email sync to generate drafts.</p>';
        return;
      }
      listEl.innerHTML = drafts.map(d => `
        <div class="draft-card">
          <div class="draft-card-body">
            <p class="draft-preview">${esc(d.content.slice(0, 200))}…</p>
            <small style="color:var(--muted)">${fmtDate(d.updated_at)}</small>
          </div>
          <div class="draft-card-meta">
            ${badge(d.status)}
            <span class="tone-label">${esc(d.tone)}</span>
          </div>
          <button class="btn btn-sm btn-secondary open-draft" data-id="${esc(d.id)}">Open</button>
        </div>`).join('');

      listEl.querySelectorAll('.open-draft').forEach(btn => {
        btn.addEventListener('click', () => {
          localStorage.setItem('selected_draft_id', btn.dataset.id);
          App.navigate('draft-detail');
        });
      });
    } catch (err) {
      if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
      listEl.innerHTML = `<p class="error-text">${esc(err.message)}</p>`;
    }
  }

  async function render(root) {
    root.innerHTML = `
      <h2>Draft Inbox</h2>
      <div class="filters card">
        <div class="filter-row">
          <div class="filter-group">
            <label>Status</label>
            <div id="status-filters" class="checkbox-group">
              ${ALL_STATUSES.map(s => `<label><input type="checkbox" value="${s}"> ${s}</label>`).join('')}
            </div>
          </div>
          <div class="filter-group">
            <label>Tone</label>
            <select id="tone-filter">
              <option value="">All</option>
              ${ALL_TONES.map(t => `<option value="${t}">${t}</option>`).join('')}
            </select>
          </div>
          <div class="filter-group">
            <label>Search</label>
            <input id="search-input" type="text" placeholder="Search content…" />
          </div>
          <button id="apply-btn"   class="btn btn-primary">Apply</button>
          <button id="refresh-btn" class="btn btn-secondary">↺ Refresh</button>
        </div>
      </div>
      <div id="draft-list"></div>`;

    const listEl = document.getElementById('draft-list');
    document.getElementById('apply-btn').addEventListener('click',   () => loadDrafts(listEl));
    document.getElementById('refresh-btn').addEventListener('click', () => loadDrafts(listEl));
    document.getElementById('search-input').addEventListener('keydown', e => {
      if (e.key === 'Enter') loadDrafts(listEl);
    });

    await loadDrafts(listEl);
  }

  return { render };
})();
