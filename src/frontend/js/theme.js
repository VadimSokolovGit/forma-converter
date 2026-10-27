/* Подключается до отрисовки страницы, чтобы тема не мигала. Режимы: auto → light → dark. */
(() => {
  const modes = ['auto', 'light', 'dark'];
  const read = () => {
    try {
      return modes.includes(localStorage.getItem('forma-theme')) ? localStorage.getItem('forma-theme') : 'auto';
    } catch {
      return 'auto';
    }
  };
  const apply = (mode) => {
    if (mode === 'auto') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.dataset.theme = mode;
  };
  apply(read());
  const labels = { auto: 'Авто', light: 'Светлая', dark: 'Тёмная' };
  const icons = {
    auto: '<circle cx="12" cy="12" r="9"/><path d="M12 3v18" /><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
    light: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    dark: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
  };
  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('theme-toggle');
    if (!button) return;
    const paint = () => {
      const mode = read();
      button.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[mode]}</svg>`;
      button.title = `Тема: ${labels[mode]}`;
    };
    button.addEventListener('click', () => {
      const next = modes[(modes.indexOf(read()) + 1) % modes.length];
      try {
        localStorage.setItem('forma-theme', next);
      } catch {
        /* Хранилище недоступно: тема действует до перезагрузки. */
      }
      apply(next);
      paint();
    });
    paint();
  });
})();
