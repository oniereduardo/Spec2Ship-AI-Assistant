import { useState } from "react";
import { api } from "@/core/api";
import { useData, useToast } from "@/core/live";
import { useT } from "@/core/i18n";
import { useAnalyzers } from "@/features/projects/utils/analyzers";
import { useConfirm } from "@/shared/components/Confirm";
import { Btn, Modal, inputStyle } from "@/shared/components/Form";
import InfoNote from "@/shared/components/InfoNote";
import Icon from "@/shared/components/Icons";

const SOURCE = {
  builtin: ["Incluido", "Built-in", "#8B93A1"],
  preset: ["Preset", "Preset", "#4C8DFF"],
  user: ["Tuyo", "Yours", "#2FB67C"],
};

// Icono principal y tecnologías asociadas para cada analizador (public/languages/).
const DARK_INVERT_FILES = new Set(["rust.png", "gradle.png"]);
const SQUARE_FILES = new Set(["js.png", "typescript.png", "dotnet.png", "go.png", "scala.png", "ios.png"]);

const ANALYZER_ICONS = {
  flutter: ["flutter.webp", [["dart.png", "Dart"]]],
  js: ["js.png", [["typescript.png", "TypeScript"], ["react.png", "React"], ["vite.svg", "Vite"]]],
  python: ["python.webp", []],
  android: ["android.svg", [["kotlin.png", "Kotlin"], ["java.webp", "Java"], ["gradle.png", "Gradle"]]],
  "c-cpp": ["cpp.png", [["c.png", "C"], ["cmake.png", "CMake"]]],
  dart: ["dart.png", []],
  django: ["django.svg", [["python.webp", "Python"]]],
  dotnet: ["dotnet.png", [["csharp.svg", "C#"], ["fsharp.svg", "F#"]]],
  elixir: ["elixir.png", []],
  go: ["go.png", []],
  java: ["java.webp", [["kotlin.png", "Kotlin"], ["maven.png", "Maven"], ["gradle.png", "Gradle"]]],
  laravel: ["laravel.svg", [["php.svg", "PHP"]]],
  "nodejs-monorepo": ["node.webp", [["typescript.png", "TypeScript"], ["js.png", "JavaScript"]]],
  php: ["php.svg", []],
  rails: ["rails.png", [["ruby.svg", "Ruby"]]],
  ruby: ["ruby.svg", []],
  rust: ["rust.png", []],
  scala: ["scala.png", []],
  "spring-boot": ["springboot.png", [["java.webp", "Java"], ["kotlin.png", "Kotlin"]]],
  swift: ["swift.png", [["ios.png", "iOS"]]],
};

