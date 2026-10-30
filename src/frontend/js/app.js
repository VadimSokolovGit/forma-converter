/** Composition root. Importing feature modules does not mount their interfaces. */
import {createScope} from './shared/lifecycle.js';
import {initializeResultMenus} from './shared/ui.js';
import {initializePreviews} from './shared/previews.js';
import {initializeDesktop} from './features/settings/desktop.js';
import {initializeLanguage} from './features/preferences/language.js';
import {initializeThemeLabels} from './features/preferences/theme-labels.js';
import {initializeSettingsTabs} from './features/settings/tabs.js';
import {initializeCompression} from './features/compression/controller.js';
import {initializeConverter} from './features/conversion/controller.js';

let current = null;
export function startApp() {
  if (current?.active) return current;
  const scope = createScope();
  current = scope;
  scope.add(() => {
    document.querySelectorAll('dialog[open]').forEach(dialog => dialog.close());
    if (current === scope) current = null;
  });
  initializeLanguage(scope);
  initializeThemeLabels(scope);
  initializeSettingsTabs(scope);
  initializeResultMenus(scope);
  initializePreviews(scope);
  initializeDesktop(scope);
  const compression = initializeCompression(scope);
  initializeConverter(scope, compression);
  scope.listen(window, 'pagehide', event => { if (!event.persisted) scope.dispose(); });
  return scope;
}

export function stopApp() { current?.dispose(); }
startApp();
