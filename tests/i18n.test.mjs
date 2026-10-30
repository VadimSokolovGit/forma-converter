import assert from 'node:assert/strict';
import test from 'node:test';
import ru from '../src/frontend/js/features/preferences/ru-messages.js';
import en from '../src/frontend/js/features/preferences/en-messages.js';
import {t, getLocale, setLocale, onLocaleChange, translateMarkup, setMessage, setMessages, clearMessage, MessageError, setErrorMessage, setAttributeMessage} from '../src/frontend/js/shared/i18n.js';
import {createScope} from '../src/frontend/js/shared/lifecycle.js';

test('RU/EN catalogs have identical explicit keys and interpolation parameters', () => {
  assert.deepEqual(Object.keys(ru).sort(), Object.keys(en).sort());
  const placeholders = value => [...new Set((typeof value === 'string' ? value : Object.values(value).join(' '))
    .match(/\{\w+\}/g))].sort();
  for (const key of Object.keys(ru)) {
    assert.match(key, /^[a-z][a-zA-Z0-9.]*$/);
    assert.deepEqual(placeholders(ru[key]), placeholders(en[key]), key);
    if (typeof ru[key] !== 'string') {
      assert.ok(ru[key].other && en[key].other, key);
    }
  }
});

test('plural rules handle Russian and English without matching source text', () => {
  for (const [count, word] of [[1,'формат'],[2,'формата'],[5,'форматов'],[11,'форматов'],[21,'формат'],[22,'формата'],[0,'форматов']]) {
    assert.equal(t('picker.count', {count}, 'ru'), `${count} ${word}`);
    assert.equal(t('picker.count', {count}, 'en'), `${count} ${count === 1 ? 'format' : 'formats'}`);
  }
  assert.equal(t('settings.summary', {extensions:74,routes:747}, 'en'), 'Extensions: 74 · Conversions: 747');
  assert.equal(t('settings.summary', {extensions:'<user> $& {routes}',routes:2}, 'en'), 'Extensions: <user> $& {routes} · Conversions: 2');
  assert.throws(() => t('picker.count'), TypeError);
  assert.throws(() => t('settings.summary'), TypeError);
  assert.throws(() => t('missing.key'), RangeError);
});

test('locale subscriptions are synchronous, idempotent, and released with their controller', () => {
  setLocale('ru');
  const scope = createScope(), changes = [];
  onLocaleChange(value => changes.push(value), scope);
  setLocale('en'); setLocale('en'); setLocale('ru');
  assert.deepEqual(changes, ['en','ru']);
  scope.dispose(); setLocale('en');
  assert.deepEqual(changes, ['en','ru']);
  assert.equal(getLocale(), 'en');
  setLocale('ru');
});

test('markup bindings write text and declared attributes without rewriting arbitrary text', () => {
  const attributes = new Map([['data-i18n','settings.title'], ['data-i18n-title','settings.sections']]);
  const element = {textContent:'', hasAttribute:key=>attributes.has(key), getAttribute:key=>attributes.get(key),
    setAttribute:(key,value)=>attributes.set(key,value)};
  const untouched = {textContent:'Настройки'};
  translateMarkup({querySelectorAll:()=>[element]});
  assert.equal(element.textContent,'Настройки');
  assert.equal(attributes.get('title'),'Разделы настроек');
  setLocale('en'); translateMarkup({querySelectorAll:()=>[element]});
  assert.equal(element.textContent,'Settings');
  assert.equal(attributes.get('title'),'Settings sections');
  assert.equal(untouched.textContent,'Настройки');
  setLocale('ru');
});

