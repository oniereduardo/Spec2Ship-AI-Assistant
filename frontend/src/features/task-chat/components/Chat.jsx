import { useEffect, useMemo, useRef, useState } from "react";
import { ago, tint } from "@/shared/utils/util";
import { useData, useToast } from "@/core/live";
import { useT } from "@/core/i18n";
import { Btn } from "@/shared/components/Form";
import Icon from "@/shared/components/Icons";
import { AgentLogo } from "@/shared/components/Shared";
import { useConfirm } from "@/shared/components/Confirm";

const ARTIFACT_LINE_RE = /^\[(?:Artefacto adjunto|Attached artifact):\s*(.+?)\s*\|\s*([^\s|]+)\s*(?:\|\s*(.+?))?\]$/;

const READ_DELAY_MS = 2500; // S2S-112: tiempo a la vista antes de marcar un mensaje como leído

function parseMessageBody(body = "") {
  const lines = String(body || "").split("\n");
  const textLines = [];
  const attachments = [];
  for (const line of lines) {
    const m = line.trim().match(ARTIFACT_LINE_RE);
    if (m) {
      attachments.push({ title: m[1].trim(), ref: m[2].trim(), path: (m[3] || "").trim() });
    } else {
      textLines.push(line);
    }
  }
  return { text: textLines.join("\n").trim(), attachments };
}

const attachmentLine = (a) =>
  `[Artefacto adjunto: ${a.title} | ${a.ref}${a.path ? ` | ${a.path}` : ""}]`;

function quotePreview(rawBody = "") {
  const parsed = parseMessageBody(rawBody);
  const clean = parsed.text.replace(/\s+/g, " ").trim();
  if (clean) return clean;
  return parsed.attachments.map((a) => `📎 ${a.title}`).join(" · ");
}

export const KIND = {
  changes: { label: "Cambios pedidos", en: "Changes requested", c: "#D29922" },
  approval: { label: "Plan aprobado", en: "Plan approved", c: "#2FB67C" },
  question: { label: "Pregunta", en: "Question", c: "#4C8DFF" },
  answer: { label: "Respuesta", en: "Answer", c: "#8B93A1" },
  comment: { label: "Comentario", en: "Comment", c: "#8B93A1" },
};
const TONE = {
  ok: { c: "#2FB67C", bg: "rgba(47,182,124,.08)" },
  info: { c: "var(--muted)", bg: "var(--elev)" },
  warn: { c: "#D29922", bg: "rgba(210,153,34,.08)" },
};

