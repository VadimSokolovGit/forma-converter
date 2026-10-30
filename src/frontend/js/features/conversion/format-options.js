/** До загрузки показываем объединение направлений, после — пересечение для реальных файлов. */
export function targetOptions(catalog, sources, category = 'all') {
  const group = catalog.groups.find((item) => item.id === category);
  const candidates = sources.length ? sources : group?.extensions || Object.keys(catalog.conversions);
  const targets = new Map();

  for (const source of candidates) {
    for (const target of catalog.conversions[source] || []) {
      const previous = targets.get(target.extension);
      targets.set(target.extension, {
        extension: target.extension,
        available: Boolean(previous?.available || target.available),
      });
    }
  }

  return [...targets.values()]
    .filter(
      (target) =>
        !sources.length ||
        sources.every((source) =>
          catalog.conversions[source]?.some((item) => item.extension === target.extension)
        )
    )
    .map((target) => ({
      ...target,
      available: sources.length
        ? sources.every(
            (source) =>
              catalog.conversions[source].find((item) => item.extension === target.extension)?.available
          )
        : target.available,
    }))
    .sort(
      (a, b) =>
        Number(b.extension === 'pdf') - Number(a.extension === 'pdf') ||
        a.extension.localeCompare(b.extension)
    );
}
