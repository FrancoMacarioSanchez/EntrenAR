import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import Icon from "../../components/Icon";
import { MediaGallery, MediaStrip } from "../../components/ExerciseMedia";
import RestTimer from "../../components/RestTimer";
import { useToast } from "../../components/Toast";
import { Confetti, Empty, Loader, Sheet, Stepper } from "../../components/ui";
import { kv } from "../../lib/db";
import { mmss, today } from "../../lib/format";
import { useApi } from "../../lib/hooks";
import { enqueue, onSync, uuid } from "../../lib/sync";

const KEY = "workout:current";
const PREFS_KEY = "workout:prefs";
const FEEL = ["😫", "😕", "🙂", "💪", "🔥"];
// advanced: RIR, RPE y series de calentamiento. rest: arranca solo el descanso al completar una serie.
const PREFS = { advanced: false, rest: true, restSets: 90, restEx: 120 };

function newSet(n, rex, last, sug) {
  const prev = last?.sets?.[n - 1];
  return {
    client_uuid: uuid(), set_number: n, done: false,
    weight: sug?.weight ?? prev?.weight ?? rex?.target_weight ?? "",
    reps: "", repsHint: prev?.reps ?? rex?.reps_max ?? rex?.reps_min ?? "",
    to_failure: !!(rex?.to_failure && rex?.sets === n), rpe: "", rir: "", warmup: false, duration_seconds: "",
  };
}

function buildBlocks(day) {
  return (day?.exercises || []).map((rex) => ({
    key: `r${rex.id}`, rex, exercise: rex.exercise, last: rex.last, suggestion: rex.suggestion, rest: null,
    sets: Array.from({ length: rex.sets }, (_, i) => newSet(i + 1, rex, rex.last, rex.suggestion)),
  }));
}

const tope = (val, max) => (val !== "" && Number(val) > max ? String(max) : val);
const vivas = (b) => b.sets.filter((s) => !s.deleted);
const terminado = (b) => { const v = vivas(b); return v.length > 0 && v.every((s) => s.done); };
const primeraPendiente = (blocks, desde = 0) => {
  for (let k = 0; k < blocks.length; k += 1) {
    const b = blocks[(desde + k) % blocks.length];
    if (!terminado(b)) return b.key;
  }
  return null;
};

