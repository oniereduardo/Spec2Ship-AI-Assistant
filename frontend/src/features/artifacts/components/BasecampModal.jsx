import { useEffect, useMemo, useState } from "react";
import { api } from "@/core/api";
import { useToast } from "@/core/live";
import { useT } from "@/core/i18n";
import { useConfirm } from "@/shared/components/Confirm";
import { Btn, Field, Modal, inputStyle } from "@/shared/components/Form";
import { allocate } from "@/shared/utils/allocate";
import InfoNote from "@/shared/components/InfoNote";

export default function BasecampModal({ artifact, onClose }) {
  const { L } = useT();
  const toast = useToast();
  const confirm = useConfirm();
  const [status, setStatus] = useState(null);
  const [draft, setDraft] = useState(null);
  const [err, setErr] = useState("");
  const [dest, setDest] = useState({
    project_id: "",
    todoset_id: "",
    lista_id: "",
    sprint: "",
  });
  const [working, setWorking] = useState(0);
  const [out, setOut] = useState(null);
  const [busy, setBusy] = useState("");

  useEffect(() => {
    api
      .get("/api/basecamp/status")
      .then(setStatus)
      .catch((e) => setErr(e.message));
    api
      .post("/api/basecamp/draft", {
        project_id: artifact.project_id,
        name: artifact.name,
      })
      .then((d) => {
        setDraft(d);
        setWorking(d.working_days);
        setDest({
          project_id: d.project_id,
          todoset_id: d.todoset_id,
          lista_id: d.lista_id ?? "",
          sprint: d.sprint ?? "",
        });
      })
      .catch((e) => setErr(e.message));
  }, [artifact]);

  const changeSprint = (value) => {
    const map = draft?.sprint_todosets ?? status?.sprint_todosets ?? {};
    const hit = Object.entries(map).find(
      ([k]) => k.trim().toLowerCase() === value.trim().toLowerCase(),
    );
    setDest((o) => ({
      ...o,
      sprint: value,
      ...(hit ? { todoset_id: hit[1] } : {}),
    }));
  };

  const included = draft
    ? draft.sections.filter((s) => s.include && s.group.trim())
    : [];
  const flat = included.flatMap((s, si) =>
    s.tasks.map((t, ti) => ({ si, ti, t })),
  );
  const days = useMemo(
    () =>
      allocate(
        flat.map((x) => x.t.horas),
        Number(working) || 0,
      ),
    [JSON.stringify(flat.map((x) => x.t.horas)), working],
  ); // eslint-disable-line react-hooks/exhaustive-deps
  const dayOf = (s, t) => days[flat.findIndex((x) => x.t === t)] ?? 0;
  const totalDays = days.reduce((a, b) => a + b, 0);

  const editSection = (i, patch) =>
    setDraft((d) => ({
      ...d,
      sections: d.sections.map((s, k) => (k === i ? { ...s, ...patch } : s)),
    }));
  const editTask = (i, j, patch) =>
    setDraft((d) => ({
      ...d,
      sections: d.sections.map((s, k) =>
        k === i
          ? {
              ...s,
              tasks: s.tasks.map((t, m) => (m === j ? { ...t, ...patch } : t)),
            }
          : s,
      ),
    }));

  const payload = () => {
    const byGroup = new Map();
    for (const s of included) {
      const list = byGroup.get(s.group.trim()) ?? [];
      s.tasks.forEach((t) =>
        list.push({
          titulo: t.titulo.trim(),
          dias: dayOf(s, t),
          puntos: t.puntos.filter((p) => p.trim()),
        }),
      );
      byGroup.set(s.group.trim(), list);
    }
    return {
      project_id: Number(dest.project_id),
      todoset_id: Number(dest.todoset_id),
      lista_id: dest.lista_id ? Number(dest.lista_id) : null,
      month: draft.month,
      listas: [...byGroup].map(([nombre, tareas]) => ({ nombre, tareas })),
    };
  };
  const run = async (publish) => {
    if (!flat.length) {
      toast(L("No hay tareas seleccionadas", "No tasks selected"), "", true);
      return;
    }
    if (publish) {
      const ok = await confirm({
        always: true,
        ok: L("Publicar", "Publish"),
        title: L(
          `¿Publicar ${flat.length} to-dos en Basecamp?`,
          `Publish ${flat.length} to-dos to Basecamp?`,
        ),
        detail: L(
          `Se crean en el sprint ${dest.todoset_id}${dest.lista_id ? `, lista ${dest.lista_id}` : ""}, asignados a ti y sin completar. Las tareas que ya existan con el mismo título se omiten.`,
          `They will be created in sprint ${dest.todoset_id}${dest.lista_id ? `, list ${dest.lista_id}` : ""}, assigned to you and uncompleted. Existing tasks with the same title are skipped.`,
        ),
      });
      if (!ok) return;
    }
    setBusy(publish ? "publish" : "preview");
    setOut(null);
    try {
      await api.patch("/api/basecamp/config", {
        project_id: Number(dest.project_id),
        todoset_id: Number(dest.todoset_id),
        lista_id: dest.lista_id ? Number(dest.lista_id) : undefined,
        sprint: dest.sprint.trim() || undefined,
      });
      const r = await api.post("/api/basecamp/run", {
        ...payload(),
        publish,
        confirm: publish,
      });
      setOut({ ok: true, text: r.output, published: publish });
      toast(
        publish
          ? L("Publicado en Basecamp", "Published to Basecamp")
          : L("Vista previa lista", "Preview ready"),
        publish
          ? `${flat.length} to-dos`
          : L("no se escribió nada", "nothing written"),
      );
    } catch (e) {
      setOut({ ok: false, text: e.message });
    } finally {
      setBusy("");
    }
  };

  const small = { ...inputStyle, padding: "5px 8px", fontSize: 12.5 };
  return (
    <Modal
      title={L("Publicar en Basecamp", "Publish to Basecamp")}
      kicker={`${artifact.title}`}
      onClose={onClose}
      width={920}
      footer={
        <>
          <span
            className="mono"
            style={{
              fontSize: 11.5,
              color: totalDays === Number(working) ? "var(--muted)" : "#D29922",
            }}
          >
            {L(
              `${flat.length} to-dos · ${totalDays} de ${working} días laborables`,
              `${flat.length} to-dos · ${totalDays} of ${working} working days`,
            )}
          </span>
          <span style={{ marginLeft: "auto" }} />
          <Btn type="button" onClick={onClose}>
            {L("Cerrar", "Close")}
          </Btn>
          <Btn
            type="button"
            onClick={() => run(false)}
            disabled={!draft || !!busy}
            loading={busy === "preview"}
          >
            {L("Vista previa", "Preview")}
          </Btn>
          <Btn
            primary
            type="button"
            onClick={() => run(true)}
            disabled={!draft || !!busy || out?.published}
            loading={busy === "publish"}
          >
            {L("Publicar", "Publish")}
          </Btn>
        </>
      }
    >
      {status && (!status.account_ok || !status.keychain_ok) && (
        <div
          role="alert"
          style={{
            padding: "8px 12px",
            borderRadius: 8,
            border: "1px solid rgba(240,82,82,.4)",
            background: "rgba(240,82,82,.08)",
            fontSize: 12.5,
          }}
        >
          {!status.keychain_ok
            ? L(
                "Faltan las credenciales de Basecamp: añádelas en Ajustes › Integraciones › Basecamp.",
                "Basecamp credentials are missing: add them in Settings › Integrations › Basecamp.",
              )
            : L(
                "Falta el id de la cuenta de Basecamp: indícalo en Ajustes › Integraciones › Basecamp.",
                "The Basecamp account id is missing: set it in Settings › Integrations › Basecamp.",
              )}
        </div>
      )}
      {err && (
        <div
          role="alert"
          style={{
            padding: "10px 12px",
            borderRadius: 8,
            border: "1px solid rgba(210,153,34,.5)",
            background: "rgba(210,153,34,.08)",
            fontSize: 12.5,
            lineHeight: 1.55,
          }}
        >
          {err}
        </div>
      )}
      {!draft && !err && <div className="skel" style={{ height: 160 }} />}
      {draft && (
        <>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
              gap: 10,
            }}
          >
            <Field
              label="Sprint"
              hint={L("propone el todoset", "suggests the todoset")}
            >
              <input
                value={dest.sprint}
                list="bc-sprints-list"
                onChange={(e) => changeSprint(e.target.value)}
                placeholder={L("p. ej. Sprint 12", "e.g. Sprint 12")}
                style={small}
              />
              <datalist id="bc-sprints-list">
                {(draft.sprints ?? []).map((sp) => (
                  <option key={sp} value={sp} />
                ))}
              </datalist>
            </Field>
            <Field label={L("Proyecto", "Project")}>
              <input
                className="mono"
                value={dest.project_id}
                onChange={(e) =>
                  setDest({ ...dest, project_id: e.target.value })
                }
                style={small}
              />
            </Field>
            <Field
              label="Sprint (todoset)"
              hint={L("cambia cada sprint", "changes each sprint")}
            >
              <input
                className="mono"
                value={dest.todoset_id}
                onChange={(e) =>
                  setDest({ ...dest, todoset_id: e.target.value })
                }
                style={small}
              />
            </Field>
            <Field
              label={L("Lista", "List")}
              hint={L("grupos dentro de esta lista", "groups inside this list")}
            >
              <input
                className="mono"
                value={dest.lista_id}
                onChange={(e) => setDest({ ...dest, lista_id: e.target.value })}
                style={small}
              />
            </Field>
            <Field
              label={L(
                `Días laborables · ${draft.month}`,
                `Working days · ${draft.month}`,
              )}
            >
              <input
                type="number"
                min={1}
                max={31}
                value={working}
                onChange={(e) => setWorking(e.target.value)}
                style={small}
              />
            </Field>
          </div>
          {draft.sections.map((s, i) => (
            <fieldset
              key={i}
              style={{
                border: "1px solid var(--line)",
                borderRadius: 10,
                padding: "10px 12px",
                margin: 0,
                opacity: s.include ? 1 : 0.6,
              }}
            >
              <legend
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  padding: "0 6px",
                  fontWeight: 600,
                }}
              >
                <input
                  type="checkbox"
                  checked={s.include}
                  onChange={(e) =>
                    editSection(i, { include: e.target.checked })
                  }
                  aria-label={L(`Publicar ${s.name}`, `Publish ${s.name}`)}
                  style={{ accentColor: "var(--acc)" }}
                />
                {s.name}
              </legend>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  marginBottom: 8,
                }}
              >
                <span style={{ fontSize: 12, color: "var(--muted)" }}>
                  {L("Grupo en Basecamp", "Basecamp group")}
                </span>
                <input
                  value={s.group}
                  onChange={(e) => editSection(i, { group: e.target.value })}
                  placeholder={
                    s.include
                      ? L("nombre del grupo", "group name")
                      : L("no se publica", "not published")
                  }
                  style={{ ...small, maxWidth: 260 }}
                />
              </div>
              {s.tasks.map((t, j) => (
                <div
                  key={j}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "minmax(0, 1fr) 70px 64px",
                    gap: 8,
                    alignItems: "start",
                    padding: "6px 0",
                    borderTop: "1px solid var(--line)",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 4,
                      minWidth: 0,
                    }}
                  >
                    <input
                      aria-label={L("Título del to-do", "To-do title")}
                      value={t.titulo}
                      onChange={(e) =>
                        editTask(i, j, { titulo: e.target.value })
                      }
                      style={{ ...small, fontWeight: 500 }}
                    />
                    <textarea
                      aria-label={L(
                        "Puntos (uno por línea)",
                        "Bullet points (one per line)",
                      )}
                      rows={Math.min(5, Math.max(2, t.puntos.length))}
                      value={t.puntos.join("\n")}
                      onChange={(e) =>
                        editTask(i, j, { puntos: e.target.value.split("\n") })
                      }
                      style={{ ...small, resize: "vertical", fontSize: 12 }}
                    />
                  </div>
                  <label
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 3,
                      fontSize: 10.5,
                      color: "var(--muted)",
                    }}
                  >
                    {L("horas", "hours")}
                    <input
                      type="number"
                      min={0}
                      value={t.horas}
                      onChange={(e) =>
                        editTask(i, j, { horas: e.target.value })
                      }
                      style={small}
                    />
                  </label>
                  <span
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: 3,
                      fontSize: 10.5,
                      color: "var(--muted)",
                    }}
                  >
                    {L("días", "days")}
                    <span
                      className="mono"
                      style={{
                        fontSize: 15,
                        fontWeight: 600,
                        color: s.include ? "var(--fg)" : "var(--muted)",
                        padding: "3px 0",
                      }}
                    >
                      {s.include && s.group.trim() ? dayOf(s, t) : "—"}
                    </span>
                  </span>
                </div>
              ))}
            </fieldset>
          ))}
          <InfoNote
            compact
            title={L("Cómo se calculan los días", "How days are calculated")}
            items={[
              {
                text: L(
                  "Se reparten en días enteros según las horas de cada tarea, con un mínimo de 1, hasta cubrir los días laborables del mes.",
                  "They are split into whole days by each task’s hours, with a minimum of 1, until the month’s working days are covered.",
                ),
              },
              {
                text: L(
                  "Cada to-do incluye sus puntos y «Tiempo Plan: N días».",
                  "Each to-do includes its points and “Planned time: N days”.",
                ),
              },
            ]}
          />
        </>
      )}
      {out && (
        <div
          className="mono"
          role="status"
          style={{
            border: `1px solid ${out.ok ? "var(--line)" : "rgba(240,82,82,.45)"}`,
            borderRadius: 9,
            background: "var(--bg)",
            padding: "10px 12px",
            fontSize: 11.5,
            lineHeight: 1.6,
            whiteSpace: "pre-wrap",
            maxHeight: 280,
            overflowY: "auto",
            color: out.ok ? "var(--fg)" : "#F05252",
          }}
        >
          {out.text}
        </div>
      )}
    </Modal>
  );
}
