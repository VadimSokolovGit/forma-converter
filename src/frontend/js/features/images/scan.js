import {MessageError, setMessage, setErrorMessage} from '../../shared/i18n.js';
import {serverError, messageError} from '../../shared/server-errors.js';
import { api } from '../../shared/api.js';
import { desktop } from '../../shared/desktop.js';

/** Preview is transactional: every attempt starts from the same current draft. */
export function createScanControls({dialog, listen, canvas, snapshot, loadBitmap, restore, finishText, setBusy, commit, select}) {
  const $ = id => document.getElementById('scan-' + id);
  const message = document.getElementById('image-editor-message');
  let draft = null, before = false;
  const settings = () => ({auto_deskew:$('auto').checked, angle:Number($('angle').value),
    crop_margins:$('crop').checked, remove_shadows:$('shadows').checked,
    contrast:$('contrast').checked, mode:$('mode').value});
  function paint() {
    dialog.classList.toggle('scan-preview-pending', Boolean(draft?.result));
    for (const id of ['compare','apply','cancel']) $(id).hidden = !draft?.result;
    $('angle').disabled = $('auto').checked;
    setMessage($('compare'), before ? 'images.scan.showResult' : 'images.scan.showOriginal');
    if (draft?.result) {
      for (const control of dialog.querySelectorAll('#image-editor-tools button, #image-editor-tools input, .image-editor-actions button, #image-editor-copy, #image-editor-apply')) control.disabled = true;
      canvas().discardActiveObject(); canvas().selection = false;
      canvas().skipTargetFind = true; canvas().isDrawingMode = false;
    }
  }
  function describe() {
    if (!draft?.result) return;
    const result = draft.result;
    const shown = before ? draft.base : result;
    const notes = result.notes.map((note,index) => messageError(result.note_info?.[index],note))
      .reduce((first,second) => first === null ? second : new MessageError('images.scan.joinNotes',{first,second}), null) || '';
    setMessage(message, before ? 'images.scan.description.original' : 'images.scan.description.result', {width:shown.width, height:shown.height, angle:result.angle.toFixed(1), notes});
  }
  listen($('auto'), 'change', paint);
  listen($('preview'), 'click', async () => {
    finishText();
    const options = settings();
    if (!Number.isFinite(options.angle) || Math.abs(options.angle) > 15) {
      setMessage(message, 'images.scan.angleError'); return;
    }
    const base = draft?.base || snapshot();
    const source = draft?.source || canvas().toDataURL({format:'png', multiplier:1});
    setBusy(true); setMessage(message, 'images.scan.processing');
    try {
      if (!(await api.formats()).features?.scan_editor) throw new MessageError('images.scan.restart');
      let result;
      if (desktop.enabled) result = await desktop.call('process_scan', source, options);
      else {
        const bytes = Uint8Array.from(atob(source.split(',')[1]), c => c.charCodeAt(0));
        const body = new FormData(); body.append('file', new Blob([bytes], {type:'image/png'}), 'scan.png');
        body.append('settings', JSON.stringify(options));
        const response = await fetch('/api/editor/scan', {method:'POST', body});
        result = await response.json();
        if (!response.ok) throw (result.detail || result.error_info ? serverError(result) : new MessageError('images.scan.failed'));
      }
      await loadBitmap(result.image, result.width, result.height);
      draft = {base, source, result}; before = false;
      setBusy(false); paint(); describe();
    } catch (error) { setBusy(false); paint(); setErrorMessage(message, error); }
  });
  listen($('compare'), 'click', async () => {
    if (!draft?.result) return;
    setBusy(true);
    try {
      before = !before;
      if (before) await restore(draft.base);
      else await loadBitmap(draft.result.image, draft.result.width, draft.result.height);
    } finally { setBusy(false); paint(); describe(); }
  });
  listen($('cancel'), 'click', async () => {
    if (!draft) return;
    setBusy(true);
    try { await restore(draft.base); draft = null; before = false; }
    finally { setBusy(false); paint(); select(); }
  });
  listen($('apply'), 'click', async () => {
    if (!draft?.result) return;
    setBusy(true);
    try {
      if (before) await loadBitmap(draft.result.image, draft.result.width, draft.result.height);
      draft = null; before = false; setBusy(false); paint(); commit(); select();
      setMessage(message, 'images.scan.applied');
    } catch (error) { setBusy(false); paint(); setErrorMessage(message, error); }
  });
  paint();
  return {sync:paint, get pending() { return Boolean(draft); }, clear() { draft = null; before = false; paint(); }};
}
