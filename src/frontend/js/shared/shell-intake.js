import {intakeError} from './server-errors.js';
/** Consume user-authorized OS file selections only through the native bridge. */
import {desktop} from './desktop.js';
import { toastMessage, toastError } from './ui.js';
export function createShellIntake({scope, receiveCompressionRequest, state, addFiles, renderTargets, showView, resetCategory}) {
  const pending = [];
  let reading = false;
  async function poll() {
    if (!desktop.enabled || !state.catalog || state.busy || state.adding || reading) return;
    reading = true;
    try {
      if (!pending.length) pending.push(...await desktop.call('take_open_requests'));
      if (!scope.active) return;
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
      if (request.errors?.length) toastError(intakeError(request));
      if (quick && request.files?.length) {
        const profile = {jpeg:'jpeg',pdf:'print',photo:'photo'}[request.profile];
        const selector = document.querySelector('#task-preset');
        const option = [...selector.options].find(o => o.value === profile);
        if (!option || option.disabled || request.errors?.length || state.files.length !== request.files.length) {
          toastMessage('shell.incompatible');
          return;
        }
        selector.value = profile; selector.dispatchEvent(new Event('change'));
        const button = document.querySelector('#convert-button');
        if (!button.disabled) button.click();
        else toastMessage('shell.checkEngines');
      } else if (request.files?.length) toastMessage('shell.added', {count:request.files.length});
    } catch (e) { toastError(e); }
    finally { reading = false; }
  }
  scope.interval(poll, 900);
  scope.listen(window, 'forma:desktopchanged', poll);
  scope.listen(window, 'forma:catalogready', poll);
}
