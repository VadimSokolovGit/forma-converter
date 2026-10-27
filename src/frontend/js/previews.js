/** Page/zoom coordination is separate from rendering and asynchronous request revisions. */
import { api } from './api.js';
import { size, toast } from './ui.js';
import { overlayCompatible, linkedScroll } from './comparison-utils.js';

const dialog = document.querySelector('#preview-dialog');
const gallery = document.querySelector('#preview-pages');
let session = 0, cleanup = () => {};
const zoomChoices = [['fit', 'Вписать целиком'], ['1', 'По ширине'], ['2', '200%'], ['3', '300%']];

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function select(choices, label) {
  const node = element('select'); node.setAttribute('aria-label', label);
  for (const [value, text] of choices) { const option = element('option', text); option.value = value; node.append(option); }
  return node;
}

function pane(label, name, load, initial = null, firstPage = 0, changed = () => {}) {
  const section = element('section', '', 'comparison-pane');
  const heading = element('h3', label), filename = element('p', name, 'field-help');
  const tools = element('div', '', 'preview-tools');
  const previous = element('button', '←'); previous.type = 'button';
  previous.setAttribute('aria-label', `${label}: предыдущая страница`);
  const counter = element('span'); counter.setAttribute('role', 'status');
  const next = element('button', '→'); next.type = 'button';
  next.setAttribute('aria-label', `${label}: следующая страница`);
  const number = element('input'); number.type = 'number'; number.min = 1; number.step = 1;
  number.setAttribute('aria-label', `${label}: номер страницы`);
  const zoom = select(zoomChoices, `${label}: масштаб`); zoom.value = '1';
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
    dispose() { disposed = true; revision += 1; section.remove(); },
  };
  function draw(error = null) {
    viewport.replaceChildren();
    const selected = controller.image;
    if (error) viewport.append(element('p', error));
    else if (selected?.image.startsWith('data:image/png;base64,')) {
      const image = element('img'); image.src = selected.image;
      image.alt = `${label}: ${name}, страница ${page + 1}`;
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
    info.textContent = data ? `${size(data.size)} · ${selected?.width || '?'} × ${selected?.height || '?'}${data.kind === 'pdf' ? ' pt' : ' px'}${data.kind !== 'pdf' && data.page_count > 1 ? ' · показан первый кадр' : ''}` : '';
  }
  async function refresh() {
    if (!load) { draw(); changed('ready', controller); return; }
    const request = ++revision;
    loading = true; draw(); viewport.textContent = 'Готовим страницу…';
    try {
      const result = await load(page, zoom.value === 'fit' ? 1 : Number(zoom.value));
      if (session !== currentSession || revision !== request || disposed) return;
      data = result; loading = false; draw(); changed('ready', controller);
    } catch (error) {
      if (session === currentSession && revision === request && !disposed) {
        data = null; loading = false; draw(error.message); changed('ready', controller);
      }
    }
  }
  previous.addEventListener('click', () => controller.setPage(page - 1));
  next.addEventListener('click', () => controller.setPage(page + 1));
  number.addEventListener('change', () => {
    if (!number.checkValidity()) { number.reportValidity(); number.value = page + 1; return; }
    controller.setPage(Number(number.value) - 1);
  });
  number.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); number.dispatchEvent(new Event('change')); } });
  zoom.addEventListener('change', () => controller.setZoom(zoom.value));
  if (initial) { draw(); queueMicrotask(() => changed('ready', controller)); } else refresh();
  return controller;
}

function open(name, comparison) {
  cleanup(); cleanup = () => {}; session += 1;
  document.querySelector('#preview-name').textContent = name;
  document.querySelector('#preview-info').textContent = comparison
    ? 'Сравните страницы или изображения. Синхронизацию можно отключить; увеличение относится к предпросмотру.'
    : 'Выберите страницу по номеру и масштаб. «Вписать целиком» показывает всю страницу.';
  gallery.replaceChildren(); gallery.classList.toggle('comparison', comparison);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

export function showPreview(name, data, load = null) {
  open(name, false);
  const single = pane('Предпросмотр', name, load, data); cleanup = () => single.dispose();
}

document.querySelector('#close-preview').addEventListener('click', () => dialog.close());
dialog.addEventListener('close', () => { cleanup(); cleanup = () => {}; session += 1; gallery.replaceChildren(); });
dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });

