import { useMemo, useRef, useState } from "react"
import { api } from "@/core/api"
import { useData, useToast } from "@/core/live"
import { useT } from "@/core/i18n"
import Markdown from "@/shared/components/Markdown"
import { Btn, Field, Modal, inputStyle, tagsToList } from "@/shared/components/Form"

const TYPES = [
  ["documento", "Documento", "Document"],
  ["plan", "Plan técnico", "Technical plan"],
  ["qa", "Reporte QA", "QA report"],
  ["release", "Notas de versión", "Release notes"],
  ["monthly", "Reporte mensual", "Monthly report"],
  ["map", "Mapa del proyecto", "Project map"],
  ["contract", "Contrato API", "API contract"],
  ["adr", "Decisión (ADR)", "Decision (ADR)"],
]


/** Convierte «plan_migracion-db.md» en «plan migracion db»: sin extensión, guiones ni guiones bajos. */
export const cleanArtifactName = (filename) =>
  String(filename)
    .replace(/\.[^/.]+$/, "")
    .replace(/[-_]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()

/** Importa un archivo .md / .txt como artefacto. Maneja su propio estado. */
export default function ImportArtifactModal({ projects = [], onClose, onSaved }) {
  const { L } = useT()
  const toast = useToast()
  const fileRef = useRef(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState("")
  const pick = async (f) => {
    setFile(f)
    setPreview("")
    if (!f) return
    const ext = f.name.split(".").pop().toLowerCase()
    if (!["md", "markdown", "txt"].includes(ext)) return
    try {
      setPreview(await f.text())
    } catch {
      setPreview("")
    }
  }
  const [project, setProject] = useState("general")
  const [type, setType] = useState("documento")
  const [tags, setTags] = useState("")
  const [taskId, setTaskId] = useState("")
  const { data: allTasks } = useData("/api/tasks?limit=2000", ["task"])
  const tasks = useMemo(
    () => (Array.isArray(allTasks) ? allTasks : []).filter((t) => project !== "general" && t.project_id === project),
    [allTasks, project],
  )
  const [busy, setBusy] = useState(false)

  const save = async () => {
    if (!file) {
      toast(L("Elige un archivo", "Choose a file"), "", true)
      return
    }
    if (!project) {
      toast(L("Elige un proyecto", "Choose a project"), "", true)
      return
    }
    const ext = file.name.split(".").pop().toLowerCase()
    if (!["md", "markdown", "txt"].includes(ext)) {
      toast(
        L("Formato no soportado", "Unsupported format"),
        L("Por ahora solo se pueden importar archivos .md o .txt", "Only .md or .txt files can be imported for now"),
        true,
      )
      return
    }
    setBusy(true)
    try {
      const content = preview || (await file.text())
      const a = await api.post("/api/artifacts", {
        title: cleanArtifactName(file.name) || L("Nuevo artefacto", "New artifact"),
        type,
        tags: tagsToList(tags),
        content,
        project_id: project,
        ...(taskId ? { task_id: Number(taskId) } : {}),
        author: "Usuario",
      })
      toast(L("Artefacto importado", "Artifact imported"), a.name)
      onSaved?.(a)
      onClose()
    } catch (e) {
      toast(L("No se pudo importar", "Could not import"), e.message, true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title={L("Importar artefacto", "Import artifact")}
      kicker={L("Artefacto", "Artifact")}
      onClose={onClose}
      width={620}
      footer={
        <>
          <span style={{ marginLeft: "auto" }} />
          <Btn type="button" onClick={onClose}>
            {L("Cancelar", "Cancel")}
          </Btn>
          <Btn primary type="button" onClick={save} loading={busy}>
            {L("Importar", "Import")}
          </Btn>
        </>
      }
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <Field label={L("Archivo (.md, .txt)", "File (.md, .txt)")}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <input
              ref={fileRef}
              type="file"
              accept=".md,.markdown,.txt"
              onChange={(e) => pick(e.target.files?.[0] ?? null)}
              style={{ display: "none" }}
            />
            <Btn type="button" onClick={() => fileRef.current?.click()}>
              {L("Seleccionar archivo", "Choose file")}
            </Btn>
            <span
              className="mono"
              style={{
                fontSize: 11.5,
                color: file ? "var(--fg)" : "var(--muted)",
                minWidth: 0,
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
              }}
            >
              {file ? file.name : L("Ningún archivo seleccionado", "No file selected")}
            </span>
          </div>
        </Field>
        {file && (
          <Field label={L("Vista previa", "Preview")}>
            <div
              className="paper"
              style={{
                background: "#FFFFFF",
                borderRadius: 6,
                padding: "18px 22px",
                maxHeight: "min(40vh, 320px)",
                overflow: "auto",
                border: "1px solid var(--line)",
              }}
            >
              <Markdown
                source={
                  preview ||
                  L("_No hay vista previa para este formato._", "_No preview available for this format._")
                }
              />
            </div>
          </Field>
        )}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: 10,
          }}
        >
          <Field label={L("Proyecto", "Project")}>
            <select value={project} onChange={(e) => { setProject(e.target.value); setTaskId("") }} style={inputStyle}>
              <option value="general">General</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label={L("Tipo", "Type")}>
            <select value={type} onChange={(e) => setType(e.target.value)} style={inputStyle}>
              {TYPES.map(([k, es, en]) => (
                <option key={k} value={k}>
                  {L(es, en)}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <Field
          label={L("Tarea relacionada", "Related task")}
          hint={project === "general" ? L("Elige un proyecto para relacionar una tarea", "Choose a project to link a task") : undefined}
        >
          <select
            value={taskId}
            onChange={(e) => setTaskId(e.target.value)}
            disabled={project === "general"}
            style={inputStyle}
          >
            <option value="">{L("Sin tarea", "No task")}</option>
            {tasks.map((t) => (
              <option key={t.id} value={t.id}>
                {t.code || `#${t.id}`} · {t.title}
              </option>
            ))}
          </select>
        </Field>
        <Field label={L("Etiquetas", "Tags")}>
          <input
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            placeholder={L("separadas por comas", "comma-separated")}
            style={inputStyle}
          />
        </Field>
      </div>
    </Modal>
  )
}
