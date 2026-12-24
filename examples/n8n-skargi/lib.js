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
function composeDraft(parsed, attachments, signature) {
  const flag = parsed.do_czlowieka || attachments || !parsed.szkic;
  const reasons = [];
  if (parsed.do_czlowieka) reasons.push(parsed.powod || 'model prosi o decyzję człowieka');
  if (attachments) reasons.push('mail ma załączniki (nie były analizowane ani wysyłane do modelu)');
  const banner = flag ? `⚠ DO CZŁOWIEKA: ${reasons.join('; ')}\n— — —\n\n` : '';
  return `${banner}${parsed.szkic}\n\n${signature}\n\n[Szkic wygenerowany automatycznie. Kategoria: ${parsed.kategoria}, pilność: ${parsed.pilnosc}. Sprawdź przed wysłaniem.]`;
}
module.exports = { cleanBody, hasAttachments, parseModel, composeDraft };
