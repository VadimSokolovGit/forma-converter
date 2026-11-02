/** Label ownership is independent of the synchronous prepaint theme script. */
import {onLocaleChange, setAttributeMessage} from '../../shared/i18n.js';

export function initializeThemeLabels(scope) {
  const button = document.getElementById('theme-toggle');
  function paint() {
    const mode = button.dataset.themeMode || document.documentElement.dataset.theme || 'auto';
    setAttributeMessage(button, 'title', `theme.${mode}`);
  }
  scope.listen(button, 'forma:themechanged', paint);
  onLocaleChange(paint, scope);
  paint();
}
