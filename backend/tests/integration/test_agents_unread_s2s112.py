"""S2S-112: el contador «sin leer» de un agente cuenta lo que el agente te escribió y no has leído (no lo tuyo que el
agente aún no ha leído), y se puede marcar como leído mensaje a mensaje."""
from app.modules.tasks.repository import now, session

PANEL = {"X-Orchestrator-Client": "mission-control"}


def test_unread_for_user_counts_agent_messages_to_the_user(client):
    r = client.post("/api/agents/config", json={"name": "Chatty-112", "roles": ["developer"], "delivery": "manual"})
    assert r.status_code == 201, r.text
    try:
        with session() as conn:
            for i in range(2):
                conn.execute("INSERT INTO messages(sender,recipient,body,kind,created_at) VALUES(?,?,?,?,?)",
                             ("Chatty-112", "Usuario", f"pregunta {i}", "comment", now()))
        for i in range(3):
            assert client.post("/api/messages", json={"recipient": "Chatty-112", "body": f"orden {i}"}, headers=PANEL).status_code == 201
        a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "Chatty-112")
        assert (a["unread_for_user"], a["unread"]) == (2, 3)

        ids = [m["id"] for m in client.get("/api/messages", params={"agent": "Chatty-112"}).json()
               if m["sender"] == "Chatty-112"]
        r = client.post("/api/inbox/read", json={"reader": "Usuario", "ids": ids[:1]}, headers=PANEL)
        assert r.json()["marked"] == 1
        a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "Chatty-112")
        assert (a["unread_for_user"], a["unread"]) == (1, 3)
    finally:
        client.delete("/api/agents/config/Chatty-112")


def test_settings_expose_the_machine_utc_offset(client):
    """El panel agrupa el chat por días con el reloj de la máquina: el navegador puede tener otra zona horaria."""
    from datetime import datetime

    off = datetime.now().astimezone().utcoffset()
    body = client.get("/api/settings").json()
    assert body["utc_offset_min"] == int(off.total_seconds() // 60)


def test_old_unread_messages_reach_the_chat_and_reading_a_later_one_clears_them(client):
    """Mensajes del agente sin leer de hace días, por debajo de los últimos 50 del chat: el chat los trae igual, y al
    leer uno posterior quedan leídos los anteriores de ese agente (como WhatsApp)."""
    r = client.post("/api/agents/config", json={"name": "Old-112", "roles": ["developer"], "delivery": "manual"})
    assert r.status_code == 201, r.text
    try:
        with session() as conn:
            for i in range(3):
                conn.execute("INSERT INTO messages(sender,recipient,body,kind,created_at,read_at) VALUES(?,?,?,?,?,?)",
                             ("Old-112", "Usuario", f"viejo {i}", "comment", f"2026-12-01T10:0{i}:00+00:00", None))
            for i in range(60):
                conn.execute("INSERT INTO messages(sender,recipient,body,kind,created_at,read_at) VALUES(?,?,?,?,?,?)",
                             ("Old-112", "Usuario", f"leído {i}", "comment", f"2026-12-02T10:{i:02d}:00+00:00",
                              "2026-12-02T12:00:00+00:00"))
            conn.execute("INSERT INTO messages(sender,recipient,body,kind,created_at,read_at) VALUES(?,?,?,?,?,?)",
                         ("Old-112", "Usuario", "nuevo", "comment", "2026-12-03T10:00:00+00:00", None))
        msgs = client.get("/api/messages", params={"agent": "Old-112"}).json()
        assert len(msgs) == 64 and msgs[0]["body"] == "viejo 0"
        a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "Old-112")
        assert a["unread_for_user"] == 4

        nuevo = next(m["id"] for m in msgs if m["body"] == "nuevo")
        r = client.post("/api/inbox/read", json={"reader": "Usuario", "ids": [nuevo]}, headers=PANEL)
        assert r.json()["marked"] == 4
        a = next(x for x in client.get("/api/agents").json()["agents"] if x["name"] == "Old-112")
        assert a["unread_for_user"] == 0
        # sin no leídos, el chat vuelve a traer solo los últimos 50
        assert len(client.get("/api/messages", params={"agent": "Old-112"}).json()) == 50
    finally:
        client.delete("/api/agents/config/Old-112")
