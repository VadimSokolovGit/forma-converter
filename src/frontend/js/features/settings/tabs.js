
export function initializeSettingsTabs(scope) {
  const tablist = document.querySelector('.settings-tabs');
  const tabs = [...tablist.querySelectorAll('[aria-controls]')];

  function selectTab(selected) {
    for (const tab of tabs) {
      const active = tab === selected;
      tab.setAttribute('aria-expanded', String(active));
      tab.tabIndex = 0;
      document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
    }
  }

  scope.listen(tablist, 'click', (event) => {
    const tab = event.target.closest('[aria-controls]');
    if (tab && !tab.hidden) selectTab(tab.getAttribute('aria-expanded') === 'true' ? null : tab);
  });

  scope.listen(tablist, 'keydown', (event) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    const visible = tabs.filter((tab) => !tab.hidden);
    const index = visible.indexOf(document.activeElement);
    if (index < 0) return;
    event.preventDefault();
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? visible.length - 1 :
      (index + (event.key === 'ArrowRight' ? 1 : -1) + visible.length) % visible.length;
    selectTab(visible[next]);
    visible[next].focus();
  });


}
