// Logika węzłów Code (testowalna w Node). W n8n wklejane są te same funkcje.
function cleanBody(text, max = 6000) {
  const lines = String(text || '').replace(/\r/g, '').split('\n');
  const out = [];
  for (const l of lines) {
    if (/^\s*>/.test(l)) continue;                                   // cytat
    if (/^(W dniu|Dnia|On)\b.*(napisał|napisała|wrote)/i.test(l.trim()) ||
        /^-{2,}\s*(Oryginalna wiadomość|Original Message)/i.test(l.trim()) ||
        /^(Od|From):\s/.test(l.trim()) && out.length > 3) break;      // początek cytowanej historii
    out.push(l);
  }
  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim().slice(0, max);
}
function hasAttachments(item) {
  const bin = item.binary && Object.keys(item.binary).length > 0;
  const att = Array.isArray(item.json.attachments) && item.json.attachments.length > 0;
  const parts = (function walk(p) { return !!p && ((p.filename && p.filename.length > 0) || (p.parts || []).some(walk)); })(item.json.payload);
  return !!(bin || att || parts);
}
function parseModel(content) {
  const m = String(content || '').match(/\{[\s\S]*\}/);
  if (!m) throw new Error('model nie zwrócił JSON');
  const o = JSON.parse(m[0]);
  return { kategoria: String(o.kategoria || ''), pilnosc: String(o.pilnosc || ''), do_czlowieka: o.do_czlowieka !== false,
           powod: String(o.powod || ''), szkic: String(o.szkic || '') };
}
function composeDraft(parsed, attachments, signature, residue) {
  const flag = parsed.do_czlowieka || attachments || !parsed.szkic || (residue && residue.length > 0);
  const reasons = [];
  if (parsed.do_czlowieka) reasons.push(parsed.powod || 'model prosi o decyzję człowieka');
  if (attachments) reasons.push('mail ma załączniki (nie były analizowane ani wysyłane do modelu)');
  if (residue && residue.length) reasons.push('kontrola anonimizacji zgłosiła podejrzane fragmenty (zob. wiadomość [KONTROLA])');
  const banner = flag ? `⚠ DO CZŁOWIEKA: ${reasons.join('; ')}\n— — —\n\n` : '';
  return `${banner}${parsed.szkic}\n\n${signature}`;
}
function flattenSent(messages) {
  const text = (c) => typeof c === 'string' ? c
    : Array.isArray(c) ? c.map((p) => (p && p.text) || '').filter(Boolean).join('\n') : '';
  return (messages || []).filter((m) => m.role === 'user').map((m) => text(m.content)).join('\n---\n');
}
function composeControl(parsed, pg, attachments) {
  pg = pg || {};
  const entries = Object.entries(pg.report || {});
  const total = entries.reduce((n, [, v]) => n + v, 0);
  const counts = entries.length ? entries.map(([k, v]) => `${k} ${v}`).join(', ') + ` (${total} oznaczeń)` : 'nic nie wykryto';
  const residue = pg.residue || [];
  const check = residue.length
    ? '⚠ UWAGA: w tekście wysłanym do modelu zostały podejrzane fragmenty:\n' + residue.map((r) => `  - ${r.kind}: „${r.context}”`).join('\n')
    : '✅ Kontrola niezależna: w tekście wysłanym do modelu nie ma wzorców e-mail, IBAN ani długich ciągów cyfr.';
  const att = attachments ? '\nZałączniki: mail je miał, nie były analizowane ani wysyłane do modelu.\n' : '';
  return `Zamaskowano: ${counts}\n${check}\n${att}\nDo modelu zewnętrznego wysłano:\n${flattenSent(pg.sent)}\n\n` +
    `Model zwrócił: kategoria „${parsed.kategoria}”, pilność „${parsed.pilnosc}”, do człowieka: ${parsed.do_czlowieka ? 'tak' : 'nie'}` +
    `${parsed.powod ? ' (' + parsed.powod + ')' : ''}.\n\nTa wiadomość jest wewnętrzna: nie wysyłaj jej klientowi.`;
}
function composeHeld(src, reason) {
  return [
    '⏸ WSTRZYMANO: bramka nie wysłała tej wiadomości do AI.',
    'Powód: ' + (reason || 'wykryto możliwe dane osobowe po anonimizacji lub błąd bramki'),
    '',
    'Nic nie zostało wysłane do AI i nie powstał szkic odpowiedzi. Odpowiedz ręcznie.',
    '',
    'Od: ' + (src.from || '(brak)'),
    'Temat: ' + (src.subject || '(brak)'),
    src.attachments ? 'Uwaga: wiadomość ma załącznik.' : '',
    '',
    'Treść wiadomości klienta jest w oryginalnym mailu. Ta wiadomość jest wewnętrzna: nie wysyłaj jej klientowi.'
  ].filter((l, i, a) => l !== '' || a[i - 1] !== '').join('\n');
}

module.exports = { composeHeld, cleanBody, hasAttachments, parseModel, composeDraft, composeControl, flattenSent };
