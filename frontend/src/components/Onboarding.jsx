import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Logo } from './Brand'
import { useAnalyzers } from '../lib/analyzers'
import { api, baseUrl } from '../lib/api'
import { useToast } from '../lib/live'
import { useSettings } from '../lib/settings'
import { useT } from '../lib/i18n'
import { PROJECT_PALETTE, home, tint } from '../lib/util'
import { useScrollLock } from '../lib/scroll'
import { usePresence, useReducedMotion } from '../lib/motion'
import Icon from './Icons'
import Markdown from './Markdown'
import ConnectorModal from './ConnectorModal'
import { AgentModal, HookPreviewModal } from './AgentModals'
import { AGENT_PRESETS, AgentAvatar, DeliveryBadge, IntegrationItem, ProjectIcon, StackBadges } from './Shared'

const STEP_NAMES_ES = [
  "Bienvenida",
  "Proyectos",
  "Agentes",
  "Integraciones",
  "Reglas",
  "Listo",
];
const STEP_NAMES_EN = [
  "Welcome",
  "Projects",
  "Agents",
  "Integrations",
  "Rules",
  "All set",
];
const PACK_EN = {
  neutral: [
    "Neutral",
    "Phases, commits, and when to stop. Works for any project.",
  ],
  flutter: [
    "Flutter",
    "Neutral + feature-first architecture, BLoC, l10n, and Flutter checks.",
  ],
  web: [
    "Web (JS/TS)",
    "Neutral + src/features modules, TypeScript, accessibility, and build.",
  ],
  python: ["Python", "Neutral + domain packages, typing, and pytest."],
  empty: [
    "Start empty",
    "No rules: you will write them yourself in Guides & rules.",
  ],
};

function AnalyzerSelect({ value, options, disabled, onChange, ariaLabel }) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState(null);
  const btnRef = useRef(null);
  const popRef = useRef(null);
  const presence = usePresence(open, 140);
  const current = options.find((o) => o.value === value) ?? options[0];

  const measure = useCallback(() => {
    const btn = btnRef.current;
    if (!btn) return;
    const card = btn.closest("[data-project-card]") || btn;
    const r = card.getBoundingClientRect();
    const gap = 6;
    const maxH = 260;
    const spaceBelow = window.innerHeight - r.bottom - gap - 12;
    const spaceAbove = r.top - gap - 12;
    const above = spaceBelow < 150 && spaceAbove > spaceBelow;
    const height = Math.max(
      120,
      Math.min(maxH, above ? spaceAbove : spaceBelow),
    );
    setPos({
      left: r.left,
      width: r.width,
      top: above ? undefined : r.bottom + gap,
      bottom: above ? window.innerHeight - r.top + gap : undefined,
      maxHeight: height,
      origin: above ? "bottom center" : "top center",
    });
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    measure();
    const onDown = (e) => {
      if (
        btnRef.current?.contains(e.target) ||
        popRef.current?.contains(e.target)
      )
        return;
      setOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        setOpen(false);
        btnRef.current?.focus();
      }
    };
    const onScroll = (e) => {
      if (popRef.current?.contains(e.target)) return;
      measure();
    };
    window.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", onScroll, true);
    return () => {
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey, true);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", onScroll, true);
    };
  }, [open, measure]);

  const host =
    typeof document !== "undefined"
      ? btnRef.current?.closest(".orch") || document.body
      : null;

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={ariaLabel}
        onClick={() => {
          if (!disabled) setOpen((o) => !o);
        }}
        style={{
          flex: 1,
          minWidth: 0,
          width: "100%",
          maxWidth: "100%",
          display: "flex",
          alignItems: "center",
          gap: 6,
          padding: "5px 8px",
          borderRadius: 7,
          border: `1px solid ${open ? "var(--acc)" : "var(--line)"}`,
          background: "var(--card)",
          color: "var(--fg)",
          fontSize: 11.5,
          textAlign: "left",
          transition: "border-color var(--dur-fast) var(--ease-out)",
        }}
      >
        <span className="trunc" style={{ flex: 1, minWidth: 0 }}>
          {current?.label ?? ""}
        </span>
        <Icon
          name="chevron"
          size={12}
          stroke={2.1}
          style={{
            color: "var(--muted)",
            flex: "none",
            transition: "transform var(--dur) var(--ease-out)",
            transform: open ? "rotate(180deg)" : "none",
          }}
        />
      </button>
      {presence.mounted &&
        pos &&
        host &&
        createPortal(
          <div
            ref={popRef}
            role="listbox"
            aria-label={ariaLabel}
            className="menu-pop glass"
            data-state={presence.state}
            style={{
              position: "fixed",
              left: pos.left,
              width: pos.width,
              top: pos.top,
              bottom: pos.bottom,
              maxHeight: pos.maxHeight,
              overflowY: "auto",
              zIndex: 90,
              borderRadius: 10,
              padding: 5,
              display: "flex",
              flexDirection: "column",
              gap: 1,
              transformOrigin: pos.origin,
            }}
          >
            {options.map((o) => {
              const active = o.value === value;
              return (
                <button
                  key={o.value}
                  type="button"
                  role="option"
                  aria-selected={active}
                  className={active ? "nav on" : "hv"}
                  onClick={() => {
                    onChange(o.value);
                    setOpen(false);
                    btnRef.current?.focus();
                  }}
                  style={{
                    width: "100%",
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    padding: "7px 10px",
                    borderRadius: 6,
                    fontSize: 12,
                    textAlign: "left",
                    color: active ? "var(--fg)" : "var(--muted)",
                    fontWeight: active ? 500 : 400,
                  }}
                >
                  <span
                    style={{
                      width: 13,
                      display: "inline-flex",
                      justifyContent: "center",
                      color: "var(--acc)",
                      flex: "none",
                    }}
                  >
                    {active ? (
                      <Icon name="check" size={12} stroke={2.5} />
                    ) : null}
                  </span>
                  <span className="trunc" style={{ flex: 1, minWidth: 0 }}>
                    {o.label}
                  </span>
                </button>
              );
            })}
          </div>,
          host,
        )}
    </>
  );
}

