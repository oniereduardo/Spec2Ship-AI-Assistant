import { useId } from "react";

/* Marca de Spec2Ship Project Assistant (lámina «Marca · logotipo e isotipo» v2 del prototipo).
   Isotipo: un agente, un robot en el centro de una red neuronal cuyas conexiones salen como sinapsis hacia otros
   nodos. Degradado #9393F8 → #5656D3, esquinas r = 8/32. Desde 24 px el isotipo completo; a 20 px o menos, la
   versión simple (cabeza y antena), porque las sinapsis se funden. En la interfaz el «2» usa el acento (--acc). */

export function Isotype({ size = 26, title, simple }) {
  const id = `s2s-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const g = `url(#${id})`;
  const small = simple ?? size <= 20;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      style={{ flex: "none", display: "block" }}
    >
      <defs>
        <linearGradient
          id={id}
          x1="4"
          y1="2"
          x2="28"
          y2="30"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0" stopColor="#9393F8" />
          <stop offset="1" stopColor="#5656D3" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill={g} />
      {small ? (
        <>
          <path
            d="M16 9V6"
            stroke="#fff"
            strokeWidth="2"
            strokeLinecap="round"
          />
          <circle cx="16" cy="5.4" r="2.1" fill="#fff" />
          <rect x="6.5" y="9.4" width="19" height="17" rx="5" fill="#fff" />
          <rect x="11" y="15.2" width="3.2" height="5.2" rx="1.6" fill={g} />
          <rect x="17.8" y="15.2" width="3.2" height="5.2" rx="1.6" fill={g} />
        </>
      ) : (
        <>
          <path
            d="M7.4 18.2L4.6 13.2M7.4 18.2L4.6 23.2M24.6 18.2L27.4 13.2M24.6 18.2L27.4 23.2M16 9.6V6.4"
            stroke="#fff"
            strokeWidth="1.4"
            strokeLinecap="round"
            opacity=".85"
          />
          <circle cx="4.6" cy="13.2" r="1.5" fill="#fff" />
          <circle cx="4.6" cy="23.2" r="1.5" fill="#fff" />
          <circle cx="27.4" cy="13.2" r="1.5" fill="#fff" />
          <circle cx="27.4" cy="23.2" r="1.5" fill="#fff" />
          <circle cx="16" cy="5.6" r="1.8" fill="#fff" />
          <rect x="8.6" y="10" width="14.8" height="16" rx="4.4" fill="#fff" />
          <rect x="12" y="15.2" width="2.5" height="4.2" rx="1.25" fill={g} />
          <rect x="17.5" y="15.2" width="2.5" height="4.2" rx="1.25" fill={g} />
          <circle cx="7.4" cy="18.2" r="1.9" fill="#fff" />
          <circle cx="24.6" cy="18.2" r="1.9" fill="#fff" />
        </>
      )}
    </svg>
  );
}

/** Logotipo: isotipo + «Spec2Ship» (Inter SemiBold −1,5 %) sobre «Project Assistant» (Inter Medium +2 %). */
export function Logo({ size = 26 }) {
  const name = Math.round(size * 0.56 * 2) / 2; // 26 px → 14,5 px, como en la lámina
  return (
    <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <Isotype size={size} />
      <span
        style={{ display: "flex", flexDirection: "column", lineHeight: 1.12 }}
      >
        <span
          style={{
            fontWeight: 600,
            fontSize: name,
            letterSpacing: "-.015em",
            color: "var(--fg)",
          }}
        >
          Spec<span style={{ color: "var(--acc)" }}>2</span>Ship
        </span>
        <span
          style={{
            fontSize: 11,
            fontWeight: 500,
            letterSpacing: ".02em",
            color: "var(--muted)",
          }}
        >
          Project Assistant
        </span>
      </span>
    </span>
  );
}
