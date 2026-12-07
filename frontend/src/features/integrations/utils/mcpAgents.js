/**
 * Normaliza la lista de agentes configurados (`configuredAgents`), que puede llegar
 * como arreglo de objetos `{ name, ... }` desde `App.jsx` o como arreglo de cadenas,
 * devolviendo nombres únicos no vacíos en orden estable.
 */
export function normalizeAgentNames(configuredAgents = []) {
  if (!Array.isArray(configuredAgents)) return [];
  const seen = new Set();
  const out = [];
  for (const item of configuredAgents) {
    const raw = typeof item === "string" ? item : item?.name;
    const name = typeof raw === "string" ? raw.trim() : "";
    if (!name) continue;
    const key = name.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(name);
  }
  return out;
}

const normKey = (v) => v.trim().toLowerCase().replace(/[\s_-]+/g, "");

/** Comprueba de forma segura si un servidor MCP está instalado en el agente indicado. */
export function isInstalledInAgent(clients, agentName) {
  if (!Array.isArray(clients) || typeof agentName !== "string" || !agentName.trim()) {
    return false;
  }
  const needle = normKey(agentName);
  return clients.some(
    (c) => typeof c === "string" && c.trim() && normKey(c) === needle,
  );
}