export default function Onboarding({ onClose, projects, go, initialStep = 0 }) {
  const { settings, update, reload } = useSettings();
  const { en, L } = useT();
  const toast = useToast();
  const reduced = useReducedMotion();
  const [alive, setAlive] = useState(true);
  const { state } = usePresence(alive, 200);
  const closingRef = useRef(false);
  const timerRef = useRef(null);
  useScrollLock();

  const requestClose = useCallback(
    (after) => {
      if (closingRef.current) return;
      closingRef.current = true;
      if (reduced) {
        onClose?.();
        after?.();
        return;
      }
      setAlive(false);
      timerRef.current = setTimeout(() => {
        onClose?.();
        after?.();
      }, 200);
    },
    [onClose, reduced],
  );
  useEffect(() => () => clearTimeout(timerRef.current), []);

  const [step, setStep] = useState(initialStep);
  const [lang, setLang] = useState(settings.language === "en" ? "en" : "es");
  const [path, setPath] = useState(home(settings.workspace || "~/dev"));
  const [scanning, setScanning] = useState(false);

  const [found, setFound] = useState([]);
  const [sel, setSel] = useState({});
  const [analyzers, setAnalyzers] = useState({});
  const [registering, setRegistering] = useState(false);
  const [registeredProjectIds, setRegisteredProjectIds] = useState([]);

  const [agentsCfg, setAgentsCfg] = useState([]);
  const [agentModal, setAgentModal] = useState(null);
  const [hookModal, setHookModal] = useState(null);
  const [modifiedFiles, setModifiedFiles] = useState([]);
  const [autostart, setAutostart] = useState(null);
  const [autoBusy, setAutoBusy] = useState(false);

  const [integrations, setIntegrations] = useState([]);
  const [connModal, setConnModal] = useState(null);
  const [testingInt, setTestingInt] = useState("");

  const [packs, setPacks] = useState([]);
  const [selectedPack, setSelectedPack] = useState("neutral");
  const [ruleScope, setRuleScope] = useState("all");
  const [ruleProject, setRuleProject] = useState(projects[0]?.id ?? "");
  const [applyingRules, setApplyingRules] = useState(false);
  const [rulesSummary, setRulesSummary] = useState({
    pack: "",
    created: 0,
    skipped: 0,
  });

  const stepNames = lang === "en" || en ? STEP_NAMES_EN : STEP_NAMES_ES;

  useEffect(() => {
    if (step !== 5 || autostart) return;
    api
      .get("/api/system/autostart")
      .then(setAutostart)
      .catch(() => setAutostart({ supported: false }));
  }, [step]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggleAutostart = async () => {
    if (!autostart?.supported || autoBusy) return;
    setAutoBusy(true);
    try {
      setAutostart(
        await api.post("/api/system/autostart", {
          enabled: !autostart.enabled,
          confirm: true,
        }),
      );
    } catch (e) {
      toast(L("No se pudo cambiar", "Could not update"), e.message, true);
    } finally {
      setAutoBusy(false);
    }
  };
  const { list: analyzerList, labels: apiLabels } = useAnalyzers();
  const analyzerLabels = {
    ...apiLabels,
    manual: L("ninguno", "none"),
    multi: L("varios (subcarpetas)", "several (subfolders)"),
  };

  const refreshAgents = () =>
    api
      .get("/api/agents/config")
      .then((r) => setAgentsCfg(r.agents ?? []))
      .catch(() => {});
  const refreshIntegrations = () =>
    api
      .get("/api/integrations")
      .then((r) => setIntegrations(r.integrations ?? []))
      .catch(() => {});

  useEffect(() => {
    refreshAgents();
    refreshIntegrations();
    api
      .get("/api/onboarding/rule-packs")
      .then((r) => {
        const list = r.packs ?? [];
        setPacks(list);
        if (list.length && !list.some((p) => p.id === selectedPack))
          setSelectedPack(list[0].id);
      })
      .catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!ruleProject && projects.length) setRuleProject(projects[0].id);
  }, [projects, ruleProject]);

  const usedColors = projects.map((p) => p.color);
  const freeColors = PROJECT_PALETTE.filter((c) => !usedColors.includes(c));
  const rows = useMemo(() => {
    let k = 0;
    return found.map((f) => {
      const reg = projects.find((p) => p.path === f.path);
      const color =
        reg?.color ??
        freeColors[k++ % Math.max(1, freeColors.length)] ??
        PROJECT_PALETTE[k % PROJECT_PALETTE.length];
      return { ...f, color, reg };
    });
  }, [found, projects]); // eslint-disable-line react-hooks/exhaustive-deps
  const chosen = rows.filter((r) => !r.reg && sel[r.path]);

  const pickLang = (code) => {
    setLang(code);
    update({ language: code }).catch(() => {});
  };

  const continueFromWelcome = async () => {
    await update({ language: lang }).catch(() => {});
    setScanning(true);
    try {
      const r = await api.post("/api/onboarding/scan", { path });
      setFound(r.found);
      setSel(
        Object.fromEntries(
          r.found.map((f) => [f.path, !f.registered && f.markers.length > 0]),
        ),
      );
      setAnalyzers(Object.fromEntries(r.found.map((f) => [f.path, "auto"])));
      setStep(1);
    } catch (e) {
      toast(
        L("No se pudo escanear la carpeta", "Could not scan folder"),
        e.message,
        true,
      );
    } finally {
      setScanning(false);
    }
  };

  const registerProjects = async () => {
    setRegistering(true);
    try {
      if (chosen.length) {
        const r = await api.post("/api/onboarding/register", {
          workspace: path,
          projects: chosen.map((c) => ({
            name: c.name,
            path: c.path,
            stack: c.stack,
            analyzer: analyzers[c.path] || "auto",
          })),
        });
        setRegisteredProjectIds((ids) => [
          ...new Set([...ids, ...r.created.map((project) => project.id)]),
        ]);
        toast(
          L(
            `${r.created.length} proyecto${r.created.length === 1 ? "" : "s"} registrado${r.created.length === 1 ? "" : "s"}`,
            `${r.created.length} project${r.created.length === 1 ? "" : "s"} registered`,
          ),
          L("colores asignados", "colors assigned"),
        );
        api.post("/api/graph/sync", {}).catch(() => {});
        if (!ruleProject && r.created[0]) setRuleProject(r.created[0].id);
      }
      setStep(2);
    } catch (e) {
      toast(L("No se pudo registrar", "Could not register"), e.message, true);
    } finally {
      setRegistering(false);
    }
  };

  const testIntegration = async (item) => {
    setTestingInt(item.id);
    try {
      const r = await api.post(`/api/integrations/${item.id}/test`, {});
      setIntegrations((list) => list.map((x) => (x.id === item.id ? r : x)));
      toast(
        r.last_test?.ok
          ? L(`${item.name} conectada`, `${item.name} connected`)
          : L(`${item.name} con error`, `${item.name} error`),
        r.last_test?.detail,
        !r.last_test?.ok,
      );
    } catch (e) {
      toast(L("Error al probar", "Test failed"), e.message, true);
    } finally {
      setTestingInt("");
    }
  };

  const packName = (p) =>
    en && PACK_EN[p?.id] ? PACK_EN[p.id][0] : (p?.name ?? "");
  const packDesc = (p) =>
    en && PACK_EN[p?.id] ? PACK_EN[p.id][1] : (p?.description ?? "");

  const applyRulesAndContinue = async () => {
    const packObj = packs.find((p) => p.id === selectedPack);
    if (!selectedPack || selectedPack === "empty") {
      setRulesSummary({
        pack: packName(packObj) || L("Empezar vacío", "Start empty"),
        created: 0,
        skipped: 0,
      });
      setStep(5);
      return;
    }
    setApplyingRules(true);
    try {
      const body = {
        pack: selectedPack,
        project_id: ruleScope === "project" ? ruleProject || null : null,
      };
      const r = await api.post("/api/onboarding/rule-packs/apply", body);
      setRulesSummary({
        pack: packName(packObj) || selectedPack,
        created: r.created.length,
        skipped: r.skipped.length,
      });
      toast(
        L("Reglas aplicadas", "Rules applied"),
        L(
          `${r.created.length} creadas · ${r.skipped.length} ya existían`,
          `${r.created.length} created · ${r.skipped.length} already existed`,
        ),
      );
      setStep(5);
    } catch (e) {
      toast(
        L("No se pudieron aplicar las reglas", "Could not apply rules"),
        e.message,
        true,
      );
    } finally {
      setApplyingRules(false);
    }
  };

  const finish = async (dest = "dashboard") => {
    await update({ onboarded: true, language: lang }).catch(() => {});
    reload();
    requestClose(() => go(dest));
  };

  const skipAll = async () => {
    await update({ onboarded: true }).catch(() => {});
    requestClose();
  };

  const curPack = packs.find((p) => p.id === selectedPack);
  const previewFile = curPack?.files?.[0];
  const totalProjects = new Set([
    ...projects.map((project) => project.id),
    ...registeredProjectIds,
  ]).size;
  const configuredIntegrations = integrations.filter((i) => i.configured);

  return (
    <div
      className="modal-backdrop"
      data-state={state}
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 65,
        background: "rgba(5,6,9,.78)",
        display: "flex",
        flexDirection: "column",
        overflowY: "auto",
      }}
    >
      <div
        className="modal-panel"
        data-state={state}
        role="dialog"
        aria-modal="true"
        aria-label={L("Asistente de configuración inicial", "Setup wizard")}
        style={{
          flex: 1,
          display: "flex",
          flexDirection: "column",
          maxWidth: 1040,
          width: "100%",
          margin: "0 auto",
          padding: "18px 24px 28px",
          gap: 18,
        }}
      >
        {/* Barra superior */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 16,
            flexWrap: "wrap",
            paddingBottom: 14,
            borderBottom: "1px solid var(--line)",
          }}
        >
          <span title="Spec2Ship AI Assistant">
            <Logo size={28} />
          </span>

          <div
            style={{
              flex: 1,
              minWidth: 260,
              display: "flex",
              flexDirection: "column",
              gap: 6,
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: 11.5,
              }}
            >
              <span className="mono" style={{ color: "var(--muted)" }}>
                {L(`Paso ${step + 1} de 6`, `Step ${step + 1} of 6`)}
              </span>
              <span style={{ fontWeight: 500 }}>{stepNames[step]}</span>
            </div>
            <div className="pbar-track" style={{ height: 4 }}>
              <div
                className="pbar-fill"
                style={{
                  background: "var(--acc)",
                  transform: `scaleX(${(step + 1) / 6})`,
                }}
              />
            </div>
            <div
              style={{
                display: "flex",
                gap: 12,
                flexWrap: "wrap",
                fontSize: 11,
              }}
            >
              {stepNames.map((label, i) => (
                <button
                  key={label}
                  type="button"
                  onClick={() => i <= step && setStep(i)}
                  disabled={i > step}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 5,
                    color:
                      i === step
                        ? "var(--fg)"
                        : i < step
                          ? "#2FB67C"
                          : "var(--muted)",
                    opacity: i > step ? 0.55 : 1,
                    cursor: i <= step ? "pointer" : "default",
                  }}
                >
                  <span
                    style={{
                      width: 6,
                      height: 6,
                      borderRadius: "50%",
                      background:
                        i === step
                          ? "var(--acc)"
                          : i < step
                            ? "#2FB67C"
                            : "var(--line)",
                    }}
                  />
                  {label}
                </button>
              ))}
            </div>
          </div>

          {step < 5 && (
            <button
              type="button"
              className="hv"
              onClick={skipAll}
              style={{
                padding: "6px 11px",
                borderRadius: 7,
                border: "1px solid var(--line)",
                fontSize: 12,
                color: "var(--muted)",
              }}
            >
              {L("Saltar el asistente", "Skip wizard")}
            </button>
          )}
        </div>

        {/* Contenido del paso */}
        <div
          className="glass-strong"
          style={{
            flex: 1,
            borderRadius: 16,
            padding: "26px 28px",
            display: "flex",
            flexDirection: "column",
            gap: 20,
          }}
        >
          {step === 0 && (
            <>
              <div>
                <h2
                  style={{
                    margin: 0,
                    fontSize: 22,
                    fontWeight: 600,
                    letterSpacing: "-.015em",
                  }}
                >
                  {L("Te damos la bienvenida", "Welcome")}
                </h2>
                <p
                  style={{
                    margin: "6px 0 0",
                    color: "var(--muted)",
                    lineHeight: 1.6,
                    maxWidth: 640,
                  }}
                >
                  {L(
                    "En unos minutos el panel estará listo para seguir tus proyectos y tus agentes. Todo lo que elijas aquí se puede cambiar después en Ajustes.",
                    "In a few minutes the dashboard will be ready to track your projects and agents. Everything you pick here can be changed later in Settings.",
                  )}
                </p>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <span style={{ fontWeight: 500, fontSize: 12.5 }}>
                  {L("Idioma", "Language")}
                </span>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                    gap: 10,
                    maxWidth: 520,
                  }}
                >
                  {[
                    ["es", "Español", "Usar el panel en español"],
                    ["en", "English", "Use the panel in English"],
                  ].map(([code, title, sub]) => {
                    const on = lang === code;
                    return (
                      <button
                        key={code}
                        type="button"
                        onClick={() => pickLang(code)}
                        role="radio"
                        aria-checked={on}
                        style={{
                          textAlign: "left",
                          padding: "12px 14px",
                          borderRadius: 10,
                          border: `1px solid ${on ? "var(--acc)" : "var(--line)"}`,
                          background: on
                            ? "rgba(124,124,240,.08)"
                            : "var(--bg)",
                          display: "flex",
                          alignItems: "flex-start",
                          gap: 10,
                        }}
                      >
                        <span
                          style={{
                            width: 16,
                            height: 16,
                            borderRadius: "50%",
                            border: `2px solid ${on ? "var(--acc)" : "var(--subtle)"}`,
                            display: "grid",
                            placeItems: "center",
                            marginTop: 2,
                            flex: "none",
                          }}
                        >
                          {on && (
                            <span
                              style={{
                                width: 8,
                                height: 8,
                                borderRadius: "50%",
                                background: "var(--acc)",
                              }}
                            />
                          )}
                        </span>
                        <span
                          style={{
                            display: "flex",
                            flexDirection: "column",
                            gap: 2,
                          }}
                        >
                          <span style={{ fontWeight: 600 }}>{title}</span>
                          <span style={{ fontSize: 12, color: "var(--muted)" }}>
                            {sub}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: 7,
                  maxWidth: 580,
                }}
              >
                <label
                  htmlFor="ob-folder"
                  style={{ fontWeight: 500, fontSize: 12.5 }}
                >
                  {L("¿Dónde están tus proyectos?", "Where are your projects?")}
                </label>
                <div style={{ display: "flex", gap: 8 }}>
                  <span
                    style={{
                      flex: 1,
                      display: "flex",
                      alignItems: "center",
                      border: "1px solid var(--line)",
                      borderRadius: 8,
                      background: "var(--bg)",
                      overflow: "hidden",
                    }}
                  >
                    <span
                      style={{
                        padding: "0 10px",
                        color: "var(--muted)",
                        display: "grid",
                        placeItems: "center",
                      }}
                    >
                      <Icon name="folder" size={15} />
                    </span>
                    <input
                      id="ob-folder"
                      className="mono"
                      value={path}
                      onChange={(e) => setPath(e.target.value)}
                      onKeyDown={(e) =>
                        e.key === "Enter" && continueFromWelcome()
                      }
                      style={{
                        flex: 1,
                        border: 0,
                        outline: "none",
                        background: "transparent",
                        padding: "10px 10px 10px 0",
                        fontSize: 13,
                      }}
                    />
                  </span>
                </div>
                <span style={{ fontSize: 12, color: "var(--muted)" }}>
                  {L(
                    "Buscaremos un nivel dentro de esta carpeta. Nada sale de tu equipo.",
                    "We will scan one level inside this folder. Nothing leaves your machine.",
                  )}
                </span>
              </div>
            </>
          )}

          {step === 1 && (
            <>
              <div>
                <h2
                  style={{
                    margin: 0,
                    fontSize: 22,
                    fontWeight: 600,
                    letterSpacing: "-.015em",
                  }}
                >
                  {L("Elige tus proyectos", "Choose your projects")}
                </h2>
                <p
                  style={{
                    margin: "6px 0 0",
                    color: "var(--muted)",
                    lineHeight: 1.5,
                  }}
                >
                  {L(
                    `${found.length} proyectos encontrados · ${chosen.length} seleccionados para registrar.`,
                    `${found.length} projects found · ${chosen.length} selected to register.`,
                  )}
                </p>
              </div>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))",
                  gap: 10,
                  maxHeight: 420,
                  overflowY: "auto",
                  paddingRight: 2,
                }}
              >
                {rows.map((r, idx) => {
                  const on = r.reg ? true : !!sel[r.path];
                  const det = r.detected_analyzer || "manual";
                  const an = analyzers[r.path] || "auto";
                  const noAnalyzer =
                    an === "manual" || (an === "auto" && det === "manual");
                  const iconProj = r.reg ?? {
                    id: r.project_id || r.name,
                    name: r.name,
                    color: PROJECT_PALETTE[idx % PROJECT_PALETTE.length],
                    has_icon: !!r.has_icon,
                  };
                  const iconUrl =
                    !r.reg && r.has_icon
                      ? `${baseUrl()}/api/onboarding/icon?path=${encodeURIComponent(r.path)}`
                      : null;
                  return (
                    <div key={r.path} data-project-card="" style={{ padding: 13, borderRadius: 11, border: `1px solid ${on ? 'var(--acc)' : 'var(--line)'}`, background: 'var(--bg)', display: 'flex', flexDirection: 'column', gap: 9, opacity: on ? 1 : 0.72, minWidth: 0, overflow: 'hidden' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                        <input type="checkbox" disabled={!!r.reg} checked={on} onChange={() => setSel((x) => ({ ...x, [r.path]: !x[r.path] }))} style={{ accentColor: 'var(--acc)', width: 15, height: 15, flex: 'none' }} />
                        <ProjectIcon project={iconProj} iconUrl={iconUrl} size={22} />
                        <span style={{ fontWeight: 600, flex: 1, minWidth: 0 }} className="trunc">{r.name}</span>
                        <StackBadges stack={r.stack} size={15} align="right" fallback={null} />
                      </div>
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 8,
                          minWidth: 0,
                        }}
                      >
                        <span
                          style={{
                            fontSize: 11.5,
                            color: "var(--muted)",
                            flex: "none",
                          }}
                        >
                          {L("Analizador", "Analyzer")}
                        </span>
                        <AnalyzerSelect
                          disabled={!!r.reg}
                          value={an}
                          ariaLabel={L(
                            `Analizador para ${r.name}`,
                            `Analyzer for ${r.name}`,
                          )}
                          onChange={(val) =>
                            setAnalyzers((a) => ({ ...a, [r.path]: val }))
                          }
                          options={[
                            {
                              value: "auto",
                              label: L(
                                `Automático (detectado: ${analyzerLabels[det] ?? det})`,
                                `Automatic (detected: ${analyzerLabels[det] ?? det})`,
                              ),
                            },
                            ...analyzerList.map((x) => ({
                              value: x.id,
                              label: x.name,
                            })),
                            { value: "manual", label: "Manual" },
                          ]}
                        />
                      </div>
                      {r.reg ? (
                        <span
                          className="mono"
                          style={{ fontSize: 11, color: "#2FB67C" }}
                        >
                          {L("✓ ya registrado", "✓ already registered")}
                        </span>
                      ) : (
                        noAnalyzer && (
                          <span style={{ fontSize: 11.5, color: "#D29922" }}>
                            {L(
                              "Sin analizador: casos de uso a mano",
                              "No analyzer: add use cases manually",
                            )}
                          </span>
                        )
                      )}
                    </div>
                  );
                })}
                {!rows.length && (
                  <div style={{ color: "var(--muted)", padding: 16 }}>
                    {L(
                      "No se encontraron proyectos en esa ubicación.",
                      "No projects found in that location.",
                    )}
                  </div>
                )}
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <div>
                <h2
                  style={{
                    margin: 0,
                    fontSize: 22,
                    fontWeight: 600,
                    letterSpacing: "-.015em",
                  }}
                >
                  {L(
                    "¿Con qué agentes trabajas?",
                    "Which agents do you work with?",
                  )}
                </h2>
                <p
                  style={{
                    margin: "6px 0 0",
                    color: "var(--muted)",
                    lineHeight: 1.5,
                  }}
                >
                  {L(
                    "Elige los que usas. De cada uno te pediremos un nombre, su rol y cómo quieres que le lleguen tus mensajes.",
                    "Pick the ones you use. For each one we will ask for a name, role, and how messages should be delivered.",
                  )}
                </p>
              </div>
              <div
                className="scroll-shadows"
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fill, minmax(210px, 1fr))",
                  gap: 10,
                  maxHeight: 268,
                  overflowY: "auto",
                  paddingRight: 4,
                  alignContent: "start",
                }}
              >
                {AGENT_PRESETS.map((p) => {
                  const already = agentsCfg.some(
                    (a) => a.name.toLowerCase() === p.name.toLowerCase(),
                  );
                  return (
                    <button
                      key={p.id}
                      type="button"
                      className="card hv"
                      onClick={() => setAgentModal({ preset: p })}
                      style={{
                        textAlign: "left",
                        padding: 13,
                        borderRadius: 11,
                        border: `1px solid ${already ? "#2FB67C" : "var(--line)"}`,
                        background: "var(--bg)",
                        display: "flex",
                        flexDirection: "column",
                        gap: 8,
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 9,
                        }}
                      >
                        <AgentAvatar name={p.name} color={p.color} size={30} />
                        <span style={{ fontWeight: 600, flex: 1 }}>
                          {p.name}
                        </span>
                        {already && (
                          <span
                            className="mono"
                            style={{ fontSize: 10, color: "#2FB67C" }}
                          >
                            ✓
                          </span>
                        )}
                      </div>
                      <span
                        style={{
                          fontSize: 12,
                          color: "var(--muted)",
                          lineHeight: 1.45,
                          flex: 1,
                        }}
                      >
                        {en ? p.roleEn : p.role}
                      </span>
                      <span
                        className="mono"
                        style={{
                          fontSize: 10.5,
                          color: p.autoDelivery ? "#2FB67C" : "#D29922",
                        }}
                      >
                        {p.autoDelivery
                          ? L("Entrega automática", "Automatic delivery")
                          : L("Entrega manual", "Manual delivery")}
                      </span>
                    </button>
                  );
                })}
                <button
                  type="button"
                  className="hv"
                  onClick={() =>
                    setAgentModal({
                      preset: {
                        id: "custom",
                        name: "",
                        role: "",
                        roleEn: "",
                        color: "#7C7CF0",
                        autoDelivery: null,
                      },
                    })
                  }
                  style={{
                    padding: 13,
                    borderRadius: 11,
                    border: "1.5px dashed var(--line)",
                    background: "transparent",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: 6,
                    color: "var(--muted)",
                    minHeight: 116,
                  }}
                >
                  <Icon name="plus" size={18} />
                  <span style={{ fontWeight: 500, color: "var(--fg)" }}>
                    {L("Agente personalizado", "Custom agent")}
                  </span>
                </button>
              </div>

              <div
                style={{
                  border: "1px solid var(--line)",
                  borderRadius: 11,
                  background: "var(--bg)",
                  padding: "12px 14px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                }}
              >
                <span style={{ fontSize: 12, fontWeight: 600 }}>
                  {L("Tus agentes", "Your agents")}{" "}
                  <span className="mono" style={{ color: "var(--muted)" }}>
                    ({agentsCfg.length})
                  </span>
                </span>
                {!agentsCfg.length ? (
                  <span style={{ fontSize: 12.5, color: "var(--muted)" }}>
                    {L(
                      "Ninguno todavía. Puedes seguir sin agentes y añadirlos después.",
                      "None yet. You can continue without agents and add them later.",
                    )}
                  </span>
                ) : (
                  <div
                    className="scroll-shadows"
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 6,
                      maxHeight: 152,
                      overflowY: "auto",
                      paddingRight: 4,
                    }}
                  >
                    {agentsCfg.map((a) => (
                      <div
                        key={a.name}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 10,
                          padding: "6px 8px",
                          borderRadius: 8,
                          background: "var(--card)",
                          border: "1px solid var(--line)",
                        }}
                      >
                        <AgentAvatar
                          name={a.name}
                          color={a.color || "#8B93A1"}
                          size={26}
                        />
                        <span style={{ fontWeight: 500 }}>{a.name}</span>
                        <span
                          className="trunc"
                          style={{
                            fontSize: 12,
                            color: "var(--muted)",
                            flex: 1,
                          }}
                        >
                          {a.role}
                        </span>
                        <DeliveryBadge delivery={a.delivery} />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}

          {step === 3 && (
            <>
              <div>
                <h2
                  style={{
                    margin: 0,
                    fontSize: 22,
                    fontWeight: 600,
                    letterSpacing: "-.015em",
                  }}
                >
                  {L("Integraciones · opcional", "Integrations · optional")}
                </h2>
                <p
                  style={{
                    margin: "6px 0 0",
                    color: "var(--muted)",
                    lineHeight: 1.5,
                  }}
                >
                  {L(
                    "Conecta las herramientas donde ya trabajas. Las claves se guardan solo en este equipo y puedes saltarte este paso.",
                    "Connect the tools you already use. Keys stay on this machine and you can skip this step.",
                  )}
                </p>
              </div>
              <div
                className="scroll-shadows"
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))",
                  gap: 12,
                  maxHeight: 360,
                  overflowY: "auto",
                  paddingRight: 4,
                  alignContent: "start",
                }}
              >
                {integrations.map((item) => (
                  <IntegrationItem
                    key={item.id}
                    item={item}
                    variant="card"
                    onConfigure={setConnModal}
                    onTest={testIntegration}
                    testing={testingInt === item.id}
                  />
                ))}
              </div>
            </>
          )}

          {step === 4 && (
            <>
              <div>
                <h2
                  style={{
                    margin: 0,
                    fontSize: 22,
                    fontWeight: 600,
                    letterSpacing: "-.015em",
                  }}
                >
                  {L("Reglas de partida", "Starter rules")}
                </h2>
                <p
                  style={{
                    margin: "6px 0 0",
                    color: "var(--muted)",
                    lineHeight: 1.5,
                  }}
                >
                  {L(
                    "Un punto de partida para que los agentes trabajen igual en todos tus proyectos. Podrás editarlas en Guías y reglas.",
                    "A starting point so agents follow the same standards across your projects. You can edit them later in Guides & rules.",
                  )}
                </p>
              </div>

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  flexWrap: "wrap",
                }}
              >
                <span style={{ fontSize: 12, color: "var(--muted)" }}>
                  {L("Dónde aplicarlas", "Where to apply")}
                </span>
                <div
                  role="radiogroup"
                  style={{
                    display: "flex",
                    padding: 3,
                    borderRadius: 8,
                    background: "var(--elev)",
                    gap: 2,
                  }}
                >
                  {[
                    ["all", L("Para todos los proyectos", "For all projects")],
                    [
                      "project",
                      L("Solo para un proyecto", "Single project only"),
                    ],
                  ].map(([v, l]) => (
                    <button
                      key={v}
                      type="button"
                      role="radio"
                      aria-checked={ruleScope === v}
                      className={`seg ${ruleScope === v ? "on" : ""}`}
                      onClick={() => setRuleScope(v)}
                      style={{
                        padding: "5px 11px",
                        borderRadius: 6,
                        fontSize: 12,
                        color: ruleScope === v ? "var(--fg)" : "var(--muted)",
                      }}
                    >
                      {l}
                    </button>
                  ))}
                </div>
                {ruleScope === "project" && (
                  <select
                    value={ruleProject}
                    onChange={(e) => setRuleProject(e.target.value)}
                    style={{
                      padding: "6px 10px",
                      borderRadius: 7,
                      border: "1px solid var(--line)",
                      background: "var(--bg)",
                      fontSize: 12.5,
                    }}
                  >
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <div
                style={{
                  padding: "8px 12px",
                  borderRadius: 8,
                  border: "1px solid var(--line)",
                  background: "var(--elev)",
                  fontSize: 12,
                  color: "var(--muted)",
                }}
              >
                {L(
                  "Nunca se sobrescriben tus archivos: los que ya existan se dejan como están.",
                  "Existing files are never overwritten: anything already present is left untouched.",
                )}
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns:
                    "minmax(240px, 1fr) minmax(300px, 1.35fr)",
                  gap: 14,
                  alignItems: "start",
                }}
              >
                <div
                  style={{ display: "flex", flexDirection: "column", gap: 8 }}
                >
                  {packs.map((p) => {
                    const on = selectedPack === p.id;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        role="radio"
                        aria-checked={on}
                        onClick={() => setSelectedPack(p.id)}
                        style={{
                          textAlign: "left",
                          padding: "10px 12px",
                          borderRadius: 10,
                          border: `1px solid ${on ? "var(--acc)" : "var(--line)"}`,
                          background: on
                            ? "rgba(124,124,240,.08)"
                            : "var(--bg)",
                          display: "flex",
                          alignItems: "flex-start",
                          gap: 10,
                        }}
                      >
                        <span
                          style={{
                            width: 15,
                            height: 15,
                            borderRadius: "50%",
                            border: `2px solid ${on ? "var(--acc)" : "var(--subtle)"}`,
                            display: "grid",
                            placeItems: "center",
                            marginTop: 2,
                            flex: "none",
                          }}
                        >
                          {on && (
                            <span
                              style={{
                                width: 7,
                                height: 7,
                                borderRadius: "50%",
                                background: "var(--acc)",
                              }}
                            />
                          )}
                        </span>
                        <span
                          style={{
                            display: "flex",
                            flexDirection: "column",
                            gap: 2,
                          }}
                        >
                          <span style={{ fontWeight: 600 }}>{packName(p)}</span>
                          <span
                            style={{
                              fontSize: 11.5,
                              color: "var(--muted)",
                              lineHeight: 1.45,
                            }}
                          >
                            {packDesc(p)}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                </div>
                <div
                  style={{
                    border: "1px solid var(--line)",
                    borderRadius: 10,
                    background: "var(--bg)",
                    overflow: "hidden",
                    maxHeight: 340,
                    display: "flex",
                    flexDirection: "column",
                  }}
                >
                  <div
                    className="mono"
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      padding: "8px 12px",
                      borderBottom: "1px solid var(--line)",
                      background: "var(--elev)",
                      fontSize: 11,
                      color: "var(--muted)",
                    }}
                  >
                    <span className="trunc" style={{ flex: 1 }}>
                      {L("Vista previa", "Preview")} ·{" "}
                      {previewFile?.name ?? L("sin archivos", "no files")} ·{" "}
                      {packName(curPack)}
                    </span>
                    {previewFile && (
                      <button
                        type="button"
                        className="hv"
                        onClick={() => {
                          try {
                            navigator.clipboard.writeText(previewFile.preview);
                          } catch {
                            /* */
                          }
                          toast(L("Vista previa copiada", "Preview copied"));
                        }}
                        style={{
                          padding: "2px 7px",
                          borderRadius: 5,
                          border: "1px solid var(--line)",
                        }}
                      >
                        {L("Copiar", "Copy")}
                      </button>
                    )}
                  </div>
                  <div style={{ padding: 14, overflowY: "auto", fontSize: 12 }}>
                    {previewFile ? (
                      <Markdown source={previewFile.preview} />
                    ) : (
                      <span style={{ color: "var(--muted)" }}>
                        {L(
                          "No se añadirá ningún archivo de reglas.",
                          "No rule files will be added.",
                        )}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </>
          )}

          {step === 5 && (
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: 18,
                padding: "12px 0",
              }}
            >
              <span
                style={{
                  width: 48,
                  height: 48,
                  borderRadius: "50%",
                  display: "grid",
                  placeItems: "center",
                  background: "rgba(47,182,124,.16)",
                  color: "#2FB67C",
                  border: "1px solid rgba(47,182,124,.35)",
                }}
              >
                <Icon name="check" size={24} stroke={2.5} />
              </span>
              <div style={{ textAlign: "center" }}>
                <h2 style={{ margin: 0, fontSize: 22, fontWeight: 600 }}>
                  {L("Todo listo", "All set")}
                </h2>
                <p style={{ margin: "5px 0 0", color: "var(--muted)" }}>
                  {L(
                    "Esto es lo que configuraste. Puedes cambiarlo cuando quieras en Ajustes.",
                    "Here is what you configured. You can change any of this in Settings.",
                  )}
                </p>
              </div>

              <div
                style={{
                  width: "100%",
                  maxWidth: 640,
                  border: "1px solid var(--line)",
                  borderRadius: 12,
                  background: "var(--bg)",
                  overflow: "hidden",
                }}
              >
                {[
                  [
                    L("Idioma", "Language"),
                    lang === "en" ? "English" : "Español",
                  ],
                  [L("Carpeta", "Folder"), path],
                  [
                    L("Proyectos", "Projects"),
                    L(
                      `${totalProjects} registrados`,
                      `${totalProjects} registered`,
                    ),
                  ],
                  [
                    L("Agentes", "Agents"),
                    agentsCfg.length
                      ? agentsCfg.map((a) => a.name).join(", ")
                      : L(
                          "ninguno (puedes añadirlos luego)",
                          "none (you can add them later)",
                        ),
                  ],
                  [
                    L("Integraciones", "Integrations"),
                    configuredIntegrations.length
                      ? configuredIntegrations.map((i) => i.name).join(", ")
                      : L("ninguna", "none"),
                  ],
                  [
                    L("Reglas", "Rules"),
                    rulesSummary.pack || L("ninguna", "none"),
                  ],
                  [
                    L(
                      "Agentes con archivos modificados (.orch-bak)",
                      "Agents with modified config files (.orch-bak)",
                    ),
                    modifiedFiles.length
                      ? modifiedFiles.join(", ")
                      : L("ninguno", "none"),
                  ],
                  [
                    L(
                      "Reglas creadas · ya existían",
                      "Rules created · already existed",
                    ),
                    L(
                      `${rulesSummary.created} creadas · ${rulesSummary.skipped} ya existían`,
                      `${rulesSummary.created} created · ${rulesSummary.skipped} already existed`,
                    ),
                  ],
                ].map(([k, v], i, arr) => (
                  <div
                    key={k}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      gap: 16,
                      padding: "10px 14px",
                      borderBottom:
                        i === arr.length - 1 ? 0 : "1px solid var(--line)",
                      fontSize: 12.5,
                    }}
                  >
                    <span style={{ color: "var(--muted)" }}>{k}</span>
                    <span
                      className="mono"
                      style={{ textAlign: "right", color: "var(--fg)" }}
                    >
                      {v}
                    </span>
                  </div>
                ))}
              </div>

              {autostart?.supported && (
                <label
                  style={{
                    width: "100%",
                    maxWidth: 640,
                    display: "flex",
                    alignItems: "flex-start",
                    gap: 10,
                    padding: "11px 14px",
                    border: "1px solid var(--line)",
                    borderRadius: 12,
                    background: "var(--bg)",
                    cursor: autoBusy ? "wait" : "pointer",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={!!autostart.enabled}
                    disabled={autoBusy}
                    onChange={toggleAutostart}
                    style={{
                      accentColor: "var(--acc)",
                      width: 15,
                      height: 15,
                      marginTop: 2,
                    }}
                  />
                  <span
                    style={{ display: "flex", flexDirection: "column", gap: 3 }}
                  >
                    <span style={{ fontWeight: 500, fontSize: 13 }}>
                      {L(
                        "Arrancar el orquestador al iniciar sesión (opcional)",
                        "Start the orchestrator when I log in (optional)",
                      )}
                    </span>
                    <span style={{ fontSize: 12, color: "var(--muted)" }}>
                      {L("Se crea ", "Creates ")}
                      <span className="mono">{home(autostart.file)}</span>
                      {L(
                        ". Puedes quitarlo en Ajustes › Sistema.",
                        ". You can turn it off in Settings › System.",
                      )}
                    </span>
                  </span>
                </label>
              )}

              <div
                style={{
                  display: "flex",
                  gap: 10,
                  flexWrap: "wrap",
                  justifyContent: "center",
                  marginTop: 4,
                }}
              >
                <button
                  type="button"
                  className="btnp"
                  onClick={() => finish("dashboard")}
                  style={{
                    padding: "9px 18px",
                    borderRadius: 8,
                    background: "var(--acc)",
                    color: "var(--accfg)",
                    fontWeight: 500,
                  }}
                >
                  {L("Abrir el panel", "Open dashboard")}
                </button>
                <button
                  type="button"
                  className="hv"
                  onClick={() => finish("agents")}
                  style={{
                    padding: "9px 16px",
                    borderRadius: 8,
                    border: "1px solid var(--line)",
                    fontWeight: 500,
                  }}
                >
                  {L("Ver cómo trabajan los agentes", "See how agents work")}
                </button>
              </div>
            </div>
          )}

          {/* Barra inferior (Pasos 1–5) */}
          {step < 5 && (
            <div
              style={{
                marginTop: "auto",
                paddingTop: 14,
                borderTop: "1px solid var(--line)",
                display: "flex",
                alignItems: "center",
                gap: 10,
                flexWrap: "wrap",
              }}
            >
              {step > 0 && (
                <button
                  type="button"
                  className="hv"
                  onClick={() => setStep((s) => Math.max(0, s - 1))}
                  style={{
                    padding: "8px 14px",
                    borderRadius: 8,
                    border: "1px solid var(--line)",
                  }}
                >
                  {L("Atrás", "Back")}
                </button>
              )}
              <span style={{ marginLeft: "auto" }} />
              <button
                type="button"
                className="hv"
                onClick={() => setStep((s) => Math.min(5, s + 1))}
                style={{
                  padding: "8px 12px",
                  borderRadius: 8,
                  color: "var(--muted)",
                }}
              >
                {L("Saltar este paso", "Skip this step")}
              </button>
              {step === 0 && (
                <button
                  type="button"
                  className="btnp"
                  disabled={scanning}
                  onClick={continueFromWelcome}
                  style={{
                    padding: "8px 16px",
                    borderRadius: 8,
                    background: "var(--acc)",
                    color: "var(--accfg)",
                    fontWeight: 500,
                  }}
                >
                  {scanning
                    ? L("Escaneando…", "Scanning…")
                    : L("Continuar", "Continue")}
                </button>
              )}
              {step === 1 && (
                <button
                  type="button"
                  className="btnp"
                  disabled={registering}
                  onClick={registerProjects}
                  style={{
                    padding: "8px 16px",
                    borderRadius: 8,
                    background: "var(--acc)",
                    color: "var(--accfg)",
                    fontWeight: 500,
                  }}
                >
                  {registering
                    ? L("Registrando…", "Registering…")
                    : chosen.length
                      ? L(
                          `Registrar ${chosen.length} proyecto${chosen.length === 1 ? "" : "s"}`,
                          `Register ${chosen.length} project${chosen.length === 1 ? "" : "s"}`,
                        )
                      : L("Continuar", "Continue")}
                </button>
              )}
              {step === 2 && (
                <button
                  type="button"
                  className="btnp"
                  onClick={() => setStep(3)}
                  style={{
                    padding: "8px 16px",
                    borderRadius: 8,
                    background: "var(--acc)",
                    color: "var(--accfg)",
                    fontWeight: 500,
                  }}
                >
                  {agentsCfg.length
                    ? L("Continuar", "Continue")
                    : L("Continuar sin agentes", "Continue without agents")}
                </button>
              )}
              {step === 3 && (
                <button
                  type="button"
                  className="btnp"
                  onClick={() => setStep(4)}
                  style={{
                    padding: "8px 16px",
                    borderRadius: 8,
                    background: "var(--acc)",
                    color: "var(--accfg)",
                    fontWeight: 500,
                  }}
                >
                  {L("Continuar", "Continue")}
                </button>
              )}
              {step === 4 && (
                <button
                  type="button"
                  className="btnp"
                  disabled={applyingRules}
                  onClick={applyRulesAndContinue}
                  style={{
                    padding: "8px 16px",
                    borderRadius: 8,
                    background: "var(--acc)",
                    color: "var(--accfg)",
                    fontWeight: 500,
                  }}
                >
                  {applyingRules
                    ? L("Aplicando…", "Applying…")
                    : L("Continuar", "Continue")}
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {agentModal && (
        <AgentModal
          preset={agentModal.preset}
          existingNames={agentsCfg.map((a) => a.name)}
          onClose={() => setAgentModal(null)}
          onSaved={(saved, meta) => {
            refreshAgents();
            if (meta?.hookInstalled)
              setModifiedFiles((f) => [...new Set([...f, saved.name])]);
          }}
          onOpenHook={(n, act) => setHookModal({ name: n, action: act })}
        />
      )}
      {hookModal && (
        <HookPreviewModal
          agentName={hookModal.name}
          action={hookModal.action}
          onClose={() => setHookModal(null)}
          onApplied={(r) => {
            refreshAgents();
            if (r.file)
              setModifiedFiles((f) => [...new Set([...f, home(r.file)])]);
          }}
        />
      )}
      {connModal && (
        <ConnectorModal
          item={connModal}
          onClose={() => setConnModal(null)}
          onSaved={refreshIntegrations}
        />
      )}
    </div>
  );
}
