import {MessageError} from './i18n.js';
import {serverError} from './server-errors.js';
import { legacyFileOptions } from './file-settings.js';
import { desktop } from './desktop.js';
/** HTTP только здесь: остальной интерфейс не зависит от деталей FastAPI. */
export async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) {
    let error = new MessageError('http.status', {status:response.status});
    try {
      const body = await response.json();
      if (typeof body.detail === 'string' || body.error_info) error = serverError(body, error.message);
    } catch {
      /* Не JSON. */
    }
    throw error;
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
  database: (file, table = null, signal) => {
    if (file.nativeId) return desktop.call('database_tables', file.nativeId, table);
    const body = new FormData(); body.append('file', file);
    return request(`/database${table == null ? '' : `?table=${encodeURIComponent(table)}`}`, {method:'POST', body, signal});
  },
  jobs: () => request('/jobs'),
  job: (id, signal) => request(`/jobs/${encodeURIComponent(id)}`, {signal}),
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
    options = legacyFileOptions(options);
    if (files.every((file) => file.nativeId)) {
      return desktop.call('convert_local', files.map((file) => file.nativeId), target, options);
    }
    if (files.some((file) => file.nativeId)) throw new MessageError('http.mixedFiles');
    const body = new FormData();
    for (const file of files) body.append('files', file);
    body.append('target', target);
    body.append('options', JSON.stringify(options));
    return request('/jobs', { method: 'POST', body });
  },
};