export default function Workout() {
  const { dayId } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { data, loading } = useApi("/me/routine/");
  const [w, setW] = useState(null);           // sesión en curso
  const [rest, setRest] = useState(null);     // {seconds, startedAt, next, entreEjercicios}
  const [picker, setPicker] = useState(false);
  const [finish, setFinish] = useState(false);
  const [ajustes, setAjustes] = useState(false);
  const [prefs, setPrefsState] = useState(PREFS);
  const [party, setParty] = useState(null);   // récords para festejar
  const [summary, setSummary] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [tecnica, setTecnica] = useState(null); // ejercicio cuya técnica se está mirando
  const saveTimer = useRef();

  const routine = data?.routine;

  useEffect(() => { kv.get(PREFS_KEY).then((p) => p && setPrefsState({ ...PREFS, ...p })).catch(() => {}); }, []);
  const setPrefs = (patch) => setPrefsState((p) => { const n = { ...p, ...patch }; kv.set(PREFS_KEY, n).catch(() => {}); return n; });

  // restaurar o crear la sesión
  useEffect(() => {
    if (loading && !routine) return;
    (async () => {
      const cur = await kv.get(KEY).catch(() => null);
      if (cur && (!dayId || String(cur.routine_day || "libre") === String(dayId))) {
        setW(cur.open === undefined ? { ...cur, open: primeraPendiente(cur.blocks) } : cur); return;
      }
      if (!dayId) return;
      const day = routine?.days.find((d) => String(d.id) === String(dayId));
      const blocks = buildBlocks(day);
      const fresh = {
        client_uuid: uuid(), routine_day: day?.id || null, day_name: day?.name || "Entrenamiento libre",
        date: today(), started_at: new Date().toISOString(), blocks, notes: "", feeling: null, open: blocks[0]?.key ?? null,
      };
      setW(fresh);
      kv.set(KEY, fresh);
    })();
  }, [dayId, routine, loading]);

  // persistir cada cambio (por si se cierra la app)
  useEffect(() => {
    if (!w) return;
    clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => kv.set(KEY, w).catch(() => {}), 250);
  }, [w]);

  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);

  // festejar récords cuando el servidor los confirma
  useEffect(() => onSync((e) => {
    if (e.type !== "synced") return;
    const recs = e.results.flatMap((r) => r.records || []);
    const ach = e.results.flatMap((r) => r.achievements || []);
    if (recs.length) {
      setParty(recs);
      navigator.vibrate?.([60, 40, 60, 40, 120]);
      setTimeout(() => setParty(null), 4200);
    }
    ach.forEach((a) => toast(`${a.icon} ¡Logro desbloqueado: ${a.title}!`, "success", 5000));
  }), [toast]);

  const payload = useCallback((ws, finished) => ({
    client_uuid: ws.client_uuid, routine_day: ws.routine_day, date: ws.date, started_at: ws.started_at,
    finished_at: finished ? new Date().toISOString() : null, feeling: ws.feeling, notes: ws.notes,
    sets: ws.blocks.flatMap((b) => b.sets.filter((s) => s.done || s.deleted).map((s) => ({
      client_uuid: s.client_uuid, deleted: !!s.deleted, exercise: b.exercise.id, routine_exercise: b.rex?.id || null,
      set_number: s.set_number, reps: s.reps === "" ? null : Number(s.reps), weight: s.weight === "" ? null : Number(s.weight),
      duration_seconds: s.duration_seconds === "" ? null : Number(s.duration_seconds), to_failure: s.to_failure,
      rpe: s.rpe === "" || s.rpe == null ? null : Number(s.rpe), rir: s.rir === "" || s.rir == null ? null : Number(s.rir),
      is_warmup: !!s.warmup, created_at: s.done_at,
    }))),
  }), []);

  const update = (bi, si, patch) => setW((x) => {
    const blocks = x.blocks.map((b, i) => i !== bi ? b : { ...b, sets: b.sets.map((s, j) => (j === si ? { ...s, ...patch } : s)) });
    return { ...x, blocks };
  });
  const updateBlock = (bi, patch) => setW((x) => ({ ...x, blocks: x.blocks.map((b, i) => (i === bi ? { ...b, ...patch } : b)) }));
  const toggle = (key) => setW((x) => ({ ...x, open: x.open === key ? null : key }));
  const descansoSeries = (b) => b.rest ?? b.rex?.rest_seconds ?? prefs.restSets;

  const complete = (bi, si) => {
    const b = w.blocks[bi], s = b.sets[si];
    const tracking = b.exercise.tracking;
    if (!s.done) {
      const reps = s.reps === "" ? s.repsHint : s.reps;
      if (tracking !== "time" && tracking !== "distance_time" && (reps === "" || reps == null)) {
        toast("Cargá las repeticiones", "error"); return;
      }
      const patch = { done: true, reps: tracking === "time" ? s.reps : reps, done_at: new Date().toISOString() };
      const blocks = w.blocks.map((bb, i) => i !== bi ? bb : { ...bb, sets: bb.sets.map((ss, j) => (j === si ? { ...ss, ...patch } : ss)) });
      const cerro = terminado(blocks[bi]);
      // Al terminar un ejercicio se contrae y se abre el siguiente que falte.
      const open = cerro ? primeraPendiente(blocks, bi + 1) : w.open;
      const next = { ...w, blocks, open };
      setW(next);
      kv.set(KEY, next);
      enqueue("session", payload(next, false)); // guarda la serie y detecta récords
      if (prefs.rest) {
        const sigue = cerro ? blocks.find((x) => x.key === open) : null;
        const seconds = cerro ? (sigue ? prefs.restEx : 0) : descansoSeries(b);
        if (seconds > 0) setRest({ seconds, startedAt: Date.now(), entreEjercicios: cerro, next: sigue?.exercise.name });
      }
      navigator.vibrate?.(cerro ? [30, 40, 30] : 30);
    } else {
      update(bi, si, { done: false });
    }
  };

  const addSet = (bi) => setW((x) => ({ ...x, blocks: x.blocks.map((b, i) => {
    if (i !== bi) return b;
    const lastSet = b.sets[b.sets.length - 1];
    const ns = newSet(b.sets.length + 1, b.rex, b.last, b.suggestion);
    if (lastSet) { ns.weight = lastSet.weight; ns.repsHint = lastSet.reps || lastSet.repsHint; }
    return { ...b, sets: [...b.sets, ns] };
  }) }));

  const removeSet = (bi, si) => setW((x) => ({ ...x, blocks: x.blocks.map((b, i) => i !== bi ? b : {
    ...b, sets: b.sets.map((s, j) => (j === si ? (s.done ? { ...s, deleted: true, done: false } : null) : s)).filter(Boolean),
  }) }));

  const addExercise = (ex) => {
    const key = `e${ex.id}-${Date.now()}`;
    setW((x) => ({ ...x, open: key, blocks: [...x.blocks, { key, rex: null, exercise: ex, last: null, suggestion: null, rest: null,
      sets: [newSet(1, null, null, null), newSet(2, null, null, null), newSet(3, null, null, null)] }] }));
    setPicker(false);
  };

  const doFinish = async () => {
    const done = w.blocks.flatMap((b) => b.sets.filter((s) => s.done && !s.warmup));
    const p = payload(w, true);
    await enqueue("session", p);
    await kv.del(KEY);
    const vol = done.reduce((a, s) => a + (Number(s.weight) || 0) * (Number(s.reps) || 0), 0);
    setSummary({ sets: done.length, volume: Math.round(vol), minutes: Math.round((Date.now() - new Date(w.started_at)) / 60000),
      exercises: w.blocks.filter((b) => b.sets.some((s) => s.done)).length });
    setFinish(false);
  };

  const discard = async () => {
    if (!confirm("¿Descartar el entrenamiento? Las series ya enviadas quedan guardadas.")) return;
    await kv.del(KEY);
    nav("/");
  };

  const avance = useMemo(() => {
    if (!w) return { hechos: 0, total: 0, series: 0, seriesTotal: 0 };
    const all = w.blocks.flatMap(vivas);
    return { hechos: w.blocks.filter(terminado).length, total: w.blocks.length,
      series: all.filter((s) => s.done).length, seriesTotal: all.length };
  }, [w]);

  if (summary) return (
    <div className="page-pad stack center">
      <Confetti show />
      <div className="done-badge">🏁</div>
      <h1>¡Entrenamiento terminado!</h1>
      <div className="grid3">
        <div className="mini"><small>Series</small><b>{summary.sets}</b></div>
        <div className="mini"><small>Volumen</small><b>{(summary.volume / 1000).toFixed(1)} t</b></div>
        <div className="mini"><small>Duración</small><b>{summary.minutes} min</b></div>
      </div>
      <p className="muted">Si no tenías señal, se sincroniza solo cuando vuelva la conexión.</p>
      <button className="btn primary lg block" onClick={() => nav("/progreso")}>Ver mi progreso</button>
      <button className="btn block" onClick={() => nav("/")}>Volver al inicio</button>
    </div>
  );

  if (!dayId && !w) {
    if (loading && !routine) return <Loader />;
    return (
      <div className="page-pad stack">
        <h1 className="title">¿Qué entrenás hoy?</h1>
        {routine ? routine.days.map((d) => (
          <button key={d.id} className={`card day-pick ${d.id === routine.next_day ? "next" : ""}`} onClick={() => nav(`/entrenar/${d.id}`)}>
            <div><b>{d.name}</b>{d.id === routine.next_day && <span className="pill info">Te toca</span>}<br />
              <small className="muted">{d.exercises.map((e) => e.exercise.name).slice(0, 4).join(" · ")}{d.exercises.length > 4 ? "…" : ""}</small></div>
            <Icon name="next" />
          </button>
        )) : <Empty icon="list" title="Sin rutina asignada">Podés registrar un entrenamiento libre.</Empty>}
        <button className="btn block" onClick={() => nav("/entrenar/libre")}><Icon name="plus" size={18} />Entrenamiento libre</button>
      </div>
    );
  }
  if (!w) return <Loader />;

  const elapsed = Math.floor((now - new Date(w.started_at).getTime()) / 1000);
  const pct = avance.total ? avance.hechos / avance.total : 0;

  return (
    <div className="workout">
      <Confetti show={!!party} />
      {party && <div className="pr-pop"><Icon name="trophy" size={34} /><b>¡NUEVO RÉCORD!</b>
        {party.map((r) => <span key={r.id}>{r.exercise_name}: {r.label}</span>)}</div>}

      <div className="wk-head">
        <button className="icon-btn" onClick={() => nav("/")} aria-label="Volver"><Icon name="back" /></button>
        <div className="wk-title"><b>{w.day_name}</b><small>{mmss(elapsed)} · {avance.series}/{avance.seriesTotal} series</small></div>
        <button className="icon-btn" onClick={() => setAjustes(true)} aria-label="Ajustes del entrenamiento"><Icon name="sliders" /></button>
        <button className="btn sm primary" onClick={() => setFinish(true)}>Terminar</button>
        <div className="wk-meta">
          <div className="wk-progress" role="progressbar" aria-valuemin={0} aria-valuemax={avance.total} aria-valuenow={avance.hechos}>
            <span style={{ width: `${pct * 100}%` }} /></div>
          <small><b>{avance.hechos}</b>/{avance.total} ejercicios</small>
        </div>
      </div>

      <div className="page-pad stack">
        {w.blocks.length === 0 && <Empty icon="dumbbell" title="Agregá tu primer ejercicio" />}
        {w.blocks.map((b, bi) => {
          const t = b.exercise.tracking;
          const timeOnly = t === "time" || t === "distance_time";
          const abierto = w.open === b.key;
          const ok = terminado(b);
          const v = vivas(b);
          const hechas = v.filter((s) => s.done).length;
          const media = b.exercise.media || [];
          const thumb = media.find((m) => m.thumb);
          return (
            <section key={b.key} className={`card ex-block ${abierto ? "abierto" : ""} ${ok ? "hecho" : ""} ${b.rex?.superset_group ? "superset" : ""}`}>
              <button type="button" className="ex-sum" onClick={() => toggle(b.key)} aria-expanded={abierto}>
                <span className="ex-thumb">{thumb ? <img src={thumb.thumb} alt="" loading="lazy" /> : <Icon name="dumbbell" size={20} />}
                  {ok && <i className="ex-ok"><Icon name="check" size={14} stroke={3} /></i>}</span>
                <span className="ex-sum-txt">
                  <b>{b.exercise.name}</b>
                  <small>{b.rex?.superset_group ? `Superserie ${b.rex.superset_group} · ` : ""}{b.exercise.muscle_label}
                    {b.rex ? ` · ${b.rex.sets}×${b.rex.reps_label || "—"}` : ""}</small>
                </span>
                <span className={`ex-count ${ok ? "ok" : hechas ? "mid" : ""}`}>{hechas}/{v.length}</span>
                <Icon name="down" size={18} className="ex-chev" />
              </button>

              {abierto && <div className="ex-body">
                <div className="ex-tools">
                  {media.length > 0 && <MediaStrip items={media} />}
                  {(media.length > 0 || b.exercise.instructions) && <button type="button" className="btn sm ghost tec-btn" onClick={() => setTecnica(b.exercise)}>
                    <Icon name="play" size={15} />Técnica</button>}
                </div>
                {b.rex && (b.rex.tempo || b.rex.rpe_target) && <small className="muted">{b.rex.tempo ? `Tempo ${b.rex.tempo}` : ""}{b.rex.tempo && b.rex.rpe_target ? " · " : ""}{b.rex.rpe_target ? `RPE objetivo ${b.rex.rpe_target}` : ""}</small>}
                {b.rex?.notes && <p className="note"><Icon name="msg" size={14} /> {b.rex.notes}</p>}
                {(b.suggestion || b.last) && <div className="hint">
                  {b.last && <small>Última vez ({b.last.date}): {b.last.sets.map((s) => `${s.weight ? s.weight + "×" : ""}${s.reps ?? ""}`).join(" · ")}</small>}
                  {b.suggestion && <small className="sug"><Icon name="fire" size={14} /> {b.suggestion.text}</small>}
                </div>}
                <div className="set-grid head"><span>#</span><span>{timeOnly ? "Seg." : "Kg"}</span><span>{timeOnly ? "" : "Reps"}</span><span>Fallo</span><span /></div>
                {b.sets.map((s, si) => s.deleted ? null : (
                  <div key={s.client_uuid} className={`set-row ${s.done ? "done" : ""} ${s.warmup ? "warm" : ""}`}>
                    <div className={`set-grid ${s.done ? "done" : ""}`}>
                      <button className="set-n" onClick={() => removeSet(bi, si)} title="Quitar serie">{s.warmup ? "C" : s.set_number}</button>
                      {timeOnly
                        ? <Stepper value={s.duration_seconds} onChange={(val) => update(bi, si, { duration_seconds: val })} step={5} inputMode="numeric" placeholder="0" />
                        : <Stepper value={s.weight} onChange={(val) => update(bi, si, { weight: val })} step={b.exercise.equipment === "dumbbell" ? 1 : 2.5} placeholder="0" />}
                      {timeOnly ? <span /> : <Stepper value={s.reps} onChange={(val) => update(bi, si, { reps: val })} step={1} inputMode="numeric" placeholder={String(s.repsHint || "0")} />}
                      <button className={`fail ${s.to_failure ? "on" : ""}`} onClick={() => update(bi, si, { to_failure: !s.to_failure })} aria-pressed={s.to_failure} title="Al fallo">F</button>
                      <button className={`ok-btn ${s.done ? "on" : ""}`} onClick={() => complete(bi, si)} aria-label="Serie hecha"><Icon name="check" size={20} stroke={3} /></button>
                    </div>
                    {prefs.advanced && <div className="set-adv">
                      <div className="adv-f"><span>RIR</span><Stepper value={s.rir} onChange={(val) => update(bi, si, { rir: tope(val, 10) })} step={1} inputMode="numeric" placeholder="–" /></div>
                      <div className="adv-f"><span>RPE</span><Stepper value={s.rpe} onChange={(val) => update(bi, si, { rpe: tope(val, 10) })} step={0.5} placeholder="–" /></div>
                      <button type="button" className={`chip ${s.warmup ? "on" : ""}`} onClick={() => update(bi, si, { warmup: !s.warmup })} aria-pressed={s.warmup} title="Serie de calentamiento (no cuenta para récords)">Calent.</button>
                    </div>}
                  </div>
                ))}
                <div className="ex-foot">
                  <button className="btn sm ghost" onClick={() => addSet(bi)}><Icon name="plus" size={16} />Agregar serie</button>
                  {prefs.rest && <div className="rest-cfg" title="Descanso entre series de este ejercicio">
                    <Icon name="timer" size={16} />
                    <button type="button" onClick={() => updateBlock(bi, { rest: Math.max(0, descansoSeries(b) - 15) })} aria-label="Menos descanso"><Icon name="minus" size={14} /></button>
                    <b>{mmss(descansoSeries(b))}</b>
                    <button type="button" onClick={() => updateBlock(bi, { rest: descansoSeries(b) + 15 })} aria-label="Más descanso"><Icon name="plus" size={14} /></button>
                  </div>}
                </div>
              </div>}
            </section>
          );
        })}
        <button className="btn block" onClick={() => setPicker(true)}><Icon name="plus" size={18} />Agregar ejercicio</button>
        <button className="btn ghost block danger-text" onClick={discard}>Descartar entrenamiento</button>
      </div>

      {rest && <RestTimer seconds={rest.seconds} startedAt={rest.startedAt} next={rest.next} entreEjercicios={rest.entreEjercicios}
        onDone={() => setRest(null)} onAdd={(s) => setRest((r) => ({ ...r, seconds: r.seconds + s }))} />}

      <ExercisePicker open={picker} onClose={() => setPicker(false)} onPick={addExercise} />

      <Sheet open={ajustes} onClose={() => setAjustes(false)} title="Ajustes del entrenamiento">
        <div className="stack">
          <label className="row toggle-row">
            <input type="checkbox" checked={prefs.advanced} onChange={(e) => setPrefs({ advanced: e.target.checked })} />
            <span><b>Métricas avanzadas</b><small className="muted block">Cargá RIR (repeticiones en reserva), RPE y marcá series de calentamiento.</small></span>
          </label>
          <label className="row toggle-row">
            <input type="checkbox" checked={prefs.rest} onChange={(e) => setPrefs({ rest: e.target.checked })} />
            <span><b>Temporizador de descanso</b><small className="muted block">Arranca solo cada vez que completás una serie.</small></span>
          </label>
          {prefs.rest && <>
            <div className="rest-row"><span><b>Entre series</b><small className="muted block">Si la rutina no indica otro</small></span>
              <Stepper value={prefs.restSets} onChange={(val) => setPrefs({ restSets: Math.max(0, Number(val) || 0) })} step={15} inputMode="numeric" suffix="s" /></div>
            <div className="rest-row"><span><b>Entre ejercicios</b><small className="muted block">Al terminar la última serie</small></span>
              <Stepper value={prefs.restEx} onChange={(val) => setPrefs({ restEx: Math.max(0, Number(val) || 0) })} step={15} inputMode="numeric" suffix="s" /></div>
          </>}
          <button className="btn primary block" onClick={() => setAjustes(false)}>Listo</button>
        </div>
      </Sheet>
      <Sheet open={!!tecnica} onClose={() => setTecnica(null)} title={tecnica?.name}>
        {tecnica && <div className="stack">
          <MediaGallery items={tecnica.media} />
          {tecnica.instructions && <p>{tecnica.instructions}</p>}
          <small className="muted">{tecnica.muscle_label}{tecnica.secondary_muscles && ` · ${tecnica.secondary_muscles}`}</small>
        </div>}
      </Sheet>
      <Sheet open={finish} onClose={() => setFinish(false)} title="¿Cómo te sentiste?">
        <div className="stack">
          {avance.hechos < avance.total && <div className="card tip"><Icon name="info" size={18} />Te faltan {avance.total - avance.hechos} de {avance.total} ejercicios. Podés terminar igual.</div>}
          <div className="feel">{FEEL.map((f, i) => (
            <button key={i} className={w.feeling === i + 1 ? "on" : ""} onClick={() => setW({ ...w, feeling: i + 1 })}>{f}</button>))}</div>
          <textarea className="input" placeholder="Notas para tu entrenador (opcional)" value={w.notes}
            onChange={(e) => setW({ ...w, notes: e.target.value })} />
          <button className="btn primary lg block" onClick={doFinish}>Guardar entrenamiento</button>
        </div>
      </Sheet>
    </div>
  );
}

