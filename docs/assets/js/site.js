(function () {
  // Loaded with defer. Leave the links visible if this script cannot run.
  const toggle = document.querySelector('[data-nav-toggle]');
  const nav = document.querySelector('[data-nav]');
  if (!toggle || !nav) return;
  const header = toggle.closest('.header');
  const narrow = window.matchMedia('(max-width: 980px)');

  function setOpen(open) {
    nav.classList.toggle('open', open);
    toggle.setAttribute('aria-expanded', String(open));
  }

  toggle.addEventListener('click', function () {
    setOpen(!nav.classList.contains('open'));
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && nav.classList.contains('open')) {
      setOpen(false);
      toggle.focus();
    }
  });
  document.addEventListener('click', function (event) {
    if (!header.contains(event.target) || event.target.closest('a')) setOpen(false);
  });
  document.addEventListener('focusin', function (event) {
    if (!header.contains(event.target)) setOpen(false);
  });
  narrow.addEventListener('change', function () {
    const restore = narrow.matches && nav.contains(document.activeElement);
    setOpen(false);
    if (restore) toggle.focus();
  });
  header.classList.add('has-menu');
})();