const LANG_MATCHERS = [
  [/flutter/, "flutter.webp"], [/dart/, "dart.png"], [/spring/, "springboot.png"],
  [/android/, "android.svg"], [/kotlin|\.kt\b/, "kotlin.png"], [/scala/, "scala.png"],
  [/java\b|\.java\b/, "java.webp"], [/maven|pom\.xml/, "maven.png"], [/gradle/, "gradle.png"],
  [/django/, "django.svg"], [/python|\.py\b/, "python.webp"], [/laravel/, "laravel.svg"],
  [/php/, "php.svg"], [/rails/, "rails.png"], [/ruby|\.rb\b/, "ruby.svg"],
  [/rust|\.rs\b/, "rust.png"], [/elixir|phoenix|\.ex\b/, "elixir.png"],
  [/swift|\.swift\b/, "swift.png"], [/ios|xcode/, "ios.png"],
  [/dotnet|\.net|csproj/, "dotnet.png"], [/c#|csharp|\.cs\b/, "csharp.svg"], [/f#|fsharp|\.fs\b/, "fsharp.svg"],
  [/cmake/, "cmake.png"], [/c\+\+|cpp|\.cpp\b/, "cpp.png"], [/\bc\b|\.c\b/, "c.png"],
  [/\bgo\b|golang|\.go\b/, "go.png"], [/vite/, "vite.svg"], [/react|\.tsx?\b/, "react.png"],
  [/typescript|\.ts\b/, "typescript.png"], [/node|monorepo/, "node.webp"], [/javascript|\bjs\b/, "js.png"],
];

function resolveAnalyzerIcons(a) {
  if (!a) return { main: null, extras: [] };
  const exact = ANALYZER_ICONS[a.id];
  if (exact) return { main: exact[0], extras: exact[1] };
  const hay = `${a.id || ""} ${a.name || ""} ${(a.extensions || []).join(" ")} ${(a.detect || []).join(" ")}`.toLowerCase();
  const hit = LANG_MATCHERS.find(([re]) => re.test(hay));
  return { main: hit ? hit[1] : null, extras: [] };
}

function LangImg({ file, size = 22, title }) {
  const [broken, setBroken] = useState(false);
  if (!file || broken) return <Icon name="code" size={Math.round(size * 0.78)} style={{ color: "var(--muted)" }} />;
  const cls = DARK_INVERT_FILES.has(file) ? "lang-dark-invert" : undefined;
  return (
    <img
      src={`${import.meta.env.BASE_URL}languages/${file}`}
      alt=""
      title={title}
      width={size}
      height={size}
      draggable={false}
      className={cls}
      onError={() => setBroken(true)}
      style={{
        width: size,
        height: size,
        objectFit: "contain",
        borderRadius: SQUARE_FILES.has(file) ? Math.max(3, Math.round(size * 0.2)) : 0,
        display: "block",
        flex: "none",
      }}
    />
  );
}

function AnalyzerBadge({ analyzer, size = 36 }) {
  const { main } = resolveAnalyzerIcons(analyzer);
  return (
    <span
      aria-hidden="true"
      style={{
        width: size,
        height: size,
        borderRadius: 9,
        border: "1px solid var(--line)",
        background: "var(--elev)",
        display: "grid",
        placeItems: "center",
        flex: "none",
      }}
    >
      <LangImg file={main} size={Math.round(size * 0.62)} />
    </span>
  );
}

/** Ajustes › Analizadores: qué lenguajes entiende la red de casos de uso, probarlos y crear los tuyos. */
export default function AnalyzersSection() {
  const { L } = useT();
  const toast = useToast();
  const confirm = useConfirm();
  const { list, template, userDir } = useAnalyzers();
  const { data: projects } = useData("/api/projects", ["project"]);
  const [testFor, setTestFor] = useState(null); // { analyzer?: id }
  const [editor, setEditor] = useState(null); // { spec, isNew }
  const [q, setQ] = useState("");

  const shown = list.filter(
    (a) =>
      !q ||
      `${a.name} ${a.id} ${(a.detect || []).join(" ")} ${(a.extensions || []).join(" ")}`
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  const openEdit = async (a) => {
    try {
      const full = await api.get(`/api/analyzers/${a.id}`);
      setEditor({
        spec: full.spec,
        isNew: false,
        preset: a.source === "preset",
      });
    } catch (e) {
      toast(L("No se pudo abrir", "Could not open"), e.message, true);
    }
  };
  const restore = async (a) => {
    const ok = await confirm({
      always: true,
      danger: true,
      ok: a.overrides_preset
        ? L("Restaurar", "Restore")
        : L("Eliminar", "Delete"),
      title: a.overrides_preset
        ? L(`¿Volver al preset de ${a.name}?`, `Restore the ${a.name} preset?`)
        : L(`¿Eliminar ${a.name}?`, `Delete ${a.name}?`),
      detail: a.overrides_preset
        ? L(
            "Se borra tu versión y vuelve la incluida.",
            "Your version is deleted and the built-in one comes back.",
          )
        : L(
            "Los proyectos que lo usen pasarán a «Automático».",
            "Projects using it will fall back to “Automatic”.",
          ),
      prefix: "✕",
      command: `${userDir}/${a.id}.json`,
    });
    if (!ok) return;
    try {
      await api.del(`/api/analyzers/${a.id}`);
      toast(
        a.overrides_preset
          ? L("Preset restaurado", "Preset restored")
          : L("Analizador eliminado", "Analyzer deleted"),
        a.id,
      );
    } catch (e) {
      toast(L("No se pudo", "Failed"), e.message, true);
    }
  };

  return (
    <div
      style={{
        background: "var(--card)",
        border: "1px solid var(--line)",
        borderRadius: 12,
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 10,
          padding: "14px 18px",
          borderBottom: "1px solid var(--line)",
          flexWrap: "wrap",
        }}
      >
        <div style={{ flex: 1, minWidth: 220 }}>
          <h2 style={{ margin: 0, fontSize: 14, fontWeight: 600 }}>
            {L("Analizadores de código", "Code analyzers")}
          </h2>
          <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--muted)" }}>
            {L(
              "Leen cada proyecto para dibujar la red de casos de uso: módulos, dependencias y pruebas.",
              "They read each project to draw the use-case network: modules, dependencies and tests.",
            )}
          </p>
        </div>
        <Btn type="button" onClick={() => setTestFor({})}>
          <Icon name="flask" size={13} />
          {L("Probar con un proyecto", "Test on a project")}
        </Btn>
        <Btn
          primary
          type="button"
          onClick={() => setEditor({ spec: template, isNew: true })}
        >
          <Icon name="plus" size={13} stroke={2.2} />
          {L("Nuevo analizador", "New analyzer")}
        </Btn>
      </div>
      <div
        style={{ padding: "10px 18px", borderBottom: "1px solid var(--line)" }}
      >
        <label className="sr-only" htmlFor="an-q">
          {L("Buscar", "Search")}
        </label>
        <input
          id="an-q"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={L(
            "Buscar por lenguaje, archivo o extensión…",
            "Search by language, file or extension…",
          )}
          style={{ ...inputStyle, maxWidth: 360 }}
        />
      </div>
      {shown.map((a) => {
        const s = SOURCE[a.source] ?? SOURCE.preset;
        const { extras } = resolveAnalyzerIcons(a);
        return (
          <div
            key={a.id}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 12,
              padding: "11px 18px",
              borderBottom: "1px solid var(--line)",
              flexWrap: "wrap",
            }}
          >
            <AnalyzerBadge analyzer={a} size={36} />
            <div
              style={{
                flex: "1 1 320px",
                minWidth: 0,
                display: "flex",
                flexDirection: "column",
                gap: 3,
              }}
            >
              <span
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  flexWrap: "wrap",
                }}
              >
                <span style={{ fontWeight: 500 }}>{a.name}</span>
                {extras.length > 0 && (
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                    {extras.map(([file, label]) => (
                      <span
                        key={file}
                        title={label}
                        style={{
                          width: 20,
                          height: 20,
                          borderRadius: 5,
                          border: "1px solid var(--line)",
                          background: "var(--elev)",
                          display: "grid",
                          placeItems: "center",
                        }}
                      >
                        <LangImg file={file} size={13} title={label} />
                      </span>
                    ))}
                  </span>
                )}
                <span
                  className="mono"
                  style={{
                    fontSize: 10,
                    padding: "1px 6px",
                    borderRadius: 4,
                    border: `1px solid ${s[2]}`,
                    color: s[2],
                  }}
                >
                  {a.overrides_preset
                    ? L(
                        "Tuyo · sustituye al preset",
                        "Yours · overrides preset",
                      )
                    : L(s[0], s[1])}
                </span>
                <span
                  className="mono"
                  style={{ fontSize: 10.5, color: "var(--muted)" }}
                >
                  {a.id} · {L("prioridad", "priority")} {a.priority}
                </span>
              </span>
              <span
                style={{
                  fontSize: 12,
                  color: "var(--muted)",
                  lineHeight: 1.45,
                }}
              >
                {a.description}
              </span>
              {a.detect && (
                <span
                  className="mono trunc"
                  style={{ fontSize: 10.5, color: "var(--muted)" }}
                >
                  {L("detecta", "detects")}: {a.detect.slice(0, 4).join(" · ")}{" "}
                  · {(a.extensions || []).join(" ")}
                </span>
              )}
            </div>
            <div style={{ display: "flex", gap: 6, flex: "none" }}>
              <Btn
                type="button"
                onClick={() => setTestFor({ analyzer: a.id })}
                style={{ padding: "4px 10px", fontSize: 12 }}
              >
                {L("Probar", "Test")}
              </Btn>
              {a.source !== "builtin" && (
                <Btn
                  type="button"
                  onClick={() => openEdit(a)}
                  style={{ padding: "4px 10px", fontSize: 12 }}
                >
                  {a.source === "preset"
                    ? L("Personalizar", "Customize")
                    : L("Editar", "Edit")}
                </Btn>
              )}
              {a.source === "user" && (
                <Btn
                  danger
                  type="button"
                  onClick={() => restore(a)}
                  style={{ padding: "4px 10px", fontSize: 12 }}
                >
                  {a.overrides_preset
                    ? L("Restaurar", "Restore")
                    : L("Eliminar", "Delete")}
                </Btn>
              )}
            </div>
          </div>
        );
      })}
      {!shown.length && (
        <div
          style={{ padding: 24, textAlign: "center", color: "var(--muted)" }}
        >
          {L("Ningún analizador coincide", "No matching analyzers")}
        </div>
      )}
      <div style={{ padding: 14 }}>
        <InfoNote
          compact
          items={[
            {
              label: L("Automático", "Automatic"),
              text: L(
                "cada proyecto usa el analizador de mayor prioridad que encaje con sus archivos; puedes fijar otro en Red › inspector del proyecto.",
                "each project uses the highest-priority analyzer that matches its files; you can pick another in Network › project inspector.",
              ),
            },
            {
              label: L("Tus analizadores", "Your analyzers"),
              text: <span className="mono">{userDir}</span>,
              color: "var(--muted)",
            },
          ]}
        />
      </div>
      {testFor && (
        <TestModal
          projects={projects ?? []}
          analyzers={list}
          initial={testFor}
          onClose={() => setTestFor(null)}
        />
      )}
      {editor && (
        <EditorModal
          editor={editor}
          projects={projects ?? []}
          onClose={() => setEditor(null)}
        />
      )}
    </div>
  );
}

