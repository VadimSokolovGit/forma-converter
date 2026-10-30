import {t, onLocaleChange, setMessage, clearMessage, setErrorMessage, setAttributeMessage, MessageError} from './i18n.js';
/** Page/zoom coordination is separate from rendering and asynchronous request revisions. */
import { api } from './api.js';
import { size, toastError } from './ui.js';
import { overlayCompatible, linkedScroll } from './comparison-utils.js';

let dialog, gallery, scope;
let session = 0, cleanup = () => {};
const zoomChoices = [['fit', {key:'preview.fitWhole'}], ['1', {key:'preview.width'}], ['2', '200%'], ['3', '300%']];

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function localized(tag, key, className) {
  const node = element(tag, '', className); setMessage(node, key); return node;
}
function part(node, index, key) {
  node.setAttribute('data-i18n-parts', `${index}:${key}`);
  node.childNodes[index].nodeValue = t(key);
}
function select(choices, labelKey) {
  const node = element('select'); setAttributeMessage(node, 'aria-label', labelKey);
  for (const [value, text] of choices) {
    const option = typeof text === 'object' ? localized('option', text.key) : element('option', text);
    option.value = value; node.append(option);
  }
  return node;
}

function pane(role, name, load, initial = null, firstPage = 0, changed = () => {}) {
  const labelKey = suffix => `preview.${role}.${suffix}`;
  const section = element('section', '', 'comparison-pane');
  const heading = localized('h3', labelKey('title')), filename = element('p', name, 'field-help');
  const tools = element('div', '', 'preview-tools');
  const previous = element('button', '←'); previous.type = 'button';
  setAttributeMessage(previous, 'aria-label', labelKey('previous'));
  const counter = element('span'); counter.setAttribute('role', 'status');
  const next = element('button', '→'); next.type = 'button';
  setAttributeMessage(next, 'aria-label', labelKey('next'));
  const number = element('input'); number.type = 'number'; number.min = 1; number.step = 1;
  setAttributeMessage(number, 'aria-label', labelKey('number'));
  const zoom = select(zoomChoices, labelKey('zoom')); zoom.value = '1';
  const viewport = element('div', '', 'preview-viewport');
  const info = element('p', '', 'field-help');
  tools.append(previous, counter, next, number, zoom); section.append(heading, filename, tools, viewport, info);
  gallery.append(section);
  const currentSession = session;
  let data = initial, page = firstPage, revision = 0, disposed = false, loading = false;
  const controller = {
    section, viewport, get data() { return data; }, get page() { return page; }, get zoom() { return zoom.value; },
    get count() { return data?.kind === 'pdf' ? data.page_count : 1; },
    get image() { return data?.pages.find((item) => item.number === page + 1) || data?.pages[0]; },
    setPage(value, emit = true) {
      if (!Number.isInteger(value) || value < 0 || data && value >= controller.count) return;
      page = value; refresh(); if (emit) changed('page', controller);
    },
    setZoom(value, emit = true) {
      if (!zoomChoices.some(([key]) => key === value)) return;
      zoom.value = value; refresh(); if (emit) changed('zoom', controller);
    },
    dispose() { disposed = true; revision += 1; stopLocale(); section.remove(); },
  };
  function draw(error = null) {
    clearMessage(viewport);
    const selected = controller.image;
    if (error) { const notice=element('p'); setErrorMessage(notice,error); viewport.append(notice); }
    else if (selected?.image.startsWith('data:image/png;base64,')) {
      const image = element('img'); image.src = selected.image;
      setAttributeMessage(image, 'alt', labelKey('image'), {name,page:page+1});
      image.classList.toggle('fit-whole', zoom.value === 'fit');
      if (zoom.value !== 'fit') image.style.width = `${Number(zoom.value) * 100}%`;
      viewport.append(image);
    }
    counter.textContent = `${page + 1} / ${controller.count}`;
    previous.disabled = loading || !load || page <= 0;
    next.disabled = loading || !load || !data || page >= controller.count - 1;
    number.value = page + 1; number.max = controller.count;
    number.disabled = loading || !load || data?.kind !== 'pdf';
    zoom.disabled = !load && !data;
    updateInfo();
  }
  function updateInfo() {
    const selected = controller.image;
    info.textContent = data ? `${size(data.size)} · ${selected?.width || '?'} × ${selected?.height || '?'}${data.kind === 'pdf' ? ' pt' : ' px'}${data.kind !== 'pdf' && data.page_count > 1 ? t('preview.firstFrame') : ''}` : '';
  }
  async function refresh() {
    if (!load) { draw(); changed('ready', controller); return; }
    const request = ++revision;
    loading = true; draw(); setMessage(viewport, 'preview.loading');
    try {
      const result = await load(page, zoom.value === 'fit' ? 1 : Number(zoom.value));
      if (session !== currentSession || revision !== request || disposed) return;
      data = result; loading = false; draw(); changed('ready', controller);
    } catch (error) {
      if (session === currentSession && revision === request && !disposed) {
        data = null; loading = false; draw(error); changed('ready', controller);
      }
    }
  }
  scope.listen(previous, 'click', () => controller.setPage(page - 1));
  scope.listen(next, 'click', () => controller.setPage(page + 1));
  scope.listen(number, 'change', () => {
    if (!number.checkValidity()) { number.reportValidity(); number.value = page + 1; return; }
    controller.setPage(Number(number.value) - 1);
  });
  scope.listen(number, 'keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); number.dispatchEvent(new Event('change')); } });
  scope.listen(zoom, 'change', () => controller.setZoom(zoom.value));
  const stopLocale = onLocaleChange(updateInfo);
  if (initial) { draw(); queueMicrotask(() => changed('ready', controller)); } else refresh();
  return controller;
}

function open(name, comparison) {
  cleanup(); cleanup = () => {}; session += 1;
  document.querySelector('#preview-name').textContent = name;
  setMessage(document.querySelector('#preview-info'), comparison ? 'preview.compareHint' : 'preview.singleHint');
  gallery.replaceChildren(); gallery.classList.toggle('comparison', comparison);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

export function showPreview(name, data, load = null) {
  open(name, false);
  const single = pane('single', name, load, data); cleanup = () => single.dispose();
}


function comparison(job, output) {
  const original = element('div', '', 'comparison-source');
  const sourceLabel = localized('label', 'preview.source'); sourceLabel.htmlFor = 'compare-source';
  const selector = select(job.names.map((name, index) => [index, name]), 'preview.source'); selector.id = 'compare-source';
  selector.value = output.source_index ?? 0; original.append(sourceLabel, selector); gallery.append(original);
  original.hidden = job.names.length <= 1;
  const controls = element('div', '', 'comparison-controls'); controls.setAttribute('role', 'group'); setAttributeMessage(controls, 'aria-label', 'preview.controls');
  const sync = element('input'); sync.type = 'checkbox'; sync.checked = true; sync.id = 'compare-sync';
  const scroll = element('input'); scroll.type = 'checkbox'; scroll.checked = true; scroll.id = 'compare-scroll';
  const syncLabel = element('label'); syncLabel.append(sync, document.createTextNode('')); part(syncLabel,1,'preview.linkPages');
  const scrollLabel = element('label'); scrollLabel.append(scroll, document.createTextNode('')); part(scrollLabel,1,'preview.linkScroll');
  const zoom = select([...zoomChoices, ['mixed', {key:'preview.mixedZoom'}]], 'preview.commonZoom'); zoom.id = 'compare-zoom'; zoom.value = '1';
  zoom.querySelector('[value="mixed"]').disabled = true;
  const zoomLabel = element('label', ' '); zoomLabel.append(zoom); part(zoomLabel,0,'preview.zoom');
  const number = element('input'); number.type = 'number'; number.min = 1; number.step = 1; number.id = 'compare-page';
  const count = element('span');
  const pageLabel = element('label', ' '); pageLabel.append(number, count);
  const mode = select([['side', {key:'preview.side'}], ['split', {key:'preview.split'}]], 'preview.mode'); mode.id = 'compare-mode';
  const modeLabel = element('label', ' '); modeLabel.append(mode); part(modeLabel,0,'preview.view');
  controls.append(syncLabel, scrollLabel, zoomLabel, pageLabel, modeLabel); gallery.append(controls);
  const note = element('p', '', 'comparison-note'); gallery.append(note);
  const overlay = element('section', '', 'before-after'); overlay.hidden = true;
  const viewport = element('div', '', 'before-after-viewport'), stage = element('div', '', 'before-after-stage');
  viewport.append(stage);
  const captions = element('div', '', 'split-caption'); captions.append(localized('span', 'preview.original.title'), localized('span', 'preview.result.title'));
  const split = element('input'); split.type = 'range'; split.min = 0; split.max = 100; split.value = 50; split.id = 'compare-split'; setAttributeMessage(split, 'aria-label', 'preview.divider');
  overlay.append(viewport, captions, split);
  let sourcePane, resultPane, moving = false, syncingScroll = false, frame, pendingSourceSync = true;
  const panes = () => [sourcePane, resultPane].filter(Boolean);
  const pdfPane = () => panes().find((item) => item.data?.kind === 'pdf');
  function placeDivider(value) {
    split.value = Math.max(0, Math.min(100, value)); stage.style.setProperty('--split', `${split.value}%`);
  }
  function fitOverlay() {
    const image = sourcePane?.image;
    if (!image || overlay.hidden) return;
    const ratio = image.width / image.height;
    const width = Math.min(viewport.clientWidth, viewport.clientHeight * ratio);
    stage.style.width = `${width}px`; stage.style.height = `${width / ratio}px`;
  }
  const observer = new ResizeObserver(fitOverlay); observer.observe(viewport);
  function showMode() {
    const compatible = overlayCompatible(sourcePane?.data, resultPane?.data);
    mode.querySelector('[value="split"]').disabled = !compatible;
    if (!compatible) mode.value = 'side';
    const isSplit = mode.value === 'split';
    overlay.hidden = !isSplit;
    panes().forEach((item) => { item.section.hidden = isSplit; });
    if (isSplit) {
      stage.replaceChildren();
      const after = element('img'); after.src = resultPane.image.image; setAttributeMessage(after, 'alt', 'preview.result.title');
      const before = element('img', '', 'split-original'); before.src = sourcePane.image.image; setAttributeMessage(before, 'alt', 'preview.original.title');
      stage.append(after, before, element('span', '', 'split-line')); fitOverlay(); placeDivider(Number(split.value));
    }
    setMessage(note, isSplit ? 'preview.splitHint' : compatible ? 'preview.splitAvailable' : 'preview.splitUnavailable');
    zoom.disabled = number.disabled = isSplit;
  }
  function update() {
    const pdf = pdfPane(), pdfs = panes().filter((item) => item.data?.kind === 'pdf');
    pageLabel.hidden = !pdf;
    part(pageLabel,0, sync.checked ? 'preview.pdfPage' : pdf === sourcePane ? 'preview.originalPage' : 'preview.resultPage');
    const max = sync.checked && pdfs.length > 1 ? Math.min(...pdfs.map((item) => item.count)) : pdf?.count || 1;
    number.max = max; number.value = Math.min((pdf?.page || 0) + 1, max); count.textContent = `/ ${max}`;
    const values = panes().map((item) => item.zoom); zoom.value = new Set(values).size > 1 ? 'mixed' : values[0] || '1';
    showMode();
  }
  function changed(type, origin) {
    if (type === 'ready' && pendingSourceSync && sourcePane?.data && resultPane?.data) {
      pendingSourceSync = false;
      if (sync.checked && sourcePane.data.kind === 'pdf' && resultPane.data.kind === 'pdf') {
        const common = Math.min(sourcePane.page, sourcePane.count - 1, resultPane.count - 1);
        if (sourcePane.page !== common) sourcePane.setPage(common, false);
        if (resultPane.page !== common) resultPane.setPage(common, false);
      }
    }
    if (sync.checked && ['page', 'zoom'].includes(type)) {
      for (const peer of panes().filter((item) => item !== origin)) {
        if (type === 'zoom') peer.setZoom(origin.zoom, false);
        if (type === 'page' && origin.data?.kind === 'pdf' && peer.data?.kind === 'pdf') {
          const common = Math.min(origin.page, peer.count - 1, origin.count - 1);
          if (origin.page !== common) origin.setPage(common, false);
          peer.setPage(common, false);
        }
      }
    }
    update();
  }
  function wireScroll(item) {
    scope.listen(item.viewport, 'scroll', () => {
      if (!scroll.checked || syncingScroll) return;
      syncingScroll = true;
      for (const peer of panes().filter((peer) => peer !== item)) {
        const position = linkedScroll(item.viewport, peer.viewport);
        peer.viewport.scrollTop = position.top; peer.viewport.scrollLeft = position.left;
      }
      frame = requestAnimationFrame(() => { syncingScroll = false; });
    });
  }
  function renderSource() {
    sourcePane?.dispose();
    pendingSourceSync = true;
    const index = Number(selector.value);
    sourcePane = pane('original', job.names[index], (page, zoom) => api.previewOriginal(job.id, index, page, zoom), null,
      index === output.source_index ? output.source_page ?? 0 : 0, changed);
    gallery.insertBefore(sourcePane.section, overlay);
    wireScroll(sourcePane);
    if (sync.checked && resultPane && resultPane.zoom !== '1') sourcePane.setZoom(resultPane.zoom, false);
    update();
  }
  scope.listen(selector, 'change', renderSource);
  gallery.append(overlay);
  renderSource();
  resultPane = pane('result', output.name, (page, zoom) => api.previewOutput(job.id, output.id, page, zoom), null, 0, changed);
  gallery.insertBefore(resultPane.section, overlay); wireScroll(resultPane);
  scope.listen(sync, 'change', () => {
    if (sync.checked && sourcePane && resultPane) {
      resultPane.setZoom(sourcePane.zoom, false);
      if (sourcePane.data?.kind === 'pdf' && resultPane.data?.kind === 'pdf') {
        const common = Math.min(sourcePane.page, sourcePane.count - 1, resultPane.count - 1);
        sourcePane.setPage(common, false); resultPane.setPage(common, false);
      }
    }
    update();
  });
  scope.listen(zoom, 'change', () => panes().forEach((item) => item.setZoom(zoom.value, false)));
  scope.listen(number, 'change', () => {
    if (!number.checkValidity()) { number.reportValidity(); update(); return; }
    const value = Number(number.value) - 1, pdf = pdfPane();
    if (sync.checked) panes().filter((item) => item.data?.kind === 'pdf').forEach((item) => item.setPage(Math.min(value, item.count - 1), false));
    else pdf?.setPage(value, false);
  });
  scope.listen(number, 'keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); number.dispatchEvent(new Event('change')); } });
  scope.listen(mode, 'change', () => { showMode(); dialog.scrollTop = 0; });
  scope.listen(split, 'input', () => placeDivider(Number(split.value)));
  const point = (event) => { const box = stage.getBoundingClientRect(); if (box.width) placeDivider((event.clientX - box.left) / box.width * 100); };
  scope.listen(stage, 'pointerdown', (event) => { if (event.button !== 0) return; moving = true; stage.setPointerCapture(event.pointerId); point(event); });
  scope.listen(stage, 'pointermove', (event) => { if (moving) point(event); });
  scope.listen(stage, 'pointerup', () => { moving = false; });
  scope.listen(stage, 'pointercancel', () => { moving = false; });
  cleanup = () => { panes().forEach((item) => item.dispose()); observer.disconnect(); cancelAnimationFrame(frame); };
  update();
}


export function initializePreviews(owner) {
  scope = owner;
  dialog = document.querySelector('#preview-dialog');
  gallery = document.querySelector('#preview-pages');
scope.listen(document.querySelector('#close-preview'), 'click', () => dialog.close());
scope.listen(dialog, 'close', () => { cleanup(); cleanup = () => {}; session += 1; gallery.replaceChildren(); });
scope.listen(dialog, 'click', (event) => { if (event.target === dialog) dialog.close(); });

scope.listen(document, 'click', async (event) => {
  const button = event.target.closest('[data-preview-job]');
  if (!button || button.disabled) return;
  button.disabled = true;
  const requestedSession = session;
  try {
    const job = await api.job(button.dataset.previewJob);
    if (requestedSession !== session) return;
    const output = job.outputs.find((item) => item.id === button.dataset.previewFile);
    if (!output) throw new MessageError('preview.deleted');
    open(output.name, true); comparison(job, output);
  } catch (error) { toastError(error); }
  finally { button.disabled = false; }
});

  scope.add(() => { session += 1; cleanup(); cleanup = () => {}; if (dialog.open) dialog.close(); });
}
