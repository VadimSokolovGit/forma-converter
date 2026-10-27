import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
const source = await readFile(new URL('../src/frontend/js/settings-summary.js', import.meta.url), 'utf8');
const { settingsSummary } = await import(`data:text/javascript,${encodeURIComponent(source)}`);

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