function Results({ r }) {
  const { L } = useT();
  if (!r) return null;
  const STATUS = {
    tested: ["con pruebas", "tested", "#2FB67C"],
    implemented: ["con código", "implemented", "#4C8DFF"],
    planned: ["vacío", "planned", "#8B93A1"],
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <InfoNote
        compact
        tone={r.detected ? "info" : "warn"}
        items={[
          {
            label: L("Analizador", "Analyzer"),
            text: `${r.analyzer} · ${r.detected ? L("encaja con este proyecto", "matches this project") : L("no encaja con los archivos de este proyecto", "does not match this project’s files")}`,
          },
          {
            label: L("Encajan", "Matching"),
            text: r.matches.join(", ") || L("ninguno", "none"),
          },
          {
            label: L("Resultado", "Result"),
            text: L(
              `${r.modules.length} módulos y ${r.dependencies.length} dependencias en ${r.duration_ms} ms`,
              `${r.modules.length} modules and ${r.dependencies.length} dependencies in ${r.duration_ms} ms`,
            ),
          },
        ]}
      />
      {r.modules.length > 0 && (
        <div
          style={{
            border: "1px solid var(--line)",
            borderRadius: 9,
            overflow: "hidden",
            maxHeight: 300,
            overflowY: "auto",
          }}
        >
          {r.modules.map((m) => {
            const st = STATUS[m.status] ?? STATUS.planned;
            return (
              <div
                key={m.name}
                style={{
                  display: "grid",
                  gridTemplateColumns:
                    "minmax(120px, 1fr) 70px 110px minmax(0, 1.4fr)",
                  gap: 10,
                  padding: "7px 10px",
                  borderBottom: "1px solid var(--line)",
                  fontSize: 12,
                  alignItems: "center",
                }}
              >
                <span
                  style={{ fontWeight: 500 }}
                  className="trunc"
                  title={m.path}
                >
                  {m.name}
                </span>
                <span className="mono" style={{ color: "var(--muted)" }}>
                  {m.files} {L("arch.", "files")}
                </span>
                <span style={{ color: st[2] }}>● {L(st[0], st[1])}</span>
                <span
                  className="mono trunc"
                  style={{ fontSize: 10.5, color: "var(--muted)" }}
                >
                  {[
                    ...m.tags,
                    ...Object.entries(m.meta || {})
                      .filter(([k]) => !k.startsWith("n_"))
                      .map(([k, v]) => `${k}: ${v}`),
                  ].join(" · ")}
                </span>
              </div>
            );
          })}
        </div>
      )}
      {r.dependencies.length > 0 && (
        <div
          className="mono"
          style={{
            fontSize: 11,
            color: "var(--muted)",
            lineHeight: 1.7,
            maxHeight: 120,
            overflowY: "auto",
          }}
        >
          {r.dependencies.map((d) => `${d.from} → ${d.to}`).join("   ·   ")}
        </div>
      )}
    </div>
  );
}

