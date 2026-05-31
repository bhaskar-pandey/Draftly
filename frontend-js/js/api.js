/**
 * api.js — Thin fetch wrapper that proxies all calls through /api/v1.
 * The nginx reverse proxy forwards /api/ -> http://web:8000/api/.
 */
const API = (() => {
  const BASE = '/api/v1';

  function getToken() { return localStorage.getItem('jwt'); }

  function buildHeaders() {
    const h = { 'Content-Type': 'application/json', 'Accept': 'application/json' };
    const token = getToken();
    if (token) h['Authorization'] = `Bearer ${token}`;
    return h;
  }

  async function request(method, path, body, params) {
    let url = BASE + path;
    if (params) {
      const sp = new URLSearchParams();
      for (const [k, v] of Object.entries(params)) {
        if (Array.isArray(v))              { v.forEach(vi => sp.append(k, vi)); }
        else if (v !== null && v !== undefined) { sp.append(k, String(v)); }
      }
      const qs = sp.toString();
      if (qs) url += '?' + qs;
    }

    const opts = { method, headers: buildHeaders() };
    if (body !== undefined && body !== null) opts.body = JSON.stringify(body);

    const res = await fetch(url, opts);

    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const j = await res.json();
        detail = (typeof j.detail === 'string') ? j.detail : JSON.stringify(j.detail || j);
      } catch (_) {
        detail = res.statusText || detail;
      }
      const err = new Error(detail);
      err.status = res.status;
      throw err;
    }

    if (res.status === 204 || res.headers.get('content-length') === '0') return null;
    return res.json();
  }

  return {
    // ── Auth ──────────────────────────────────────────────────────
    startGoogleLogin:    ()             => request('POST', '/auth/google/login'),
    completeCallback:    (code, state)  => request('GET',  '/auth/google/callback', null, { code, state }),
    logout:              ()             => request('POST', '/auth/google/logout'),

    // ── Drafts ────────────────────────────────────────────────────
    listDrafts:          (params)       => request('GET',  '/drafts', null, params),
    getDraft:            (id)           => request('GET',  `/drafts/${id}`),
    updateDraft:         (id, content)  => request('PUT',  `/drafts/${id}`,          { content }),
    approveDraft:        (id)           => request('POST', `/drafts/${id}/approve`),
    rejectDraft:         (id)           => request('POST', `/drafts/${id}/reject`),
    sendDraft:           (id)           => request('POST', `/drafts/${id}/send`),
    regenerateDraft:     (id, tone, availabilitySlots, customFeedback, currentDraftContent) => {
      const payload = {};
      if (tone) payload.tone = tone;
      if (Array.isArray(availabilitySlots) && availabilitySlots.length > 0) {
        payload.availability_slots = availabilitySlots;
      }
      if (typeof customFeedback === 'string' && customFeedback.trim().length > 0) {
        payload.custom_feedback = customFeedback.trim();
      }
      if (typeof currentDraftContent === 'string' && currentDraftContent.trim().length > 0) {
        payload.current_draft_content = currentDraftContent.trim();
      }
      return request('POST', `/drafts/${id}/regenerate`, payload);
    },

    // ── Emails / Tasks ────────────────────────────────────────────
    syncEmails:          ()             => request('POST', '/emails/sync'),
    getTaskStatus:       (id)           => request('GET',  `/tasks/${id}`),
    getCalendarAvailability: (params)   => request('GET', '/calendar/availability', null, params),

    // ── Settings ──────────────────────────────────────────────────
    getPreferences:      ()             => request('GET',  '/settings/preferences'),
    updatePreferences:   (prefs)        => request('PUT',  '/settings/preferences', prefs),

    // ── Auth helpers (localStorage) ───────────────────────────────
    saveSession:   (token, email) => { localStorage.setItem('jwt', token); localStorage.setItem('user_email', email); },
    clearSession:  ()             => { localStorage.removeItem('jwt'); localStorage.removeItem('user_email'); },
    isAuthed:      ()             => !!localStorage.getItem('jwt'),
    userEmail:     ()             => localStorage.getItem('user_email') || '',
  };
})();
