import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/core/api";
import { useData, useToast } from "@/core/live";
import { usePresence } from "@/shared/utils/motion";
import { useSettings } from "@/core/settings";
import { ago, tint } from "@/shared/utils/util";
import { useT } from "@/core/i18n";
import { buildMonthlyDraftPrompt } from "@/features/artifacts/utils/monthlyPrompt";
import Icon from "@/shared/components/Icons";
import { Btn } from "@/shared/components/Form";
import Markdown from "@/shared/components/Markdown";
import OverlayPortal from "@/shared/components/OverlayPortal";
import {
  CopyBtn,
  CountUp,
  ErrorLine,
  IntegrationLogo,
  ProjectIcon,
} from "@/shared/components/Shared";
import { ResizeHandle, usePanelWidth } from "@/shared/components/Resizable";
import ArtifactEditor from "@/features/artifacts/components/ArtifactEditor";
import BasecampModal from "@/features/artifacts/components/BasecampModal";
import ImportArtifactModal from "@/features/artifacts/components/ImportArtifactModal";
import { useConfirm } from "@/shared/components/Confirm";
import InfoNote from "@/shared/components/InfoNote";

const GENERAL = {
  id: "general",
  short: "General",
  name: "General",
  color: "#8B93A1",
};
export const AK = {
  plan: ["Plan técnico", "Technical plan", "#8B93A1"],
  qa: ["Reporte QA", "QA report", "#D29922"],
  release: ["Notas de versión", "Release notes", "#2FB67C"],
  monthly: ["Reporte mensual", "Monthly report", "#7C7CF0"],
  map: ["Mapa del proyecto", "Project map", "#4CB8C4"],
  contract: ["Contrato API", "API contract", "#4C8DFF"],
  adr: ["Decisión (ADR)", "Decision (ADR)", "#E06C9F"],
};
const kindOf = (t, en) => {
  const hit = AK[t];
  if (hit) return [en ? hit[1] : hit[0], hit[2]];
  return [
    t ? t[0].toUpperCase() + t.slice(1) : en ? "Document" : "Documento",
    "#6A717E",
  ];
};
const DocIcon = ({ kind, size = 15, style }) => (
  <img
    src={`${import.meta.env.BASE_URL}icons/${kind}.png`}
    alt=""
    width={size}
    height={size}
    draggable={false}
    style={{
      width: size,
      height: size,
      objectFit: "contain",
      display: "block",
      flex: "none",
      ...style,
    }}
  />
);

