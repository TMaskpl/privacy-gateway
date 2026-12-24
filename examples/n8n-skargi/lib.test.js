const test = require('node:test'); const assert = require('node:assert');
const { cleanBody, hasAttachments, parseModel, composeDraft, composeControl, composeHeld } = require('./lib.js');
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

const P = { kategoria: 'reklamacja', pilnosc: 'wysoka', do_czlowieka: false, powod: '', szkic: 'Treść' };
test('szkic nie zawiera już dopisku technicznego', () => assert.doesNotMatch(composeDraft(P, false, 'Podpis', []), /wygenerowany automatycznie|Kategoria:/));
test('ostrzeżenie kontroli dodaje baner w szkicu', () =>
  assert.match(composeDraft(P, false, 'S', [{ kind: 'e-mail', context: 'x@y.pl' }]), /^⚠ DO CZŁOWIEKA: .*kontrola anonimizacji/));
test('mail kontrolny: liczby, tekst wysłany, czysta kontrola', () => {
  const c = composeControl(P, { report: { OSOBA: 2, PESEL: 1 }, residue: [],
    sent: [{ role: 'system', content: 'prompt' }, { role: 'user', content: 'Temat: x\n\nOSOBA_001 PESEL_001' }] }, false);
  assert.match(c, /OSOBA 2, PESEL 1 \(3 oznaczeń\)/); assert.match(c, /✅ Kontrola niezależna/);
  assert.match(c, /OSOBA_001 PESEL_001/); assert.doesNotMatch(c, /prompt/); assert.match(c, /nie wysyłaj jej klientowi/);
});
test('mail kontrolny: ostrzeżenie z kontekstem i załączniki', () => {
  const c = composeControl(P, { report: {}, residue: [{ kind: 'ciąg cyfr', context: 'tel 601234567 ok' }], sent: [] }, true);
  assert.match(c, /⚠ UWAGA/); assert.match(c, /ciąg cyfr: „tel 601234567 ok”/); assert.match(c, /nic nie wykryto/); assert.match(c, /Załączniki/);
});
test('mail kontrolny: części tekstowe w content jako lista', () => {
  const c = composeControl(P, { report: {}, residue: [], sent: [{ role: 'user', content: [{ type: 'text', text: 'A' }, { type: 'text', text: 'B' }] }] }, false);
  assert.match(c, /A\nB/);
});

test('szkic wstrzymania: powód, nadawca i temat, bez treści maila klienta', () => {
  const m = composeHeld({ from: 'klient@example.com', subject: 'Reklamacja 4416', attachments: false }, 'Request failed with status code 422');
  assert.match(m, /WSTRZYMANO/);
  assert.match(m, /klient@example\.com/);
  assert.match(m, /Reklamacja 4416/);
  assert.match(m, /nic nie zosta[łl]o wys[łl]ane do AI/i);
  assert.match(m, /odpowiedz r[ęe]cznie/i);
});

test('szkic wstrzymania: błąd inny niż blokada też wstrzymuje i jest opisany', () => {
  const m = composeHeld({ from: 'a@b.pl', subject: 'x', attachments: true }, 'connect ECONNREFUSED');
  assert.match(m, /ECONNREFUSED/);
  assert.match(m, /za[łl][ąa]cznik/i);
});
