import { useEffect, useMemo, useState } from "react";
import { api } from "@/core/api";
import { useToast } from "@/core/live";
import { useT } from "@/core/i18n";
import { useConfirm } from "@/shared/components/Confirm";
import { Btn, Field, Modal, Seg, inputStyle } from "@/shared/components/Form";
import Icon, { Spinner } from "@/shared/components/Icons";
import { AgentAvatar, ProjectIcon, humanSkillName } from "@/shared/components/Shared";

/** Modal para importar habilidades desde agentes configurados, proyectos, URL o comando (npx, curl, git clone). */
export default function ImportSkillsModal({ projects = [], onClose, onImported }) {
  const { L } = useT();
  const toast = useToast();
  const confirm = useConfirm();

  const [tab, setTab] = useState("agents"); // 'agents' | 'projects' | 'url' | 'command'
  const [sources, setSources] = useState({ agents: [], projects: [] });
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  const [selAgent, setSelAgent] = useState("");
  const [selProject, setSelProject] = useState("");
  const [picked, setPicked] = useState(() => new Set());

  const [urlInput, setUrlInput] = useState("");
  const [nameInput, setNameInput] = useState("");
  const [cmdInput, setCmdInput] = useState("");

  const [targetProject, setTargetProject] = useState("global");
  const [overwrite, setOverwrite] = useState(false);
  const [busy, setBusy] = useState(false);

  const byId = useMemo(() => Object.fromEntries(projects.map((p) => [p.id, p])), [projects]);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setErr("");
    api
      .get("/api/skills/sources")
      .then((res) => {
        if (!alive) return;
        const agents = Array.isArray(res?.agents) ? res.agents : [];
        const projs = Array.isArray(res?.projects) ? res.projects : [];
        setSources({ agents, projects: projs });
        const firstAg = agents.find((a) => a.skills?.length > 0) ?? agents[0];
        const firstPr = projs.find((p) => p.skills?.length > 0) ?? projs[0];
        if (firstAg) {
          setSelAgent(firstAg.name);
          setPicked(new Set((firstAg.skills ?? []).filter((s) => !s.already_installed).map((s) => s.slug)));
        }
        if (firstPr) setSelProject(firstPr.id);
      })
      .catch((e) => {
        if (alive) setErr(e.message);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  const currentAgent = useMemo(
    () => sources.agents.find((a) => a.name === selAgent) ?? null,
    [sources.agents, selAgent],
  );
  const currentProject = useMemo(
    () => sources.projects.find((p) => p.id === selProject) ?? null,
    [sources.projects, selProject],
  );
  const currentList = tab === "agents" ? (currentAgent?.skills ?? []) : tab === "projects" ? (currentProject?.skills ?? []) : [];

  const switchTab = (next) => {
    setTab(next);
    if (next === "agents") {
      const list = currentAgent?.skills ?? [];
      setPicked(new Set(list.filter((s) => !s.already_installed).map((s) => s.slug)));
    } else if (next === "projects") {
      const list = currentProject?.skills ?? [];
      setPicked(new Set(list.filter((s) => !s.already_installed).map((s) => s.slug)));
    }
  };

  const chooseAgent = (ag) => {
    setSelAgent(ag.name);
    setPicked(new Set((ag.skills ?? []).filter((s) => !s.already_installed).map((s) => s.slug)));
  };

  const chooseProject = (pr) => {
    setSelProject(pr.id);
    setPicked(new Set((pr.skills ?? []).filter((s) => !s.already_installed).map((s) => s.slug)));
  };

  const toggle = (slug) => {
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      return next;
    });
  };

  const reportResult = (r, originLabel) => {
    const nImp = r.imported?.length ?? 0;
    const nSkip = r.skipped?.length ?? 0;
    if (nImp > 0) {
      toast(
        L(
          `${nImp} habilidad${nImp === 1 ? "" : "es"} importada${nImp === 1 ? "" : "s"}`,
          `${nImp} skill${nImp === 1 ? "" : "s"} imported`,
        ),
        nSkip > 0
          ? L(`${originLabel} · ${nSkip} omitida${nSkip === 1 ? "" : "s"}`, `${originLabel} · ${nSkip} skipped`)
          : originLabel,
      );
      onImported?.();
      onClose?.();
    } else {
      toast(
        L("Las habilidades seleccionadas ya estaban instaladas", "Selected skills were already installed"),
        L("Activa «Sobrescribir existentes» para reemplazarlas", "Enable “Overwrite existing” to replace them"),
        true,
      );
    }
  };

  const handleSubmit = async () => {
    if (busy) return;
    const target = targetProject === "global" ? null : targetProject;

    if (tab === "agents" || tab === "projects") {
      const sourceId = tab === "agents" ? currentAgent?.name : currentProject?.id;
      if (!sourceId || picked.size === 0) return;
      setBusy(true);
      try {
        const r = await api.post("/api/skills/import-local", {
          source_kind: tab === "agents" ? "agent" : "project",
          source_id: sourceId,
          slugs: [...picked],
          target_project: target,
          overwrite,
        });
        reportResult(r, tab === "agents" ? currentAgent.name : currentProject.name);
      } catch (e) {
        toast(L("No se pudieron importar las habilidades", "Could not import skills"), e.message, true);
      } finally {
        setBusy(false);
      }
      return;
    }

    if (tab === "url") {
      if (!urlInput.trim()) return;
      setBusy(true);
      try {
        const r = await api.post("/api/skills/import-url", {
          url: urlInput.trim(),
          name: nameInput.trim(),
          target_project: target,
          overwrite,
        });
        reportResult(r, L("desde URL", "from URL"));
      } catch (e) {
        toast(L("No se pudo importar desde la URL", "Could not import from URL"), e.message, true);
      } finally {
        setBusy(false);
      }
      return;
    }

    if (tab === "command") {
      const cmd = cmdInput.trim();
      if (!cmd) return;
      const ok = await confirm({
        always: true,
        ok: L("Ejecutar e importar", "Run and import"),
        title: L("¿Ejecutar comando para importar habilidades?", "Run command to import skills?"),
        detail: L(
          "El comando se ejecutará en una carpeta temporal aislada y solo se copiarán las habilidades (SKILL.md) generadas.",
          "The command will run in an isolated temporary folder and only the generated skills (SKILL.md) will be copied.",
        ),
        command: cmd,
      });
      if (!ok) return;
      setBusy(true);
      try {
        const r = await api.post("/api/skills/import-command", {
          command: cmd,
          target_project: target,
          overwrite,
          confirm: true,
        });
        reportResult(r, L("desde comando", "from command"));
      } catch (e) {
        toast(L("No se pudo importar desde el comando", "Could not import from command"), e.message, true);
      } finally {
        setBusy(false);
      }
    }
  };

  const canSubmit =
    !busy &&
    ((tab === "agents" && currentAgent && picked.size > 0) ||
      (tab === "projects" && currentProject && picked.size > 0) ||
      (tab === "url" && urlInput.trim().length > 0) ||
      (tab === "command" && cmdInput.trim().length > 0));

  const submitLabel =
    tab === "agents" || tab === "projects"
      ? L(`Importar (${picked.size})`, `Import (${picked.size})`)
      : tab === "url"
        ? L("Importar desde URL", "Import from URL")
        : L("Ejecutar e importar", "Run and import");

  return (
    <Modal
      title={L("Importar habilidades", "Import skills")}
      kicker={L("Agentes, proyectos o proveedores externos", "Agents, projects, or external providers")}
      width={680}
      onClose={onClose}
      footer={
        <>
          <label style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12, color: "var(--muted)", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={overwrite}
              onChange={(e) => setOverwrite(e.target.checked)}
              style={{ accentColor: "var(--acc)" }}
            />
            {L("Sobrescribir existentes", "Overwrite existing")}
          </label>
          <span style={{ flex: 1 }} />
          <Btn type="button" onClick={onClose}>
            {L("Cancelar", "Cancel")}
          </Btn>
          <Btn primary type="button" onClick={handleSubmit} loading={busy} disabled={!canSubmit}>
            {submitLabel}
          </Btn>
        </>
      }
    >
      {/* Barra superior: fuente + destino */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
        <Seg
          label={L("Fuente de habilidades", "Skills source")}
          value={tab}
          options={[
            ["agents", L("Agentes", "Agents")],
            ["projects", L("Proyectos", "Projects")],
            ["url", "URL"],
            ["command", L("Comando", "Command")],
          ]}
          onChange={switchTab}
        />
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "var(--muted)" }}>
          <span>{L("Destino:", "Target:")}</span>
          <select
            value={targetProject}
            onChange={(e) => setTargetProject(e.target.value)}
            style={{ ...inputStyle, width: "auto", padding: "4px 9px", fontSize: 12 }}
          >
            <option value="global">{L("Global (todos los proyectos)", "Global (all projects)")}</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* Pestañas Agentes / Proyectos */}
      {(tab === "agents" || tab === "projects") && (
        loading ? (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 8, padding: "26px 12px", color: "var(--muted)", fontSize: 12.5 }}>
            <Spinner size={16} />
            {L("Escaneando habilidades disponibles…", "Scanning available skills…")}
          </div>
        ) : err ? (
          <div style={{ padding: "10px 12px", borderRadius: 8, border: "1px solid rgba(240,82,82,.35)", background: "rgba(240,82,82,.1)", color: "#F05252", fontSize: 12.5 }}>
            {err}
          </div>
        ) : (
          <>
            <div style={{ display: "flex", gap: 7, flexWrap: "wrap" }}>
              {tab === "agents"
                ? sources.agents.map((ag) => {
                    const active = ag.name === selAgent;
                    return (
                      <button
                        key={ag.name}
                        type="button"
                        onClick={() => chooseAgent(ag)}
                        className={`pill ${active ? "on" : ""}`}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 7,
                          padding: "5px 11px",
                          borderRadius: 999,
                          border: `1px solid ${active ? "var(--acc)" : "var(--line)"}`,
                          background: active ? "var(--acc-soft)" : "var(--bg)",
                          fontSize: 12,
                        }}
                      >
                        <AgentAvatar name={ag.name} color={ag.color} size={18} />
                        <span style={{ fontWeight: active ? 600 : 500 }}>{ag.name}</span>
                        <span className="mono" style={{ fontSize: 10.5, padding: "1px 6px", borderRadius: 99, background: "var(--elev)", color: ag.skills.length ? "var(--fg)" : "var(--muted)" }}>
                          {ag.skills.length}
                        </span>
                      </button>
                    );
                  })
                : sources.projects.map((pr) => {
                    const active = pr.id === selProject;
                    const meta = byId[pr.id] ?? pr;
                    return (
                      <button
                        key={pr.id}
                        type="button"
                        onClick={() => chooseProject(pr)}
                        className={`pill ${active ? "on" : ""}`}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 7,
                          padding: "5px 11px",
                          borderRadius: 999,
                          border: `1px solid ${active ? "var(--acc)" : "var(--line)"}`,
                          background: active ? "var(--acc-soft)" : "var(--bg)",
                          fontSize: 12,
                        }}
                      >
                        <ProjectIcon project={meta} size={17} />
                        <span style={{ fontWeight: active ? 600 : 500 }}>{pr.name}</span>
                        <span className="mono" style={{ fontSize: 10.5, padding: "1px 6px", borderRadius: 99, background: "var(--elev)", color: pr.skills.length ? "var(--fg)" : "var(--muted)" }}>
                          {pr.skills.length}
                        </span>
                      </button>
                    );
                  })}
            </div>

            {currentList.length === 0 ? (
              <div style={{ padding: "22px 14px", borderRadius: 10, border: "1px dashed var(--line)", textAlign: "center", color: "var(--muted)", fontSize: 12.5 }}>
                {L(
                  "No se encontraron habilidades en el origen seleccionado.",
                  "No skills were found in the selected source.",
                )}
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 6 }}>
                  <button
                    type="button"
                    className="hv"
                    onClick={() => setPicked(new Set(currentList.filter((s) => !s.already_installed).map((s) => s.slug)))}
                    style={{ padding: "3px 8px", borderRadius: 6, border: "1px solid var(--line)", fontSize: 11 }}
                  >
                    {L("Solo nuevas", "New only")}
                  </button>
                  <button
                    type="button"
                    className="hv"
                    onClick={() => setPicked(new Set(currentList.map((s) => s.slug)))}
                    style={{ padding: "3px 8px", borderRadius: 6, border: "1px solid var(--line)", fontSize: 11 }}
                  >
                    {L("Todas", "All")}
                  </button>
                  <button
                    type="button"
                    className="hv"
                    onClick={() => setPicked(new Set())}
                    style={{ padding: "3px 8px", borderRadius: 6, border: "1px solid var(--line)", fontSize: 11, color: "var(--muted)" }}
                  >
                    {L("Ninguna", "None")}
                  </button>
                </div>

                <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 290, overflowY: "auto", paddingRight: 2 }}>
                  {currentList.map((s) => {
                    const checked = picked.has(s.slug);
                    return (
                      <label
                        key={s.slug}
                        style={{
                          display: "flex",
                          alignItems: "flex-start",
                          gap: 10,
                          padding: "10px 12px",
                          borderRadius: 9,
                          border: `1px solid ${checked ? "var(--acc)" : "var(--line)"}`,
                          background: checked ? "var(--acc-soft)" : "var(--bg)",
                          cursor: "pointer",
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggle(s.slug)}
                          style={{ accentColor: "var(--acc)", marginTop: 2, flex: "none" }}
                        />
                        <div style={{ display: "flex", flexDirection: "column", gap: 3, flex: 1, minWidth: 0 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                            <span style={{ fontWeight: 600, fontSize: 13 }}>{humanSkillName(s.name)}</span>
                            {s.already_installed && (
                              <span className="mono" style={{ fontSize: 10, padding: "1px 6px", borderRadius: 4, background: "rgba(47,182,124,.14)", color: "#2FB67C" }}>
                                {L("Ya instalada", "Already installed")}
                              </span>
                            )}
                          </div>
                          {s.description && (
                            <span className="clamp2" style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.45 }}>
                              {s.description}
                            </span>
                          )}
                        </div>
                      </label>
                    );
                  })}
                </div>
              </div>
            )}
          </>
        )
      )}

      {/* Pestaña URL */}
      {tab === "url" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <Field
            label={L("URL de la habilidad o repositorio", "Skill or repository URL")}
            hint={L(
              "Admite enlaces directos a SKILL.md (GitHub/raw), carpetas o repositorios de GitHub y archivos .zip o .tar.gz.",
              "Supports direct SKILL.md links (GitHub/raw), GitHub repositories/folders, and .zip or .tar.gz archives.",
            )}
          >
            <input
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="https://github.com/owner/repo/blob/main/skills/my-skill/SKILL.md"
              style={inputStyle}
            />
          </Field>
          <Field
            label={L("Nombre personalizado (opcional)", "Custom name (optional)")}
            hint={L(
              "Si se deja vacío, se usa el nombre declarado en el frontmatter de la habilidad.",
              "If left blank, the name declared in the skill frontmatter is used.",
            )}
          >
            <input
              value={nameInput}
              onChange={(e) => setNameInput(e.target.value)}
              placeholder="my-custom-skill"
              style={inputStyle}
            />
          </Field>
        </div>
      )}

      {/* Pestaña Comando */}
      {tab === "command" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <Field
            label={L("Comando de instalación", "Install command")}
            hint={L(
              "Admite npx (p. ej. npx skills add …), curl (descarga directa) o git clone. Se ejecuta en un directorio temporal aislado.",
              "Supports npx (e.g. npx skills add …), curl (direct download), or git clone. Runs in an isolated temporary directory.",
            )}
          >
            <input
              className="mono"
              value={cmdInput}
              onChange={(e) => setCmdInput(e.target.value)}
              placeholder="npx skills add vercel-labs/agent-skills --skill ..."
              style={inputStyle}
            />
          </Field>
          <div style={{ display: "flex", flexDirection: "column", gap: 6, padding: "10px 12px", borderRadius: 9, background: "var(--bg)", border: "1px solid var(--line)", fontSize: 11.5, color: "var(--muted)" }}>
            <span style={{ fontWeight: 600, color: "var(--fg)" }}>{L("Ejemplos compatibles:", "Supported examples:")}</span>
            <span className="mono">npx skills add owner/repo --skill my-skill</span>
            <span className="mono">curl -fsSL https://raw.githubusercontent.com/owner/repo/main/SKILL.md</span>
            <span className="mono">git clone https://github.com/owner/agent-skills.git</span>
          </div>
        </div>
      )}
    </Modal>
  );
}
