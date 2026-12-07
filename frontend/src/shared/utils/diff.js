/**
 * Diff línea a línea ligero (LCS) para la vista previa de hooks/plugins.
 * Devuelve [{ kind: 'ctx' | 'add' | 'del', text }].
 */
export function diffLines(oldText, newText) {
  const a = oldText ? String(oldText).replace(/\n$/, '').split('\n') : []
  const b = newText ? String(newText).replace(/\n$/, '').split('\n') : []
  if (!a.length) return b.map((text) => ({ kind: 'add', text }))
  if (!b.length) return a.map((text) => ({ kind: 'del', text }))

  // Si los archivos son muy grandes, evitar DP O(n*m) pesada.
  if (a.length * b.length > 250000) {
    return [
      ...a.map((text) => ({ kind: 'del', text })),
      ...b.map((text) => ({ kind: 'add', text })),
    ]
  }

  const m = a.length
  const n = b.length
  const dp = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1))
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
    }
  }

  const out = []
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      out.push({ kind: 'ctx', text: a[i] })
      i++
      j++
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      out.push({ kind: 'del', text: a[i] })
      i++
    } else {
      out.push({ kind: 'add', text: b[j] })
      j++
    }
  }
  while (i < m) out.push({ kind: 'del', text: a[i++] })
  while (j < n) out.push({ kind: 'add', text: b[j++] })
  return out
}