test('dynamic message bindings retain parameters, combine raw details and release stale messages', () => {
  const attributes = new Map();
  const element = {textContent:'', hasAttribute:key=>attributes.has(key), getAttribute:key=>attributes.get(key),
    setAttribute:(key,value)=>attributes.set(key,value), removeAttribute:key=>attributes.delete(key)};
  const root = {querySelectorAll:()=>[element]};
  const values = {name:'Настройки.png'};
  setMessage(element,'files.invalidSize',values);
  values.name='changed';
  setLocale('en'); translateMarkup(root);
  assert.equal(element.textContent,'“Настройки.png”: choose a non-empty file up to 100 MB.');
  setMessages(element,[{key:'files.tooMany'},'technical <detail>',{key:'files.invalidSize',parameters:{name:'Готово.png'}}]);
  setLocale('ru'); translateMarkup(root);
  assert.equal(element.textContent,'Можно добавить не больше 20 файлов.\ntechnical <detail>\n«Готово.png»: нужен непустой файл до 100 МБ.');
  clearMessage(element,'raw replacement'); setLocale('en'); translateMarkup(root);
  assert.equal(element.textContent,'raw replacement');
  assert.equal(attributes.has('data-i18n'),false);
  assert.equal(attributes.has('data-i18n-messages'),false);
  setLocale('ru');
});

test('mixed labels translate only declared text nodes and preserve controls and whitespace', () => {
  const text = {nodeType:3,nodeValue:'  Цвет '}, input = {nodeType:1,value:'#123456'};
  const element = {childNodes:[text,input],hasAttribute:key=>key==='data-i18n-parts',getAttribute:()=> '0:images.static.color'};
  setLocale('en'); translateMarkup({querySelectorAll:()=>[element]});
  assert.equal(text.nodeValue,'  Color '); assert.equal(input.value,'#123456');
  assert.equal(element.childNodes[1],input);
  setLocale('ru'); translateMarkup({querySelectorAll:()=>[element]});
  assert.equal(text.nodeValue,'  Цвет ');
});

test('expected client errors keep their identity across language changes; raw errors release bindings', () => {
  const attributes = new Map(), element = {textContent:'',hasAttribute:key=>attributes.has(key),getAttribute:key=>attributes.get(key),
    setAttribute:(key,value)=>attributes.set(key,value),removeAttribute:key=>attributes.delete(key)};
  const error = new MessageError('images.pixelLimit');
  setLocale('en'); setErrorMessage(element,error);
  assert.equal(element.textContent,'The editor accepts images up to 40 megapixels.');
  setErrorMessage(element,new Error('technical detail')); setLocale('ru');
  translateMarkup({querySelectorAll:()=>[element]});
  assert.equal(element.textContent,'technical detail');
});

test('text and translated attributes keep independent parameters; PDF nouns retain filenames', () => {
  const attributes = new Map(), element = {textContent:'',hasAttribute:key=>attributes.has(key),getAttribute:key=>attributes.get(key),
    setAttribute:(key,value)=>attributes.set(key,value),removeAttribute:key=>attributes.delete(key)};
  setMessage(element,'profiles.snapshot',{format:'PNG'});
  setAttributeMessage(element,'title','pdf.moveEarlier',{number:2});
  setAttributeMessage(element,'aria-label','pdf.turn',{number:3});
  assert.throws(()=>setAttributeMessage(element,'onclick','pdf.turn',{number:3}),RangeError);
  setLocale('en'); translateMarkup({querySelectorAll:()=>[element]});
  assert.equal(element.textContent,'Save current options and the PNG format.');
  assert.equal(attributes.get('title'),'Move page 2 earlier');
  assert.equal(attributes.get('aria-label'),'Rotate page 3');
  assert.equal(t('pdf.loaded',{name:'Готово.pdf',count:1}),'Готово.pdf · 1 page');
  setLocale('ru');
  assert.equal(t('pdf.loaded',{name:'Готово.pdf',count:2}),'Готово.pdf · 2 страницы');
});

test('nested expected errors translate with an explicit locale rather than freezing their first text', () => {
  const error = new MessageError('files.unsupported');
  assert.equal(t('files.namedError',{name:'Настройки.png',message:error},'en'),
    '“Настройки.png”: This file format is not supported yet.');
  assert.equal(t('files.namedError',{name:'Настройки.png',message:error},'ru'),
    '«Настройки.png»: Формат файла пока не поддерживается.');
});
