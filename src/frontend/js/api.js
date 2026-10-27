import { desktop } from './desktop.js';
/** HTTP только здесь: остальной интерфейс не зависит от деталей FastAPI. */
export async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) {
    let message = `Сервер вернул ошибку ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === 'string') message = body.detail;
    } catch {
      /* Не JSON. */
    }
    throw new Error(message);
  }
  return response.json();
}

export const api = {
  presets: () => request('/presets'),
  savePreset: (preset) => request('/presets', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(preset),
  }),
  deletePreset: (id) => request(`/presets/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  inspect: (file) => {
    const body = new FormData();
    body.append('file', file);
    return request('/inspect', { method: 'POST', body });
  },
  sheets: (file) => {
    if (file.nativeId) return desktop.call('input_sheets', file.nativeId);
    const body = new FormData(); body.append('file', file);
    return request('/sheets', { method: 'POST', body });
  },
  formats: () => request('/formats'),
  jobs: () => request('/jobs'),
  job: (id) => request(`/jobs/${encodeURIComponent(id)}`),
  remove: (id) => request(`/jobs/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  cancel: (id) => request(`/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  retry: (id) => request(`/jobs/${encodeURIComponent(id)}/retry`, { method: 'POST' }),
  preview: (file, signal, page = null, zoom = 1) => {
    if (file.nativeId) return desktop.call('preview_input', file.nativeId, page, zoom);
    const body = new FormData();
    body.append('file', file);
    return request(`/preview?zoom=${zoom}${page == null ? '' : `&page=${page}`}`, { method: 'POST', body, signal });
  },
  previewOutput: (job, file, page = 0, zoom = 1) => request(`/jobs/${encodeURIComponent(job)}/files/${encodeURIComponent(file)}/preview?page=${page}&zoom=${zoom}`),
  previewOriginal: (job, index, page = 0, zoom = 1) => request(`/jobs/${encodeURIComponent(job)}/inputs/${index}/preview?page=${page}&zoom=${zoom}`),
  convert: (files, target, options) => {
    if (files.every((file) => file.nativeId)) {
      return desktop.call('convert_local', files.map((file) => file.nativeId), target, options);
    }
    if (files.some((file) => file.nativeId)) throw new Error('Файлы с диска и вставленные изображения преобразуйте отдельными группами.');
    const body = new FormData();
    for (const file of files) body.append('files', file);
    body.append('target', target);
    body.append('options', JSON.stringify(options));
    return request('/jobs', { method: 'POST', body });
  },
};
