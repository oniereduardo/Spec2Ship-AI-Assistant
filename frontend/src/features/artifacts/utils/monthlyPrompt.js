const MESES = [
  'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
  'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
]

export function monthLabelFromArtifact(artifact) {
  const hay = `${artifact?.name ?? ''} ${(artifact?.tags ?? []).join(' ')}`
  const m = hay.match(/\b(20\d{2})-(0[1-9]|1[0-2])\b/)
  if (!m) return 'Mes Año'
  return `${MESES[Number(m[2]) - 1]} ${m[1]}`
}

/**
 * Construye el mensaje que se envía al agente seleccionado para redactar el reporte mensual
 * a partir de la materia prima guardada en un artefacto de tipo `monthly`.
 */
export function buildMonthlyDraftPrompt(artifact) {
  const label = monthLabelFromArtifact(artifact)
  const source = artifact?.path || `${artifact?.project_id ?? 'general'}/${artifact?.name ?? ''}`
  const targetName = artifact?.name || 'reporte-mensual.md'
  return [
    `Redacta el reporte mensual definitivo (${label}) a partir de la materia prima en \`${source}\`.`,
    '',
    'Formato obligatorio:',
    `- Título principal: \`## 📅 Resumen de Tareas Realizadas — ${label}\``,
    '- Una sección por proyecto con encabezado: `### 🔹 Proyecto`',
    '- Viñetas con formato: `* **Tarea (N h):** …` usando el tiempo estimado registrado en cada tarea.',
    '- Redacción en pasado, clara y sin códigos de tarea internos.',
    '- Tabla final de distribución de esfuerzo con la suma real de horas estimadas por proyecto.',
    '',
    `Al terminar, guarda el resultado con \`orch artifact save -t "Reporte mensual — ${label}" -f <archivo.md> --type monthly --general --name ${targetName} --overwrite\`.`,
  ].join('\n')
}
