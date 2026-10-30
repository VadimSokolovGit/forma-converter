/** Own listeners, timers and resources for one mounted application. */
export function createScope() {
  let active = true;
  const listeners = [], disposers = [], timers = new Set();
  return {
    get active() { return active; },
    listen(target, type, handler, options) {
      if (!active || !target) return;
      target.addEventListener(type, handler, options);
      // Removed cards can be collected while the application is still mounted.
      listeners.push([new WeakRef(target), type, new WeakRef(handler), options]);
    },
    add(dispose) { if (active) disposers.push(dispose); else dispose(); },
    timeout(callback, milliseconds) {
      const timer = setTimeout(() => { timers.delete(timer); if (active) callback(); }, milliseconds);
      timers.add(timer); return timer;
    },
    interval(callback, milliseconds) {
      const timer = setInterval(() => { if (active) callback(); }, milliseconds);
      this.add(() => clearInterval(timer)); return timer;
    },
    dispose() {
      if (!active) return;
      active = false;
      for (const timer of timers) clearTimeout(timer);
      timers.clear();
      for (const [target, type, handler, options] of listeners) {
        const listener = handler.deref();
        if (listener) target.deref()?.removeEventListener(type, listener, options);
      }
      listeners.length = 0;
      for (const dispose of disposers.reverse()) dispose();
      disposers.length = 0;
    },
  };
}
