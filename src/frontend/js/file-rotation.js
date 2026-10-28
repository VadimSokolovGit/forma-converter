/** Rotate preview bitmaps only; original files stay untouched until conversion. */
export async function rotatePreview(data, angle) {
  if (!angle || !data) return data;
  const pages = await Promise.all(data.pages.map(async (page) => {
    const image = new Image();
    image.src = page.image;
    await image.decode();
    const canvas = document.createElement('canvas');
    const swap = angle % 180 !== 0;
    canvas.width = swap ? image.naturalHeight : image.naturalWidth;
    canvas.height = swap ? image.naturalWidth : image.naturalHeight;
    const context = canvas.getContext('2d');
    context.translate(canvas.width / 2, canvas.height / 2);
    context.rotate(angle * Math.PI / 180);
    context.drawImage(image, -image.naturalWidth / 2, -image.naturalHeight / 2);
    return { ...page, image: canvas.toDataURL('image/png'), width: swap ? page.height : page.width, height: swap ? page.width : page.height };
  }));
  return { ...data, pages };
}
