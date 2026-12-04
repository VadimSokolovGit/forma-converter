import {MessageError} from '../../shared/i18n.js';
/** Compatibility with an already running server that predates the editor endpoint. */
export async function browserEditorSource(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const view = new DataView(bytes.buffer);
  const tag = (offset) => String.fromCharCode(...bytes.subarray(offset, offset + 4));
  let supported = false, animated = false;
  if (bytes.length >= 24 && tag(1) === 'PNG\r') {
    supported = true;
    for (let offset = 8; offset + 12 <= bytes.length;) {
      const length = view.getUint32(offset);
      if (tag(offset + 4) === 'acTL') animated = true;
      offset += length + 12;
    }
  } else if (bytes[0] === 0xff && bytes[1] === 0xd8 || tag(0).startsWith('BM')) supported = true;
  else if (tag(0) === 'RIFF' && tag(8) === 'WEBP') {
    supported = true;
    for (let offset = 12; offset + 8 <= bytes.length;) {
      if (tag(offset) === 'ANIM' || tag(offset) === 'ANMF') animated = true;
      offset += 8 + view.getUint32(offset + 4, true) + (view.getUint32(offset + 4, true) % 2);
    }
  }
  if (animated) throw new MessageError('images.staticOnly');
  if (!supported) throw new MessageError('images.restartSource');
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, {imageOrientation: 'from-image'});
    if (bitmap.width * bitmap.height > 40_000_000) throw new MessageError('images.pixelLimit');
    const canvas = document.createElement('canvas'); canvas.width = bitmap.width; canvas.height = bitmap.height;
    canvas.getContext('2d').drawImage(bitmap, 0, 0);
    return {image: canvas.toDataURL('image/png'), width: canvas.width, height: canvas.height};
  } finally { bitmap?.close(); }
}
