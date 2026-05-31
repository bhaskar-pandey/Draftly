/**
 * app.js — SPA router, toast notifications, nav state.
 * Pages register themselves on the global Pages object.
 */
const Pages = {};

const App = (() => {
  // ── Toast ──────────────────────────────────────────────────────
  function toast(type, message) {
    const container = document.getElementById('toast-container');
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    container.appendChild(el);
    // Trigger transition on next frame
    requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add('show')));
    setTimeout(() => {
      el.classList.remove('show');
      setTimeout(() => el.remove(), 320);
    }, 4200);
  }

  // ── Nav ────────────────────────────────────────────────────────
  function refreshNav() {
    const authed = API.isAuthed();
    document.querySelectorAll('.auth-only').forEach(el => el.classList.toggle('hidden', !authed));
    document.getElementById('logout-btn').classList.toggle('hidden', !authed);
    document.getElementById('user-info').textContent = authed ? API.userEmail() : '';
  }

  function setActiveLink(hash) {
    document.querySelectorAll('#nav-links a').forEach(a => {
      a.classList.toggle('active', a.getAttribute('href') === '#' + hash);
    });
  }

  // ── Router ─────────────────────────────────────────────────────
  async function render() {
    const hash = location.hash.slice(1) || 'dashboard';
    refreshNav();
    setActiveLink(hash);

    const root = document.getElementById('page-root');
    root.innerHTML = '';

    const pageMap = {
      dashboard:    Pages.Dashboard,
      inbox:        Pages.Inbox,
      'draft-detail': Pages.DraftDetail,
      settings:     Pages.Settings,
      sync:         Pages.Sync,
    };

    const Page = pageMap[hash];
    if (!Page) {
      root.innerHTML = '<h2>404</h2><p>Page not found.</p>';
      return;
    }

    // Guard auth-required pages
    if (hash !== 'dashboard' && !API.isAuthed()) {
      navigate('dashboard');
      return;
    }

    try {
      await Page.render(root);
    } catch (err) {
      root.innerHTML = `<h2>Error</h2><p class="error-text">${err.message}</p>`;
    }
  }

  function navigate(page) {
    location.hash = page;
  }

  // ── Init ───────────────────────────────────────────────────────
  function init() {
    document.getElementById('logout-btn').addEventListener('click', async () => {
      try { await API.logout(); } catch (_) {}
      API.clearSession();
      toast('info', 'Signed out.');
      navigate('dashboard');
    });

    window.addEventListener('hashchange', render);

    // Handle OAuth redirect — Google appends ?code=&state= to the page URL
    const urlParams = new URLSearchParams(location.search);
    const code  = urlParams.get('code');
    const state = urlParams.get('state');

    if (code && state) {
      // Clean the URL immediately to avoid re-triggering on refresh
      history.replaceState({}, '', location.pathname + location.hash);
      API.completeCallback(code, state)
        .then(data => {
          API.saveSession(data.access_token, data.user_email);
          toast('success', `Signed in as ${data.user_email}`);
          navigate('dashboard');
          render();
        })
        .catch(err => {
          toast('error', `Sign-in failed: ${err.message}`);
          navigate('dashboard');
          render();
        });
      return;
    }

    render();
  }

  return { init, navigate, toast };
})();