/** Explica cuándo leerá el agente el mensaje y, si hace falta, cómo pedírselo. */
function DeliveryHint({ to, pending }) {
  const { lang, L } = useT();
  const { data } = useData("/api/agents", ["agent", "message"]);
  const toast = useToast();
  const [dismissed, setDismissed] = useState(false);
  useEffect(() => {
    try { setDismissed(localStorage.getItem(`orch-chat-hint:${to}`) === "1"); } catch { /* */ }
  }, [to]);
  if (dismissed) return null;
  if (!data || !to || to === "Usuario") return null;
  const copy = (text, what) => {
    try {
      navigator.clipboard.writeText(text);
    } catch {
      /* sin portapapeles */
    }
    toast(
      L(`${what} copiado`, `${what} copied`),
      L("pégalo en el chat del agente", "paste it in the agent chat"),
    );
  };
  const box = (tone, children) => (
    <div
      role="note"
      style={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        gap: 8,
        padding: "7px 10px",
        borderRadius: 8,
        border: `1px solid ${tone === "info" ? "var(--line)" : TONE[tone].c}`,
        background: TONE[tone].bg,
        fontSize: 12,
        lineHeight: 1.45,
      }}
    >
      <span
        style={{
          flex: "1 1 240px",
          color: tone === "info" ? "var(--muted)" : "var(--fg)",
        }}
      >
        {children}
      </span>
    </div>
  );
  const waiting = pending
    ? L(` Tiene ${pending} mensaje(s) tuyo(s) sin leer.`, ` It has ${pending} unread message(s) from you.`)
    : "";
  if (to === "*")
    return (
      <div style={{ position: "relative" }}>
        {box(
          pending ? "warn" : "info",
          <>
            {L(
              "Lo leerá el primer agente que revise sus mensajes.",
              "The first agent to check its inbox will read this.",
            )}
            {waiting}
          </>,
        )}
        <button
          type="button"
          onClick={() => {
            try { localStorage.setItem(`orch-chat-hint:${to}`, "1"); } catch {}
            setDismissed(true);
          }}
          style={{
            padding: 0,
            border: 0,
            background: "transparent",
            color: "var(--muted)",
            fontSize: 14,
            lineHeight: 1,
            cursor: "pointer",
            flex: "none",
            position: "absolute",
            top: 6,
            right: 8,
          }}
        >
          ×
        </button>
      </div>
    );
  const a = data.agents.find((x) => x.name === to);
  if (!a) return null;
  if (a.delivery === "none") {
    return (
      <div style={{ position: "relative" }}>
        {box(
          "info",
          <>
            {L(
              `${to} está configurado sin buzón. Lo que escribas aquí se guarda solo como nota local.`,
              `${to} is configured without an inbox. Anything you write here is saved only as a local note.`,
            )}
          </>,
        )}
        <button
          type="button"
          onClick={() => {
            try { localStorage.setItem(`orch-chat-hint:${to}`, "1"); } catch {}
            setDismissed(true);
          }}
          style={{
            padding: 0,
            border: 0,
            background: "transparent",
            color: "var(--muted)",
            fontSize: 14,
            lineHeight: 1,
            cursor: "pointer",
            flex: "none",
            position: "absolute",
            top: 6,
            right: 8,
          }}
        >
          ×
        </button>
      </div>
    );
  }
  if (a.auto_delivery) {
    return (
      <div style={{ position: "relative" }}>
        {box(
          "ok",
          <>
            {L(
              `● Entrega automática · ${to} recibe tus mensajes al instante en su siguiente turno.`,
              `● Automatic delivery · ${to} receives your messages automatically on its next turn.`,
            )}
            {waiting}
          </>,
        )}
        <button
          type="button"
          onClick={() => {
            try { localStorage.setItem(`orch-chat-hint:${to}`, "1"); } catch {}
            setDismissed(true);
          }}
          style={{
            padding: 0,
            border: 0,
            background: "transparent",
            color: "var(--muted)",
            fontSize: 14,
            lineHeight: 1,
            cursor: "pointer",
            flex: "none",
            position: "absolute",
            top: 6,
            right: 8,
          }}
        >
          ×
        </button>
      </div>
    );
  }
  const seen =
    a.presence === "never"
      ? L("nunca se ha conectado", "never connected")
      : L(
          `última vez ${ago(a.last_seen, Date.now(), lang)}`,
          `last seen ${ago(a.last_seen, Date.now(), lang)}`,
        );
  const phrase = L(
    "Revisa tu buzón de Spec2Ship y responde a los mensajes pendientes.",
    "Check your Spec2Ship inbox and reply to pending messages.",
  );
  const cmd = `ORCH_AGENT="${to}" ~/.ai-orchestrator/bin/orch inbox`;
  const btn = {
    padding: "3px 8px",
    borderRadius: 6,
    border: "1px solid var(--line)",
    background: "var(--card)",
    fontSize: 11.5,
    flex: "none",
  };
  return (
    <div style={{ position: "relative" }}>
      <div
        role="note"
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 6,
          padding: "8px 10px",
          borderRadius: 8,
          border: `1px solid ${pending ? TONE.warn.c : "var(--line)"}`,
          background: pending ? TONE.warn.bg : "var(--elev)",
          fontSize: 12,
          lineHeight: 1.45,
        }}
      >
        <span>
          {a.presence === "online" ? (
            <>
              {L(
                `${to} está conectado, pero solo ve los mensajes cuando revisa su buzón.`,
                `${to} is online, but only sees messages when it checks its inbox.`,
              )}
            </>
          ) : (
            <>
              {L(
                `${to} no está conectado (${seen}). El mensaje esperará a su próxima sesión.`,
                `${to} is offline (${seen}). Your message will wait for its next session.`,
              )}
            </>
          )}
          {waiting} {L("Para que lo lea, escríbele:", "To prompt it, send:")}{" "}
          <b>«{phrase}»</b>
        </span>
        <span style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <button
            type="button"
            className="hv"
            style={btn}
            onClick={() => copy(phrase, L("Frase", "Prompt"))}
          >
            {L("Copiar frase", "Copy prompt")}
          </button>
          <button
            type="button"
            className="hv mono"
            style={btn}
            onClick={() => copy(cmd, L("Comando", "Command"))}
            title={cmd}
          >
            {L("Copiar comando", "Copy command")}
          </button>
        </span>
      </div>
      <button
        type="button"
        onClick={() => {
          try { localStorage.setItem(`orch-chat-hint:${to}`, "1"); } catch {}
          setDismissed(true);
        }}
        style={{
          padding: 0,
          border: 0,
          background: "transparent",
          color: "var(--muted)",
          fontSize: 14,
          lineHeight: 1,
          cursor: "pointer",
          flex: "none",
          position: "absolute",
          top: 6,
          right: 8,
        }}
      >
        ×
      </button>
    </div>
  );
}

const initials = (n, en) =>
  n === "Usuario"
    ? en
      ? "YOU"
      : "TÚ"
    : n
        .split(/\s+/)
        .map((w) => w[0])
        .join("")
        .slice(0, 2)
        .toUpperCase();

