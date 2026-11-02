import {intakeMessages} from '../../shared/server-errors.js';
import {createJobWatcher} from '../../shared/job-watcher.js';
import { fileSettings } from '../../shared/file-settings.js';
import { api } from '../../shared/api.js';
import { createCompressionFiles } from './files.js';
import {compressionStatus, compressionResults} from './presentation.js';
import {onLocaleChange, setMessage, clearMessage, setErrorMessage} from '../../shared/i18n.js';

export function initializeCompression(scope) {
  const watcher = createJobWatcher({load:api.job, scope, interval:700});
  /** Compression jobs use the same file cards and input handling as conversion. */

  const $ = (id) => document.getElementById(id);
  let active = null, working = false, selection;
  let statusJob = null, lastResult = null;
  function showMessage(key, parameters) {
    statusJob = null;
    setMessage($('compression-status'), key, parameters);
  }
  function showError(error) {
    statusJob = null;
    setErrorMessage($('compression-status'), error);
  }
  function renderStatus() {
    if (statusJob) clearMessage($('compression-status'),
      compressionStatus(statusJob.job, statusJob.action, statusJob.complete));
  }
  function renderResult() {
    if (lastResult) $('compression-results').innerHTML = compressionResults(lastResult.job, lastResult);
  }
  function publish(job, context, complete = false) {
    statusJob = {job, ...context, complete};
    renderStatus();
    if (complete) { lastResult = statusJob; renderResult(); }
  }
  onLocaleChange(() => { renderStatus(); renderResult(); }, scope);
  const sizeFields = ['compression-target-value', 'compression-target-unit'];
  function targetControls() {
    const enabled = $('compression-action').value === 'compress' && $('compression-target-enabled').checked;
    $('compression-target-row').hidden = $('compression-action').value !== 'compress';
    $('compression-target-fields').hidden = !enabled;
    $('compression-target-enabled').disabled = working;
    for (const id of sizeFields) $(id).disabled = working || !enabled;
    const totalEnabled = $('compression-action').value === 'compress' && $('compression-total-enabled').checked;
    $('compression-total-row').hidden = $('compression-action').value !== 'compress';
    $('compression-total-fields').hidden = !totalEnabled;
    $('compression-total-enabled').disabled = working;
    for (const id of ['compression-total-value', 'compression-total-unit']) $(id).disabled = working || !totalEnabled;
  }
  scope.listen($('compression-target-enabled'), 'change', targetControls);
  scope.listen($('compression-total-enabled'), 'change', targetControls);
  function syncSubmit() { $('compression-submit').disabled = working || !selection?.items.length; }
  selection = createCompressionFiles(syncSubmit, scope);
  function mode() {
    const action = $('compression-action').value;
    $('compression-format-row').hidden = action !== 'pack';
    $('compression-level-row').hidden = action === 'extract';
    setMessage($('compression-submit'), `compression.submit.${action}`);
    setMessage($('compression-help'), `compression.help.${action}`);
    targetControls();
    if (action !== 'compress') selection.resetRotation();
    else selection.setBusy(working);
  }
  scope.listen($('compression-action'), 'change', mode);
  scope.listen($('compression-cancel'), 'click', async () => {
    if (active) { try { await api.cancel(active); } catch (error) { showError(error); } }
  });
  scope.listen($('compression-form'), 'submit', async (event) => {
    event.preventDefault();
    if (working || !selection.items.length) return;
    const submitted = selection.items.slice(), files = submitted.map(item => item.file);
    const action = $('compression-action').value;
    const target = action === 'pack' ? $('compression-format').value : 'zip';
    const options = {operation:action, photo_metadata:'preserve', compression_level:$('compression-level').value,
      file_settings:fileSettings(submitted, {rotation:action === 'compress', archives:action === 'extract'})};
    const ceiling = action === 'compress' && $('compression-target-enabled').checked
      ? Math.floor(Number($('compression-target-value').value) * Number($('compression-target-unit').value)) : null;
    if (ceiling !== null && (!Number.isSafeInteger(ceiling) || ceiling < 1024 || ceiling > 32 * 1024 ** 3)) {
      $('compression-result').hidden = false;
      showMessage('compression.invalidTarget');
      return;
    }
    const totalCeiling = action === 'compress' && $('compression-total-enabled').checked
      ? Math.floor(Number($('compression-total-value').value) * Number($('compression-total-unit').value)) : null;
    if (totalCeiling !== null && (!Number.isSafeInteger(totalCeiling) || totalCeiling < 1024 * files.length || totalCeiling > 32 * 1024 ** 3)) {
      $('compression-result').hidden = false;
      showMessage('compression.invalidTotal', {count:files.length});
      return;
    }
    options.compression_total_bytes = totalCeiling;
    options.compression_target_bytes = ceiling;
    working = true; targetControls(); selection.setBusy(true);
    ['compression-action','compression-format','compression-level'].forEach(id => { $(id).disabled = true; });
    $('compression-result').hidden = false;
    lastResult = null;
    $('compression-results').replaceChildren();
    showMessage('compression.preparing');
    const context = {action, ceiling, totalCeiling};
    try {
      if (ceiling || totalCeiling) {
        const features = (await api.formats()).features || {};
        if (ceiling && !features.compression_target_size || totalCeiling && !features.compression_total_size) {
          showMessage('compression.restartTarget'); return;
        }
      }
      if (action === 'extract' && options.file_settings.some(item => item.archive_members !== null) && !(await api.formats()).features?.archive_selection) {
        showMessage('compression.restartArchive'); return;
      }
      let job = await api.convert(files, target, options); if (!scope.active) return; active = job.id;
      $('compression-cancel').hidden = false; selection.update(job, submitted);
      job = await watcher.follow(job, current => {
        selection.update(current, submitted);
        publish(current, context);
      });
      if (!scope.active) return;
      publish(job, context, true);
    } catch (error) { if (scope.active && error.name !== 'AbortError') showError(error); }
    finally {
      if (!scope.active) return;
      active = null; working = false; $('compression-cancel').hidden = true;
      ['compression-action','compression-format','compression-level'].forEach(id => { $(id).disabled = false; });
      targetControls(); selection.setBusy(false);
    }
  });
  mode(); selection.setBusy(false); syncSubmit();

  /** Explorer selections open the tool for review before any lossy processing. */
  function receiveCompressionRequest(request) {
    if (working) return false;
    $('compression-clear').click();
    const supported = new Set(['jpg','jpeg','png','webp','pdf','mp4','mkv','mov','webm','mp3','m4a','ogg','opus']);
    const files = request.files || [];
    const compressible = files.length && files.every(file => supported.has(file.name.split('.').pop().toLowerCase()));
    $('compression-action').value = compressible ? 'compress' : 'pack';
    $('compression-format').value = 'zip';
    $('compression-result').hidden = true;
    mode();
    selection.add(files, intakeMessages(request));
    return true;
  }

  return {receiveCompressionRequest};
}
