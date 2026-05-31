Pages.DraftDetail = (() => {
  const BADGE_CLASS = {
    PENDING_REVIEW: 'badge-yellow', APPROVED: 'badge-green', EDITED: 'badge-blue',
    SENT: 'badge-teal', REJECTED: 'badge-red', FAILED: 'badge-red',
  };

  function esc(text) {
    return String(text)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function fmtDate(iso) { return iso ? new Date(iso).toLocaleString() : '—'; }

  function formatDayKey(iso, timezone) {
    if (!iso) return 'Unknown day';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return 'Unknown day';
    return d.toLocaleDateString(undefined, {
      weekday: 'long', month: 'short', day: 'numeric', year: 'numeric', timeZone: timezone || 'UTC'
    });
  }

  function formatSlotLabel(slot, timezone) {
    if (!slot || !slot.start_at || !slot.end_at) {
      return slot && slot.label ? slot.label : 'Unknown slot';
    }
    const start = new Date(slot.start_at);
    const end = new Date(slot.end_at);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
      return slot.label || `${slot.start_at} - ${slot.end_at}`;
    }
    return `${start.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', timeZone: timezone || 'UTC' })} - ${end.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', timeZone: timezone || 'UTC' })}`;
  }

  function groupSlotsByDay(slots, timezone) {
    const grouped = new Map();
    for (const slot of slots) {
      const day = formatDayKey(slot.start_at, timezone);
      if (!grouped.has(day)) grouped.set(day, []);
      grouped.get(day).push(slot);
    }
    return [...grouped.entries()];
  }

  function badge(status) {
    return `<span class="badge ${BADGE_CLASS[status] || 'badge-gray'}">${esc(status)}</span>`;
  }

  function getDefaultTimezone() {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
    } catch (_) {
      return 'UTC';
    }
  }

  async function render(root) {
    const draftId = localStorage.getItem('selected_draft_id');
    if (!draftId) {
      root.innerHTML = '<h2>Draft Detail</h2><p>No draft selected. <a href="#inbox">Go to Draft Inbox</a>.</p>';
      return;
    }

    root.innerHTML = '<h2>Draft Detail</h2><div class="spinner"></div>';

    let draft;
    try {
      draft = await API.getDraft(draftId);
    } catch (err) {
      if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
      root.innerHTML = `<h2>Draft Detail</h2><p class="error-text">${esc(err.message)}</p>`;
      return;
    }

    const canSend    = draft.status === 'APPROVED';

    root.innerHTML = `
      <h2>Draft Detail</h2>
      <div class="card">
        <div class="draft-header">
          <span class="draft-id">${esc(draft.id)}</span>
          ${badge(draft.status)}
          <span class="tone-label">Tone: ${esc(draft.tone)}</span>
        </div>
        <p class="meta">
          Created: ${fmtDate(draft.created_at)} &nbsp;|&nbsp; Updated: ${fmtDate(draft.updated_at)}
        </p>
        <div class="meta" style="display:grid;grid-template-columns:1fr 1fr;gap:6px 16px;margin-bottom:12px;">
          <div><strong>User Name:</strong> ${esc(draft.user_name || '—')}</div>
          <div><strong>User Email:</strong> ${esc(draft.user_email || '—')}</div>
          <div><strong>From Name:</strong> ${esc(draft.sender_name || '—')}</div>
          <div><strong>From Email:</strong> ${esc(draft.sender_email || draft.sender_raw || '—')}</div>
          <div style="grid-column:1 / span 2;"><strong>Subject:</strong> ${esc(draft.email_subject || '—')}</div>
          <div style="grid-column:1 / span 2;"><strong>Email Received At:</strong> ${fmtDate(draft.email_received_at)}</div>
        </div>
        <div class="email-body-panel">
          <div class="email-body-header">
            <h3>Received Email Body</h3>
            <small>Source context used to generate this draft</small>
          </div>
          <pre id="source-email-body" class="email-body-content">${esc(draft.email_body || draft.inbound_body || 'No inbound email body available.')}</pre>
        </div>
        ${draft.failure_reason ? `<p class="error-text" style="margin-bottom:10px">Failure: ${esc(draft.failure_reason)}</p>` : ''}

        <div class="form-group">
          <label for="draft-content">Content</label>
          <textarea id="draft-content" rows="14">${esc(draft.content)}</textarea>
        </div>

        <div class="action-bar">
          <button id="save-btn"    class="btn btn-secondary">Save Edit</button>
          <button id="approve-btn" class="btn btn-success">Approve</button>
          <button id="reject-btn"  class="btn btn-danger">Reject</button>
          <button id="send-btn"    class="btn btn-primary" ${canSend ? '' : 'disabled'} title="${canSend ? '' : 'Draft must be Approved first'}">Send</button>
        </div>

        <div class="regen-bar">
          <label for="regen-tone">Regenerate with tone:</label>
          <select id="regen-tone">
            <option value="">Keep current (${esc(draft.tone)})</option>
            <option value="formal">formal</option>
            <option value="concise">concise</option>
            <option value="friendly">friendly</option>
          </select>
          <button id="regen-btn" class="btn btn-warning">↺ Regenerate</button>
        </div>

        <div class="form-group" style="margin-top:10px;">
          <label for="regen-feedback">Optional Regeneration Feedback</label>
          <textarea id="regen-feedback" rows="4" maxlength="2000" placeholder="Add specific feedback to guide the regenerated draft (optional)"></textarea>
          <small>This is optional. If provided, it will be included with selected availability slots when regenerating.</small>
        </div>

        <details class="card availability-shell" style="margin-top:14px;" open>
          <summary class="availability-summary">Calendar Availability (Optional)</summary>
          <div class="filter-row" style="margin:10px 0;">
            <div class="filter-group">
              <label for="working-days">Working Days</label>
              <input id="working-days" type="number" min="1" max="14" value="5" />
            </div>
            <div class="filter-group">
              <label for="start-hour">Start Hour</label>
              <input id="start-hour" type="number" min="0" max="23" value="9" />
            </div>
            <div class="filter-group">
              <label for="end-hour">End Hour</label>
              <input id="end-hour" type="number" min="1" max="24" value="18" />
            </div>
            <div class="filter-group">
              <label for="slot-minutes">Slot Minutes</label>
              <input id="slot-minutes" type="number" min="15" max="120" step="15" value="30" />
            </div>
            <div class="filter-group" style="min-width:220px;">
              <label for="availability-timezone">Timezone</label>
              <input id="availability-timezone" type="text" value="${esc(getDefaultTimezone())}" />
            </div>
            <button id="refresh-availability" class="btn btn-secondary">Load Availability</button>
          </div>
          <small style="display:block;margin-bottom:8px;color:var(--muted);">
            Select one or many available slots to include in regeneration. Slots are grouped by day.
          </small>
          <div id="availability-slot-list" class="availability-slot-list"></div>
        </details>
      </div>`;

    function readAvailabilityParams() {
      return {
        working_days: Number(document.getElementById('working-days').value || 5),
        start_hour: Number(document.getElementById('start-hour').value || 9),
        end_hour: Number(document.getElementById('end-hour').value || 18),
        slot_minutes: Number(document.getElementById('slot-minutes').value || 30),
        timezone: document.getElementById('availability-timezone').value || 'UTC',
      };
    }

    async function loadAvailability() {
      const listEl = document.getElementById('availability-slot-list');
      listEl.innerHTML = '<div class="spinner"></div>';
      try {
        const response = await API.getCalendarAvailability(readAvailabilityParams());
        const slots = Array.isArray(response.available_slots) ? response.available_slots : [];
        if (!slots.length) {
          listEl.innerHTML = '<small style="color:var(--muted);">No available slots found for current filters.</small>';
          return;
        }
        const timezone = document.getElementById('availability-timezone').value || 'UTC';
        const groupedSlots = groupSlotsByDay(slots, timezone);
        listEl.innerHTML = groupedSlots.map(([dayLabel, daySlots], dayIndex) => {
          const dayContent = daySlots.map((slot, slotIndex) => {
            const label = slot.label || formatSlotLabel(slot, timezone);
            const key = `${dayIndex}-${slotIndex}`;
            return (
              `<label class="slot-item">
                <input type="checkbox" class="slot-choice" id="slot-${key}" data-start-at="${slot.start_at}" data-end-at="${slot.end_at}" data-label="${esc(label)}" />
                <span>${esc(label)}</span>
              </label>`
            );
          }).join('');

          return (
            `<details class="availability-day" ${dayIndex === 0 ? 'open' : ''}>
              <summary>${esc(dayLabel)} (${daySlots.length})</summary>
              <div class="availability-day-slots">${dayContent}</div>
            </details>`
          );
        }).join('');
      } catch (err) {
        if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
        listEl.innerHTML = `<small class="error-text">${esc(err.message)}</small>`;
      }
    }

    // Helper — run an action and re-render on success
    async function doAction(label, apiFn) {
      try {
        const result = await apiFn();
        App.toast('success', (result && result.message) ? result.message : `${label} successful`);
        await render(root);
      } catch (err) {
        if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
        App.toast('error', err.message);
      }
    }

    document.getElementById('save-btn').addEventListener('click', () => {
      const content = document.getElementById('draft-content').value;
      doAction('Save', () => API.updateDraft(draftId, content));
    });

    document.getElementById('approve-btn').addEventListener('click', () =>
      doAction('Approve', () => API.approveDraft(draftId)));

    document.getElementById('reject-btn').addEventListener('click', () =>
      doAction('Reject', () => API.rejectDraft(draftId)));

    document.getElementById('send-btn').addEventListener('click', () =>
      doAction('Send', () => API.sendDraft(draftId)));

    document.getElementById('refresh-availability').addEventListener('click', () => {
      loadAvailability();
    });

    document.getElementById('regen-btn').addEventListener('click', async () => {
      const tone  = document.getElementById('regen-tone').value || null;
      const customFeedback = document.getElementById('regen-feedback').value || null;
      const currentDraftContent = document.getElementById('draft-content').value || null;
      const selectedSlots = [...document.querySelectorAll('.slot-choice:checked')].map(slot => ({
        start_at: slot.getAttribute('data-start-at'),
        end_at: slot.getAttribute('data-end-at'),
        label: slot.getAttribute('data-label'),
      }));
      const btn   = document.getElementById('regen-btn');
      btn.disabled    = true;
      btn.textContent = 'Regenerating…';
      try {
        await API.regenerateDraft(draftId, tone, selectedSlots, customFeedback, currentDraftContent);
        App.toast('success', 'Draft regenerated');
        await render(root);
      } catch (err) {
        if (err.status === 401) { API.clearSession(); App.navigate('dashboard'); return; }
        App.toast('error', err.message);
        // btn might be gone if render already ran; guard it
        const b = document.getElementById('regen-btn');
        if (b) { b.disabled = false; b.textContent = '↺ Regenerate'; }
      }
    });

    await loadAvailability();
  }

  return { render };
})();
