import assert from 'node:assert/strict';
import test from 'node:test';
import {conversionWarnings, warningSummary} from '../../src/frontend/features/conversion/warnings.js';
import {setLocale} from '../../src/frontend/shared/i18n.js';

test('English warnings keep critical losses and interpolate effective settings', () => {
  setLocale('en');
  try {
    assert.match(conversionWarnings(['mp4'],'gif').join(' '), /GIF has no audio/);
    assert.match(conversionWarnings(['xlsx'],'csv',{sheet_mode:'single'}).join(' '), /selected worksheet/);
    assert.match(warningSummary(['png'],'jpg',{photo_background:'#123456'}), /#123456/);
    assert.match(warningSummary(['png'],'jpg'), /Lossy compression/);
    assert.doesNotMatch(conversionWarnings(['pdf'],'docx',{ocr_mode:'always'}).join(' '), /[А-Яа-яЁё]/);
  } finally { setLocale('ru'); }
});

test('media warnings distinguish stream copy, encoding, GIF and audio extraction', () => {
  assert.equal(conversionWarnings(['mp4'], 'mkv', { video_mode: 'copy' }).length, 0);
  assert.match(conversionWarnings(['mp4'], 'mp4', { video_mode: 'encode' }).join(' '), /субтитры/);
  assert.match(conversionWarnings(['mp4'], 'mp3').join(' '), /первая аудиодорожка/);
  assert.match(conversionWarnings(['mp4'], 'gif').join(' '), /не содержит звук/);
});

test('collapsed summary preserves independent critical losses', () => {
  assert.equal(warningSummary(['mp4'], 'gif'), 'Звук не сохранится.');
  const text = warningSummary(['gif','svg'], 'jpg');
  assert.match(text, /первый кадр/); assert.match(text, /#ffffff/); assert.match(text, /пиксели/);
  assert.match(warningSummary(['xlsx'], 'csv', {sheet_mode:'single'}), /без оформления и формул.*только выбранный лист/);
  assert.match(warningSummary(['mp4'], 'webm', {video_mode:'auto'}), /без субтитров/);
});
test('animation, alpha, spreadsheet and OCR losses are shown before execution', () => {
  assert.match(conversionWarnings(['gif'], 'jpg').join(' '), /первый кадр/);
  assert.match(conversionWarnings(['png'], 'jpg').join(' '), /прозрачные области/);
  assert.match(conversionWarnings(['xlsx'], 'csv', {sheet_mode:'single'}).join(' '), /один выбранный лист/);
  assert.ok(!conversionWarnings(['xlsx'], 'csv', {sheet_mode:'all'}).join(' ').includes('один выбранный лист'));
  assert.match(conversionWarnings(['pdf'], 'docx', {ocr_mode:'always'}).join(' '), /без исходной вёрстки/);
});
