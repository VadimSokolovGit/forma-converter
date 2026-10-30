/** Shared cancellable observation for conversion, compression and PDF tasks. */
export const activeJob = job => ['queued', 'running', 'cancelling'].includes(job.status);

function aborted() { return new DOMException('Observation stopped', 'AbortError'); }
function delay(milliseconds, signal) {
  return new Promise((resolve, reject) => {
    if (signal.aborted) { reject(aborted()); return; }
    const cancel = () => { clearTimeout(timer); reject(aborted()); };
    const timer = setTimeout(() => { signal.removeEventListener('abort', cancel); resolve(); }, milliseconds);
    signal.addEventListener('abort', cancel, {once:true});
  });
}

export function createJobWatcher({load, scope, interval=500, retries=4, retryDelay=2000}) {
  let generation = 0, controller;
  const stop = () => { generation += 1; controller?.abort(); controller = null; };
  scope?.add(stop);
  return {
    stop,
    async follow(initial, update) {
      stop();
      const token = generation, cancellation = new AbortController();
      controller = cancellation;
      const current = () => token === generation && !cancellation.signal.aborted && (!scope || scope.active);
      const check = () => { if (!current()) throw aborted(); };
      const id = typeof initial === 'string' ? initial : initial.id;
      let job = typeof initial === 'string' ? null : initial;
      try {
        while (true) {
          check();
          if (!job) {
            for (let attempt = 0; ; attempt += 1) {
              try { job = await load(id, cancellation.signal); check(); break; }
              catch (error) {
                check();
                if (attempt >= retries) throw error;
                await delay(retryDelay, cancellation.signal);
              }
            }
          }
          await update(job); check();
          if (!activeJob(job)) return job;
          await delay(interval, cancellation.signal);
          job = null;
        }
      } finally {
        if (controller === cancellation) controller = null;
      }
    },
  };
}
