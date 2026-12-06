const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/**
 * Divide el asunto de un commit en tramos de texto y códigos de tarea enlazables.
 * `taskCodes` es un mapa `{ "NW-042": 233 }` (código -> id de tarea).
 */
export function splitCommitSubject(subject, taskCodes) {
  const text = String(subject ?? '')
  if (!text || !taskCodes) return [{ text, task: null }]
  const entries = Object.entries(taskCodes).filter(([code, id]) => code && id != null)
  if (!entries.length) return [{ text, task: null }]

  entries.sort((a, b) => b[0].length - a[0].length)
  const byUpper = Object.fromEntries(entries.map(([code, id]) => [code.toUpperCase(), { id, code }]))
  const re = new RegExp(`(?<![A-Za-z0-9])(${entries.map(([c]) => escapeRe(c)).join('|')})(?![A-Za-z0-9])`, 'gi')

  const out = []
  let last = 0
  for (const m of text.matchAll(re)) {
    if (m.index > last) out.push({ text: text.slice(last, m.index), task: null })
    out.push({ text: m[0], task: byUpper[m[0].toUpperCase()] })
    last = m.index + m[0].length
  }
  if (last < text.length) out.push({ text: text.slice(last), task: null })
  return out.length ? out : [{ text, task: null }]
}
