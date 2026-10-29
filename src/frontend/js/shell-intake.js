/** Consume user-authorized OS file selections only through the native bridge. */
import {desktop} from './desktop.js';
import {toast} from './ui.js';
import {receiveCompressionRequest} from './compression-controls.js';
export function createShellIntake({state, addFiles, renderTargets, showView, resetCategory}) {
  const pending = [];
  let reading = false;
  async function poll() {
    if (!desktop.enabled || !state.catalog || state.busy || state.adding || reading) return;
    reading = true;
    try {
      if (!pending.length) pending.push(...await desktop.call('take_open_requests'));
      const request = pending.shift();
      if (!request) return;
      if (request.profile === 'compress') {
        if (!receiveCompressionRequest(request)) { pending.unshift(request); return; }
        showView('compression');
        return;
      }
      showView('converter');
      resetCategory();
      const quick = request.profile !== 'open';
      if (quick) document.querySelector('#clear-files').click();
      renderTargets();
      await addFiles(request.files || []);
      if (request.errors?.length) toast(request.errors.join('\n'));
      if (quick && request.files?.length) {
        const profile = {jpeg:'jpeg',pdf:'print',photo:'photo'}[request.profile];
        const selector = document.querySelector('#task-preset');
        const option = [...selector.options].find(o => o.value === profile);
        if (!option || option.disabled || request.errors?.length || state.files.length !== request.files.length) {
          toast('Быстрое действие не запущено: проверьте совместимость выбранных файлов.');
          return;
        }
        selector.value = profile; selector.dispatchEvent(new Event('change'));
        const button = document.querySelector('#convert-button');
        if (!button.disabled) button.click();
        else toast('Проверьте формат и необходимые движки перед конвертацией.');
      } else if (request.files?.length) toast(`Добавлено файлов: ${request.files.length}`);
    } catch (e) { toast(e.message); }
    finally { reading = false; }
  }
  setInterval(poll, 900);
  window.addEventListener('forma:desktopchanged', poll);
  window.addEventListener('forma:catalogready', poll);
}
