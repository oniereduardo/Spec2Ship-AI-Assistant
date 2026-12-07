import { useMemo, useState } from 'react'
import { useT } from '@/core/i18n'
import Icon from '@/shared/components/Icons'

// Port del componente «Renderizador Markdown» del lienzo de diseño. Sin HTML crudo: todo son nodos React.
const CALL = {
  NOTE: ['Nota', 'Note', '#4C8DFF', 'M12 16v-4M12 8h.01'],
  TIP: ['Consejo', 'Tip', '#2FB67C', 'M9 12l2 2 4-4'],
  IMPORTANT: ['Importante', 'Important', '#A371F7', 'M12 7v6M12 16h.01'],
  WARNING: ['Advertencia', 'Warning', '#D29922', 'M12 7v6M12 16h.01'],
  CAUTION: ['Precaución', 'Caution', '#F05252', 'M9 9l6 6M15 9l-6 6'],
}
const KW = /^(const|let|var|final|class|extends|return|if|else|for|while|import|from|export|async|await|function|void|new|throw|try|catch|func|package|type|interface|def|true|false|null|nil|this|static|late|required|override|switch|case|break|default|in|of|super|on|go|defer|struct|range|name|scope|category)$/
const CODE_STYLE = { fontFamily: "'JetBrains Mono', monospace", fontSize: '.85em', padding: '1px 6px', borderRadius: 4, background: 'var(--elev)', border: '1px solid var(--line)' }

function alpha(hex, a) { const n = parseInt(hex.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})` }

function safeDecode(seg) {
  try { return decodeURIComponent(seg) } catch { return seg }
}

function resolveMediaSrc(rawSrc, projectId, resolveImage) {
  const clean = String(rawSrc || '').trim().replace(/\s+["'].*$/, '')
  if (!clean) return ''
  if (typeof resolveImage === 'function') return resolveImage(clean)
  if (/^(https?:|data:|blob:|\/)/.test(clean)) return clean
  if (projectId) {
    const rel = clean.replace(/^\.?\//, '').replace(/^media\//, '')
    const encoded = rel.split('/').filter(Boolean).map((s) => encodeURIComponent(safeDecode(s))).join('/')
    return `/api/artifacts/${encodeURIComponent(projectId)}/media/${encoded}`
  }
  return clean
}

function inl(text) {
  const out = []
  String(text).split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*\s][^*]*\*|(?<![\w])_[^_\s][^_]*_(?![\w])|!\[[^\]]*\]\([^)]+\)|\[[^\]]+\]\([^)]+\))/).forEach((p) => {
    if (!p) return
    if (p[0] === '`' && p.length > 1 && p.endsWith('`')) out.push({ k: 'code', t: p.slice(1, -1) })
    else if (p.startsWith('**') && p.endsWith('**') && p.length > 4) out.push({ k: 'bold', t: p.slice(2, -2) })
    else if (/^(\*[^*].*\*|_[^_].*_)$/.test(p) && p.length > 2) out.push({ k: 'em', t: p.slice(1, -1) })
    else if (/^!\[[^\]]*\]\([^)]+\)$/.test(p)) { const m = p.match(/^!\[([^\]]*)\]\(([^)]+)\)$/); out.push({ k: 'img', alt: m[1], src: m[2] }) }
    else if (/^\[[^\]]+\]\([^)]+\)$/.test(p)) { const m = p.match(/^\[([^\]]+)\]\(([^)]+)\)$/); out.push({ k: 'link', t: m[1], href: m[2] }) }
    else out.push({ k: 'text', t: p.replace(/ {2}$/gm, '') })
  })
  return out
}
const plain = (text) => String(text).replace(/`|\*\*/g, '')

