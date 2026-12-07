/** Reparte `total` días enteros entre tareas según sus horas: mínimo 1 por tarea y restos mayores. */
export function allocate(hours, total) {
  const n = hours.length
  if (!n) return []
  const h = hours.map((x) => Math.max(0, Number(x) || 0))
  const H = h.reduce((a, b) => a + b, 0) || n
  const q = h.map((x) => (total * (x || H / n)) / H)
  const d = q.map((x) => Math.max(1, Math.floor(x)))
  let diff = total - d.reduce((a, b) => a + b, 0)
  const byFrac = q.map((x, i) => [x - Math.floor(x), i]).sort((a, b) => b[0] - a[0]).map(([, i]) => i)
  for (let k = 0; diff > 0; k++, diff--) d[byFrac[k % n]]++
  const byDays = () => d.map((x, i) => [x, i]).sort((a, b) => b[0] - a[0]).map(([, i]) => i)
  while (diff < 0) { const i = byDays()[0]; if (d[i] <= 1) break; d[i]--; diff++ }
  return d
}
