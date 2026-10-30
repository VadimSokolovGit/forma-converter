import assert from 'node:assert/strict';
import test from 'node:test';
import {settingsSummary} from '../src/frontend/js/features/conversion/settings-summary.js';
import {setLocale} from '../src/frontend/js/shared/i18n.js';

test('English summary localizes labels while preserving a user worksheet name', () => {
  setLocale('en');
  try {
    assert.equal(settingsSummary('jpg',{quality:80,max_side:1920,color_profile:'preserve',photo_metadata:'no_gps'},['quality','resize','photo']),
      'JPEG · 80% · up to 1920 px · original ICC · no GPS');
    assert.equal(settingsSummary('csv',{sheet_mode:'single',sheet_name:'Настройки'},['sheet']), 'CSV · Настройки');
  } finally { setLocale('ru'); }
});

test('photo summary names effective quality and dimensions without unrelated options', () => {
  assert.equal(settingsSummary('jpg', {quality: 80, max_side: 1920, dpi: 300, video_fps: 24}, ['quality', 'resize']),
    'JPEG · 80% · до 1920 px');
});

test('document summary reflects OCR, language, merge and sheet settings', () => {
  assert.equal(settingsSummary('docx', {ocr_mode: 'always', ocr_language: 'rus+eng'}, ['ocr']),
    'DOCX · OCR всего документа · русский + английский');
  assert.equal(settingsSummary('pdf', {merge: true, dpi: 300}, ['dpi']), 'PDF · 300 DPI · объединить');
  assert.equal(settingsSummary('csv', {sheet_mode: 'all', csv_encoding: 'utf-8-sig'}, ['sheet', 'csv']),
    'CSV · все листы · UTF-8-SIG');
});

test('audio summary does not inherit hidden video dimensions', () => {
  assert.equal(settingsSummary('mp3', {audio_bitrate: 128, video_max_height: 720, video_fps: 30}, ['media', 'audio-bitrate']),
    'MP3 · 128 кбит/с');
});