/** Hilo de mensajes entre el usuario y los agentes, con caja de envío. */
export default function Chat({
  messages,
  onSend,
  onEdit = null,
  onDelete = null,
  recipients,
  defaultRecipient,
  emptyText,
  compact = false,
  fill = false,
  submitLabel,
  placeholder,
  showTask = false,
  projectId = null,
  draftId = null,
  onOpenArtifact = null,
  onRead = null,
}) {
  const { lang, en, L } = useT();
  const toast = useToast();
  const confirm = useConfirm();
  const [editingId, setEditingId] = useState(null);
  const [messageBusy, setMessageBusy] = useState("");
  const composerBeforeEdit = useRef(null);
  // Borrador persistente: la clave es por proyecto y por tarea (draftId) si se
  // proporciona, de modo que cada conversación conserva su propio borrador.
  const draftKey = useMemo(
    () =>
      `orch-chat-draft:${projectId || "general"}:${
        draftId != null ? `task:${draftId}` : String(defaultRecipient)
      }`,
    [projectId, draftId, defaultRecipient],
  );
  // Se inicializa leyendo localStorage en el primer render para no sobrescribir
  // el borrador guardado con un valor vacío antes de recuperarlo.
  const [text, setText] = useState(() => {
    try {
      return localStorage.getItem(draftKey) ?? "";
    } catch {
      return "";
    }
  });
  const [to, setTo] = useState(defaultRecipient);
  const [replyTo, setReplyTo] = useState(null);
  const [busy, setBusy] = useState(false);
  const draftLoadedRef = useRef(false);
  // Si la clave cambia (otra tarea/destinatario) recarga su borrador guardado.
  useEffect(() => {
    if (!draftLoadedRef.current) {
      draftLoadedRef.current = true;
      return;
    }
    try {
      setText(localStorage.getItem(draftKey) ?? "");
    } catch {
      setText("");
    }
  }, [draftKey]);
  const savedKeyRef = useRef(draftKey);
  useEffect(() => {
    if (editingId !== null) return;
    try {
      if (savedKeyRef.current !== draftKey) {
        savedKeyRef.current = draftKey;
        return;
      }
      localStorage.setItem(draftKey, text);
    } catch { /* */ }
  }, [text, draftKey, editingId]);
  const [attachments, setAttachments] = useState([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [artQuery, setArtQuery] = useState("");
  const pickerRef = useRef(null);
  const { data: allArtifacts } = useData("/api/artifacts", ["artifact"]);
  const end = useRef(null);
  const listRef = useRef(null);
  const composerRef = useRef(null);
  useEffect(() => {
    setTo(defaultRecipient);
    // Cambiar de conversación (tarea o agente del panel) descarta la cita;
    // cambiar solo el destinatario del selector la conserva para que el nuevo
    // agente reciba el contexto de la respuesta anterior.
    setReplyTo(null);
    const draft = composerBeforeEdit.current;
    if (draft) {
      composerBeforeEdit.current = null;
      if (draft.key === draftKey) {
        setText(draft.text);
        setAttachments(draft.attachments);
      } else {
        setAttachments([]);
      }
    }
    setEditingId(null);
  }, [defaultRecipient, draftKey]);
  useEffect(() => {
    if (editingId !== null) composerRef.current?.focus();
  }, [editingId]);

  useEffect(() => {
    if (!pickerOpen) return undefined;
    const onDown = (e) => {
      if (pickerRef.current && !pickerRef.current.contains(e.target)) {
        setPickerOpen(false);
      }
    };
    const onKey = (e) => {
      if (e.key === "Escape") setPickerOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [pickerOpen]);

  const artifactOptions = useMemo(() => {
    const list = Array.isArray(allArtifacts) ? [...allArtifacts] : [];
    const q = artQuery.trim().toLowerCase();
    const filtered = q
      ? list.filter((a) =>
          `${a.title || ""} ${a.name || ""} ${a.project_id || ""} ${a.type || ""}`
            .toLowerCase()
            .includes(q),
        )
      : list;
    // Prioriza los artefactos del proyecto actual, luego generales, luego el resto
    filtered.sort((a, b) => {
      const rank = (x) =>
        projectId && x.project_id === projectId ? 0 : x.project_id === "general" ? 1 : 2;
      const d = rank(a) - rank(b);
      if (d !== 0) return d;
      return String(b.updated || "").localeCompare(String(a.updated || ""));
    });
    return filtered;
  }, [allArtifacts, artQuery, projectId]);

  const toggleAttachment = (art) => {
    const ref = `${art.project_id}/${art.name}`;
    setAttachments((prev) =>
      prev.some((x) => x.ref === ref)
        ? prev.filter((x) => x.ref !== ref)
        : [
            ...prev,
            {
              ref,
              title: art.title || art.name,
              path: art.path || "",
              type: art.type || "doc",
              project_id: art.project_id,
            },
          ],
    );
  };
  // Pegado al final: mientras no subas a leer algo anterior, el chat muestra siempre el último mensaje,
  // también cuando el panel cambia de ancho o el contenido crece después de pintarse.
  const stick = useRef(true);
  const onScroll = () => {
    const el = listRef.current;
    if (el)
      stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
  };
  useEffect(() => {
    const el = listRef.current;
    if (!fill || !el) {
      end.current?.scrollIntoView({ block: "nearest" });
      return;
    }
    const toBottom = () => {
      if (stick.current) el.scrollTop = el.scrollHeight;
    };
    toBottom();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(toBottom);
    ro.observe(el);
    for (const c of el.children) ro.observe(c);
    return () => ro.disconnect();
  }, [messages?.length, fill, defaultRecipient]);

  // S2S-112: un mensaje que te escribió el agente y no has leído se marca como leído cuando lleva READ_DELAY_MS a la
  // vista en el área de mensajes (al abrir el chat o al llegar a él con el scroll), así da tiempo a ver el indicador.
  // Si sale de la vista antes, se cancela y sigue sin leer.
  const onReadRef = useRef(onRead);
  onReadRef.current = onRead;
  const readTimers = useRef(new Map());
  const readSent = useRef(new Set());
  useEffect(() => {
    if (!onRead || typeof IntersectionObserver === "undefined") return undefined;
    const timers = readTimers.current;
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          const id = Number(e.target.dataset.unreadId);
          if (e.isIntersecting && e.intersectionRatio >= 0.5) {
            if (timers.has(id) || readSent.current.has(id)) continue;
            timers.set(id, setTimeout(() => {
              timers.delete(id);
              readSent.current.add(id);
              Promise.resolve(onReadRef.current?.([id])).catch(() => readSent.current.delete(id));
            }, READ_DELAY_MS));
          } else if (timers.has(id)) {
            clearTimeout(timers.get(id));
            timers.delete(id);
          }
        }
      },
      { root: fill ? listRef.current : null, threshold: [0, 0.5] },
    );
    listRef.current?.querySelectorAll("[data-unread-id]").forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [messages, fill, !!onRead]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => readTimers.current.forEach(clearTimeout), []);

  const beginReply = (m) => {
    if (messageBusy || busy || editingId !== null) return;
    setReplyTo(m);
    setPickerOpen(false);
    requestAnimationFrame(() => composerRef.current?.focus());
  };

  const cancelReply = () => setReplyTo(null);

  const beginEdit = (m) => {
    const parsed = parseMessageBody(m.body);
    composerBeforeEdit.current = { text, attachments, to, replyTo, key: draftKey };
    setEditingId(m.id);
    setReplyTo(null);
    setTo(m.recipient || defaultRecipient);
    setText(parsed.text);
    setAttachments(parsed.attachments.map((att) => ({
      ...att,
      project_id: projectId || "general",
      type: "doc",
    })));
    setPickerOpen(false);
  };

  const cancelEdit = () => {
    const draft = composerBeforeEdit.current;
    composerBeforeEdit.current = null;
    setEditingId(null);
    if (draft) {
      setText(draft.text);
      setAttachments(draft.attachments);
      setTo(draft.to);
      setReplyTo(draft.replyTo ?? null);
    }
  };

  const saveEdit = async () => {
    const m = (messages ?? []).find((message) => message.id === editingId);
    if (!onEdit || messageBusy) return;
    if (!m) {
      cancelEdit();
      return;
    }
    const body = [text.trim(), ...attachments.map(attachmentLine)]
      .filter(Boolean)
      .join("\n");
    if (!body) return;
    if (body === String(m.body || "").trim() && to === m.recipient) {
      cancelEdit();
      return;
    }
    setMessageBusy(`edit:${m.id}`);
    try {
      await onEdit(m.id, body, to);
      cancelEdit();
      toast(L("Mensaje actualizado", "Message updated"));
    } catch (e) {
      toast(L("No se pudo editar el mensaje", "Could not edit message"), e.message, true);
    } finally {
      setMessageBusy("");
    }
  };

  const removeMessage = async (m) => {
    if (!onDelete || messageBusy) return;
    const parsed = parseMessageBody(m.body);
    const excerpt = parsed.text || parsed.attachments[0]?.title || L("Mensaje", "Message");
    const ok = await confirm({
      always: true,
      danger: true,
      ok: L("Eliminar mensaje", "Delete message"),
      title: L("¿Eliminar este mensaje?", "Delete this message?"),
      detail: L(
        "Desaparecerá de esta conversación y del buzón. Esta acción no se puede deshacer.",
        "It will disappear from this conversation and the inbox. This action cannot be undone.",
      ),
      prefix: "✕",
      command: excerpt.length > 180 ? `${excerpt.slice(0, 177)}…` : excerpt,
    });
    if (!ok) return;
    setMessageBusy(`delete:${m.id}`);
    try {
      await onDelete(m.id);
      if (editingId === m.id) setEditingId(null);
      if (replyTo?.id === m.id) setReplyTo(null);
      toast(L("Mensaje eliminado", "Message deleted"));
    } catch (e) {
      toast(L("No se pudo eliminar el mensaje", "Could not delete message"), e.message, true);
    } finally {
      setMessageBusy("");
    }
  };

  const send = async () => {
    if (editingId !== null) {
      await saveEdit();
      return;
    }
    if ((!text.trim() && attachments.length === 0) || busy) return;
    setBusy(true);
    stick.current = true; // al enviar, ve a tu mensaje y a la respuesta
    try {
      const attLines = attachments.map(attachmentLine);
      const body = [text.trim(), ...attLines].filter(Boolean).join("\n");
      await onSend(body, to, replyTo ? { reply_to: replyTo.id } : undefined);
      setText("");
      setAttachments([]);
      setReplyTo(null);
      setPickerOpen(false);
    } finally {
      setBusy(false);
    }
  };

  const visibleMessages = (messages ?? []).filter((m) => m.id !== editingId);
  const pending = (messages ?? []).filter(
    (m) =>
      m.sender === "Usuario" &&
      !m.read_at &&
      (to === "*" || m.recipient === to),
  ).length;
  const effectiveSubmit = editingId !== null
    ? L("Actualizar", "Update")
    : submitLabel ?? (replyTo ? L("Responder", "Reply") : L("Enviar", "Send"));
  const replyExcerpt = replyTo
    ? quotePreview(replyTo.body).slice(0, 180)
    : "";
  const effectivePlaceholder =
    placeholder ??
    L(
      "Escribe una instrucción o respuesta para el agente…",
      "Write an instruction or reply for the agent…",
    );
  const recipientOptions = recipients && recipients.some(([value]) => value === to)
    ? recipients
    : recipients ? [[to, to], ...recipients] : null;

  const thread = (
    <div
      ref={listRef}
      onScroll={onScroll}
      style={
        fill
          ? {
              flex: 1,
              minHeight: 0,
              overflowY: "auto",
              overscrollBehavior: "contain",
              padding: "16px 18px",
              display: "flex",
              flexDirection: "column",
              gap: 10,
            }
          : { display: "flex", flexDirection: "column", gap: 10, minWidth: 0 }
      }
    >
      {!visibleMessages.length && editingId === null && (
        <div
          style={{
            padding: compact ? 10 : 24,
            textAlign: "center",
            color: "var(--muted)",
            fontSize: 12.5,
            border: "1px dashed var(--line)",
            borderRadius: 8,
          }}
        >
          {emptyText}
        </div>
      )}
      {visibleMessages.map((m) => {
        const mine = m.sender === "Usuario";
        const k = KIND[m.kind] ?? KIND.comment;
        const parsed = parseMessageBody(m.body);
        const replyParent = m.reply_to
          ? (messages ?? []).find((x) => x.id === m.reply_to) ?? null
          : null;
        const replyBody = m.reply_to
          ? quotePreview(replyParent?.body ?? m.reply_body ?? "")
          : "";
        const replySender = replyParent?.sender ?? m.reply_sender ?? "";
        const unreadForMe = !mine && !m.read_at && m.recipient === "Usuario";
        return (
          <div
            key={m.id}
            id={`chat-msg-${m.id}`}
            data-unread-id={unreadForMe ? m.id : undefined}
            style={{
              display: "flex",
              gap: 8,
              flexDirection: mine ? "row-reverse" : "row",
              alignItems: "flex-start",
              minWidth: 0,
            }}
          >
            <span
              className="mono"
              aria-hidden="true"
              style={{
                width: 26,
                height: 26,
                borderRadius: "50%",
                display: "grid",
                placeItems: "center",
                fontSize: 9.5,
                fontWeight: 600,
                flex: "none",
                background: mine ? "var(--acc)" : "var(--elev)",
                color: mine ? "var(--accfg)" : "var(--fg)",
                border: "1px solid var(--line)",
                overflow: "hidden",
              }}
            >
              {mine ? initials(m.sender, en) : <AgentLogo name={m.sender} size={24} radius="50%" fallback={initials(m.sender, en)} />}
            </span>
            <div
              style={{
                maxWidth: "85%",
                minWidth: 0,
                display: "flex",
                flexDirection: "column",
                gap: 4,
                alignItems: mine ? "flex-end" : "flex-start",
              }}
            >
              <div
                className="mono"
                style={{
                  display: "flex",
                  gap: 6,
                  alignItems: "center",
                  fontSize: 10.5,
                  color: "var(--muted)",
                  flexWrap: "wrap",
                  justifyContent: mine ? "flex-end" : "flex-start",
                }}
              >
                <span style={{ color: "var(--fg)" }}>
                  {mine ? L("Tú", "You") : m.sender}
                </span>
                {mine && m.recipient && (
                  <span>
                    →{" "}
                    {m.recipient === "*"
                      ? L("cualquier agente", "any agent")
                      : m.recipient}
                  </span>
                )}
                {m.kind !== "comment" && (
                  <span
                    style={{
                      padding: "0 5px",
                      borderRadius: 4,
                      border: `1px solid ${k.c}`,
                      color: k.c,
                    }}
                  >
                    {en ? k.en : k.label}
                  </span>
                )}
                {showTask && (m.task_code || m.task_id) && (
                  <span
                    title={m.task_title || ""}
                    style={{
                      padding: "0 5px",
                      borderRadius: 4,
                      background: "var(--elev)",
                      border: "1px solid var(--line)",
                      color: "var(--fg)",
                    }}
                  >
                    {m.task_code || `#${m.task_id}`}
                  </span>
                )}
                <span title={new Date(m.created_at).toLocaleString(lang)}>
                  {ago(m.created_at, Date.now(), lang)}
                </span>
                {mine && (
                  <span
                    style={{ color: m.read_at ? "#2FB67C" : "var(--muted)" }}
                  >
                    {m.read_at
                      ? L(`✓ leído por ${m.read_by}`, `✓ read by ${m.read_by}`)
                      : m.recipient && m.recipient !== "*"
                        ? L(`· sin leer por ${m.recipient}`, `· not read by ${m.recipient} yet`)
                        : L("· sin leer", "· unread")}
                  </span>
                )}
                {unreadForMe && (
                  <span style={{ color: "#4C8DFF", fontWeight: 600 }}>
                    {L("● sin leer", "● unread")}
                  </span>
                )}
                {(onSend || (mine && onEdit) || onDelete) && (
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 2, marginLeft: 2 }}>
                    {onSend && (
                      <button
                        type="button"
                        className="hv"
                        onClick={() => beginReply(m)}
                        disabled={!!messageBusy || busy || editingId !== null}
                        aria-label={L("Responder mensaje", "Reply to message")}
                        title={L("Responder mensaje", "Reply to message")}
                        style={{ width: 22, height: 22, padding: 0, display: "grid", placeItems: "center", color: replyTo?.id === m.id ? "var(--acc)" : "var(--muted)" }}
                      >
                        <Icon name="reply" size={12} stroke={2} />
                      </button>
                    )}
                    {mine && onEdit && (
                      <button
                        type="button"
                        className="hv"
                        onClick={() => beginEdit(m)}
                        disabled={!!messageBusy || busy || editingId !== null}
                        aria-label={L("Editar mensaje", "Edit message")}
                        title={L("Editar mensaje", "Edit message")}
                        style={{ width: 22, height: 22, padding: 0, display: "grid", placeItems: "center", color: "var(--muted)" }}
                      >
                        <Icon name="edit" size={12} stroke={2} />
                      </button>
                    )}
                    {onDelete && (
                      <button
                        type="button"
                        className="hv"
                        onClick={() => removeMessage(m)}
                        disabled={!!messageBusy}
                        aria-label={L("Eliminar mensaje", "Delete message")}
                        title={L("Eliminar mensaje", "Delete message")}
                        style={{ width: 22, height: 22, padding: 0, display: "grid", placeItems: "center", color: messageBusy === `delete:${m.id}` ? "var(--acc)" : "var(--muted)" }}
                      >
                        <Icon name="trash" size={12} stroke={2} />
                      </button>
                    )}
                  </span>
                )}
              </div>
              <div
                style={{
                  padding: "8px 11px",
                  borderRadius: mine ? "10px 2px 10px 10px" : "2px 10px 10px 10px",
                  background: mine ? "rgba(124,124,240,.14)" : unreadForMe ? "rgba(76,141,255,.10)" : "var(--elev)",
                  border: `1px solid ${unreadForMe ? "rgba(76,141,255,.55)" : "var(--line)"}`,
                  boxShadow: unreadForMe ? "inset 3px 0 0 #4C8DFF" : undefined,
                  transition: "background .4s, border-color .4s, box-shadow .4s",
                  whiteSpace: "pre-wrap",
                  lineHeight: 1.5,
                  overflowWrap: "anywhere",
                  maxWidth: "100%",
                  minWidth: 0,
                  boxSizing: "border-box",
                  display: "flex",
                  flexDirection: "column",
                  gap: parsed.attachments.length ? 8 : 0,
                }}
              >
                {m.reply_to && (replySender || replyBody) && (
                  <button
                    type="button"
                    className={replyParent ? "hv" : undefined}
                    onClick={replyParent ? () => {
                      const el = document.getElementById(`chat-msg-${replyParent.id}`);
                      el?.scrollIntoView({ block: "nearest", behavior: "smooth" });
                    } : undefined}
                    title={replyParent ? L("Ir al mensaje original", "Go to original message") : ""}
                    style={{
                      textAlign: "left",
                      padding: "4px 8px",
                      borderRadius: 6,
                      border: 0,
                      borderLeft: "2px solid var(--acc)",
                      background: "rgba(124,124,240,.10)",
                      color: "var(--muted)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 2,
                      cursor: replyParent ? "pointer" : "default",
                      maxWidth: "100%",
                      minWidth: 0,
                      whiteSpace: "normal",
                    }}
                  >
                    <span className="mono" style={{ fontSize: 10 }}>
                      <Icon name="reply" size={10} stroke={2.2} style={{ verticalAlign: "-1px", marginRight: 4 }} />
                      {L("En respuesta a", "In reply to")}{" "}
                      <b style={{ color: "var(--fg)", fontWeight: 600 }}>
                        {replySender === "Usuario" ? L("tu mensaje", "your message") : replySender}
                      </b>
                    </span>
                    {replyBody && (
                      <span style={{
                        fontSize: 11.5,
                        lineHeight: 1.4,
                        overflow: "hidden",
                        display: "-webkit-box",
                        WebkitLineClamp: 3,
                        WebkitBoxOrient: "vertical",
                      }}
                      >
                        {replyBody}
                      </span>
                    )}
                  </button>
                )}
                {parsed.text && <span>{parsed.text}</span>}
                {parsed.attachments.length > 0 && (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6, minWidth: 0, maxWidth: "100%" }}>
                    {parsed.attachments.map((att) => (
                      <button
                        key={att.ref}
                        type="button"
                        className="hv"
                        onClick={() => onOpenArtifact?.(att.ref)}
                        disabled={!onOpenArtifact}
                        title={L("Abrir artefacto", "Open artifact")}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 6,
                          padding: "4px 9px",
                          borderRadius: 7,
                          border: `1px solid ${tint("#7C7CF0", 0.4)}`,
                          background: "var(--card)",
                          fontSize: 11.5,
                          color: "var(--fg)",
                          cursor: onOpenArtifact ? "pointer" : "default",
                          maxWidth: "100%",
                          minWidth: 0,
                          whiteSpace: "nowrap",
                        }}
                      >
                        <Icon name="doc" size={12} stroke={2} style={{ color: "var(--acc)", flex: "none" }} />
                        <span className="trunc" style={{ fontWeight: 500, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{att.title}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        );
      })}
      <div ref={end} />
    </div>
  );

  const composer = (
    <div
      style={
        fill
          ? {
              flex: "none",
              padding: "12px 18px 16px",
              borderTop: "1px solid var(--line)",
              display: "flex",
              flexDirection: "column",
              gap: 10,
              background: "transparent",
            }
          : { display: "flex", flexDirection: "column", gap: 12 }
      }
    >
      <DeliveryHint to={to} pending={pending} />
      <div
        style={{
          border: "1px solid var(--line)",
          borderRadius: 9,
          background: "var(--bg)",
          position: "relative",
        }}
      >
        {replyTo && (
          <div
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: 8,
              padding: "7px 10px",
              borderBottom: "1px solid var(--line)",
              background: "var(--elev)",
              borderTopLeftRadius: 8,
              borderTopRightRadius: 8,
            }}
          >
            <Icon name="reply" size={13} stroke={2} style={{ color: "var(--acc)", flex: "none", marginTop: 1 }} />
            <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1 }}>
              <span className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>
                {L("Respondiendo a", "Replying to")}{" "}
                <b style={{ color: "var(--fg)", fontWeight: 600 }}>
                  {replyTo.sender === "Usuario" ? L("tu mensaje", "your message") : replyTo.sender}
                </b>
              </span>
              {replyExcerpt && (
                <span className="trunc" style={{ fontSize: 11.5, color: "var(--muted)" }} title={replyExcerpt}>
                  {replyExcerpt}
                </span>
              )}
              <span style={{ fontSize: 10.5, color: "var(--muted)", lineHeight: 1.4 }}>
                {L(
                  "Se enviará con este contexto al agente que elijas.",
                  "It will be sent with this context to the agent you choose.",
                )}
              </span>
            </span>
            <button
              type="button"
              onClick={cancelReply}
              aria-label={L("Cancelar respuesta", "Cancel reply")}
              title={L("Cancelar respuesta", "Cancel reply")}
              style={{ display: "grid", placeItems: "center", color: "var(--muted)", flex: "none", padding: 2 }}
            >
              <Icon name="close" size={12} stroke={2.2} />
            </button>
          </div>
        )}
        {attachments.length > 0 && (
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 6,
              padding: "8px 10px 2px",
            }}
          >
            {attachments.map((att) => (
              <span
                key={att.ref}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "3px 8px",
                  borderRadius: 99,
                  background: "var(--acc-soft)",
                  border: `1px solid ${tint("#7C7CF0", 0.4)}`,
                  fontSize: 11.5,
                  maxWidth: 260,
                }}
              >
                <Icon name="doc" size={11} stroke={2} style={{ color: "var(--acc)", flex: "none" }} />
                <span className="trunc">{att.title}</span>
                <button
                  type="button"
                  onClick={() => setAttachments((prev) => prev.filter((x) => x.ref !== att.ref))}
                  aria-label={L("Quitar adjunto", "Remove attachment")}
                  style={{ display: "grid", placeItems: "center", color: "var(--muted)", marginLeft: 2 }}
                >
                  <Icon name="close" size={11} stroke={2.2} />
                </button>
              </span>
            ))}
          </div>
        )}
        <label className="sr-only" htmlFor={`chat-${defaultRecipient}`}>
          {L("Mensaje", "Message")}
        </label>
        <textarea
          ref={composerRef}
          id={`chat-${defaultRecipient}`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          disabled={!!messageBusy}
          rows={compact ? 2 : 3}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
              e.preventDefault();
              send();
            } else if (editingId !== null && e.key === "Escape") {
              e.preventDefault();
              cancelEdit();
            }
          }}
          placeholder={effectivePlaceholder}
          style={{
            width: "100%",
            resize: "none",
            border: 0,
            outline: "none",
            background: "transparent",
            padding: "9px 11px",
            lineHeight: 1.5,
            minHeight: compact ? 52 : 70,
            maxHeight: 180,
            overflowY: "auto",
          }}
        />
        <div
          style={{
            display: "flex",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 8,
            padding: "6px 8px",
            borderTop: "1px solid var(--line)",
            background: "var(--elev)",
            borderBottomLeftRadius: 8,
            borderBottomRightRadius: 8,
          }}
        >
          {recipientOptions && (
            <label
              style={{
                display: "flex",
                alignItems: "center",
                gap: 6,
                fontSize: 11.5,
                color: "var(--muted)",
              }}
            >
              {L("Para", "To")}
              <select
                value={to}
                onChange={(e) => setTo(e.target.value)}
                className="mono"
                style={{
                  fontSize: 11.5,
                  padding: "3px 6px",
                  borderRadius: 5,
                  border: "1px solid var(--line)",
                  background: "var(--card)",
                }}
              >
                {recipientOptions.map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
          )}

          {/* Selector flotante para adjuntar artefactos */}
          <div ref={pickerRef} style={{ position: "relative" }}>
            <button
              type="button"
              className="hv"
              onClick={() => setPickerOpen((o) => !o)}
              title={L("Adjuntar artefacto al mensaje", "Attach artifact to message")}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 5,
                padding: "4px 8px",
                borderRadius: 6,
                border: `1px solid ${pickerOpen || attachments.length ? "var(--acc)" : "var(--line)"}`,
                background: pickerOpen || attachments.length ? "var(--acc-soft)" : "var(--card)",
                fontSize: 11.5,
                color: pickerOpen || attachments.length ? "var(--fg)" : "var(--muted)",
              }}
            >
              <Icon name="doc" size={12} stroke={2} />
              <span>{L("Adjuntar artefacto", "Attach artifact")}</span>
              {attachments.length > 0 && (
                <span className="mono" style={{ fontSize: 10.5, fontWeight: 600, color: "var(--acc)" }}>
                  {attachments.length}
                </span>
              )}
            </button>

            {pickerOpen && (
              <div
                className="glass-strong fade"
                style={{
                  position: "absolute",
                  bottom: "calc(100% + 8px)",
                  left: 0,
                  width: 310,
                  maxWidth: "calc(100vw - 48px)",
                  borderRadius: 11,
                  border: "1px solid var(--line)",
                  boxShadow: "0 18px 42px rgba(0,0,0,.38)",
                  padding: 8,
                  display: "flex",
                  flexDirection: "column",
                  gap: 7,
                  zIndex: 40,
                }}
              >
                <input
                  value={artQuery}
                  onChange={(e) => setArtQuery(e.target.value)}
                  placeholder={L("Buscar artefacto…", "Search artifact…")}
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: 7,
                    border: "1px solid var(--line)",
                    background: "var(--bg)",
                    fontSize: 12,
                    outline: "none",
                  }}
                />
                <div style={{ display: "flex", flexDirection: "column", gap: 4, maxHeight: 220, overflowY: "auto" }}>
                  {artifactOptions.length === 0 ? (
                    <span style={{ fontSize: 11.5, color: "var(--muted)", padding: "12px 6px", textAlign: "center" }}>
                      {L("No hay artefactos disponibles.", "No artifacts available.")}
                    </span>
                  ) : (
                    artifactOptions.map((art) => {
                      const ref = `${art.project_id}/${art.name}`;
                      const active = attachments.some((x) => x.ref === ref);
                      return (
                        <button
                          key={ref}
                          type="button"
                          className="hv"
                          onClick={() => toggleAttachment(art)}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: 8,
                            padding: "6px 8px",
                            borderRadius: 7,
                            border: `1px solid ${active ? "var(--acc)" : "transparent"}`,
                            background: active ? "var(--acc-soft)" : "transparent",
                            textAlign: "left",
                            minWidth: 0,
                          }}
                        >
                          <Icon name={active ? "check" : "doc"} size={13} stroke={2} style={{ color: active ? "var(--acc)" : "var(--muted)", flex: "none" }} />
                          <span style={{ display: "flex", flexDirection: "column", minWidth: 0, flex: 1 }}>
                            <span className="trunc" style={{ fontSize: 12, fontWeight: 500 }}>{art.title || art.name}</span>
                            <span className="mono trunc" style={{ fontSize: 10, color: "var(--muted)" }}>
                              {art.project_id === "general" ? L("General", "General") : art.project_id} · {art.type || "doc"}
                            </span>
                          </span>
                        </button>
                      );
                    })
                  )}
                </div>
              </div>
            )}
          </div>

          <span
            className="mono"
            style={{
              fontSize: 10.5,
              color: "var(--muted)",
              marginLeft: "auto",
              whiteSpace: "nowrap",
            }}
          >
            {L("⌘↵ para enviar", "⌘↵ to send")}
          </span>
          {editingId !== null && (
            <button type="button" className="hv" onClick={cancelEdit} disabled={!!messageBusy} style={{ padding: "5px 10px", borderRadius: 6, fontSize: 12 }}>
              {L("Cancelar", "Cancel")}
            </button>
          )}
          <Btn
            primary
            type="button"
            onClick={send}
            disabled={(!text.trim() && attachments.length === 0) || !!messageBusy}
            loading={busy || (editingId !== null && messageBusy === `edit:${editingId}`)}
            style={{ padding: "5px 12px", borderRadius: 6, fontSize: 12 }}
          >
            {effectiveSubmit}
          </Btn>
        </div>
      </div>
    </div>
  );

  return (
    <div
      className="liquid-glass liquid-glass--flat"
      style={
        fill
          ? {
              flex: 1,
              minHeight: 0,
              height: "100%",
              display: "flex",
              flexDirection: "column",
              boxSizing: "border-box",
            }
          : { display: "flex", flexDirection: "column", gap: 12 }
      }
    >
      {thread}
      {composer}
    </div>
  );
}
