/** Normalized rectangles are stored in the source preview's orientation. */
export const fullPage = () => ({x:0, y:0, width:1, height:1});
export function rotateCrop(rect, rotation) {
  const {x,y,width,height} = rect;
  let result;
  switch ((rotation % 360 + 360) % 360) {
    case 90: result={x:1-y-height, y:x, width:height, height:width};break;
    case 180: result={x:1-x-width, y:1-y-height, width, height};break;
    case 270: result={x:y, y:1-x-width, width:height, height:width};break;
    default: result={...rect};
  }
  // A rectangle touching an edge must not produce -1e-17 after rotation.
  result.x=Math.max(0,result.x);result.y=Math.max(0,result.y);
  result.width=Math.min(result.width,1-result.x);result.height=Math.min(result.height,1-result.y);
  return result;
}

export function paintPage(canvas, image, crop = fullPage(), rotation = 0) {
  const width = image.naturalWidth * crop.width, height = image.naturalHeight * crop.height;
  const swap = rotation % 180 !== 0;
  canvas.width = Math.max(1, Math.round(swap ? height : width));
  canvas.height = Math.max(1, Math.round(swap ? width : height));
  const context = canvas.getContext('2d');
  context.translate(canvas.width / 2, canvas.height / 2);
  context.rotate(rotation * Math.PI / 180);
  context.drawImage(image, crop.x * image.naturalWidth, crop.y * image.naturalHeight,
    width, height, -width / 2, -height / 2, width, height);
}
