import ru from '../features/preferences/ru-messages.js';
import en from '../features/preferences/en-messages.js';

const catalogs = {ru, en};
const pluralRules = {ru: new Intl.PluralRules('ru'), en: new Intl.PluralRules('en')};
const listeners = new Set();
const parametersByElement = new WeakMap();
const attributeParametersByElement = new WeakMap();
const messagesByElement = new WeakMap();
let locale = 'ru';

export function getLocale() { return locale; }
export function hasMessage(key) { return Object.hasOwn(ru, key); }

/** Expected client-side failure retains its message identity across an asynchronous operation. */
export class MessageError extends Error {
  constructor(key, parameters = {}) {
    super(t(key, parameters));
    this.name = 'MessageError';
    this.messageKey = key;
    this.parameters = {...parameters};
  }
}

export function setErrorMessage(element, error) {
  if (error instanceof MessageError) setMessage(element, error.messageKey, error.parameters);
  else clearMessage(element, errorText(error));
}

export function errorText(error, language = locale) {
  if (error instanceof MessageError) return t(error.messageKey, error.parameters, language);
  return typeof error === 'string' ? error : error?.message || String(error);
}

/** Pure formatting: no DOM, storage, text matching, or HTML interpretation. */
export function t(key, parameters = {}, language = locale) {
  const catalog = catalogs[language];
  if (!catalog || !Object.hasOwn(catalog, key)) throw new RangeError(`Unknown message: ${language}/${key}`);
  let message = catalog[key];
  if (typeof message !== 'string') {
    if (!Number.isFinite(parameters.count)) throw new TypeError(`Missing numeric count: ${key}`);
    message = message[pluralRules[language].select(parameters.count)] ?? message.other;
  }
  return message.replace(/\{([a-zA-Z][a-zA-Z0-9_]*)\}/g, (_, name) => {
    if (!Object.hasOwn(parameters, name)) throw new TypeError(`Missing parameter ${name}: ${key}`);
    return parameters[name] instanceof Error ? errorText(parameters[name], language) : String(parameters[name]);
  });
}

export function setLocale(value) {
  const next = value === 'en' ? 'en' : 'ru';
  if (next === locale) return;
  locale = next;
  for (const listener of [...listeners]) listener(locale);
}

/** Locale subscriptions have the same lifetime as their feature controller. */
export function onLocaleChange(callback, scope) {
  listeners.add(callback);
  const unsubscribe = () => listeners.delete(callback);
  scope?.add(unsubscribe);
  return unsubscribe;
}

/** Bind dynamic text explicitly; later locale changes retain the current message and values. */
export function setMessage(element, key, parameters = {}) {
  const value = t(key, parameters);
  messagesByElement.delete(element);
  element.removeAttribute('data-i18n-messages');
  parametersByElement.set(element, {...parameters});
  element.setAttribute('data-i18n', key);
  element.textContent = value;
}

const translatableAttributes = new Set(['title','placeholder','aria-label','label','alt']);
export function setAttributeMessage(element, attribute, key, parameters = {}) {
  if (!translatableAttributes.has(attribute)) throw new RangeError(`Unsupported translated attribute: ${attribute}`);
  const value = t(key, parameters);
  if (!attributeParametersByElement.has(element)) attributeParametersByElement.set(element, new Map());
  attributeParametersByElement.get(element).set(attribute, {...parameters});
  element.setAttribute(`data-i18n-${attribute}`, key);
  element.setAttribute(attribute, value);
}

const messageText = message => typeof message === 'string' ? message : t(message.key, message.parameters || {});

/** A list can combine coded client notices and unmodified technical details. */
export function setMessages(element, messages) {
  const snapshot = messages.map(message => typeof message === 'string' ? message :
    {key:message.key, parameters:{...message.parameters}});
  const value = snapshot.map(messageText).join('\n');
  clearMessage(element);
  messagesByElement.set(element, snapshot);
  element.setAttribute('data-i18n-messages', '');
  element.textContent = value;
}

/** Release a binding before displaying a raw technical/server message. */
export function clearMessage(element, text = '') {
  parametersByElement.delete(element);
  messagesByElement.delete(element);
  element.removeAttribute('data-i18n');
  element.removeAttribute('data-i18n-messages');
  element.textContent = text;
}

/** Only declared bindings are touched. Never walk or infer user text. */
export function translateMarkup(root) {
  const bindings = ['data-i18n', ...[...translatableAttributes].map(attribute=>`data-i18n-${attribute}`)];
  const selector = [...bindings, 'data-i18n-messages', 'data-i18n-parts'].map(attribute => `[${attribute}]`).join(',');
  const elements = [...root.querySelectorAll(selector)];
  if (root.matches?.(selector)) elements.unshift(root);
  for (const element of elements) {
    if (element.hasAttribute('data-i18n-parts')) {
      for (const part of element.getAttribute('data-i18n-parts').split(/\s+/)) {
        const [index, key] = part.split(':');
        const node = element.childNodes[Number(index)];
        if (node?.nodeType !== 3) throw new TypeError(`Invalid text binding: ${part}`);
        const leading = node.nodeValue.match(/^\s*/)[0], trailing = node.nodeValue.match(/\s*$/)[0];
        node.nodeValue = leading + t(key) + trailing;
      }
    }
    if (messagesByElement.has(element)) element.textContent = messagesByElement.get(element).map(messageText).join('\n');
    for (const attribute of bindings) {
      if (!element.hasAttribute(attribute)) continue;
      const target = attribute.slice('data-i18n-'.length);
      const parameters = attribute === 'data-i18n' ? parametersByElement.get(element) :
        attributeParametersByElement.get(element)?.get(target);
      const value = t(element.getAttribute(attribute), parameters || {});
      if (attribute === 'data-i18n') element.textContent = value;
      else element.setAttribute(target, value);
    }
  }
}
