import {setMessage} from '../../shared/i18n.js';
import {desktop} from '../../shared/desktop.js';
import { toastMessage, toastError } from '../../shared/ui.js';

export function initializeDesktop(scope) {
  function changed() {
    if (!scope.active) return;
    window.dispatchEvent(new CustomEvent('forma:desktopchanged'));
  }

  function renderSettings() {
    if (!scope.active) return;
    setMessage(document.querySelector('#history-help'), 'desktop.historyHelp');
    document.querySelector('#results-folder').value = desktop.settings.folder;
    document.querySelector('#auto-save').checked = desktop.settings.auto_save;
  }

  async function initialize() {
    if (desktop.enabled || !window.pywebview?.api?.settings) return;
    try {
      const settings = await desktop.call('settings');
      if (!scope.active) return;
      desktop.settings = settings;
      desktop.enabled = true;
      document.querySelector('#settings-saving-tab').hidden = false;
      renderSettings();
      changed();
    } catch (error) {
      toastError(error);
    }
  }

  scope.listen(window, 'pywebviewready', initialize);
  initialize();

  scope.listen(document.querySelector('#choose-results-folder'), 'click', async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      desktop.settings = await desktop.call('choose_folder');
      renderSettings();
      changed();
    } catch (error) {
      toastError(error);
    } finally {
      button.disabled = false;
    }
  });

  scope.listen(document.querySelector('#auto-save'), 'change', async (event) => {
    const checkbox = event.currentTarget;
    checkbox.disabled = true;
    try {
      desktop.settings = await desktop.call('set_auto_save', checkbox.checked);
      renderSettings();
      changed();
    } catch (error) {
      checkbox.checked = desktop.settings.auto_save;
      toastError(error);
    } finally {
      checkbox.disabled = false;
    }
  });

  scope.listen(document.querySelector('#open-results-folder'), 'click', async () => {
    try {
      await desktop.call('open_results_folder');
    } catch (error) {
      toastError(error);
    }
  });

  scope.listen(document, 'click', async (event) => {
    const button = event.target.closest('[data-desktop-action]');
    if (!button || !desktop.enabled || button.disabled) return;
    const { desktopAction, job, file } = button.dataset;
    if (!['save_job', 'save_file', 'open_file', 'show_file'].includes(desktopAction)) return;
    button.disabled = true;
    try {
      await desktop.call(desktopAction, job, ...(file ? [file] : []));
      await desktop.refresh([job]);
      changed();
      if (desktopAction.startsWith('save')) toastMessage('desktop.saved');
    } catch (error) {
      toastError(error);
    } finally {
      button.disabled = false;
    }
  });

  scope.add(() => { desktop.enabled = false; desktop.settings = null; desktop.jobs = {}; });
}
