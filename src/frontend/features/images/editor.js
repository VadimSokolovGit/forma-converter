import {t, MessageError, setMessage, setErrorMessage} from '../../shared/i18n.js';
import { createScanControls } from './scan.js';
import { desktop } from '../../shared/desktop.js';
import { browserEditorSource } from './source.js';
import { escape, extension, toastMessage, toastError } from '../../shared/ui.js';

export const editableImage = (item) => ['png','jpg','jpeg','webp','bmp','tif','tiff','heic','heif','avif','ico'].includes(extension(item.file.name));
let library;
function loadLibrary() {
  return library ||= new Promise((resolve, reject) => {
    const script = document.createElement('script'); script.src = '/vendor/fabric/fabric.min.js';
    script.onload = () => resolve(window.fabric);
    script.onerror = () => { library = null; reject(new MessageError('images.libraryFailed')); };
    document.head.append(script);
  });
}

export async function openImageEditor(items, replace) {
  const dialog = document.querySelector('#image-editor');
  if (dialog.open) return;
  const $ = (id) => document.getElementById('image-editor-' + id);
  const entries = items.filter(editableImage).map(item => ({item, history: [], cursor: -1, dirty: false}));
  if (!entries.length) { toastMessage('images.addImage'); return; }
  let f, canvas, current = -1, tool = 'select', start, shape, changing = false, working = false, closed = false;
  let scanControls;
  const disposers = [];
  function listen(element, event, action) { element.addEventListener(event, action); disposers.push(() => element.removeEventListener(event, action)); }
  function controls(busy) {
    working = busy;
    for (const el of dialog.querySelectorAll('button, input, select')) el.disabled = busy;
    if (!busy && current >= 0) {
      const entry = entries[current];
      $('undo').disabled = entry.cursor <= 0; $('redo').disabled = entry.cursor >= entry.history.length - 1;
      $('apply').disabled = !entries.some(entry => entry.dirty);
      $('delete').disabled = !canvas?.getActiveObjects().length;
      if (!entry.history.length) {
        for (const el of dialog.querySelectorAll('#image-editor-tools button, .image-editor-actions button, #image-editor-copy')) el.disabled = true;
      }
    }
    if (!busy) scanControls?.sync();
  }
  function finishText() {
    const active = canvas?.getActiveObject();
    if (active?.isEditing) active.exitEditing();
  }
  function toolHint() {
    if (working || current < 0 || !entries[current].history.length) return;
    const count = canvas.getActiveObjects().length;
    $('delete').disabled = !count;
    setMessage($('message'), tool === 'select'
      ? count ? 'images.selectedHint' : 'images.selectHint'
      : tool === 'text' ? 'images.textHint' : 'images.drawHint');
  }
  function snapshot() { return {width: canvas.width, height: canvas.height, json: canvas.toObject()}; }
  function remember() {
    if (changing || closed) return;
    const entry = entries[current];
    entry.history.splice(entry.cursor + 1); entry.history.push(snapshot());
    if (entry.history.length > 12) entry.history.shift();
    entry.cursor = entry.history.length - 1; entry.dirty = true; controls(false); filmstrip();
  }
  function fit() {
    if (!canvas) return;
    const stage = $('stage'); const zoom = $('zoom').value;
    const scale = zoom === 'fit' ? Math.min((stage.clientWidth - 60) / canvas.width, (stage.clientHeight - 60) / canvas.height, 1) : Number(zoom);
    canvas.setDimensions({width: Math.max(1, canvas.width * scale), height: Math.max(1, canvas.height * scale)}, {cssOnly: true});
    canvas.calcOffset();
    if (entries[current]) {
      $('name').textContent = `${current + 1} / ${entries.length} · ${entries[current].item.file.name} · ${canvas.width} × ${canvas.height} px`;
      $('canvas').setAttribute('aria-label', entries[current].item.file.name);
    }
  }
  function chooseTool(next) {
    tool = next; canvas.discardActiveObject(); canvas.isDrawingMode = ['pen', 'marker'].includes(tool);
    canvas.selection = tool === 'select'; canvas.skipTargetFind = tool !== 'select';
    canvas.defaultCursor = tool === 'select' ? 'default' : 'crosshair';
    if (canvas.isDrawingMode) {
      canvas.freeDrawingBrush = new f.PencilBrush(canvas);
      canvas.freeDrawingBrush.color = tool === 'marker' ? new f.Color($('color').value).setAlpha(.3).toRgba() : $('color').value;
      canvas.freeDrawingBrush.width = Number($('width').value) * (tool === 'marker' ? 4 : 1);
    }
    for (const button of dialog.querySelectorAll('[data-edit-tool]')) button.setAttribute('aria-pressed', String(button.dataset.editTool === tool));
    canvas.requestRenderAll(); toolHint();
  }
  function filmstrip() {
    $('filmstrip').innerHTML = entries.map((entry, index) => `<button type="button" data-editor-index="${index}" aria-pressed="${index === current}" ${working ? 'disabled' : ''}><img src="${entry.item.preview || '/assets/logo.svg'}" alt=""><span data-no-translate>${escape(entry.item.file.name)}</span>${entry.dirty ? ' •' : ''}</button>`).join('');
  }
  async function loadBitmap(data, width, height) {
    const image = await f.FabricImage.fromURL(data);
    canvas.clear(); canvas.setDimensions({width, height});
    image.set({left: 0, top: 0, selectable: false, evented: false});
    canvas.add(image); canvas.renderAll(); fit();
  }
  async function restore(entry) {
    changing = true;
    try {
      const state = entry.history[entry.cursor];
      canvas.setDimensions({width: state.width, height: state.height});
      await canvas.loadFromJSON(state.json); canvas.renderAll(); fit(); chooseTool(tool);
    } finally { changing = false; }
  }
  async function switchFile(index) {
    if (working || closed || index === current && entries[index].history.length) return;
    finishText(); scanControls?.clear(); controls(true); current = index; filmstrip();
    const entry = entries[index]; $('name').textContent = `${index + 1} / ${entries.length} · ${entry.item.file.name}`;
    setMessage($('message'), 'images.opening');
    try {
      if (entry.history.length) await restore(entry);
      else {
        let source;
        if (entry.item.file.nativeId) source = await desktop.call('editor_source', entry.item.file.nativeId);
        else if (['png', 'jpg', 'jpeg', 'bmp', 'webp'].includes(extension(entry.item.file.name))) {
          // Open the exact File selected/pasted by the user, without a server round trip.
          source = await browserEditorSource(entry.item.file);
        }
        else {
          const body = new FormData(); body.append('file', entry.item.file);
          const response = await fetch('/api/editor/source', {method: 'POST', body});
          if ([404, 405].includes(response.status)) source = await browserEditorSource(entry.item.file);
          else {
            source = await response.json();
            if (!response.ok) throw (source.detail || source.error_info ? serverError(source) : new MessageError('images.openFailed'));
          }
        }
        if (closed) return;
        const pixels = entries.reduce((sum, entry) => sum + (entry.original ? entry.original.width * entry.original.height : 0), 0);
        if (pixels + source.width * source.height > 80_000_000) throw new MessageError('images.sessionLimit');
        entry.original = source;
        await loadBitmap(source.image, source.width, source.height);
        if (entry.item.rotation) await rotate(false, entry.item.rotation);
        entry.history = [snapshot()]; entry.cursor = 0;
      }
      setMessage($('message'), 'images.opened');
      chooseTool('select');
    } catch (error) { setErrorMessage($('message'), error); canvas.clear(); }
    finally { if (!closed) { controls(false); $('apply').disabled = !entries.some(e => e.dirty); } }
  }
  async function rotate(record = true, angle = 90) {
    const original = canvas.toCanvasElement(); const swap = angle % 180 !== 0;
    const result = document.createElement('canvas'); result.width = swap ? original.height : original.width; result.height = swap ? original.width : original.height;
    const context = result.getContext('2d'); context.translate(result.width / 2, result.height / 2); context.rotate(angle * Math.PI / 180);
    context.drawImage(original, -original.width / 2, -original.height / 2);
    await loadBitmap(result.toDataURL('image/png'), result.width, result.height); if (record) remember();
  }
  async function finishRegion(box) {
    if (box.width < 2 || box.height < 2) return;
    const raw = canvas.toCanvasElement();
    if (tool === 'crop') {
      const cut = document.createElement('canvas'); cut.width = box.width; cut.height = box.height;
      cut.getContext('2d').drawImage(raw, box.left, box.top, box.width, box.height, 0, 0, box.width, box.height);
      await loadBitmap(cut.toDataURL(), cut.width, cut.height);
    } else {
      const patch = document.createElement('canvas'); patch.width = box.width; patch.height = box.height;
      const ctx = patch.getContext('2d');
      if (tool === 'pixelate') {
        const tiny = document.createElement('canvas'); tiny.width = Math.max(1, Math.round(box.width / 18)); tiny.height = Math.max(1, Math.round(box.height / 18));
        tiny.getContext('2d').drawImage(raw, box.left, box.top, box.width, box.height, 0, 0, tiny.width, tiny.height);
        ctx.imageSmoothingEnabled = false; ctx.drawImage(tiny, 0, 0, patch.width, patch.height);
      } else {
        // Blur the full source first so region edges do not bleed transparent pixels.
        const blurred = document.createElement('canvas'); blurred.width = raw.width; blurred.height = raw.height;
        const blur = blurred.getContext('2d'); blur.filter = `blur(${Math.max(8, Number($('width').value) * 2)}px)`; blur.drawImage(raw, 0, 0);
        ctx.drawImage(blurred, box.left, box.top, box.width, box.height, 0, 0, box.width, box.height);
      }
      const image = await f.FabricImage.fromURL(patch.toDataURL()); image.set({left: box.left, top: box.top}); canvas.add(image);
    }
    canvas.renderAll(); remember();
  }
  function close() {
    if (working) return;
    if (entries.some(e => e.dirty) && !window.confirm(t('images.confirmClose'))) return;
    dialog.close();
  }
  dialog.showModal(); controls(true);
  listen(dialog, 'cancel', event => { event.preventDefault(); close(); });
  listen(dialog, 'close', () => { closed = true; disposers.forEach(dispose => dispose()); canvas?.dispose(); });
  try {
    f = await loadLibrary(); if (closed) return;
    canvas = new f.Canvas('image-editor-canvas', {enableRetinaScaling: false, preserveObjectStacking: true});
    canvas.on('object:modified', remember); canvas.on('path:created', remember);
    canvas.on('mouse:down', event => {
      if (working || scanControls?.pending || !entries[current]?.history.length || ['select','pen','marker'].includes(tool)) return;
      const p = canvas.getScenePoint(event.e); start = {x: Math.max(0, Math.min(canvas.width, p.x)), y: Math.max(0, Math.min(canvas.height, p.y))};

    });
    canvas.on('text:editing:exited', remember);
    canvas.on('text:changed', () => { if (!changing && entries[current]) entries[current].dirty = true; });
    for (const event of ['selection:created', 'selection:updated', 'selection:cleared']) canvas.on(event, toolHint);
    canvas.on('object:added', ({target}) => { if (target && 'hiddenTextareaContainer' in target) target.hiddenTextareaContainer = dialog; });
    canvas.on('mouse:move', event => {
      if (!start) return;
      const p = canvas.getScenePoint(event.e); const x = Math.max(0, Math.min(canvas.width, p.x)), y = Math.max(0, Math.min(canvas.height, p.y));
      if (shape) canvas.remove(shape);
      const box = {left: Math.min(start.x,x), top: Math.min(start.y,y), width: Math.abs(x-start.x), height: Math.abs(y-start.y)};
      const style = {stroke: $('color').value, strokeWidth: Number($('width').value), fill: 'transparent', selectable: false, evented: false};
      if (['line','arrow'].includes(tool)) {
        const line = new f.Line([start.x,start.y,x,y], style);
        if (tool === 'arrow') {
          const angle = Math.atan2(y-start.y,x-start.x), n = Math.max(15, style.strokeWidth * 4);
          const head = new f.Polygon([{x,y}, {x:x-n*Math.cos(angle-.5),y:y-n*Math.sin(angle-.5)}, {x:x-n*Math.cos(angle+.5),y:y-n*Math.sin(angle+.5)}], {...style, fill: style.stroke});
          shape = new f.Group([line,head], {selectable:false,evented:false});
        } else shape = line;
      } else if (tool === 'ellipse') shape = new f.Ellipse({...style, left:box.left, top:box.top, rx:box.width/2, ry:box.height/2});
      else shape = new f.Rect({...style, ...box, ...(tool === 'redact' ? {fill: '#000000', strokeWidth: 0} : {})});
      canvas.add(shape); canvas.requestRenderAll();
    });
    canvas.on('mouse:up', async () => {
      if (!start) return;
      if (tool === 'text') {
        const text = new f.IText(t('images.textPlaceholder'), {left: start.x, top: start.y, fill: $('color').value, fontSize: Number($('font-size').value) || 36, hiddenTextareaContainer: dialog});
        start = null; canvas.add(text); chooseTool('select'); canvas.setActiveObject(text);
        text.enterEditing(); text.selectAll(); text.hiddenTextarea?.focus(); remember(); return;
      }
      start = null;
      if (!shape) return;
      const selected = shape; shape = null;
      if (['crop','blur','pixelate'].includes(tool)) {
        const box = {left: Math.round(selected.left), top: Math.round(selected.top), width: Math.floor(selected.width), height: Math.floor(selected.height)};
        canvas.remove(selected); controls(true);
        try { await finishRegion(box); } catch (error) { toastError(error); } finally { controls(false); }
      } else { selected.set({selectable: true, evented: true}); remember(); }
    });
    listen($('tools'), 'click', event => { const button = event.target.closest('[data-edit-tool]'); if (button && !working) chooseTool(button.dataset.editTool); });
    for (const id of ['color','width','font-size']) listen($(id), 'input', () => {
      const active = canvas.getActiveObjects();
      for (const object of active) {
        if (id === 'font-size' && object instanceof f.IText) object.set('fontSize', Math.max(8, Math.min(500, Number($('font-size').value) || 36)));
        else if (id === 'color') object.set(object instanceof f.IText ? 'fill' : 'stroke', $('color').value);
        else if (id === 'width' && !(object instanceof f.IText)) object.set('strokeWidth', Number($('width').value));
        object.setCoords();
      }
      if (active.length) { canvas.requestRenderAll(); remember(); } else chooseTool(tool);
    });
    listen($('filmstrip'), 'click', event => { const button = event.target.closest('[data-editor-index]'); if (button) switchFile(Number(button.dataset.editorIndex)); });
    for (const [id, step] of [['undo',-1],['redo',1]]) listen($(id), 'click', async () => {
      const entry = entries[current]; controls(true); entry.cursor += step;
      try { await restore(entry); entry.dirty = true; } finally { controls(false); filmstrip(); }
    });
    listen($('delete'), 'click', () => { const objects = canvas.getActiveObjects().filter(obj => obj.selectable); if (objects.length) { canvas.remove(...objects); canvas.discardActiveObject(); remember(); } });
    listen($('rotate'), 'click', async () => { finishText(); controls(true); try { await rotate(); } finally { controls(false); } });
    listen($('reset'), 'click', async () => {
      const entry = entries[current]; if (!entry.original) return;
      controls(true); try { await loadBitmap(entry.original.image, entry.original.width, entry.original.height); if (entry.item.rotation) await rotate(false, entry.item.rotation); remember(); } finally { controls(false); }
    });
    listen($('zoom'), 'change', fit); listen(window, 'resize', fit);
    const stageResize = new ResizeObserver(fit); stageResize.observe($('stage'));
    disposers.push(() => stageResize.disconnect());
    listen($('close'), 'click', close);
    listen(dialog, 'keydown', event => {
      if (working || scanControls?.pending || canvas.getActiveObject()?.isEditing || event.target.matches('input, textarea, select')) return;
      if ((event.ctrlKey || event.metaKey) && ['z','y'].includes(event.key.toLowerCase())) {
        event.preventDefault();
        const button = $(event.key.toLowerCase() === 'y' || event.shiftKey ? 'redo' : 'undo');
        if (!button.disabled) button.click();
      } else if (event.key === 'Delete') { event.preventDefault(); $('delete').click(); }
    });
    listen($('copy'), 'click', async () => {
      if (working || !entries[current]?.history.length) return;
      finishText();
      if (!navigator.clipboard?.write || !window.ClipboardItem) {
        setMessage($('message'), 'images.clipboardUnavailable');
        return;
      }
      $('copy').disabled = true;
      try {
        // Call write immediately in the user gesture; Safari accepts a promise-backed PNG.
        const image = canvas.toCanvasElement();
        const blob = new Promise((resolve, reject) => image.toBlob(value => value ? resolve(value) : reject(new MessageError('images.prepareFailed')), 'image/png'));
        await navigator.clipboard.write([new ClipboardItem({'image/png': blob})]);
        setMessage($('message'), 'images.copied');
      } catch {
        setMessage($('message'), 'images.clipboardDenied');
      } finally { $('copy').disabled = false; }
    });
    listen($('apply'), 'click', async () => {
      finishText(); controls(true); const replacements = [];
      try {
        for (const entry of entries.filter(entry => entry.dirty)) {
          setMessage($('message'), 'images.saving', {name:entry.item.file.name});
          await restore(entry);
          const data = canvas.toDataURL({format:'png', multiplier:1});
          if (data.length > 100 * 1024 * 1024 * 4 / 3) throw new MessageError('images.resultLimit');
          let file;
          if (entry.item.file.nativeId) file = await desktop.call('editor_save', entry.item.file.nativeId, data);
          else {
            const bytes = Uint8Array.from(atob(data.split(',')[1]), character => character.charCodeAt(0));
            const blob = new Blob([bytes], {type: 'image/png'});
            file = new File([blob], entry.item.file.name.replace(/\.[^.]+$/, '') + '-edited.png', {type:'image/png'});
          }
          replacements.push({item: entry.item, file});
        }
        await replace(replacements); entries.forEach(entry => entry.dirty = false); dialog.close();
      } catch (error) { setErrorMessage($('message'), error); controls(false); }
    });
    scanControls = createScanControls({dialog, listen, canvas: () => canvas, snapshot, loadBitmap,
      restore: state => restore({history:[state], cursor:0}), finishText,
      setBusy:controls, commit:remember, select:() => chooseTool('select')});
    working = false; await switchFile(0);
  } catch (error) { toastError(error); dialog.close(); }
}
import {serverError} from '../../shared/server-errors.js';
