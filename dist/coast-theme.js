/* Préférences d'affichage uniquement. Aucune requête GEE / API. */
(() => {
  const key = 'coast-ia-theme';
  let saved = 'light';
  try { saved = localStorage.getItem(key) || 'light'; } catch (_) {}
  const root = document.documentElement;
  function setTheme(value) {
    const dark = value === 'dark';
    root.dataset.theme = dark ? 'dark' : 'light';
    try { localStorage.setItem(key, root.dataset.theme); } catch (_) {}
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = dark ? '#111e2d' : '#fff5eb';
    const button = document.getElementById('themeToggle');
    if (button) {
      button.setAttribute('aria-pressed', String(dark));
      button.setAttribute('aria-label', dark ? 'Activer le mode clair' : 'Activer le mode sombre');
      button.title = button.getAttribute('aria-label');
      button.querySelector('.themeIcon').textContent = dark ? '☀' : '☾';
      button.querySelector('.themeLabel').textContent = dark ? 'Clair' : 'Sombre';
    }
  }
  setTheme(saved);
  function install() {
    const header = document.querySelector('header');
    if (!header) return;
    if (!document.getElementById('themeToggle')) {
      const button = document.createElement('button');
      button.type = 'button'; button.id = 'themeToggle';
      button.innerHTML = '<span class="themeIcon" aria-hidden="true"></span><span class="themeLabel"></span>';
      header.appendChild(button);
      button.addEventListener('click', () => setTheme(root.dataset.theme === 'dark' ? 'light' : 'dark'));
    }
    const icons = {dashboard:'▧',evolution:'↗',sentinel:'✣',hotspots:'◈',validation:'✓',transects:'⌖',method:'◉',exports:'⇧'};
    const decorate = () => header.querySelectorAll('nav .nav[data-tab]').forEach(el => {
      if (!el.dataset.coastIcon) el.dataset.coastIcon = icons[el.dataset.tab] || '◇';
    });
    decorate();
    const nav = header.querySelector('nav');
    if (nav) new MutationObserver(decorate).observe(nav, {childList:true,subtree:true});
    setTheme(root.dataset.theme);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install, {once:true});
  else install();
})();
