#!/usr/bin/env python3
"""Cabecera ANSI de los scripts de instalación y arranque: isotipo + «S2S Project Assistant».

Fuente única del dibujo. Los scripts (install.sh, start.sh, scripts/install-windows.ps1, start.ps1) llevan una copia
de los datos entre las marcas «>>> s2s-banner» y «<<< s2s-banner»; su propio código los pinta centrados.

  python3 scripts/brand/terminal_banner.py --write     # regenera los datos en los cuatro scripts
  python3 scripts/brand/terminal_banner.py --check     # falla si algún script no coincide (lo usa la suite)
  python3 scripts/brand/terminal_banner.py --preview   # pinta la cabecera en esta terminal
  python3 scripts/brand/terminal_banner.py --png out.png   # vista previa en imagen (requiere Pillow)

Colores de marca (docs/brand/README.md): degradado #9393F8 → #5656D3; el «2» en el acento.
Cada celda de terminal son dos píxeles verticales («▀» con color de texto arriba y de fondo abajo).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Isotipo 24×24 dibujado a partir de docs/brand/spec2ship-isotipo.svg (escala 0,75).
# «.» transparente · «g» fondo con degradado · «e» ojos (degradado) · «W» blanco · «L» sinapsis (blanco al 85 %)
ICON = [
    "...gggggggggggggggggg...",
    "..gggggggggggggggggggg..",
    ".ggggggggggWWgggggggggg.",
    "ggggggggggWWWWgggggggggg",
    "gggggggggggWWggggggggggg",
    "gggggggggggLLggggggggggg",
    "gggggggggggLLggggggggggg",
    "gggggggWWWWWWWWWWggggggg",
    "ggggggWWWWWWWWWWWWgggggg",
    "ggWWggWWWWWWWWWWWWggWWgg",
    "ggWWggWWWWWWWWWWWWggWWgg",
    "ggggLgWWWeeWWeeWWWgLgggg",
    "ggggWWWWWeeWWeeWWWWWgggg",
    "ggggWWWWWeeWWeeWWWWWgggg",
    "ggggWWWWWeeWWeeWWWWWgggg",
    "ggggLgWWWWWWWWWWWWgLgggg",
    "ggWWggWWWWWWWWWWWWggWWgg",
    "ggWWggWWWWWWWWWWWWggWWgg",
    "gggggggWWWWWWWWWWggggggg",
    "gggggggggggggggggggggggg",
    "gggggggggggggggggggggggg",
    ".gggggggggggggggggggggg.",
    "..gggggggggggggggggggg..",
    "...gggggggggggggggggg...",
]

# «S2S» 8×14 px con trazo de 2 px. «#» = color de texto de la terminal (se adapta a fondo claro u oscuro).
GLYPHS = {
    "S": [
        ".######.", "########", "##....##", "##......", "##......", "##......", "#######.",
        ".#######", "......##", "......##", "......##", "##....##", "########", ".######.",
    ],
    "2": [
        ".######.", "########", "##....##", "......##", "......##", "......##", ".#######",
        "#######.", "##......", "##......", "##......", "##......", "########", "########",
    ],
}
SUBTITLE = "P R O J E C T   A S S I S T A N T"

GRAD_START, GRAD_END = (0x93, 0x93, 0xF8), (0x56, 0x56, 0xD3)
WHITE, SYNAPSE = (0xFF, 0xFF, 0xFF), (0xE4, 0xE4, 0xFA)
GRAD_STEPS = 8  # tonos del degradado (letras a…h)
GAP = 4         # columnas entre el isotipo y el nombre
TEXT_TOP = 2    # fila (de 12) donde empieza «S2S»


def _lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _xterm256(rgb):
    """Índice xterm-256 más cercano (cubo 6×6×6 o escala de grises)."""
    levels = [0, 95, 135, 175, 215, 255]
    def near(v):
        return min(range(6), key=lambda i: abs(levels[i] - v))
    r, g, b = (near(c) for c in rgb)
    cube = (levels[r], levels[g], levels[b])
    gray_i = min(range(24), key=lambda i: abs(8 + 10 * i - sum(rgb) / 3))
    gray = (8 + 10 * gray_i,) * 3
    dist = lambda c: sum((x - y) ** 2 for x, y in zip(c, rgb))  # noqa: E731
    return 232 + gray_i if dist(gray) < dist(cube) else 16 + 36 * r + 6 * g + b


def palette() -> dict[str, tuple[tuple[int, int, int], int]]:
    pal = {}
    for i in range(GRAD_STEPS):
        rgb = _lerp(GRAD_START, GRAD_END, i / (GRAD_STEPS - 1))
        pal["abcdefgh"[i]] = (rgb, _xterm256(rgb))
    pal["W"] = (WHITE, 231)
    pal["L"] = (SYNAPSE, _xterm256(SYNAPSE))
    return pal


def _grad_key(x: int, y: int, size: int) -> str:
    t = (x + y) / (2 * (size - 1))  # diagonal, como el linearGradient del SVG
    return "abcdefgh"[min(GRAD_STEPS - 1, int(t * GRAD_STEPS))]


def _pixels() -> list[list[str | None]]:
    """Lienzo de píxeles: None transparente, «#» color de texto, o una clave de la paleta."""
    size = len(ICON)
    text_w = sum(len(GLYPHS[c][0]) for c in "S2S") + 2 * 2
    width = size + GAP + max(text_w, len(SUBTITLE))
    canvas: list[list[str | None]] = [[None] * width for _ in range(size)]
    for y, row in enumerate(ICON):
        for x, ch in enumerate(row):
            if ch in "ge":
                canvas[y][x] = _grad_key(x, y, size)
            elif ch in "WL":
                canvas[y][x] = ch
    x0 = size + GAP
    for i, letter in enumerate("S2S"):
        glyph = GLYPHS[letter]
        for gy, grow in enumerate(glyph):
            for gx, ch in enumerate(grow):
                if ch == "#":
                    # El «2» lleva el acento (degradado de marca); las «S», el color de texto de la terminal
                    canvas[TEXT_TOP * 2 + gy][x0 + gx] = _grad_key(gx, gy, len(glyph)) if letter == "2" else "#"
        x0 += len(glyph[0]) + 2
    return canvas


