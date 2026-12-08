// S2S-112: piezas del chat al estilo WhatsApp/Telegram: separador por día, separador de «Mensajes no leídos», checks de
// enviado/leído y menú del mensaje (editar, eliminar).
import { useEffect, useRef, useState } from "react";
import Icon from "@/shared/components/Icons";

const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** Clave del día local de un mensaje, para agruparlos. */
export function dayKey(iso) {
  const d = new Date(iso);
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

/** «Hoy», «Ayer», el día de la semana si es de esta semana, o la fecha («8 de diciembre», con año si no es este). */
export function dayLabel(iso, lang = "es", now = new Date()) {
  const en = lang === "en";
  const d = new Date(iso);
  const days = Math.round((startOfDay(now) - startOfDay(d)) / 86400000);
  if (days === 0) return en ? "Today" : "Hoy";
  if (days === 1) return en ? "Yesterday" : "Ayer";
  const loc = en ? "en" : "es";
  const txt = days > 1 && days < 7
    ? d.toLocaleDateString(loc, { weekday: "long" })
    : d.toLocaleDateString(loc, {
        day: "numeric",
        month: "long",
        ...(d.getFullYear() !== now.getFullYear() ? { year: "numeric" } : {}),
      });
  return txt.charAt(0).toUpperCase() + txt.slice(1);
}

export function DateSeparator({ label }) {
  return (
    <div role="separator" aria-label={label} style={{ display: "flex", justifyContent: "center", margin: "6px 0 2px", position: "sticky", top: 0, zIndex: 2 }}>
      <span style={{ fontSize: 11, padding: "3px 10px", borderRadius: 8, background: "var(--card)", border: "1px solid var(--line)", color: "var(--muted)", boxShadow: "0 1px 2px rgba(0,0,0,.12)" }}>
        {label}
      </span>
    </div>
  );
}

export function UnreadDivider({ label }) {
  return (
    <div role="separator" aria-label={label} style={{ display: "flex", alignItems: "center", gap: 10, margin: "4px 0", color: "#4C8DFF", fontSize: 11.5, fontWeight: 600 }}>
      <span style={{ flex: 1, borderTop: "1px dashed rgba(76,141,255,.6)" }} />
      <span style={{ whiteSpace: "nowrap" }}>{label}</span>
      <span style={{ flex: 1, borderTop: "1px dashed rgba(76,141,255,.6)" }} />
    </div>
  );
}

/** ✓ enviado (gris) · ✓✓ leído (azul). */
export function ReadTicks({ read, title }) {
  const c = read ? "#53BDEB" : "var(--muted)";
  return (
    <span role="img" aria-label={title} title={title} style={{ display: "inline-flex", color: c, flex: "none", lineHeight: 0 }}>
      <svg width={read ? 19 : 13} height="12" viewBox={read ? "0 0 19 12" : "0 0 13 12"} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M1.5 6.5l3 3 7-7.5" />
        {read && <path d="M7 8.5l1 1 8.5-7.5" />}
      </svg>
    </span>
  );
}

/** Menú del mensaje (chevron en la esquina superior derecha del globo). `items`: [{ label, icon, onClick, danger, disabled }]. */
export function MessageMenu({ items, label }) {
  const [open, setOpen] = useState(false);
  const [up, setUp] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  const toggle = () => {
    if (!open) {
      // abre hacia arriba si no hay sitio debajo dentro del área de mensajes
      const box = ref.current?.closest("[data-chat-list]")?.getBoundingClientRect();
      const btn = ref.current?.getBoundingClientRect();
      setUp(!!box && !!btn && box.bottom - btn.bottom < 40 + 34 * items.length);
    }
    setOpen(!open);
  };
  return (
    <span ref={ref} style={{ position: "absolute", top: 3, right: 3, zIndex: open ? 6 : 1 }}>
      <button
        type="button"
        className="chat-msg-menu hv"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={toggle}
        style={{ width: 20, height: 20, padding: 0, borderRadius: 5, display: "grid", placeItems: "center", color: "var(--muted)", background: "var(--card)" }}
      >
        <Icon name="chevron" size={13} stroke={2.2} />
      </button>
      {open && (
        <div
          role="menu"
          style={{
            position: "absolute",
            right: 0,
            ...(up ? { bottom: "calc(100% + 4px)" } : { top: "calc(100% + 4px)" }),
            minWidth: 150,
            padding: 4,
            borderRadius: 8,
            background: "var(--card)",
            border: "1px solid var(--line)",
            boxShadow: "0 8px 24px rgba(0,0,0,.28)",
            display: "flex",
            flexDirection: "column",
          }}
        >
          {items.map((it) => (
            <button
              key={it.label}
              type="button"
              role="menuitem"
              className="hv"
              disabled={it.disabled}
              onClick={() => { setOpen(false); it.onClick(); }}
              style={{ display: "flex", alignItems: "center", gap: 9, padding: "7px 10px", borderRadius: 6, fontSize: 12.5, textAlign: "left", color: it.danger ? "#F05252" : "var(--fg)", whiteSpace: "nowrap" }}
            >
              <Icon name={it.icon} size={13} stroke={2} />
              {it.label}
            </button>
          ))}
        </div>
      )}
    </span>
  );
}
