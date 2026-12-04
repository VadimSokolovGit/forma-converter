/** Stable identity stays on the file card while its position or bitmap changes. */
export function fileSettings(items, { rotation = true, archives = false } = {}) {
  return items.map(item => ({
    id: item.id ||= crypto.randomUUID(),
    rotation: rotation ? item.rotation || 0 : 0,
    archive_members: archives ? item.archiveSelection ?? null : null,
    ...(item.databaseTables ? {database_tables: [...item.databaseTables]} : {}),
  }));
}

export function legacyFileOptions(options) {
  // Older local servers still understand only positional fields.
  if (!options.file_settings?.length) return options;
  return { ...options,
    input_rotations: options.file_settings.map(item => item.rotation),
    archive_selections: options.file_settings.map(item => item.archive_members),
  };
}