def cells() -> list[str]:
    """Filas codificadas: 3 caracteres por celda (glifo, color de texto, color de fondo).

    Glifo: «0» espacio, «1» ▀, «2» ▄, «3» █ o una letra literal. Colores: «-» el de la terminal o una clave de la paleta.
    """
    px = _pixels()
    rows = []
    sub_row = TEXT_TOP + len(GLYPHS["S"]) // 2 + 1
    for r in range(len(px) // 2):
        top, bot = px[2 * r], px[2 * r + 1]
        out = []
        for x in range(len(top)):
            t, b = top[x], bot[x]
            if r == sub_row and x >= len(ICON) + GAP and x - len(ICON) - GAP < len(SUBTITLE):
                ch = SUBTITLE[x - len(ICON) - GAP]
                key = "abcdefgh"[min(GRAD_STEPS - 1, (x - len(ICON) - GAP) * GRAD_STEPS // len(SUBTITLE))]
                out.append(("0" if ch == " " else ch) + key + "-")
            elif t is None and b is None:
                out.append("0--")
            elif t == b:
                out.append("3" + ("-" if t == "#" else t) + "-")
            elif b is None:
                out.append("1" + ("-" if t == "#" else t) + "-")
            elif t is None:
                out.append("2" + ("-" if b == "#" else b) + "-")
            else:
                out.append("1" + t + b)
        rows.append("".join(out))
    # Recorta celdas vacías al final de cada fila
    return [re.sub(r"(0--)+$", "", row) for row in rows]


GLYPH_CHARS = {"0": " ", "1": "▀", "2": "▄", "3": "█"}


def render(mode: str = "truecolor") -> list[str]:
    """Referencia en Python de lo que pintan los scripts (sin el centrado)."""
    pal = palette()
    def code(key, bg):
        if key == "-":
            return "49" if bg else "39"
        rgb, idx = pal[key]
        if mode == "truecolor":
            return ("48;2;" if bg else "38;2;") + ";".join(map(str, rgb))
        return ("48;5;" if bg else "38;5;") + str(idx)
    lines = []
    for row in cells():
        out, cur = ["\x1b[1m"], None
        for i in range(0, len(row), 3):
            g, fg, bg = row[i], row[i + 1], row[i + 2]
            if (fg, bg) != cur:
                out.append(f"\x1b[{code(fg, False)};{code(bg, True)}m")
                cur = (fg, bg)
            out.append(GLYPH_CHARS.get(g, g))
        out.append("\x1b[0m")
        lines.append("".join(out))
    return lines


def width() -> int:
    return max(len(r) for r in cells()) // 3


# ---------------------------------------------------------------------------------------------------------------
# Bloques de datos que se insertan en los scripts
# ---------------------------------------------------------------------------------------------------------------

BEGIN, END = ">>> s2s-banner", "<<< s2s-banner"
SH_RUNTIME = r'''
# Pinta la cabecera centrada. Solo en una terminal con color (no en logs, tuberías ni con NO_COLOR).
# ORCH_BANNER=truecolor|256|off fuerza el modo; COLUMNS fija el ancho (tests).
s2s_banner_sgr() {
  local f b
  if [ "$1" = "-" ]; then f=39; else
    s2s_banner_color "$1"
    if [ "$3" = truecolor ]; then f="38;2;$S2S_TC"; else f="38;5;$S2S_C256"; fi
  fi
  if [ "$2" = "-" ]; then b=49; else
    s2s_banner_color "$2"
    if [ "$3" = truecolor ]; then b="48;2;$S2S_TC"; else b="48;5;$S2S_C256"; fi
  fi
  S2S_SGR=$'\033'"[${f};${b}m"
}
s2s_banner() {
  local mode="${ORCH_BANNER:-}" cols pad row out cur g fg bg i n
  if [ -z "$mode" ]; then
    if [ ! -t 1 ] || [ -n "${NO_COLOR:-}" ] || [ "${TERM:-dumb}" = dumb ]; then return 0; fi
    case "${COLORTERM:-}" in truecolor|24bit) mode=truecolor ;; *) mode=256 ;; esac
  fi
  if [ "$mode" = off ]; then return 0; fi
  cols="${COLUMNS:-}"
  if [ -z "$cols" ]; then cols=$(tput cols 2>/dev/null || echo 80); fi
  pad=$(( (cols - S2S_BANNER_WIDTH) / 2 ))
  if [ "$pad" -lt 0 ]; then pad=0; fi
  printf '\n'
  for row in "${S2S_BANNER_ROWS[@]}"; do
    out=""; cur=""; n=${#row}; i=0
    while [ "$i" -lt "$n" ]; do
      g=${row:$i:1}; fg=${row:$((i + 1)):1}; bg=${row:$((i + 2)):1}
      if [ "$fg$bg" != "$cur" ]; then s2s_banner_sgr "$fg" "$bg" "$mode"; out="${out}${S2S_SGR}"; cur="$fg$bg"; fi
      # Llaves obligatorias: bash 3.2 lee los bytes de ▀ como parte del nombre si se escribe $out▀
      case "$g" in 0) out="${out} " ;; 1) out="${out}▀" ;; 2) out="${out}▄" ;; 3) out="${out}█" ;; *) out="${out}${g}" ;; esac
      i=$((i + 3))
    done
    printf '%*s\033[1m%s\033[0m\n' "$pad" '' "$out"
  done
  printf '\n'
}'''
PS_RUNTIME = r'''
# Pinta la cabecera centrada. Solo en una consola con secuencias ANSI (no en logs, redirecciones ni con NO_COLOR).
# ORCH_BANNER=truecolor|256|off fuerza el modo; COLUMNS fija el ancho (tests). Escribe con [Console]::Write para
# que las secuencias ANSI no acaben en el registro de Start-Transcript.
function Get-S2SBannerSgr([string]$Fg, [string]$Bg, [string]$Mode) {
  $parts = foreach ($pair in @(@($Fg, '38', '39'), @($Bg, '48', '49'))) {
    if ($pair[0] -eq '-') { $pair[2] }
    elseif ($Mode -eq 'truecolor') { "$($pair[1]);2;$($script:S2SBannerPalette[$pair[0]][0])" }
    else { "$($pair[1]);5;$($script:S2SBannerPalette[$pair[0]][1])" }
  }
  return "$([char]27)[$($parts -join ';')m"
}
function Show-S2SBanner {
  $mode = $env:ORCH_BANNER
  if (-not $mode) {
    $vt = $false
    try { $vt = [bool]$Host.UI.SupportsVirtualTerminal -and -not [Console]::IsOutputRedirected } catch { }
    if (-not $vt -or $env:NO_COLOR) { return }
    $win = [Environment]::OSVersion.Platform -eq 'Win32NT'
    $mode = if ($env:COLORTERM -in @('truecolor', '24bit') -or $env:WT_SESSION) { 'truecolor' }
            elseif ($win -and [Environment]::OSVersion.Version.Build -ge 15063) { 'truecolor' }
            else { '256' }
  }
  if ($mode -eq 'off') { return }
  $cols = 80
  if ($env:COLUMNS) { $cols = [int]$env:COLUMNS } else { try { $cols = $Host.UI.RawUI.WindowSize.Width } catch { } }
  $pad = ' ' * [Math]::Max(0, [int][Math]::Floor(($cols - $script:S2SBannerWidth) / 2))
  $glyphs = @{ '0' = ' '; '1' = [string][char]0x2580; '2' = [string][char]0x2584; '3' = [string][char]0x2588 }
  $e = [char]27
  $sb = New-Object System.Text.StringBuilder
  [void]$sb.Append("`n")
  foreach ($row in $script:S2SBannerRows) {
    [void]$sb.Append($pad).Append("$e[1m")
    $cur = ''
    for ($i = 0; $i -lt $row.Length; $i += 3) {
      $g = [string]$row[$i]; $fg = [string]$row[$i + 1]; $bg = [string]$row[$i + 2]
      if ("$fg$bg" -cne $cur) { [void]$sb.Append((Get-S2SBannerSgr $fg $bg $mode)); $cur = "$fg$bg" }
      if ($glyphs.ContainsKey($g)) { [void]$sb.Append($glyphs[$g]) } else { [void]$sb.Append($g) }
    }
    [void]$sb.Append("$e[0m`n")
  }
  [void]$sb.Append("`n")
  [Console]::Write($sb.ToString())
}'''
NOTE = "generado por scripts/brand/terminal_banner.py --write; no editar a mano"


def _sh_block() -> str:
    pal = palette()
    lines = [f"# {BEGIN} ({NOTE})", "S2S_BANNER_ROWS=("]
    lines += [f"  '{r}'" for r in cells()]
    lines += [")", f"S2S_BANNER_WIDTH={width()}", "s2s_banner_color() {", '  case "$1" in']
    for k, (rgb, idx) in pal.items():
        lines.append(f"    {k}) S2S_TC='{';'.join(map(str, rgb))}'; S2S_C256={idx} ;;")
    lines += ["  esac", "}"]
    return "\n".join(lines) + SH_RUNTIME + f"\n# {END}"


def _ps_block() -> str:
    pal = palette()
    lines = [f"# {BEGIN} ({NOTE})", "$script:S2SBannerRows = @("]
    lines += [f"  '{r}'" for r in cells()]
    lines += [")", f"$script:S2SBannerWidth = {width()}", "$script:S2SBannerPalette = @{"]
    for k, (rgb, idx) in pal.items():
        lines.append(f"  '{k}' = @('{';'.join(map(str, rgb))}', {idx})")
    lines += ["}"]
    return "\n".join(lines) + PS_RUNTIME + f"\n# {END}"


TARGETS = {
    "install.sh": _sh_block,
    "start.sh": _sh_block,
    "scripts/install-windows.ps1": _ps_block,
    "start.ps1": _ps_block,
}
_BLOCK_RE = re.compile(r"# " + re.escape(BEGIN) + r".*?# " + re.escape(END), re.S)


def _sync(write: bool) -> list[str]:
    stale = []
    for rel, make in TARGETS.items():
        path = ROOT / rel
        raw = path.read_bytes()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig").replace("\r\n", "\n")  # git en Windows puede convertir a CRLF
        if not _BLOCK_RE.search(text):
            stale.append(f"{rel}: faltan las marcas {BEGIN} / {END}")
            continue
        new = _BLOCK_RE.sub(lambda _m: make(), text, count=1)
        if new != text:
            stale.append(rel)
            if write:
                path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8"))
    return stale


def _png(out: str) -> None:
    from PIL import Image, ImageDraw  # noqa: PLC0415 - solo para la vista previa
    pal = palette()
    cw, ch, fg_default, bg_default = 10, 20, (230, 232, 236), (24, 26, 32)
    rows = cells()
    img = Image.new("RGB", ((width() + 4) * cw, (len(rows) + 2) * ch), bg_default)
    d = ImageDraw.Draw(img)
    color = lambda k, bg: (bg_default if bg else fg_default) if k == "-" else pal[k][0]  # noqa: E731
    for r, row in enumerate(rows):
        for c in range(0, len(row), 3):
            g, fg, bg = row[c], color(row[c + 1], False), color(row[c + 2], True)
            x, y = (2 + c // 3) * cw, (1 + r) * ch
            d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=bg)
            if g == "1":
                d.rectangle([x, y, x + cw - 1, y + ch // 2 - 1], fill=fg)
            elif g == "2":
                d.rectangle([x, y + ch // 2, x + cw - 1, y + ch - 1], fill=fg)
            elif g == "3":
                d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=fg)
            elif g != "0":
                d.text((x + 2, y + 4), g, fill=fg)
    img.save(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--mode", choices=("truecolor", "256"), default="truecolor")
    ap.add_argument("--png")
    a = ap.parse_args()
    if a.preview:
        print("\n".join(render(a.mode)))
    if a.png:
        _png(a.png)
    if a.write or a.check:
        stale = _sync(write=a.write)
        if a.check and stale:
            print("Cabecera desactualizada en: " + ", ".join(stale), file=sys.stderr)
            return 1
        if a.write:
            print("Actualizados: " + (", ".join(stale) or "ninguno (ya coincidían)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