function TestModal({ projects, analyzers, initial, onClose }) {
  const { L } = useT();
  const [project, setProject] = useState(projects[0]?.id ?? "");
  const [analyzer, setAnalyzer] = useState(initial.analyzer ?? "");
  const [r, setR] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const run = async () => {
    setBusy(true);
    setErr("");
    setR(null);
    try {
      setR(
        await api.post("/api/analyzers/test", {
          project_id: project,
          analyzer: analyzer || null,
        }),
      );
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      title={L("Probar un analizador", "Test an analyzer")}
      kicker={L("Analizadores", "Analyzers")}
      onClose={onClose}
      width={760}
      footer={
        <>
          <span
            className="mono"
            style={{ fontSize: 10.5, color: "var(--muted)" }}
          >
            {L(
              "No cambia la red: solo muestra lo que leería.",
              "Does not change the network: it only shows what it would read.",
            )}
          </span>
          <span style={{ marginLeft: "auto" }} />
          <Btn type="button" onClick={onClose}>
            {L("Cerrar", "Close")}
          </Btn>
          <Btn primary type="button" onClick={run} disabled={!project} loading={busy}>
            {L("Probar", "Test")}
          </Btn>
        </>
      }
    >
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
        <label
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 5,
            fontSize: 12,
            fontWeight: 500,
          }}
        >
          {L("Proyecto", "Project")}
          <select
            value={project}
            onChange={(e) => setProject(e.target.value)}
            style={inputStyle}
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 5,
            fontSize: 12,
            fontWeight: 500,
          }}
        >
          {L("Analizador", "Analyzer")}
          <select
            value={analyzer}
            onChange={(e) => setAnalyzer(e.target.value)}
            style={inputStyle}
          >
            <option value="">
              {L(
                "El que se detecte (automático)",
                "Whatever is detected (automatic)",
              )}
            </option>
            {analyzers.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {err && (
        <InfoNote compact tone="warn">
          {err}
        </InfoNote>
      )}
      <Results r={r} />
    </Modal>
  );
}

