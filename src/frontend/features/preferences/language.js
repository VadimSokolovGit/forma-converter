import {setLocale, translateMarkup} from '../../shared/i18n.js';

/** The language controller applies declared keys; feature controllers own dynamic content. */
export function initializeLanguage(scope) {
  const control = document.getElementById('interface-language');
  let language = 'ru';
  try { language = localStorage.getItem('forma-language') === 'en' ? 'en' : 'ru'; }
  catch { /* Session preference still works. */ }

  function apply() {
    if (!scope.active) return;
    document.documentElement.lang = language;
    control.value = language;
    translateMarkup(document);
  }

  scope.listen(control, 'change', () => {
    language = control.value === 'en' ? 'en' : 'ru';
    try { localStorage.setItem('forma-language', language); } catch { /* Session only. */ }
    setLocale(language);
    apply();
  });
  setLocale(language);
  apply();
}