export default function Artifacts({
  project,
  projects,
  byId,
  configuredAgents = [],
  arg,
  go,
  setCrumb,
}) {
  const { lang, en, L } = useT();
  const toast = useToast();
  const { data, error } = useData("/api/artifacts", ["artifact"]);
  const { data: intsData } = useData("/api/integrations", ["integration"]);
  const publishIntegrations = useMemo(
    () =>
      (intsData?.integrations ?? []).filter(
        (i) =>
          i.configured &&
          (i.capabilities?.includes("publish") ||
            ["basecamp", "jira", "linear"].includes(i.provider || i.id)),
      ),
    [intsData],
  );
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("all");
  const [busy, setBusy] = useState(null);
  const [editor, setEditor] = useState(null);
  const [bc, setBc] = useState(null);
  // Estado para el modal de importación de artefactos
  const [importOpen, setImportOpen] = useState(false);
  // La vista previa es un panel superpuesto: solo se abre al elegir un artefacto.
  const closePreview = () => {
    if (arg) go("artifacts");
  };
  const confirm = useConfirm();
  const remove = async (a) => {
    const ok = await confirm({
      always: true,
      danger: true,
      ok: L("Mover a la papelera", "Move to trash"),
      title: L(
        `¿Mover «${a.title}» a la papelera?`,
        `Move “${a.title}” to trash?`,
      ),
      detail: L(
        "Se guardará 30 días. Podrás restaurarlo desde Ajustes › Papelera.",
        "It will be kept for 30 days. You can restore it in Settings › Trash.",
      ),
      prefix: "✕",
      command: a.title,
    });
    if (!ok) return;
    try {
      await api.del(
        `/api/artifacts/${a.project_id}/${encodeURIComponent(a.name)}`,
      );
      toast(
        L("Artefacto eliminado", "Artifact deleted"),
        L("movido a la papelera", "moved to trash"),
      );
      go("artifacts");
    } catch (e) {
      toast(L("No se pudo eliminar", "Could not delete"), e.message, true);
    }
  };
  const panel = usePanelWidth("artifact-preview", {
    initial: 560,
    min: 360,
    max: () => window.innerWidth - 240 - 360,
  });
  useEffect(() => {
    setCrumb(`artifacts / ${project === "all" ? L("todos", "all") : project}`);
  }, [project, setCrumb, en]); // eslint-disable-line react-hooks/exhaustive-deps

  const projOf = (id) =>
    id === "general"
      ? GENERAL
      : (byId[id] ?? { short: id, name: id, color: "#8B93A1" });
  const pool = useMemo(
    () =>
      (data ?? []).filter(
        (a) =>
          (a.project_id === "general" || byId[a.project_id]) &&
          (project === "all" ||
            a.project_id === project ||
            a.project_id === "general"),
      ),
    [data, byId, project],
  );
  const kinds = useMemo(
    () =>
      [...new Set(pool.map((a) => a.type))].sort(
        (a, b) => Object.keys(AK).indexOf(a) - Object.keys(AK).indexOf(b),
      ),
    [pool],
  );
  const list = pool.filter(
    (a) =>
      (kind === "all" || a.type === kind) &&
      (!q ||
        `${a.title} ${a.task} ${a.path} ${a.tags.join(" ")}`
          .toLowerCase()
          .includes(q.trim().toLowerCase())),
  );
  const showPreview = !!arg;
  const sel = arg
    ? (pool.find((a) => `${a.project_id}/${a.name}` === arg) ?? null)
    : null;
  // Conserva el artefacto durante la animación de salida del panel.
  const lastSelRef = useRef(null);
  useEffect(() => {
    if (sel) lastSelRef.current = sel;
  }, [sel]);
  const paneSel = sel ?? lastSelRef.current;
  const { mounted: previewMounted, state: previewState } = usePresence(
    !!sel,
    260,
  );
  useEffect(() => {
    if (!showPreview) return undefined;
    const onKey = (e) => {
      if (
        e.key === "Escape" &&
        !document.querySelector(
          "[role=dialog][aria-modal=true], [role=alertdialog]",
        )
      )
        closePreview();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }); // eslint-disable-line react-hooks/exhaustive-deps
  const examples = pool.filter((a) => a.tags.includes("ejemplo")).length;

  const exportArt = async (a, format) => {
    if (busy) return;
    setBusy(`${a.project_id}/${a.name}:${format}`);
    try {
      const r = await api.post(
        `/api/artifacts/${a.project_id}/${encodeURIComponent(a.name)}/export`,
        { format },
      );
      toast(
        L(
          `${r.path.split("/").pop()} descargado`,
          `${r.path.split("/").pop()} downloaded`,
        ),
        format === "pdf" ? "PDF" : "Word · DOCX",
      );
    } catch (e) {
      toast(L("No se pudo exportar", "Export failed"), e.message, true);
    } finally {
      setBusy(null);
    }
  };
  const isBusy = (a, f) => busy === `${a.project_id}/${a.name}:${f}`;

  const modals = (
    <>
      {editor && (
        <ArtifactEditor
          artifact={editor.artifact}
          projects={projects}
          defaultProject={project !== "all" ? project : "general"}
          onClose={() => setEditor(null)}
          onSaved={(a) => go("artifacts", `${a.project_id}/${a.name}`)}
        />
      )}
      {bc && <BasecampModal artifact={bc} onClose={() => setBc(null)} />}
      {importOpen && (
        <ImportArtifactModal
          projects={projects ?? []}
          onClose={() => setImportOpen(false)}
          onSaved={(a) => go("artifacts", `${a.project_id}/${a.name}`)}
        />
      )}
    </>
  );
  if (data && !pool.length)
    return (
      <>
        <EmptyArtifacts
          project={project}
          byId={byId}
          go={go}
          toast={toast}
          onNew={() => setEditor({})}
        />
        {modals}
      </>
    );

  return (
    <section
      className="fill-view split-view"
      style={{
        display: "flex",
        minHeight: 0,
        position: "relative",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          flex: "1 1 360px",
          minWidth: 360,
          height: "100%",
          display: "flex",
          flexDirection: "column",
          borderRight: "1px solid var(--line)",
          minHeight: 0,
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 10,
            padding: "14px 20px",
            borderBottom: "1px solid var(--line)",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              minWidth: 0,
            }}
          >
            <label
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "0 10px",
                height: 32,
                borderRadius: 8,
                border: "1px solid var(--line)",
                background: "var(--card)",
                flex: 1,
                minWidth: 0,
              }}
            >
              <Icon
                name="search"
                size={14}
                stroke={2}
                style={{ color: "var(--muted)", flex: "none" }}
              />
              <span className="sr-only">
                {L("Buscar artefactos", "Search artifacts")}
              </span>
              <input
                className="bare-input"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder={L(
                  "Buscar por título, tarea o ruta…",
                  "Search by title, task, or path…",
                )}
                style={{
                  flex: 1,
                  minWidth: 0,
                  border: 0,
                  outline: "none",
                  background: "transparent",
                  height: "100%",
                }}
              />
            </label>
            <button
              className="hv"
              onClick={() => setImportOpen(true)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 5,
                padding: "6px 12px",
                height: 32,
                borderRadius: 7,
                border: "1px solid var(--line)",
                fontWeight: 500,
                fontSize: 12,
                flex: "none",
                whiteSpace: "nowrap",
              }}
            >
              <Icon name="arrow-up-tray" size={12} stroke={2.2} />
              {L("Importar", "Import")}
            </button>
            <button
              className="btnp"
              onClick={() => setEditor({})}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 5,
                padding: "6px 12px",
                height: 32,
                borderRadius: 7,
                background: "var(--acc)",
                color: "var(--accfg)",
                fontWeight: 500,
                fontSize: 12,
                flex: "none",
                whiteSpace: "nowrap",
              }}
            >
              <Icon name="plus" size={12} stroke={2.2} />
              {L("Nuevo", "New")}
            </button>
          </div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              flexWrap: "wrap",
            }}
          >
            <div
              style={{
                display: "flex",
                gap: 6,
                flexWrap: "wrap",
                flex: "1 1 200px",
                minWidth: 0,
              }}
            >
              {[
                ["all", L("Todos", "All")],
                ...kinds.map((k) => [k, kindOf(k, en)[0]]),
              ].map(([k, l]) => (
                <button
                  key={k}
                  className={`pill ${kind === k ? "on" : ""}`}
                  onClick={() => setKind(k)}
                  style={{
                    padding: "4px 10px",
                    borderRadius: 999,
                    border: "1px solid var(--line)",
                    color: "var(--muted)",
                    fontSize: 11.5,
                  }}
                >
                  {l}
                </button>
              ))}
            </div>
            {examples > 0 && (
              <button
                className="hv"
                onClick={async () => {
                  const r = await api.del("/api/artifacts/seed-examples");
                  toast(
                    L(
                      `${r.deleted} artefactos de ejemplo eliminados`,
                      `${r.deleted} sample artifacts removed`,
                    ),
                  );
                }}
                style={{
                  padding: "3px 9px",
                  borderRadius: 999,
                  border: "1px dashed var(--line)",
                  fontSize: 11,
                  color: "var(--muted)",
                  flex: "none",
                  whiteSpace: "nowrap",
                }}
              >
                {L("Quitar ejemplos", "Remove samples")}
              </button>
            )}
            <span
              className="mono tnum"
              style={{
                marginLeft: "auto",
                fontSize: 11,
                color: "var(--muted)",
                flex: "none",
                whiteSpace: "nowrap",
              }}
            >
              <CountUp value={list.length} duration={260} /> {L("de", "of")}{" "}
              <CountUp value={pool.length} duration={260} />{" "}
              {L("artefactos", "artifacts")}
            </span>
          </div>
        </div>
        <div
          className="scroll-shadows"
          style={{ "--scroll-bg": "transparent", flex: 1, overflowY: "auto" }}
        >
          {error && (
            <div style={{ padding: 16 }}>
              <ErrorLine text={error} />
            </div>
          )}
          {!data &&
            Array.from({ length: 8 }).map((_, i) => (
              <div
                key={i}
                className="skel"
                style={{ height: 50, margin: "8px 16px" }}
              />
            ))}
          {list.map((a, idx) => {
            const p = projOf(a.project_id);
            const k = kindOf(a.type, en);
            const on =
              sel &&
              `${sel.project_id}/${sel.name}` === `${a.project_id}/${a.name}`;
            return (
              <div
                key={a.path}
                className={list.length <= 60 ? "stagger-item" : undefined}
                style={{
                  "--i": idx,
                  display: "flex",
                  alignItems: "center",
                  gap: 4,
                  padding: "0 12px 0 0",
                  borderBottom: "1px solid var(--line)",
                  background: on ? "var(--elev)" : "transparent",
                  boxShadow: `inset 2px 0 0 ${on ? "var(--acc)" : "transparent"}`,
                }}
              >
                <button
                  className="hv"
                  onClick={() => go("artifacts", `${a.project_id}/${a.name}`)}
                  aria-current={on || undefined}
                  style={{
                    flex: 1,
                    minWidth: 0,
                    overflow: "hidden",
                    display: "flex",
                    alignItems: "center",
                    gap: 12,
                    padding: "11px 8px 11px 20px",
                    textAlign: "left",
                    background: "transparent",
                  }}
                >
                  <DocIcon kind="document" size={28} />
                  <span
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 3,
                      flex: 1,
                      minWidth: 0,
                      overflow: "hidden",
                    }}
                  >
                    <span className="trunc" style={{ fontWeight: 500 }}>
                      {a.title}
                    </span>
                    <span
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 8,
                        minWidth: 0,
                        overflow: "hidden",
                      }}
                    >
                      <span
                        className="mono trunc"
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 5,
                          fontSize: 10.5,
                          flex: "0 1 auto",
                          minWidth: 0,
                        }}
                      >
                        <span
                          style={{
                            width: 6,
                            height: 6,
                            borderRadius: "50%",
                            background: p.color,
                            flex: "none",
                          }}
                        />
                        <span className="trunc">{p.short}</span>
                      </span>
                      <span
                        className="mono trunc"
                        style={{
                          fontSize: 10.5,
                          padding: "0 6px",
                          borderRadius: 4,
                          border: "1px solid var(--line)",
                          color: "var(--muted)",
                          flex: "0 1 auto",
                          minWidth: 0,
                        }}
                      >
                        {k[0]}
                      </span>
                      <span
                        className="mono trunc"
                        style={{
                          fontSize: 10.5,
                          color: "var(--muted)",
                          flex: "0 10 auto",
                          minWidth: 0,
                        }}
                      >
                        {a.task ? `${a.task} · ` : ""}
                        {ago(a.updated, Date.now(), lang)}
                      </span>
                    </span>
                  </span>
                </button>
                <Btn
                  type="button"
                  loading={isBusy(a, "pdf")}
                  onClick={() => exportArt(a, "pdf")}
                  aria-label={L(
                    `Descargar ${a.title} en PDF`,
                    `Download ${a.title} as PDF`,
                  )}
                  style={{
                    padding: "5px 8px",
                    borderRadius: 6,
                    fontSize: 11,
                    flex: "none",
                  }}
                >
                  <DocIcon kind="pdf" size={14} />
                  PDF
                </Btn>
                <Btn
                  type="button"
                  loading={isBusy(a, "docx")}
                  onClick={() => exportArt(a, "docx")}
                  aria-label={L(
                    `Descargar ${a.title} en Word`,
                    `Download ${a.title} as Word`,
                  )}
                  style={{
                    padding: "5px 8px",
                    borderRadius: 6,
                    fontSize: 11,
                    flex: "none",
                  }}
                >
                  <DocIcon kind="word" size={14} />
                  Word
                </Btn>
              </div>
            );
          })}
          {data && !list.length && (
            <div
              style={{
                padding: "56px 24px",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: 12,
                textAlign: "center",
              }}
            >
              <span
                style={{
                  width: 40,
                  height: 40,
                  borderRadius: 10,
                  display: "grid",
                  placeItems: "center",
                  background: "var(--elev)",
                  color: "var(--muted)",
                }}
              >
                <Icon name="search" size={18} stroke={2} />
              </span>
              <span style={{ fontWeight: 600, fontSize: 14 }}>
                {L("Ningún artefacto coincide", "No matching artifacts")}
              </span>
              <span
                className="mono"
                style={{ fontSize: 11.5, color: "var(--muted)" }}
              >
                {q ? `“${q}”` : L("sin texto", "no query")} ·{" "}
                {L("tipo", "type")}:{" "}
                {kind === "all" ? L("todos", "all") : kindOf(kind, en)[0]}
              </span>
              <button
                className="hv"
                onClick={() => {
                  setQ("");
                  setKind("all");
                }}
                style={{
                  marginTop: 4,
                  padding: "6px 12px",
                  borderRadius: 7,
                  border: "1px solid var(--line)",
                }}
              >
                {L("Limpiar filtros", "Clear filters")}
              </button>
            </div>
          )}
        </div>
      </div>

      {previewMounted && paneSel && (
        <OverlayPortal>
          <div
            className="panel-backdrop panel-backdrop--fixed"
            data-state={previewState}
            onClick={closePreview}
            aria-hidden="true"
          />
          <div
            className="resizable-col liquid-glass panel-overlay panel-overlay--flush"
            data-state={previewState}
            style={{
              position: "fixed",
              top: 0,
              right: 0,
              bottom: 0,
              width: panel.width,
              minWidth: 0,
              display: "flex",
              flexDirection: "column",
              minHeight: 0,
              overflow: "hidden",
            }}
          >
            <ResizeHandle
              panel={panel}
              label={L(
                "Cambiar el ancho de la vista previa",
                "Resize preview panel",
              )}
            />
            <Preview
              key={paneSel.path}
              a={paneSel}
              p={projOf(paneSel.project_id)}
              agents={configuredAgents}
              publishers={publishIntegrations}
              go={go}
              toast={toast}
              exportArt={exportArt}
              isBusy={isBusy}
              onEdit={() => setEditor({ artifact: paneSel })}
              onDelete={() => remove(paneSel)}
              onPublish={async (pub) => {
                if ((pub.provider || pub.id) === "basecamp") {
                  setBc(paneSel);
                  return;
                }
                try {
                  const full = await api.get(
                    `/api/artifacts/${paneSel.project_id}/${encodeURIComponent(paneSel.name)}`,
                  );
                  const res = await api.post(
                    `/api/integrations/${pub.id}/publish`,
                    { title: paneSel.title, body: full?.content ?? "" },
                  );
                  toast(
                    L(`Publicado en ${pub.name}`, `Published to ${pub.name}`),
                    res.id ||
                      res.url ||
                      L("enviado correctamente", "sent successfully"),
                  );
                } catch (e) {
                  toast(
                    L(
                      `No se pudo publicar en ${pub.name}`,
                      `Could not publish to ${pub.name}`,
                    ),
                    e.message,
                    true,
                  );
                }
              }}
              onClose={closePreview}
            />
          </div>
        </OverlayPortal>
      )}
      {modals}
    </section>
  );
}

