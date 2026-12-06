import { useEffect, useMemo, useState } from "react";
import { api } from "@/core/api";
import { useToast } from "@/core/live";
import { useT } from "@/core/i18n";
import { Btn, Modal } from "@/shared/components/Form";
import Icon, { Spinner } from "@/shared/components/Icons";
import { AgentAvatar, IntegrationLogo } from "@/shared/components/Shared";

/** Modal para importar al orquestador los servidores MCP configurados en los agentes conectados. */
export default function ImportAgentMcpsModal({ onClose, onImported }) {
  const { L } = useT();
  const toast = useToast();
  const [agents, setAgents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [selectedAgent, setSelectedAgent] = useState("");
  const [picked, setPicked] = useState(() => new Set());
  const [overwrite, setOverwrite] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setErr("");
    api
      .get("/api/mcps/agent-sources")
      .then((res) => {
        if (!alive) return;
        const list = Array.isArray(res?.agents) ? res.agents : [];
        setAgents(list);
        const firstWithMcps = list.find((a) => (a.servers?.length ?? 0) > 0) ?? list[0];
        if (firstWithMcps) {
          setSelectedAgent(firstWithMcps.name);
          setPicked(
            new Set(
              (firstWithMcps.servers ?? [])
                .filter((s) => !s.already_registered)
                .map((s) => s.name),
            ),
          );
        }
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

  const current = useMemo(
    () => agents.find((a) => a.name === selectedAgent) ?? null,
    [agents, selectedAgent],
  );
  const servers = useMemo(() => current?.servers ?? [], [current]);

  const chooseAgent = (ag) => {
    setSelectedAgent(ag.name);
    setPicked(
      new Set(
        (ag.servers ?? [])
          .filter((s) => !s.already_registered)
          .map((s) => s.name),
      ),
    );
  };

  const toggle = (name) => {
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  };

  const selectAll = () => setPicked(new Set(servers.map((s) => s.name)));
  const selectNew = () =>
    setPicked(new Set(servers.filter((s) => !s.already_registered).map((s) => s.name)));
  const selectNone = () => setPicked(new Set());

  const doImport = async () => {
    if (!current || picked.size === 0 || busy) return;
    setBusy(true);
    try {
      const r = await api.post("/api/mcps/import-from-agent", {
        agent: current.name,
        names: [...picked],
        overwrite,
      });
      const nImp = r.imported?.length ?? 0;
      const nSkip = r.skipped?.length ?? 0;
      if (nImp > 0) {
        toast(
          L(
            `${nImp} MCP${nImp === 1 ? "" : "s"} importado${nImp === 1 ? "" : "s"} desde ${current.name}`,
            `${nImp} MCP${nImp === 1 ? "" : "s"} imported from ${current.name}`,
          ),
          nSkip > 0 ? L(`${nSkip} omitido${nSkip === 1 ? "" : "s"} (ya registrados)`, `${nSkip} skipped (already registered)`) : undefined,
        );
      } else {
        toast(
          L("Todos los MCPs seleccionados ya estaban registrados", "All selected MCPs were already registered"),
          L("Activa «Sobrescribir existentes» si deseas actualizarlos", "Enable “Overwrite existing” to update them"),
          true,
        );
      }
      onImported?.();
      onClose?.();
    } catch (e) {
      toast(L("No se pudieron importar los MCPs", "Could not import MCPs"), e.message, true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={L("Importar MCPs desde agente", "Import MCPs from agent")}
      kicker={L("Agentes configurados", "Configured agents")}
      width={660}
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
          <Btn
            primary
            type="button"
            onClick={doImport}
            loading={busy}
            disabled={!current || picked.size === 0 || busy}
          >
            {L(`Importar (${picked.size})`, `Import (${picked.size})`)}
          </Btn>
        </>
      }
    >
      {loading ? (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 8, padding: "26px 12px", color: "var(--muted)", fontSize: 12.5 }}>
          <Spinner size={16} />
          {L("Leyendo configuraciones MCP de tus agentes…", "Reading MCP configurations from your agents…")}
        </div>
      ) : err ? (
        <div style={{ padding: "10px 12px", borderRadius: 8, border: "1px solid rgba(240,82,82,.35)", background: "rgba(240,82,82,.1)", color: "#F05252", fontSize: 12.5 }}>
          {err}
        </div>
      ) : agents.length === 0 ? (
        <div style={{ padding: "24px 14px", borderRadius: 10, border: "1px dashed var(--line)", textAlign: "center", color: "var(--muted)", fontSize: 12.5 }}>
          {L(
            "Aún no tienes agentes configurados en el orquestador. Añade uno en Ajustes › Configurar agentes.",
            "You do not have any agents configured yet. Add one in Settings › Configure agents.",
          )}
        </div>
      ) : (
        <>
          {/* Selector de agente configurado */}
          <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
            <span style={{ fontSize: 12, color: "var(--muted)" }}>
              {L("Selecciona el agente del que deseas importar:", "Select the agent to import from:")}
            </span>
            <div style={{ display: "flex", gap: 7, flexWrap: "wrap" }}>
              {agents.map((ag) => {
                const active = ag.name === selectedAgent;
                const count = ag.servers?.length ?? 0;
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
                      padding: "6px 11px",
                      borderRadius: 999,
                      border: `1px solid ${active ? "var(--acc)" : "var(--line)"}`,
                      background: active ? "var(--acc-soft)" : "var(--bg)",
                      fontSize: 12,
                    }}
                  >
                    <AgentAvatar name={ag.name} color={ag.color} size={18} />
                    <span style={{ fontWeight: active ? 600 : 500 }}>{ag.name}</span>
                    <span
                      className="mono"
                      style={{
                        fontSize: 10.5,
                        padding: "1px 6px",
                        borderRadius: 99,
                        background: "var(--elev)",
                        color: count > 0 ? "var(--fg)" : "var(--muted)",
                      }}
                    >
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Lista de MCPs encontrados en ese agente */}
          {servers.length === 0 ? (
            <div style={{ padding: "22px 14px", borderRadius: 10, border: "1px dashed var(--line)", textAlign: "center", color: "var(--muted)", fontSize: 12.5 }}>
              {L(
                `No se encontraron servidores MCP configurados en ${current?.name}.`,
                `No configured MCP servers were found in ${current?.name}.`,
              )}
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                <span style={{ fontSize: 12, color: "var(--muted)" }}>
                  {L(
                    "Los secretos y tokens no se copian: se leen directamente desde la configuración original del agente.",
                    "Secrets and tokens are never copied: they are read directly from the agent's original configuration.",
                  )}
                </span>
                <div style={{ display: "inline-flex", gap: 6 }}>
                  <button type="button" className="hv" onClick={selectNew} style={{ padding: "3px 8px", borderRadius: 6, border: "1px solid var(--line)", fontSize: 11 }}>
                    {L("Solo nuevos", "New only")}
                  </button>
                  <button type="button" className="hv" onClick={selectAll} style={{ padding: "3px 8px", borderRadius: 6, border: "1px solid var(--line)", fontSize: 11 }}>
                    {L("Todos", "All")}
                  </button>
                  <button type="button" className="hv" onClick={selectNone} style={{ padding: "3px 8px", borderRadius: 6, border: "1px solid var(--line)", fontSize: 11, color: "var(--muted)" }}>
                    {L("Ninguno", "None")}
                  </button>
                </div>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 300, overflowY: "auto", paddingRight: 2 }}>
                {servers.map((s) => {
                  const checked = picked.has(s.name);
                  const detail =
                    s.type === "stdio"
                      ? `${s.command} ${(s.args ?? []).join(" ")}`.trim()
                      : s.url || "";
                  return (
                    <label
                      key={s.name}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                        padding: "10px 12px",
                        borderRadius: 9,
                        border: `1px solid ${checked ? "var(--acc)" : "var(--line)"}`,
                        background: checked ? "var(--acc-soft)" : "var(--bg)",
                        cursor: "pointer",
                        minWidth: 0,
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggle(s.name)}
                        style={{ accentColor: "var(--acc)", flex: "none" }}
                      />
                      <IntegrationLogo
                        item={{ id: s.id, name: s.name, type: s.type, command: s.command }}
                        size={24}
                        fallback={<Icon name="plug" size={16} style={{ color: "var(--muted)" }} />}
                      />
                      <div style={{ display: "flex", flexDirection: "column", gap: 2, flex: 1, minWidth: 0 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                          <span style={{ fontWeight: 600, fontSize: 13 }}>{s.name}</span>
                          <span className="mono" style={{ fontSize: 10, padding: "1px 6px", borderRadius: 4, background: "var(--elev)", color: "var(--muted)" }}>
                            {s.type}
                          </span>
                          {s.already_registered && (
                            <span className="mono" style={{ fontSize: 10, padding: "1px 6px", borderRadius: 4, background: "rgba(47,182,124,.14)", color: "#2FB67C" }}>
                              {L("Ya registrado", "Already registered")}
                            </span>
                          )}
                          {s.has_secrets && (
                            <span className="mono" style={{ fontSize: 10, padding: "1px 6px", borderRadius: 4, background: "rgba(210,153,34,.14)", color: "#D29922" }}>
                              {L("Credenciales en origen", "Source credentials")}
                            </span>
                          )}
                        </div>
                        {detail && (
                          <span className="mono trunc" style={{ fontSize: 11, color: "var(--muted)" }}>
                            {detail}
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
      )}
    </Modal>
  );
}
