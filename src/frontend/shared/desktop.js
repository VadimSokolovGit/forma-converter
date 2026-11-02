/** Нативные функции доступны только через pywebview; браузеру остаются скачивания. */
import {serverError} from './server-errors.js';

export const desktop = {
  enabled: false,
  settings: null,
  jobs: {},
  async call(method, ...arguments_) {
    const result = await window.pywebview.api[method](...arguments_);
    if (!result.ok) throw serverError(result);
    return result.value;
  },
  async refresh(identifiers) {
    if (!this.enabled || !identifiers.length) return;
    Object.assign(this.jobs, await this.call('saved_jobs', identifiers.slice(0, 30)));
  },
};