function Preview({
  a,
  p,
  agents = [],
  publishers = [],
  go,
  toast,
  exportArt,
  isBusy,
  onEdit,
  onDelete,
  onPublish,
  onClose,
}) {
  const { lang, en, L } = useT();
  const { settings } = useSettings();
  const logoPos = settings?.report?.logo_position ?? "left";
  const logoSize = Number(settings?.report?.logo_size ?? 40);
  const { data: full } = useData(
    `/api/artifacts/${a.project_id}/${encodeURIComponent(a.name)}`,
    ["artifact.updated"],
  );
  const [asking, setAsking] = useState(false);
  const [draftOpen, setDraftOpen] = useState(false);
  const [pubOpen, setPubOpen] = useState(false);
  const agentNames = agents.map((x) => x.name).filter(Boolean);
  const k = kindOf(a.type, en);
  const content = full?.content ?? "";
  const pages = Math.max(1, Math.round(content.length / 1600));
  const requestDraft = async (recipient) => {
    if (asking || !recipient) return;
    setDraftOpen(false);
    setAsking(true);
    try {
      await api.post("/api/messages", {
        recipient,
        sender: "Usuario",
        kind: "comment",
        project_id: a.project_id === "general" ? null : a.project_id,
        body: buildMonthlyDraftPrompt(a),
      });
      toast(
        L(
          `Redacción pedida a ${recipient}`,
          `Draft requested from ${recipient}`,
        ),
        L("enviado a su buzón", "sent to its inbox"),
      );
    } catch (e) {
      toast(
        L("No se pudo enviar la petición", "Could not send request"),
        e.message,
        true,
      );
    } finally {
      setAsking(false);
    }
  };
  return (
    <>
      <div
        style={{
          padding: "16px 20px",
          borderBottom: "1px solid var(--line)",
          display: "flex",
          flexDirection: "column",
          gap: 10,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            flexWrap: "wrap",
          }}
        >
          <span
            className="mono"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 5,
              fontSize: 10.5,
              padding: "2px 7px",
              borderRadius: 5,
              background: tint(p.color, 0.14),
            }}
          >
            <span
              style={{
                width: 6,
                height: 6,
                borderRadius: "50%",
                background: p.color,
              }}
            />
            {p.short}
          </span>
          <span
            className="mono"
            style={{
              fontSize: 10.5,
              padding: "2px 7px",
              borderRadius: 5,
              border: "1px solid var(--line)",
              color: k[1],
            }}
          >
            {k[0]}
          </span>
          {a.task && (
            <button
              className="hv mono"
              onClick={() =>
                a.task_id ? go("tasks", String(a.task_id)) : null
              }
              style={{
                fontSize: 10.5,
                padding: "2px 7px",
                borderRadius: 5,
                border: "1px solid var(--line)",
                color: "var(--acc)",
              }}
            >
              {a.task} ↗
            </button>
          )}
          <button
            type="button"
            className="hv"
            onClick={onClose}
            aria-label={L("Cerrar la vista previa", "Close preview")}
            title={L("Cerrar (Esc)", "Close (Esc)")}
            style={{
              marginLeft: "auto",
              width: 30,
              height: 30,
              borderRadius: 7,
              display: "grid",
              placeItems: "center",
              flex: "none",
            }}
          >
            <Icon name="close" size={15} stroke={2} />
          </button>
        </div>
        <h2
          style={{ margin: 0, fontSize: 16, fontWeight: 600, lineHeight: 1.35 }}
        >
          {a.title}
        </h2>
        <div
          className="mono"
          style={{
            display: "flex",
            gap: 14,
            fontSize: 11,
            color: "var(--muted)",
            flexWrap: "wrap",
            minWidth: 0,
          }}
        >
          <span>
            {L("generado", "generated")} {ago(a.created, Date.now(), lang)}
            {a.author ? ` · ${a.author}` : ""}
          </span>
          <span className="tnum">
            ≈ <CountUp value={pages} duration={260} /> {L("pág. A4", "A4 pg.")}
          </span>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <Btn
            primary
            type="button"
            loading={isBusy(a, "pdf")}
            onClick={() => exportArt(a, "pdf")}
            style={{ padding: "7px 13px" }}
          >
            <DocIcon kind="pdf" size={15} />
            {L("Exportar PDF", "Export PDF")}
          </Btn>
          <Btn
            type="button"
            loading={isBusy(a, "docx")}
            onClick={() => exportArt(a, "docx")}
            style={{ padding: "7px 13px" }}
          >
            <DocIcon kind="word" size={15} />
            {L("Exportar Word", "Export Word")}
          </Btn>
          <button
            className="hv"
            onClick={onEdit}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
              padding: "7px 11px",
              borderRadius: 7,
              border: "1px solid var(--line)",
            }}
          >
            <Icon name="edit" size={13} />
            {L("Editar", "Edit")}
          </button>
          {a.type === "monthly" && (
            <div style={{ position: "relative" }}>
              <Btn
                type="button"
                disabled={!agentNames.length}
                onClick={() =>
                  agentNames.length === 1
                    ? requestDraft(agentNames[0])
                    : setDraftOpen((o) => !o)
                }
                loading={asking}
                title={
                  !agentNames.length
                    ? L(
                        "Configura al menos un agente para redactar",
                        "Configure at least one agent to draft",
                      )
                    : undefined
                }
                style={{ padding: "7px 11px" }}
              >
                <Icon name="spark" size={13} />
                {L("Redactar tareas", "Draft tasks")}
                {agentNames.length > 1 && (
                  <Icon name="chevron" size={12} stroke={2} />
                )}
              </Btn>
              {draftOpen && agentNames.length > 1 && (
                <div
                  className="menu-pop glass"
                  data-state="open"
                  style={{
                    position: "absolute",
                    top: "calc(100% + 6px)",
                    left: 0,
                    minWidth: 200,
                    padding: 5,
                    borderRadius: 10,
                    zIndex: 40,
                    display: "flex",
                    flexDirection: "column",
                    gap: 2,
                  }}
                >
                  <span
                    style={{
                      fontSize: 10.5,
                      color: "var(--muted)",
                      padding: "4px 8px",
                      textTransform: "uppercase",
                      letterSpacing: ".04em",
                    }}
                  >
                    {L("Elegir agente", "Choose agent")}
                  </span>
                  {agentNames.map((name) => (
                    <button
                      key={name}
                      type="button"
                      className="hv"
                      onClick={() => requestDraft(name)}
                      style={{
                        width: "100%",
                        padding: "7px 10px",
                        borderRadius: 6,
                        textAlign: "left",
                        fontSize: 12.5,
                        color: "var(--fg)",
                      }}
                    >
                      {name}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          {a.type === "monthly" && (
            <div style={{ position: "relative" }}>
              <button
                type="button"
                className="hv"
                disabled={!publishers.length}
                onClick={() =>
                  publishers.length === 1
                    ? onPublish(publishers[0])
                    : setPubOpen((o) => !o)
                }
                title={
                  !publishers.length
                    ? L(
                        "Configura una integración de publicación en Ajustes › Integraciones",
                        "Configure a publishing integration in Settings › Integrations",
                      )
                    : undefined
                }
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "7px 11px",
                  borderRadius: 7,
                  border: "1px solid var(--line)",
                  opacity: publishers.length ? 1 : 0.45,
                  cursor: publishers.length ? "pointer" : "not-allowed",
                }}
              >
                <Icon name="send" size={13} />
                {L("Publicar", "Publish")}
                {publishers.length > 1 && (
                  <Icon name="chevron" size={12} stroke={2} />
                )}
              </button>
              {pubOpen && publishers.length > 1 && (
                <div
                  className="menu-pop glass"
                  data-state="open"
                  style={{
                    position: "absolute",
                    top: "calc(100% + 6px)",
                    left: 0,
                    minWidth: 210,
                    padding: 5,
                    borderRadius: 10,
                    zIndex: 40,
                    display: "flex",
                    flexDirection: "column",
                    gap: 2,
                  }}
                >
                  <span
                    style={{
                      fontSize: 10.5,
                      color: "var(--muted)",
                      padding: "4px 8px",
                      textTransform: "uppercase",
                      letterSpacing: ".04em",
                    }}
                  >
                    {L("Publicar en", "Publish to")}
                  </span>
                  {publishers.map((pub) => (
                    <button
                      key={pub.id}
                      type="button"
                      className="hv"
                      onClick={() => {
                        setPubOpen(false);
                        onPublish(pub);
                      }}
                      style={{
                        width: "100%",
                        padding: "7px 10px",
                        borderRadius: 6,
                        textAlign: "left",
                        fontSize: 12.5,
                        color: "var(--fg)",
                        display: "flex",
                        alignItems: "center",
                        gap: 8,
                      }}
                    >
                      <IntegrationLogo item={pub} size={16} />
                      <span>{pub.name}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          <CopyBtn
            onClick={() => {
              try {
                navigator.clipboard.writeText(full?.raw ?? content);
              } catch {
                /* */
              }
              toast(L("Contenido copiado", "Content copied"), a.title);
            }}
            label={L("Copiar texto", "Copy text")}
            icon={<DocIcon kind="markdown" size={14} />}
            style={{
              padding: "7px 11px",
              borderRadius: 7,
              color: "var(--muted)",
            }}
          />
          <button
            className="hv"
            onClick={onDelete}
            aria-label={L("Eliminar artefacto", "Delete artifact")}
            title={L("Eliminar", "Delete")}
            style={{
              marginLeft: "auto",
              padding: "7px 9px",
              borderRadius: 7,
              color: "#F05252",
            }}
          >
            <Icon name="trash" size={14} />
          </button>
        </div>
      </div>
      <div
        style={{
          flex: 1,
          overflowY: "auto",
          padding: 22,
          background: "var(--elev)",
        }}
      >
        <div
          className="paper"
          style={{
            maxWidth: 560,
            margin: "0 auto",
            background: "#FFFFFF",
            borderRadius: 4,
            boxShadow: "0 1px 2px rgba(0,0,0,.2), 0 12px 40px rgba(0,0,0,.25)",
            padding: "44px 48px 56px",
          }}
        >
          <div
            className="mono"
            style={{
              display: "flex",
              justifyContent: "space-between",
              gap: 12,
              fontSize: 9.5,
              color: "#6A717E",
              borderBottom: "1px solid #E3E6EB",
              paddingBottom: 10,
              marginBottom: 22,
            }}
          >
            <span>
              {p.short} · {k[0]}
            </span>
            {a.task && <span className="trunc">{a.task}</span>}
          </div>
          {logoPos !== "none" && p.id !== "general" && (
            <div
              style={{
                display: "flex",
                justifyContent:
                  logoPos === "center"
                    ? "center"
                    : logoPos === "right"
                      ? "flex-end"
                      : "flex-start",
                marginBottom: 14,
              }}
            >
              <ProjectIcon project={p} size={logoSize} variant="report" />
            </div>
          )}
          {full ? (
            <Markdown
              source={content}
              projectId={a.project_id}
              onCopy={() =>
                toast(
                  L("Bloque copiado", "Snippet copied"),
                  L("portapapeles", "clipboard"),
                )
              }
            />
          ) : (
            Array.from({ length: 8 }).map((_, i) => (
              <div
                key={i}
                style={{
                  height: 12,
                  marginBottom: 12,
                  width: `${95 - (i % 4) * 12}%`,
                  background: "#F1F3F6",
                  borderRadius: 4,
                }}
              />
            ))
          )}
        </div>
        <p
          className="mono"
          style={{
            margin: "14px 0 0",
            textAlign: "center",
            fontSize: 10.5,
            color: "var(--muted)",
          }}
        >
          {L(
            "Vista previa del documento exportado · A4 · márgenes 2,5 cm",
            "Exported document preview · A4 · 2.5 cm margins",
          )}
        </p>
      </div>
    </>
  );
}

function EmptyArtifacts({ project, byId, go, toast, onNew }) {
  const { L } = useT();
  const [busy, setBusy] = useState(false);
  const name = project === "all" ? null : byId[project]?.name;
  const sources = [
    {
      when: L("AL REGISTRAR UN PLAN", "WHEN SAVING A PLAN"),
      kind: L("Plan técnico", "Technical plan"),
      c: AK.plan[2],
      desc: L(
        "El plan que el agente envía con orch plan queda guardado como documento.",
        "Plans submitted via orch plan are saved here as documents.",
      ),
      go: () => go("tasks"),
    },
    {
      when: L("AL ENVIAR TESTS", "WHEN REPORTING TESTS"),
      kind: L("Reporte QA", "QA report"),
      c: AK.qa[2],
      desc: L(
        "Resultado de los tests, ejecuciones y salida de la última, con orch test.",
        "Test run results and latest output sent with orch test.",
      ),
      go: () => go("tasks"),
    },
    {
      when: L("DESDE ACCIONES", "FROM ACTIONS"),
      kind: L("Reporte mensual · PROJECT_MAP", "Monthly report · PROJECT_MAP"),
      c: AK.monthly[2],
      desc: L(
        "Ejecuta monthly-report o project-map y el resultado aparece aquí.",
        "Run monthly-report or project-map and the output appears here.",
      ),
      go: () => go("actions"),
    },
  ];
  const seed = async () => {
    setBusy(true);
    try {
      const r = await api.post("/api/artifacts/seed-examples", {
        project_id: project === "all" ? "general" : project,
      });
      toast(
        L(
          `${r.created.length} artefactos cargados`,
          `${r.created.length} sample artifacts loaded`,
        ),
        L(
          "datos de ejemplo · etiqueta «ejemplo»",
          "sample data · tag “ejemplo”",
        ),
      );
    } catch (e) {
      toast(
        L("No se pudieron cargar", "Could not load samples"),
        e.message,
        true,
      );
    } finally {
      setBusy(false);
    }
  };
  return (
    <section
      className="fill-view"
      style={{
        padding: "20px 20px 48px",
        display: "flex",
        justifyContent: "center",
        overflowY: "auto",
      }}
    >
      <div
        style={{
          width: "100%",
          maxWidth: 820,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 26,
          paddingTop: 40,
          textAlign: "center",
        }}
      >
        <div
          aria-hidden="true"
          style={{
            position: "relative",
            width: 152,
            height: 92,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <DocIcon
            kind="pdf"
            size={42}
            style={{
              position: "absolute",
              left: 10,
              top: 24,
              transform: "rotate(-10deg)",
              filter: "drop-shadow(0 8px 16px rgba(0,0,0,.22))",
            }}
          />
          <DocIcon
            kind="word"
            size={42}
            style={{
              position: "absolute",
              right: 10,
              top: 24,
              transform: "rotate(10deg)",
              filter: "drop-shadow(0 8px 16px rgba(0,0,0,.22))",
            }}
          />
          <DocIcon
            kind="document"
            size={58}
            style={{
              position: "relative",
              zIndex: 1,
              filter: "drop-shadow(0 12px 24px rgba(0,0,0,.28))",
            }}
          />
        </div>
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 8,
            maxWidth: 560,
          }}
        >
          <h2
            style={{
              margin: 0,
              fontSize: 20,
              fontWeight: 600,
              letterSpacing: "-.015em",
            }}
          >
            {name
              ? L(
                  `${name} aún no tiene artefactos`,
                  `${name} has no artifacts yet`,
                )
              : L("Aún no hay artefactos", "No artifacts yet")}
          </h2>
          <p style={{ margin: 0, color: "var(--muted)", lineHeight: 1.6 }}>
            {L(
              "Los artefactos son los documentos que produce el agente: planes técnicos, reportes de QA, notas de versión, mapas del proyecto. Aparecen aquí en cuanto una tarea cierra una fase o ejecutas una acción, listos para descargar en PDF o Word.",
              "Artifacts are documents produced by agents: technical plans, QA reports, release notes, and project maps. They appear here automatically, ready to export to PDF or Word.",
            )}
          </p>
        </div>
        <div
          style={{
            width: "100%",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: 10,
            textAlign: "left",
          }}
        >
          {sources.map((s) => (
            <button
              key={s.kind}
              className="card hv"
              onClick={s.go}
              style={{
                background: "var(--card)",
                border: "1px solid var(--line)",
                borderRadius: 10,
                padding: 14,
                display: "flex",
                flexDirection: "column",
                gap: 8,
                textAlign: "left",
              }}
            >
              <span
                className="mono"
                style={{
                  fontSize: 10.5,
                  color: "var(--muted)",
                  letterSpacing: ".04em",
                }}
              >
                {s.when}
              </span>
              <span
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  fontWeight: 600,
                }}
              >
                <span
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: 2,
                    background: s.c,
                  }}
                />
                {s.kind}
              </span>
              <span
                style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.5 }}
              >
                {s.desc}
              </span>
            </button>
          ))}
        </div>
        <div
          style={{
            display: "flex",
            gap: 8,
            flexWrap: "wrap",
            justifyContent: "center",
          }}
        >
          <button
            className="btnp"
            onClick={() => go("actions")}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 7,
              padding: "8px 15px",
              borderRadius: 8,
              background: "var(--acc)",
              color: "var(--accfg)",
              fontWeight: 500,
            }}
          >
            <Icon name="bolt" size={13} stroke={2.2} />
            {L("Generar desde Acciones", "Generate from Actions")}
          </button>
          <button
            className="hv"
            onClick={onNew}
            style={{
              padding: "8px 15px",
              borderRadius: 8,
              border: "1px solid var(--line)",
            }}
          >
            {L("Escribir uno", "Write one")}
          </button>
          <Btn
            type="button"
            onClick={() => setImportOpen(true)}
            style={{ padding: "8px 15px", borderRadius: 8, background: "var(--acc)", color: "var(--accfg)", fontWeight: 500 }}
          >
            <Icon name="arrow-up-tray" size={13} stroke={2.2} />{L("Importar", "Import")}
          </Btn>
          <Btn
            type="button"
            onClick={seed}
            loading={busy}
            style={{ padding: "8px 15px", borderRadius: 8 }}
          >
            {L("Cargar artefactos de ejemplo", "Load sample artifacts")}
          </Btn>
        </div>
        <InfoNote
          compact
          style={{ textAlign: "left" }}
          items={[
            {
              label: L("Almacenamiento local", "Local storage"),
              text: L(
                "Cada documento se guarda automáticamente por proyecto en tu espacio de trabajo.",
                "Each document is saved automatically per project in your workspace.",
              ),
            },
          ]}
        />
      </div>
    </section>
  );
}
