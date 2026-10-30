/** Миниатюры не задерживают добавление файлов и не возвращаются в удалённые строки. */
export class PreviewQueue {
  constructor(load, publish, isCurrent, concurrency = 2) {
    this.load = load;
    this.publish = publish;
    this.isCurrent = isCurrent;
    this.concurrency = concurrency;
    this.pending = [];
    this.tasks = new Map();
    this.active = 0;
  }

  add(item) {
    if (this.tasks.has(item)) return;
    const task = { item, controller: new AbortController() };
    this.tasks.set(item, task);
    this.pending.push(task);
    this.pump();
  }

  cancel(item) {
    const task = this.tasks.get(item);
    if (!task) return;
    task.controller.abort();
    this.tasks.delete(item);
    this.pending = this.pending.filter((entry) => entry !== task);
  }

  clear() {
    for (const item of this.tasks.keys()) this.cancel(item);
  }

  pump() {
    while (this.active < this.concurrency && this.pending.length) {
      const task = this.pending.shift();
      if (!this.isCurrent(task.item)) { this.cancel(task.item); continue; }
      this.active += 1;
      const current = () => !task.controller.signal.aborted && this.isCurrent(task.item);
      Promise.resolve()
        .then(() => this.load(task.item.file, task.controller.signal))
        .then((data) => { if (current()) this.publish(task.item, data, null); })
        .catch((error) => { if (current()) this.publish(task.item, null, error.message, error); })
        .finally(() => {
          this.active -= 1;
          if (this.tasks.get(task.item) === task) this.tasks.delete(task.item);
          this.pump();
        });
    }
  }
}
