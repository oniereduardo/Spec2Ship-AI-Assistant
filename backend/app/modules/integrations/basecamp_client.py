"""Publicación del reporte en Basecamp 3 desde el propio backend (sin scripts externos ni llavero de macOS).

Recibe los mismos datos que preparaba el panel para el antiguo script:
  {"project_id": 42, "todoset_id": 1, "lista_id": 3 (opcional), "account_id": 5, "user_agent": "…" (opcional),
   "listas": [{"nombre": "…", "tareas": [{"titulo": "…", "horas": 16, "puntos": ["…"]}]}]}

- Sin `lista_id`, cada entrada de «listas» es una lista de tareas del todoset; con `lista_id`, un grupo dentro de esa lista.
- Vista previa (publish=False): solo lee; no crea nada.
- Idempotente: reutiliza la lista/grupo con el mismo nombre y omite los to-dos cuyo título ya existe (completados o no).
- Los to-dos se asignan al dueño del token, sin completar, con «Tiempo Plan: N días» (días de 8 h).
"""
import html
import json
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://launchpad.37signals.com/authorization/token"
API_BASE = "https://3.basecampapi.com"
# Basecamp exige un User-Agent con el nombre de la aplicación y un contacto: el del producto si no se configura otro.
DEFAULT_USER_AGENT = "Spec2Ship Project Assistant (https://github.com/oniereduardo/Spec2Ship-Project-Assistant)"
TIMEOUT = 30


class BasecampError(Exception):
    """Error que se puede mostrar al usuario tal cual."""


def dias(horas: float) -> str:
    d = horas / 8
    txt = f"{d:.3f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{txt} día" if d == 1 else f"{txt} días"


def descripcion(tarea: dict) -> str:
    items = "".join(f"<li>{html.escape(p)}</li>" for p in tarea.get("puntos", []))
    return f"<ul>{items}</ul><p>Tiempo Plan: {dias(tarea['horas'])}</p>"


def access_token(creds: dict, user_agent: str) -> str:
    data = urllib.parse.urlencode({"type": "refresh", "refresh_token": creds["refresh_token"],
                                   "client_id": creds["client_id"], "client_secret": creds["client_secret"]}).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode())["access_token"]
    except urllib.error.HTTPError as e:
        raise BasecampError("Basecamp rechazó las credenciales (renueva el refresh token en Ajustes › Integraciones)"
                            if e.code in (400, 401) else f"Basecamp respondió {e.code} al pedir el token")
    except (KeyError, ValueError):
        raise BasecampError("Respuesta inesperada de Basecamp al pedir el token")


class Client:
    def __init__(self, account_id: int, token: str, user_agent: str):
        self.api = f"{API_BASE}/{int(account_id)}"
        self.token, self.ua = token, user_agent

    def _req(self, method: str, url: str, body=None) -> tuple[object, str]:
        req = urllib.request.Request(url if url.startswith("http") else self.api + url, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {self.token}", "User-Agent": self.ua,
                                              "Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
                return (json.loads(raw) if raw else None), r.headers.get("Link", "") or ""
        except urllib.error.HTTPError as e:
            raise BasecampError({401: "El token de Basecamp no es válido o caducó",
                                 403: "La cuenta de Basecamp no tiene permiso para esta acción",
                                 404: "No se encontró el proyecto, la lista o la cuenta de Basecamp (revisa los ids)"}
                                .get(e.code, f"Basecamp respondió {e.code} en {method} {url}"))

    def get_all(self, url: str) -> list:
        """GET paginado (cabecera Link rel=next)."""
        out = []
        while url:
            data, link = self._req("GET", url)
            out += data or []
            url = None
            for part in link.split(","):
                if 'rel="next"' in part:
                    url = part[part.find("<") + 1:part.find(">")]
        return out

    def get(self, url: str):
        return self._req("GET", url)[0]

    def post(self, url: str, body: dict):
        return self._req("POST", url, body)[0]


def publish(data: dict, creds: dict, publicar: bool = False) -> str:
    """Vista previa o publicación. Devuelve el resumen en texto (mismo formato que el script anterior)."""
    if not data.get("account_id"):
        raise BasecampError("Falta el id de la cuenta de Basecamp: indícalo en Ajustes › Integraciones › Basecamp")
    if not all(creds.get(k) for k in ("client_id", "client_secret", "refresh_token")):
        raise BasecampError("Basecamp no está configurado: añade sus credenciales en Ajustes › Integraciones")
    ua = (data.get("user_agent") or "").strip() or DEFAULT_USER_AGENT
    bc = Client(data["account_id"], access_token(creds, ua), ua)
    p, ts, lid = data["project_id"], data["todoset_id"], data.get("lista_id")
    yo = bc.get("/my/profile.json")
    base = f"/buckets/{p}/todolists/{lid}/groups.json" if lid else f"/buckets/{p}/todosets/{ts}/todolists.json"
    tipo = "Grupo" if lid else "Lista"
    existentes = {(x.get("name") or "").strip(): x for x in bc.get_all(base)}
    lines = [("PUBLICANDO" if publicar else "VISTA PREVIA (no se escribe nada)") + f" — asignado a {yo.get('name')}", ""]
    for lista in data.get("listas", []):
        nombre = lista["nombre"].strip()
        actual = existentes.get(nombre)
        titulos: set[str] = set()
        if actual:
            for completed in ("false", "true"):
                titulos |= {(t.get("content") or "").strip() for t in
                            bc.get_all(f"/buckets/{p}/todolists/{actual['id']}/todos.json?completed={completed}")}
        total = sum(t["horas"] for t in lista["tareas"])
        lines.append(f"■ {tipo} «{nombre}» — {'ya existe' if actual else 'nueva'} — {dias(total)}")
        if publicar and not actual:
            actual = bc.post(base, {"name": nombre})
            existentes[nombre] = actual
        for t in lista["tareas"]:
            if t["titulo"].strip() in titulos:
                lines.append(f"  = {t['titulo']} (ya publicada, se omite)")
                continue
            lines.append(f"  + {t['titulo']} — Tiempo Plan: {dias(t['horas'])}")
            lines += [f"      · {x}" for x in t.get("puntos", [])]
            if publicar:
                bc.post(f"/buckets/{p}/todolists/{actual['id']}/todos.json",
                        {"content": t["titulo"], "description": descripcion(t), "assignee_ids": [yo["id"]]})
                titulos.add(t["titulo"].strip())
        if publicar and actual and actual.get("app_url"):
            lines.append(f"  → {actual['app_url']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
