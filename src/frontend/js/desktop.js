/** Нативные функции доступны только через pywebview; браузеру остаются скачивания. */
import { toast } from './ui.js';

export const desktop = {
  enabled: false,
  settings: null,
  jobs: {},
  async call(method, ...arguments_) {
    const result = await window.pywebview.api[method](...arguments_);
    if (!result.ok) throw new Error(result.error);
    return result.value;
  },
  async refresh(identifiers) {
    if (!this.enabled || !identifiers.length) return;
    Object.assign(this.jobs, await this.call('saved_jobs', identifiers.slice(0, 30)));
  },
};

function changed() {
  window.dispatchEvent(new CustomEvent('forma:desktopchanged'));
}

function renderSettings() {
  document.querySelector('#history-help').textContent =
    'Открывайте сохранённые файлы и папки. Задания видны один час; файлы в вашей папке остаются.';
  document.querySelector('#results-folder').value = desktop.settings.folder;
  document.querySelector('#auto-save').checked = desktop.settings.auto_save;
  document.querySelector('#desktop-saving-hint').textContent = desktop.settings.auto_save
    ? 'Готовые файлы автоматически сохраняются в выбранную папку.'
    : 'Автосохранение выключено. Сохранить результат можно через меню «Ещё».';
}

async function initialize() {
  if (desktop.enabled || !window.pywebview?.api?.settings) return;
  try {
    desktop.settings = await desktop.call('settings');
    desktop.enabled = true;
    document.querySelector('#desktop-settings-nav').hidden = false;
    document.querySelector('#desktop-saving-hint').hidden = false;
    renderSettings();
    changed();
  } catch (error) {
    toast(error.message);
  }
}

window.addEventListener('pywebviewready', initialize);
initialize();

document.querySelector('#choose-results-folder').addEventListener('click', async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    desktop.settings = await desktop.call('choose_folder');
    renderSettings();
    changed();
  } catch (error) {
    toast(error.message);
  } finally {
    button.disabled = false;
  }
});

document.querySelector('#auto-save').addEventListener('change', async (event) => {
  const checkbox = event.currentTarget;
  checkbox.disabled = true;
  try {
    desktop.settings = await desktop.call('set_auto_save', checkbox.checked);
    renderSettings();
    changed();
  } catch (error) {
    checkbox.checked = desktop.settings.auto_save;
    toast(error.message);
  } finally {
    checkbox.disabled = false;
  }
});

document.querySelector('#open-results-folder').addEventListener('click', async () => {
  try {
    await desktop.call('open_results_folder');
  } catch (error) {
    toast(error.message);
  }
});

document.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-desktop-action]');
  if (!button || !desktop.enabled || button.disabled) return;
  const { desktopAction, job, file } = button.dataset;
  if (!['save_job', 'save_file', 'open_file', 'show_file'].includes(desktopAction)) return;
  button.disabled = true;
  try {
    await desktop.call(desktopAction, job, ...(file ? [file] : []));
    await desktop.refresh([job]);
    changed();
    if (desktopAction.startsWith('save')) toast('Результат сохранён в папку.');
  } catch (error) {
    toast(error.message);
  } finally {
    button.disabled = false;
  }
});
