const test = require('node:test'); const assert = require('node:assert');
const { cleanBody, hasAttachments, parseModel, composeDraft } = require('./lib.js');
test('ucina cytowaną historię i linie z >', () => {
  const t = 'Dzień dobry,\nproszę o zwrot.\nPozdrawiam\nJan\n\nW dniu 3 grudnia 2026 Firma napisał:\n> stara wiadomość\n> druga';
  assert.equal(cleanBody(t), 'Dzień dobry,\nproszę o zwrot.\nPozdrawiam\nJan');
});
test('limit długości', () => assert.equal(cleanBody('a'.repeat(9000)).length, 6000));
test('wykrywa załączniki (binary, attachments, payload)', () => {
  assert.ok(hasAttachments({ json: {}, binary: { attachment_0: {} } }));
  assert.ok(hasAttachments({ json: { attachments: [{}] } }));
  assert.ok(hasAttachments({ json: { payload: { parts: [{ filename: '' }, { filename: 'skan.pdf' }] } } }));
  assert.ok(!hasAttachments({ json: { payload: { parts: [{ filename: '' }] } } }));
});
test('parsuje JSON także w znacznikach kodu', () => {
  const p = parseModel('```json\n{"kategoria":"x","pilnosc":"wysoka","do_czlowieka":false,"powod":"","szkic":"Dzień dobry OSOBA_001"}\n```');
  assert.equal(p.szkic, 'Dzień dobry OSOBA_001'); assert.equal(p.do_czlowieka, false);
});
test('brak JSON = błąd (mail zostaje bez szkicu)', () => assert.throws(() => parseModel('przepraszam, nie mogę')));
test('brak pola do_czlowieka = traktuj jako do człowieka (fail-safe)', () => assert.equal(parseModel('{"szkic":"x"}').do_czlowieka, true));
test('baner DO CZŁOWIEKA przy fladze lub załącznikach', () => {
  const p = { kategoria: 'a', pilnosc: 'b', do_czlowieka: true, powod: 'groźba sądu', szkic: 'Treść' };
  assert.match(composeDraft(p, false, 'Z poważaniem'), /^⚠ DO CZŁOWIEKA: groźba sądu/);
  assert.match(composeDraft({ ...p, do_czlowieka: false }, true, 'S'), /załączniki/);
  assert.doesNotMatch(composeDraft({ ...p, do_czlowieka: false }, false, 'S'), /DO CZŁOWIEKA/);
});