function hl(line, lang) {
  const C = 'var(--hl-c)', K = 'var(--hl-k)', S = 'var(--hl-s)', N = 'var(--hl-n)', F = 'var(--hl-f)'
  const hashC = /^(bash|sh|yaml|yml|py|python|toml|shell|zsh)$/.test(lang)
  const re = hashC
    ? /(#.*$)|("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][\w-]*)/g
    : /(\/\/.*$)|("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`]*`)|(\b\d+(?:\.\d+)?\b)|(@?[A-Za-z_]\w*)/g
  const out = []
  let last = 0
  let m
  while ((m = re.exec(line))) {
    if (m.index > last) out.push({ t: line.slice(last, m.index), c: 'inherit' })
    if (m[1]) out.push({ t: m[1], c: C })
    else if (m[2]) out.push({ t: m[2], c: lang === 'json' && /^\s*:/.test(line.slice(re.lastIndex)) ? F : S })
    else if (m[3]) out.push({ t: m[3], c: N })
    else {
      const w = m[4]
      const next = line.slice(re.lastIndex)
      let c = 'inherit'
      if (KW.test(w) || w[0] === '@') c = K
      else if (/^\s*\(/.test(next)) c = F
      else if (/^[A-Z]/.test(w)) c = N
      out.push({ t: w, c })
    }
    last = re.lastIndex
  }
  if (last < line.length) out.push({ t: line.slice(last), c: 'inherit' })
  if (!out.length) out.push({ t: ' ', c: 'inherit' })
  return out
}

function parse(src) {
  const lines = String(src).replace(/\r/g, '').split('\n')
  const out = []
  let i = 0
  const special = (l) => /^(#{1,6}\s|>|\||\s*```|\s*~~~|\s*[-*]\s+|\s*\d+\.\s+|---+\s*$|\s*!\[[^\]]*\]\([^)]+\)\s*$)/.test(l)
  while (i < lines.length) {
    const l = lines[i]
    if (/^\s*$/.test(l)) { i++; continue }
    let m = l.match(/^(\s*)(```|~~~)\s*(\S*)/)
    if (m) {
      // Bloques con sangría (dentro de listas): se quita la sangría del fence a cada línea.
      const pad = m[1].length, fence = m[2], lang = m[3] || 'text', body = []
      i++
      while (i < lines.length && !lines[i].trimStart().startsWith(fence)) body.push(lines[i++].replace(new RegExp(`^ {0,${pad}}`), ''))
      i++
      out.push({ type: 'code', lang, text: body.join('\n'), lines: body.map((x) => hl(x, lang)) })
      continue
    }
    m = l.match(/^(#{1,6})\s+(.*)/)
    if (m) { out.push({ type: 'h' + Math.min(3, m[1].length), segs: inl(m[2]), plain: plain(m[2]) }); i++; continue }
    if (/^---+\s*$/.test(l)) { out.push({ type: 'hr' }); i++; continue }
    if (l[0] === '>') {
      const body = []
      while (i < lines.length && lines[i][0] === '>') body.push(lines[i++].replace(/^>\s?/, ''))
      const cm = body[0].match(/^\[!(\w+)\]\s*(.*)/)
      const kind = cm && CALL[cm[1].toUpperCase()] ? cm[1].toUpperCase() : 'NOTE'
      const text = (cm ? [cm[2]].concat(body.slice(1)) : body).filter(Boolean).join(' ')
      const meta = CALL[kind]
      out.push({ type: 'callout', titleEs: cm ? meta[0] : 'Cita', titleEn: cm ? meta[1] : 'Quote', color: cm ? meta[2] : 'var(--muted)', bg: cm ? alpha(meta[2], 0.09) : 'var(--elev)', iconPath: meta[3], segs: inl(text) })
      continue
    }
    if (/^\s*\|/.test(l)) {
      const rows = []
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++])
      const cells = (r) => r.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map((c) => c.replace(/\\\|/g, '|').trim())
      const head = cells(rows[0]).map(plain)
      const body = rows.slice(/^\s*\|?\s*:?-/.test(rows[1] || '') ? 2 : 1).map((r) => cells(r).map(inl))
      out.push({ type: 'table', head, rows: body })
      continue
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
      const items = []
      while (i < lines.length && (/^\s*([-*]|\d+\.)\s+/.test(lines[i]))) {
        const x = lines[i++]
        const indent = (x.match(/^\s*/)[0].length >= 2)
        const ck = x.match(/^\s*[-*]\s+\[( |x|X|-)\]\s+(.*)/)
        const ol = x.match(/^\s*(\d+)\.\s+(.*)/)
        if (ck) items.push({ check: true, on: ck[1] === 'x' || ck[1] === 'X', indent, segs: inl(ck[2]) })
        else if (ol) items.push({ marker: ol[1] + '.', indent, segs: inl(ol[2]) })
        else items.push({ marker: '•', indent, segs: inl(x.replace(/^\s*[-*]\s+/, '')) })
      }
      out.push({ type: 'list', items })
      continue
    }
    m = l.match(/^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$/)
    if (m) { out.push({ type: 'img', alt: m[1].trim(), src: m[2].trim() }); i++; continue }
    const para = []
    while (i < lines.length && !/^\s*$/.test(lines[i]) && (para.length === 0 || !special(lines[i]))) para.push(lines[i++])
    out.push({ type: 'p', segs: inl(para.join('\n')) })
  }
  return out
}

function Segs({ segs, resolveSrc }) {
  return segs.map((g, i) => {
    if (g.k === 'code') return <code key={i} style={CODE_STYLE}>{g.t}</code>
    if (g.k === 'bold') return <strong key={i} style={{ fontWeight: 600 }}>{g.t}</strong>
    if (g.k === 'em') return <em key={i}>{g.t}</em>
    if (g.k === 'img') {
      const url = resolveSrc ? resolveSrc(g.src) : g.src
      return <img key={i} src={url} alt={g.alt || ''} loading="lazy" style={{ maxWidth: '100%', maxHeight: 260, height: 'auto', borderRadius: 6, border: '1px solid rgba(128,128,128,.24)', display: 'block', margin: '4px 0' }} />
    }
    if (g.k === 'link') return /^https?:/.test(g.href) ? <a key={i} href={g.href} target="_blank" rel="noreferrer">{g.t}</a> : <span key={i} style={{ textDecoration: 'underline dotted' }} title={g.href}>{g.t}</span>
    return <span key={i}>{g.t}</span>
  })
}

export default function Markdown({ source, onCopy, projectId, resolveImage }) {
  const { en } = useT()
  const blocks = useMemo(() => parse(source || ''), [source])
  const [copied, setCopied] = useState(-1)
  const resolveSrc = (s) => resolveMediaSrc(s, projectId, resolveImage)
  const copy = (i, text) => {
    try { navigator.clipboard.writeText(text) } catch { /* sin portapapeles */ }
    setCopied(i)
    setTimeout(() => setCopied(-1), 1400)
    onCopy?.()
  }
  return (
    <div style={{ fontSize: 14, lineHeight: 1.7, minWidth: 0, overflowWrap: 'anywhere' }}>
      {blocks.map((b, i) => {
        switch (b.type) {
          case 'h1': return <h1 key={i} style={{ margin: '0 0 14px', fontSize: 23, lineHeight: 1.3, fontWeight: 600, letterSpacing: '-.015em' }}><Segs segs={b.segs} resolveSrc={resolveSrc} /></h1>
          case 'h2': return <h2 key={i} style={{ margin: '28px 0 12px', paddingBottom: 7, borderBottom: '1px solid var(--line)', fontSize: 16.5, fontWeight: 600, letterSpacing: '-.01em' }}><Segs segs={b.segs} resolveSrc={resolveSrc} /></h2>
          case 'h3': return <h3 key={i} style={{ margin: '20px 0 8px', fontSize: 14.5, fontWeight: 600 }}>{b.plain}</h3>
          case 'hr': return <hr key={i} style={{ border: 0, borderTop: '1px solid var(--line)', margin: '22px 0' }} />
          case 'p': return <p key={i} style={{ margin: '0 0 12px', whiteSpace: 'pre-line' }}><Segs segs={b.segs} resolveSrc={resolveSrc} /></p>
          case 'img': {
            const url = resolveSrc(b.src)
            return (
              <figure key={i} style={{ margin: '12px 0 18px', border: '1px solid rgba(128,128,128,.24)', borderRadius: 8, overflow: 'hidden', background: 'rgba(128,128,128,.05)' }}>
                <a href={url} target="_blank" rel="noreferrer" style={{ display: 'block' }}>
                  <img src={url} alt={b.alt || ''} loading="lazy" style={{ display: 'block', maxWidth: '100%', height: 'auto', margin: '0 auto' }} />
                </a>
                {b.alt && <figcaption className="mono" style={{ padding: '6px 10px', fontSize: 11, color: '#6A717E', borderTop: '1px solid rgba(128,128,128,.18)' }}>{b.alt}</figcaption>}
              </figure>
            )
          }
          case 'list': return (
            <div key={i} role="list" style={{ margin: '0 0 14px', display: 'flex', flexDirection: 'column', gap: 4 }}>
              {b.items.map((it, j) => (
                <div key={j} role="listitem" style={{ display: 'flex', gap: 10, alignItems: 'baseline', paddingLeft: it.indent ? 24 : 0 }}>
                  {it.check ? (
                    <span aria-hidden="true" style={{ flex: 'none', width: 15, height: 15, borderRadius: 4, display: 'grid', placeItems: 'center', transform: 'translateY(2px)', border: `1.5px solid ${it.on ? 'var(--acc)' : 'var(--subtle)'}`, background: it.on ? 'var(--acc)' : 'transparent', color: 'var(--accfg)' }}>
                      <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="4" style={{ opacity: it.on ? 1 : 0 }}><path d="M5 12l5 5 9-10" /></svg>
                    </span>
                  ) : <span className="mono" style={{ flex: 'none', minWidth: 16, fontSize: 12, color: 'var(--muted)', textAlign: 'right' }}>{it.marker}</span>}
                  <span style={{ color: it.check && it.on ? 'var(--muted)' : 'inherit' }}><Segs segs={it.segs} resolveSrc={resolveSrc} /></span>
                </div>
              ))}
            </div>
          )
          case 'callout': return (
            <div key={i} role="note" style={{ margin: '14px 0 16px', padding: '10px 14px', borderLeft: `3px solid ${b.color}`, background: b.bg, borderRadius: '0 8px 8px 0' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, fontWeight: 600, letterSpacing: '.06em', textTransform: 'uppercase', color: b.color, marginBottom: 3 }}>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d={b.iconPath} /></svg>{en ? b.titleEn : b.titleEs}
              </div>
              <div><Segs segs={b.segs} resolveSrc={resolveSrc} /></div>
            </div>
          )
          case 'table': return (
            <div key={i} style={{ margin: '6px 0 18px', overflowX: 'auto', overscrollBehaviorY: 'auto', border: '1px solid var(--line)', borderRadius: 9 }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead><tr>{b.head.map((c, j) => <th key={j} style={{ textAlign: 'left', padding: '8px 12px', fontWeight: 500, fontSize: 12, color: 'var(--muted)', background: 'var(--elev)', borderBottom: '1px solid var(--line)', whiteSpace: 'nowrap', overflowWrap: 'normal' }}>{c}</th>)}</tr></thead>
                <tbody>{b.rows.map((r, ri) => <tr key={ri}>{r.map((c, ci) => <td key={ci} style={{ padding: '8px 12px', borderTop: ri ? '1px solid var(--line)' : 0, verticalAlign: 'top', overflowWrap: 'break-word', wordBreak: 'normal', minWidth: 56 }}><Segs segs={c} resolveSrc={resolveSrc} /></td>)}</tr>)}</tbody>
              </table>
            </div>
          )
          case 'code': return (
            <div key={i} style={{ margin: '6px 0 18px', border: '1px solid var(--line)', borderRadius: 9, overflow: 'hidden', background: 'var(--card)' }}>
              <div style={{ display: 'flex', alignItems: 'center', padding: '5px 8px 5px 12px', borderBottom: '1px solid var(--line)', background: 'var(--elev)' }}>
                <span className="mono" style={{ fontSize: 11, color: 'var(--muted)', flex: 1 }}>{b.lang}</span>
                <button onClick={() => copy(i, b.text)} aria-label={en ? 'Copy code' : 'Copiar código'} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '3px 8px', borderRadius: 5, border: '1px solid var(--line)', background: 'var(--card)', color: copied === i ? '#2FB67C' : 'var(--fg)', fontSize: 11.5 }}>
                  <Icon name={copied === i ? 'check' : 'copy'} size={12} stroke={2} />{copied === i ? (en ? 'Copied' : 'Copiado') : (en ? 'Copy' : 'Copiar')}
                </button>
              </div>
              <pre className="mono" style={{ margin: 0, padding: '12px 14px', overflowX: 'auto', overscrollBehaviorY: 'auto', fontSize: 12.5, lineHeight: 1.65 }}>
                {b.lines.map((ln, li) => <div key={li} style={{ minHeight: '1.65em' }}>{ln.map((tk, ti) => <span key={ti} style={{ color: tk.c }}>{tk.t}</span>)}</div>)}
              </pre>
            </div>
          )
          default: return null
        }
      })}
    </div>
  )
}
