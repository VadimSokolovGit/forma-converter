import {MessageError} from './i18n.js';
import { extension } from './ui.js';

/** Добавляем определённое расширение только копии в браузере; исходник на диске не меняется. */
export async function prepareFile(file, conversions, inspect) {
  if (conversions[extension(file.name)] && !['sqlite','sqlite3','db'].includes(extension(file.name))) return file;
  const result = await inspect(file);
  if (!conversions[result.extension]) throw new MessageError('files.unsupported');
  return new File([file], result.name, { type: result.mime || file.type, lastModified: file.lastModified });
}