export function ExercisePicker({ open, onClose, onPick }) {
  const { data } = useApi(open ? "/exercises/" : null);
  const [q, setQ] = useState("");
  const [g, setG] = useState("");
  const list = (data?.results || []).filter((e) => (!g || e.muscle_group === g) &&
    (!q || e.name.toLowerCase().includes(q.toLowerCase())));
  const groups = [...new Map((data?.results || []).map((e) => [e.muscle_group, e.muscle_label])).entries()];
  return (
    <Sheet open={open} onClose={onClose} title="Elegí un ejercicio" tall>
      <div className="search-box"><Icon name="search" size={18} /><input className="input" placeholder="Buscar…" value={q} onChange={(e) => setQ(e.target.value)} autoFocus /></div>
      <div className="chips-scroll">
        <button className={`chip ${!g ? "on" : ""}`} onClick={() => setG("")}>Todos</button>
        {groups.map(([k, l]) => <button key={k} className={`chip ${g === k ? "on" : ""}`} onClick={() => setG(k)}>{l}</button>)}
      </div>
      {!data ? <Loader /> : <div className="list">{list.map((e) => (
        <button key={e.id} className="li" onClick={() => onPick(e)}>
          <span style={{ textAlign: "left" }}><b>{e.name}</b><br /><small className="muted">{e.muscle_label} · {e.equipment_label}</small></span>
          <Icon name="plus" size={18} /></button>))}
        {!list.length && <p className="muted center">No encontramos ejercicios.</p>}</div>}
    </Sheet>
  );
}