function comparison(job, output) {
  const original = element('div', '', 'comparison-source');
  const sourceLabel = element('label', 'Оригинал для сравнения'); sourceLabel.htmlFor = 'compare-source';
  const selector = select(job.names.map((name, index) => [index, name]), 'Оригинал для сравнения'); selector.id = 'compare-source';
  selector.value = output.source_index ?? 0; original.append(sourceLabel, selector); gallery.append(original);
  original.hidden = job.names.length <= 1;
  const controls = element('div', '', 'comparison-controls'); controls.setAttribute('role', 'group'); controls.setAttribute('aria-label', 'Общие настройки сравнения');
  const sync = element('input'); sync.type = 'checkbox'; sync.checked = true; sync.id = 'compare-sync';
  const scroll = element('input'); scroll.type = 'checkbox'; scroll.checked = true; scroll.id = 'compare-scroll';
  const syncLabel = element('label'); syncLabel.append(sync, document.createTextNode('Связать страницы и масштаб'));
  const scrollLabel = element('label'); scrollLabel.append(scroll, document.createTextNode('Связать прокрутку'));
  const zoom = select([...zoomChoices, ['mixed', 'Разный масштаб']], 'Общий масштаб'); zoom.id = 'compare-zoom'; zoom.value = '1';
  zoom.querySelector('[value="mixed"]').disabled = true;
  const zoomLabel = element('label', 'Масштаб'); zoomLabel.append(zoom);
  const number = element('input'); number.type = 'number'; number.min = 1; number.step = 1; number.id = 'compare-page';
  const count = element('span');
  const pageLabel = element('label', 'Страница PDF'); pageLabel.append(number, count);
  const mode = select([['side', 'Рядом'], ['split', 'До / После']], 'Режим сравнения'); mode.id = 'compare-mode';
  const modeLabel = element('label', 'Вид'); modeLabel.append(mode);
  controls.append(syncLabel, scrollLabel, zoomLabel, pageLabel, modeLabel); gallery.append(controls);
  const note = element('p', '', 'comparison-note'); gallery.append(note);
  const overlay = element('section', '', 'before-after'); overlay.hidden = true;
  const viewport = element('div', '', 'before-after-viewport'), stage = element('div', '', 'before-after-stage');
  viewport.append(stage);
  const captions = element('div', '', 'split-caption'); captions.append(element('span', 'Оригинал'), element('span', 'Результат'));
  const split = element('input'); split.type = 'range'; split.min = 0; split.max = 100; split.value = 50; split.id = 'compare-split'; split.setAttribute('aria-label', 'Положение разделителя До / После');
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
      const after = element('img'); after.src = resultPane.image.image; after.alt = 'Результат';
      const before = element('img', '', 'split-original'); before.src = sourcePane.image.image; before.alt = 'Оригинал';
      stage.append(after, before, element('span', '', 'split-line')); fitOverlay(); placeDivider(Number(split.value));
    }
    note.textContent = isSplit ? 'Перетащите разделитель по изображению или используйте ползунок. Изображения вписаны целиком; масштаб и страницы настраиваются в виде «Рядом».'
      : compatible ? '«До / После» позволяет сравнить статичные изображения разделителем.'
        : '«До / После» доступно для статичных изображений с одинаковыми пропорциями. Страницы двух PDF связываются по номеру; при разном количестве — в общем диапазоне.';
    zoom.disabled = number.disabled = isSplit;
  }
  function update() {
    const pdf = pdfPane(), pdfs = panes().filter((item) => item.data?.kind === 'pdf');
    pageLabel.hidden = !pdf;
    pageLabel.firstChild.textContent = sync.checked ? 'Страница PDF' : pdf === sourcePane ? 'Страница оригинала' : 'Страница результата';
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
    item.viewport.addEventListener('scroll', () => {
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
    sourcePane = pane('Оригинал', job.names[index], (page, zoom) => api.previewOriginal(job.id, index, page, zoom), null,
      index === output.source_index ? output.source_page ?? 0 : 0, changed);
    gallery.insertBefore(sourcePane.section, overlay);
    wireScroll(sourcePane);
    if (sync.checked && resultPane && resultPane.zoom !== '1') sourcePane.setZoom(resultPane.zoom, false);
    update();
  }
  selector.addEventListener('change', renderSource);
  gallery.append(overlay);
  renderSource();
  resultPane = pane('Результат', output.name, (page, zoom) => api.previewOutput(job.id, output.id, page, zoom), null, 0, changed);
  gallery.insertBefore(resultPane.section, overlay); wireScroll(resultPane);
  sync.addEventListener('change', () => {
    if (sync.checked && sourcePane && resultPane) {
      resultPane.setZoom(sourcePane.zoom, false);
      if (sourcePane.data?.kind === 'pdf' && resultPane.data?.kind === 'pdf') {
        const common = Math.min(sourcePane.page, sourcePane.count - 1, resultPane.count - 1);
        sourcePane.setPage(common, false); resultPane.setPage(common, false);
      }
    }
    update();
  });
  zoom.addEventListener('change', () => panes().forEach((item) => item.setZoom(zoom.value, false)));
  number.addEventListener('change', () => {
    if (!number.checkValidity()) { number.reportValidity(); update(); return; }
    const value = Number(number.value) - 1, pdf = pdfPane();
    if (sync.checked) panes().filter((item) => item.data?.kind === 'pdf').forEach((item) => item.setPage(Math.min(value, item.count - 1), false));
    else pdf?.setPage(value, false);
  });
  number.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); number.dispatchEvent(new Event('change')); } });
  mode.addEventListener('change', () => { showMode(); dialog.scrollTop = 0; });
  split.addEventListener('input', () => placeDivider(Number(split.value)));
  const point = (event) => { const box = stage.getBoundingClientRect(); if (box.width) placeDivider((event.clientX - box.left) / box.width * 100); };
  stage.addEventListener('pointerdown', (event) => { if (event.button !== 0) return; moving = true; stage.setPointerCapture(event.pointerId); point(event); });
  stage.addEventListener('pointermove', (event) => { if (moving) point(event); });
  stage.addEventListener('pointerup', () => { moving = false; });
  stage.addEventListener('pointercancel', () => { moving = false; });
  cleanup = () => { panes().forEach((item) => item.dispose()); observer.disconnect(); cancelAnimationFrame(frame); };
  update();
}

document.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-preview-job]');
  if (!button || button.disabled) return;
  button.disabled = true;
  const requestedSession = session;
  try {
    const job = await api.job(button.dataset.previewJob);
    if (requestedSession !== session) return;
    const output = job.outputs.find((item) => item.id === button.dataset.previewFile);
    if (!output) throw new Error('Результат уже удалён.');
    open(output.name, true); comparison(job, output);
  } catch (error) { toast(error.message); }
  finally { button.disabled = false; }
});
