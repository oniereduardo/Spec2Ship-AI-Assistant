import { useEffect, useState } from "react";
import { api } from "@/core/api";
import { useToast } from "@/core/live";
import { useT } from "@/core/i18n";
import { Btn, Field, Modal, inputStyle, tagsToList } from "@/shared/components/Form";
import Markdown from "@/shared/components/Markdown";

const TYPES = [
  ["documento", "Documento", "Document"],
  ["plan", "Plan técnico", "Technical plan"],
  ["qa", "Reporte QA", "QA report"],
  ["release", "Notas de versión", "Release notes"],
  ["monthly", "Reporte mensual", "Monthly report"],
  ["map", "Mapa del proyecto", "Project map"],
  ["contract", "Contrato API", "API contract"],
  ["adr", "Decisión (ADR)", "Decision (ADR)"],
];

/** Crear (artifact = null) o editar un artefacto .md del orquestador. */
export default function ArtifactEditor({
  artifact,
  projects,
  defaultProject,
  onClose,
  onSaved,
}) {
  const { en, L } = useT();
  const editing = !!artifact;
  const toast = useToast();
  const [f, setF] = useState({
    project_id: artifact?.project_id ?? defaultProject ?? "general",
    title: artifact?.title ?? "",
    type: artifact?.type ?? "documento",
    tags: (artifact?.tags ?? []).join(", "),
    content: "",
  });
  const [loaded, setLoaded] = useState(!editing);
  const [tab, setTab] = useState("edit");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const set = (k) => (e) => {
    setDirty(true);
    setF((o) => ({ ...o, [k]: e.target.value }));
  };

  useEffect(() => {
    if (!editing) return;
    api
      .get(
        `/api/artifacts/${artifact.project_id}/${encodeURIComponent(artifact.name)}`,
      )
      .then((a) => {
        setF((o) => ({ ...o, content: a.content }));
        setLoaded(true);
      })
      .catch((e) =>
        toast(L("No se pudo abrir", "Could not open"), e.message, true),
      );
  }, [artifact]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    if (!f.title.trim()) {
      toast(L("Escribe un título", "Enter a title"), "", true);
      return;
    }
    setBusy(true);
    try {
      const body = {
        title: f.title.trim(),
        type: f.type,
        tags: tagsToList(f.tags),
        content: f.content,
      };
      const a = editing
        ? await api.put(
            `/api/artifacts/${artifact.project_id}/${encodeURIComponent(artifact.name)}`,
            body,
          )
        : await api.post("/api/artifacts", {
            ...body,
            project_id: f.project_id,
            author: "Usuario",
          });
      toast(
        editing
          ? L("Artefacto guardado", "Artifact saved")
          : L("Artefacto creado", "Artifact created"),
        a.name,
      );
      onSaved?.(a);
      onClose();
    } catch (e) {
      toast(L("No se pudo guardar", "Could not save"), e.message, true);
    } finally {
      setBusy(false);
    }
  };
  const close = () => {
    if (
      !dirty ||
      window.confirm(
        L("¿Descartar los cambios sin guardar?", "Discard unsaved changes?"),
      )
    )
      onClose();
  };

  return (
    <Modal
      title={
        editing
          ? L(`Editar ${artifact.name}`, `Edit ${artifact.name}`)
          : L("Nuevo artefacto", "New artifact")
      }
      kicker={L("Artefacto", "Artifact")}
      onClose={close}
      width={980}
      footer={
        <>
          <span
            className="mono"
            style={{ fontSize: 10.5, color: "var(--muted)" }}
          >
            {L(
              "Guardado local automático · ⌘S",
              "Saved locally in workspace · ⌘S",
            )}
          </span>
          <span style={{ marginLeft: "auto" }} />
          <Btn type="button" onClick={close}>
            {L("Cancelar", "Cancel")}
          </Btn>
          <Btn primary type="button" onClick={save} disabled={!loaded} loading={busy}>
            {editing ? L("Guardar", "Save") : L("Crear", "Create")}
          </Btn>
        </>
      }
    >
      <div
        onKeyDown={(e) => {
          if ((e.metaKey || e.ctrlKey) && e.key === "s") {
            e.preventDefault();
            save();
          }
        }}
        style={{ display: "flex", flexDirection: "column", gap: 12 }}
      >
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: 10,
          }}
        >
          {!editing && (
            <Field label={L("Proyecto", "Project")}>
              <select
                value={f.project_id}
                onChange={set("project_id")}
                style={inputStyle}
              >
                <option value="general">General</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field label={L("Título", "Title")} style={{ gridColumn: "span 2" }}>
            <input value={f.title} onChange={set("title")} style={inputStyle} />
          </Field>
          <Field label={L("Tipo", "Type")}>
            <select value={f.type} onChange={set("type")} style={inputStyle}>
              {[
                ...TYPES,
                ...(TYPES.some(([k]) => k === f.type)
                  ? []
                  : [[f.type, f.type, f.type]]),
              ].map(([k, esL, enL]) => (
                <option key={k} value={k}>
                  {en ? enL : esL}
                </option>
              ))}
            </select>
          </Field>
          <Field label={L("Etiquetas", "Tags")}>
            <input
              value={f.tags}
              onChange={set("tags")}
              placeholder={L("separadas por comas", "comma-separated")}
              style={inputStyle}
            />
          </Field>
        </div>
        <div
          role="tablist"
          style={{
            display: "flex",
            gap: 2,
            borderBottom: "1px solid var(--line)",
          }}
        >
          {[
            ["edit", L("Editar", "Edit")],
            ["preview", L("Vista previa", "Preview")],
          ].map(([k, l]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={tab === k}
              onClick={() => setTab(k)}
              style={{
                padding: "7px 12px",
                borderBottom: `2px solid ${tab === k ? "var(--acc)" : "transparent"}`,
                color: tab === k ? "var(--fg)" : "var(--muted)",
                fontWeight: 500,
              }}
            >
              {l}
            </button>
          ))}
        </div>
        {!loaded ? (
          <div className="skel" style={{ height: 360 }} />
        ) : tab === "edit" ? (
          <textarea
            aria-label={L("Contenido en Markdown", "Markdown content")}
            className="mono"
            value={f.content}
            onChange={set("content")}
            spellCheck={false}
            style={{
              ...inputStyle,
              minHeight: "min(56vh, 520px)",
              resize: "vertical",
              fontSize: 12.5,
              lineHeight: 1.6,
            }}
          />
        ) : (
          <div
            style={{
              background: "#FFFFFF",
              borderRadius: 6,
              padding: "28px 34px",
              minHeight: 300,
            }}
            className="paper"
          >
            <Markdown
              source={f.content || L("_Sin contenido._", "_No content._")}
              projectId={f.project_id}
            />
          </div>
        )}
      </div>
    </Modal>
  );
}
