import {api} from '../../shared/api.js';
import {setMessage, setErrorMessage, onLocaleChange} from '../../shared/i18n.js';
import {fullPage, rotateCrop, paintPage} from './crop-geometry.js';

/** A private draft: cancelling never changes the document or its undo history. */
export function createPdfCrop(scope) {
  const $ = name => document.getElementById(`pdf-crop-${name}`);
  const dialog = $('dialog'), stage = $('stage'), canvas = $('canvas');
  let revision = 0, entry, accept, rect = fullPage(), loaded = false, start = null;
  const fields = ['left','top','right','bottom'];
  function fit() {
    if (!loaded) return;
    const height=Math.max(160,Math.min(460,innerHeight*.42));
    stage.style.width=`${Math.min(stage.parentElement.clientWidth-24,height*canvas.width/canvas.height)}px`;
  }
  scope.listen(window,'resize',fit);
  function draw(syncFields = true) {
    const selection = $('selection');
    Object.assign(selection.style, {left:`${rect.x*100}%`,top:`${rect.y*100}%`,width:`${rect.width*100}%`,height:`${rect.height*100}%`});
    if (syncFields) {
      const values = [rect.x, rect.y, 1-rect.x-rect.width, 1-rect.y-rect.height];
      fields.forEach((key,i) => $(key).value = String(Math.round(Math.max(0, values[i])*10000)/100));
    }
    $('apply').disabled = !loaded || rect.width < .001 || rect.height < .001;
    setMessage($('message'), loaded ? 'pdf.cropHint' : 'pdf.loading');
  }
  function readFields() {
    if (!loaded) return;
    const values = fields.map(key => $(key).valueAsNumber/100);
    const [left,top,right,bottom] = values;
    if (values.some(v => !Number.isFinite(v) || v < 0 || v > 1) || left+right > .999 || top+bottom > .999) {
      $('apply').disabled = true; setMessage($('message'),'pdf.cropInvalid'); return;
    }
    rect = {x:left,y:top,width:1-left-right,height:1-top-bottom}; draw(false);
  }
  fields.forEach(key => scope.listen($(key),'input',readFields));
  const point = event => {
    const box = stage.getBoundingClientRect();
    return {x:Math.max(0,Math.min(1,(event.clientX-box.left)/box.width)),y:Math.max(0,Math.min(1,(event.clientY-box.top)/box.height))};
  };
  scope.listen(stage,'pointerdown',event => {
    if (!loaded || event.button !== 0) return;
    event.preventDefault(); start = {point:point(event), previous:{...rect}}; stage.setPointerCapture(event.pointerId);
  });
  scope.listen(stage,'pointermove',event => {
    if (!start) return;
    const p = point(event), a = start.point;
    rect = {x:Math.min(a.x,p.x),y:Math.min(a.y,p.y),width:Math.abs(a.x-p.x),height:Math.abs(a.y-p.y)}; draw();
  });
  function stopDrag(cancel = false) {
    if (!start) return;
    if (cancel || rect.width < .001 || rect.height < .001) rect = start.previous;
    start = null; draw();
  }
  scope.listen(stage,'pointerup',() => stopDrag());
  scope.listen(stage,'pointercancel',() => stopDrag(true));
  scope.listen($('reset'),'click',() => {rect=fullPage();draw();});
  scope.listen($('cancel'),'click',() => dialog.close());
  scope.listen($('apply'),'click',() => {
    if (!loaded || $('apply').disabled) return;
    const crop = rotateCrop(rect, -entry.rotation);
    accept(crop.width > .999999 && crop.height > .999999 ? null : crop);
    dialog.close();
  });
  scope.listen(dialog,'close',() => {revision++;loaded=false;entry=null;accept=null;start=null;canvas.width=canvas.height=1;});
  onLocaleChange(() => {if(dialog.open){setMessage($('title'),'pdf.cropTitle',{number:entry.index+1});if(loaded)readFields();}},scope);
  scope.add(() => {revision++;if(dialog.open)dialog.close();});
  return {async open(file, page, apply) {
    if (!scope.active || dialog.open) return;
    entry={...page};accept=apply;loaded=false;rect=rotateCrop(page.crop || fullPage(),page.rotation);
    const generation=++revision;
    setMessage($('title'),'pdf.cropTitle',{number:page.index+1});
    $('name').textContent=file.name;stage.hidden=true;
    fields.forEach(key=>$(key).disabled=true);$('reset').disabled=true;draw();dialog.showModal();
    try {
      const preview=await api.preview(file,undefined,page.index,2);
      if(generation!==revision || !scope.active)return;
      const image=new Image();image.src=preview.pages[0].image;await image.decode();
      if(generation!==revision || !scope.active)return;
      paintPage(canvas,image,fullPage(),page.rotation);
      stage.style.aspectRatio=`${canvas.width} / ${canvas.height}`;
      stage.hidden=false;loaded=true;fit();fields.forEach(key=>$(key).disabled=false);$('reset').disabled=false;draw();
    } catch(error) {if(generation===revision)setErrorMessage($('message'),error);}
  }};
}
