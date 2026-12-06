import { useState } from "react";
import { api } from "@/core/api";
import { useToast } from "@/core/live";
import { useT } from "@/core/i18n";
import { Btn, Field, Modal, Seg, inputStyle, tagsToList } from "@/shared/components/Form";

const splitArgs = (text) =>
  text.trim()
    ? text.match(/(?:[^\s"]+|"[^"]*")+/g).map((a) => a.replace(/^"|"$/g, ""))
    : [];
const joinArgs = (a) =>
  (a ?? []).map((x) => (/\s/.test(x) ? `"${x}"` : x)).join(" ");

/** Alta (server = null) o edición de un conector del registro mcps/mcps.json. */
export default function McpForm({ server, onClose, onOpenApi }) {
  const { L } = useT();
  const editing = !!server;
  const toast = useToast();
  const script = server?.type === "external-script";
  const lockedUrl = !!server?.secret_source;
  const [f, setF] = useState({
    type: server?.type ?? "stdio",
    name: server?.name ?? "",
    description: server?.description ?? "",
    tags: (server?.tags ?? []).join(", "),
    command: server?.command ?? "",
    args: joinArgs(server?.args),
    url: server?.url ?? "",
  });
  const [busy, setBusy] = useState(false);
  const set = (k) => (v) =>
    setF((o) => ({ ...o, [k]: v?.target ? v.target.value : v }));

  const save = async (e) => {
    e?.preventDefault();
    if (!f.name.trim()) {
      toast(L("Escribe un nombre", "Enter a name"), "", true);
      return;
    }
    const body = {
      name: f.name.trim(),
      description: f.description,
      tags: tagsToList(f.tags),
    };
    if (!script && f.type === "stdio")
      Object.assign(body, {
        command: f.command.trim(),
        args: splitArgs(f.args),
      });
    if (!script && f.type !== "stdio" && !lockedUrl) body.url = f.url.trim();
    setBusy(true);
    try {
      if (editing) await api.put(`/api/mcps/${server.id}`, body);
      else await api.post("/api/mcps", { ...body, type: f.type });
      toast(
        editing
          ? L("Conector guardado", "Connector saved")
          : L("Conector añadido", "Connector added"),
        L(
          "registro actualizado con copia de seguridad",
          "registry updated with backup",
        ),
      );
      onClose();
    } catch (e2) {
      toast(L("No se pudo guardar", "Could not save"), e2.message, true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={
        editing
          ? L(`Editar ${server.name}`, `Edit ${server.name}`)
          : L("Nuevo conector MCP", "New MCP connector")
      }
      kicker={L("MCPs y conectores", "MCPs & connectors")}
      onClose={onClose}
      width={600}
      footer={
        <>
          <span
            className="mono"
            style={{ fontSize: 10.5, color: "var(--muted)" }}
          >
            {L(
              "Las credenciales nunca se guardan aquí",
              "Credentials are never stored here",
            )}
          </span>
          <span style={{ marginLeft: "auto" }} />
          <Btn type="button" onClick={onClose}>
            {L("Cancelar", "Cancel")}
          </Btn>
          <Btn primary type="submit" form="mcp-form" loading={busy}>
            {editing ? L("Guardar", "Save") : L("Añadir", "Add")}
          </Btn>
        </>
      }
    >
      <form
        id="mcp-form"
        onSubmit={save}
        style={{ display: "flex", flexDirection: "column", gap: 12 }}
      >
        {!editing && (
          <Field group label={L("Tipo", "Type")}>
            <Seg
              label={L("Tipo", "Type")}
              value={f.type}
              onChange={(v) =>
                v === "openapi" ? onOpenApi?.() : set("type")(v)
              }
              options={[
                ["stdio", L("Comando local (stdio)", "Local command (stdio)")],
                ["http", L("Servidor HTTP", "HTTP server")],
                ...(onOpenApi
                  ? [
                      [
                        "openapi",
                        L(
                          "Contrato OpenAPI → tareas",
                          "OpenAPI contract → tasks",
                        ),
                      ],
                    ]
                  : []),
              ]}
            />
          </Field>
        )}
        <Field label={L("Nombre", "Name")}>
          <input value={f.name} onChange={set("name")} style={inputStyle} />
        </Field>
        <Field label={L("Descripción", "Description")}>
          <textarea
            rows={2}
            value={f.description}
            onChange={set("description")}
            style={{ ...inputStyle, resize: "vertical" }}
          />
        </Field>
        {script && (
          <p style={{ margin: 0, fontSize: 12, color: "var(--muted)" }}>
            {L(
              "En los scripts externos el comando no se edita desde el panel:",
              "External script commands cannot be edited from the dashboard:",
            )}{" "}
            <span className="mono">
              {server.command} adapters/{server.script}
            </span>
          </p>
        )}
        {!script && f.type === "stdio" && (
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "160px minmax(0, 1fr)",
              gap: 10,
            }}
          >
            <Field
              label={L("Comando", "Command")}
              hint={L("un ejecutable", "a single executable")}
            >
              <input
                className="mono"
                value={f.command}
                onChange={set("command")}
                placeholder="npx"
                style={inputStyle}
              />
            </Field>
            <Field
              label={L("Argumentos", "Arguments")}
              hint={L(
                "separados por espacios; usa comillas si llevan espacios",
                "space-separated; quote arguments with spaces",
              )}
            >
              <input
                className="mono"
                value={f.args}
                onChange={set("args")}
                placeholder="-y @modelcontextprotocol/server-fetch"
                style={inputStyle}
              />
            </Field>
          </div>
        )}
        {!script && f.type !== "stdio" && (
          <Field
            label="URL"
            hint={
              lockedUrl
                ? L(
                    "Viene de la configuración con credenciales del cliente; edítala allí.",
                    "Comes from client config with credentials; edit it there.",
                  )
                : L("http:// o https://", "http:// or https://")
            }
          >
            <input
              className="mono"
              value={f.url}
              onChange={set("url")}
              disabled={lockedUrl}
              style={{ ...inputStyle, opacity: lockedUrl ? 0.6 : 1 }}
            />
          </Field>
        )}
        <Field
          label={L("Etiquetas", "Tags")}
          hint={L("separadas por comas", "comma-separated")}
        >
          <input value={f.tags} onChange={set("tags")} style={inputStyle} />
        </Field>
      </form>
    </Modal>
  );
}