function EditorModal({ editor, projects, onClose }) {
  const { L } = useT();
  const toast = useToast();
  const [text, setText] = useState(() => JSON.stringify(editor.spec, null, 2));
  const [project, setProject] = useState(projects[0]?.id ?? "");
  const [r, setR] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const parse = () => {
    try {
      return JSON.parse(text);
    } catch (e) {
      setErr(L(`JSON no válido: ${e.message}`, `Invalid JSON: ${e.message}`));
      return null;
    }
  };
  const test = async () => {
    const spec = parse();
    if (!spec) return;
    setBusy("test");
    setErr("");
    setR(null);
    try {
      setR(
        await api.post("/api/analyzers/test", { project_id: project, spec }),
      );
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy("");
    }
  };
  const save = async () => {
    const spec = parse();
    if (!spec) return;
    setBusy("save");
    setErr("");
    try {
      if (editor.isNew) await api.post("/api/analyzers", { spec });
      else await api.put(`/api/analyzers/${spec.id}`, { spec });
      toast(
        editor.preset
          ? L("Preset personalizado", "Preset customized")
          : L("Analizador guardado", "Analyzer saved"),
        spec.id,
      );
      onClose();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy("");
    }
  };
  return (
    <Modal
      title={
        editor.isNew
          ? L("Nuevo analizador", "New analyzer")
          : L(`Editar ${editor.spec?.name}`, `Edit ${editor.spec?.name}`)
      }
      kicker={L("Analizadores", "Analyzers")}
      onClose={onClose}
      width={980}
      footer={
        <>
          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: 6,
              fontSize: 12,
            }}
          >
            {L("Probar con", "Test with")}
            <select
              value={project}
              onChange={(e) => setProject(e.target.value)}
              style={{ ...inputStyle, width: 180, padding: "4px 8px" }}
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <Btn type="button" onClick={test} disabled={!!busy || !project} loading={busy === "test"}>
            {L("Probar sin guardar", "Test without saving")}
          </Btn>
          <span style={{ marginLeft: "auto" }} />
          <Btn type="button" onClick={onClose}>
            {L("Cancelar", "Cancel")}
          </Btn>
          <Btn primary type="button" onClick={save} disabled={!!busy} loading={busy === "save"}>
            {L("Guardar", "Save")}
          </Btn>
        </>
      }
    >
      {editor.preset && (
        <InfoNote compact>
          {L(
            "Al guardar se crea tu versión, que sustituye al preset. Puedes volver al original con «Restaurar».",
            "Saving creates your own version, which overrides the preset. You can go back with “Restore”.",
          )}
        </InfoNote>
      )}
      <InfoNote
        compact
        title={L("Campos principales", "Main fields")}
        items={[
          {
            label: "detect",
            text: L(
              'archivos que delatan la tecnología, p. ej. ["go.mod"]',
              'files that reveal the technology, e.g. ["go.mod"]',
            ),
          },
          {
            label: "strategy",
            text: L(
              "dirs (subcarpetas de roots) · descend (paquetes Java) · marker (carpeta de un archivo marcador) · manifest (una carpeta por manifiesto)",
              "dirs (subfolders of roots) · descend (Java packages) · marker (folder of a marker file) · manifest (one folder per manifest)",
            ),
          },
          {
            label: "imports",
            text: L(
              "expresión regular con un grupo y modo qualified (nombres con puntos) o path (rutas)",
              "regex with one group and mode qualified (dotted names) or path (file paths)",
            ),
          },
          {
            label: "tests · tags · metrics",
            text: L(
              "cómo se reconocen las pruebas, etiquetas por contenido y recuentos",
              "how tests are recognized, content tags and counts",
            ),
          },
        ]}
      />
      <label className="sr-only" htmlFor="an-json">
        JSON
      </label>
      <textarea
        id="an-json"
        className="mono"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setErr("");
        }}
        spellCheck={false}
        style={{
          ...inputStyle,
          minHeight: 300,
          resize: "vertical",
          fontSize: 12,
          lineHeight: 1.55,
        }}
      />
      {err && (
        <InfoNote compact tone="warn">
          {err}
        </InfoNote>
      )}
      <Results r={r} />
    </Modal>
  );
}
