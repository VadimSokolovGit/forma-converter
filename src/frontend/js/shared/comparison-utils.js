/** Prevent a before/after overlay from implying alignment for unrelated geometry. */
export function overlayCompatible(before, after) {
  if (before?.kind !== 'image' || after?.kind !== 'image' || before.page_count !== 1 || after.page_count !== 1) return false;
  const a = before.pages[0], b = after.pages[0];
  if (!a?.width || !a.height || !b?.width || !b.height) return false;
  return Math.abs((a.width / a.height) / (b.width / b.height) - 1) <= .01;
}

export function linkedScroll(from, to) {
  const ratio = (value, extent) => extent > 0 ? Math.max(0, Math.min(1, value / extent)) : 0;
  return {
    top: ratio(from.scrollTop, from.scrollHeight - from.clientHeight) * Math.max(0, to.scrollHeight - to.clientHeight),
    left: ratio(from.scrollLeft, from.scrollWidth - from.clientWidth) * Math.max(0, to.scrollWidth - to.clientWidth),
  };
}
