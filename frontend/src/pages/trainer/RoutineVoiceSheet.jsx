import { useEffect, useRef, useState } from "react";
import Icon from "../../components/Icon";
import { useToast } from "../../components/Toast";
import { Sheet } from "../../components/ui";
import { api } from "../../lib/api";
import { createDictation, dictationSupported } from "../../lib/nutrition";
import { audioExtension, recordingSupported, startRecording } from "../../lib/recorder";

const EJEMPLO = "Día A pecho y tríceps: press banca 4 de 8 a 10 con 2 minutos de descanso, aperturas con mancuernas 3 de 12, "
  + "superserie de fondos y extensión en polea 3 de 12. Día B piernas: sentadilla 5 de 5, hip thrust 4 de 10 al fallo, plancha 3 de 45 segundos.";

const BLOCKED = {
  not_enabled: "Las rutinas por voz usan el complemento de IA del gimnasio, que no está activado. Pedile al administrador que lo active en Configuración → Complementos.",
  not_configured: "La IA todavía no está configurada en este servidor.",
  budget: "La IA del gimnasio está pausada hasta el mes que viene (se llegó al tope de gasto).",
};

const TIPS = [
  ["Nombrá el día", "“Día A, pecho y tríceps”"],
  ["Ejercicio y volumen", "“press banca 4 de 8 a 10” o “3 repeticiones, 2 series”"],
  ["Detalles opcionales", "descanso, peso, al fallo, superserie, segundos"],
  ["Español, inglés o mezclado", "“deadlift 3x5”, “dropset en la última”"],
];

const MAX_SECS = 240;
const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

// Dictado → borrador de rutina generado por IA. onDraft recibe { name, goal, notes, days, warnings, unmatched_count, transcript }.
// Si el navegador puede grabar, el audio va directo a la IA (entiende mejor la jerga y mezcla español e inglés).
// Si no, se usa el dictado del navegador (texto) como respaldo.
export default function RoutineVoiceSheet({ open, onClose, onDraft }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const [recording, setRecording] = useState(false); // grabando audio o dictando con el navegador
  const [starting, setStarting] = useState(false);
  const [secs, setSecs] = useState(0);
  const [audio, setAudio] = useState(null);          // { blob, secs, type, url }
  const [playing, setPlaying] = useState(false);
  const [micError, setMicError] = useState("");
  const [note, setNote] = useState("");
  const [tips, setTips] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState(null);
  const recRef = useRef(null);       // grabación de audio en curso
  const dictRef = useRef(null);      // dictado del navegador en curso (respaldo)
  const discardRef = useRef(false);  // al cerrar, la grabación en curso se descarta
  const meterRef = useRef(null);
  const playerRef = useRef(null);
  const canRecord = recordingSupported();
  const canDictate = !canRecord && dictationSupported();

  const stopAll = (discard) => {
    discardRef.current = !!discard;
    recRef.current?.stop();
    dictRef.current?.stop();
    playerRef.current?.pause();
  };

  useEffect(() => {
    if (!open) { stopAll(true); return; }
    setMicError(""); setNote("");
    api("/routines/ai-draft/").then((r) => setAi(r.ai)).catch(() => setAi(null));
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => stopAll(true), []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { if (audio?.url) URL.revokeObjectURL(audio.url); }, [audio]);

  useEffect(() => {
    if (!recording) return undefined;
    setSecs(0);
    const t = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [recording]);

  const fail = (msg) => { setMicError(msg); toast(msg, "error"); };

  const startAudio = async () => {
    setStarting(true); setMicError(""); setNote("");
    try {
      const rec = await startRecording({
        maxSecs: MAX_SECS,
        onLevel: (l) => { if (meterRef.current) meterRef.current.style.transform = `scaleX(${0.04 + l * 0.96})`; },
        onAutoStop: () => toast("Llegaste al máximo de 4 minutos. Armá la rutina o grabá otra parte después.", "info"),
      });
      discardRef.current = false;
      recRef.current = rec;
      setRecording(true);
      rec.done.then((res) => {
        recRef.current = null;
        setRecording(false);
        if (discardRef.current) return;
        if (res.blob.size < 1000) { fail("La grabación quedó vacía. Probá de nuevo hablando cerca del micrófono."); return; }
        setAudio({ ...res, url: URL.createObjectURL(res.blob) });
      });
    } catch (e) {
      fail(e.message);
    } finally { setStarting(false); }
  };

  const startDictation = () => {
    setMicError(""); setNote("");
    const base = text.trim();
    const rec = createDictation({
      continuous: true,
      onText: (t) => setText([base, t].filter(Boolean).join(" ")),
      onEnd: () => { setRecording(false); dictRef.current = null; },
      onError: fail,
    });
    if (!rec) { toast("Tu navegador no permite dictar. Usá el micrófono del teclado.", "info"); return; }
    dictRef.current = rec; setRecording(true); rec.start();
  };

  const toggleMic = () => {
    if (recording) { stopAll(false); return; }
    if (canRecord) {
      if (audio && !confirm("Ya hay una grabación. ¿Reemplazarla por una nueva?")) return;
      playerRef.current?.pause();
      startAudio();
    } else startDictation();
  };

  const togglePlay = () => {
    const p = playerRef.current;
    if (!p) return;
    if (p.paused) p.play().catch(() => toast("No se pudo reproducir la grabación.", "error"));
    else p.pause();
  };

  const deleteAudio = () => { playerRef.current?.pause(); setAudio(null); };

  const generate = async () => {
    stopAll(false);
    setBusy(true); setNote("");
    try {
      let r;
      if (audio) {
        const form = new FormData();
        form.append("audio", audio.blob, `dictado.${audioExtension(audio.type)}`);
        if (text.trim()) form.append("text", text.trim());
        r = await api("/routines/ai-draft/", { method: "POST", form });
      } else {
        r = await api("/routines/ai-draft/", { method: "POST", body: { text: text.trim() } });
      }
      setAi(r.ai);
      onDraft(r.draft, { demo: r.demo });
      setText(""); setAudio(null);
    } catch (e) {
      if (e.data?.ai) setAi(e.data.ai);
      if (e.data?.transcript) {
        // La IA entendió algo pero no una rutina: queda como texto para corregirlo y reintentar.
        setText(e.data.transcript); setAudio(null);
        setNote("Esto es lo que entendió la IA. Corregilo o completalo y probá de nuevo.");
      }
      toast(e.message, "error");
    } finally { setBusy(false); }
  };

  const blocked = ai && ai.reason && ai.reason !== "limit" ? BLOCKED[ai.reason] : null;
  const left = ai ? Math.max(0, ai.limit - ai.used) : null;
  const ready = audio || text.trim().length >= 10;
  const counter = ai && <span className={`pill xs ${left > 0 ? "" : "bad"}`} title="Rutinas por voz que quedan hoy">{left}/{ai.limit} hoy</span>;

  let title; let sub;
  if (recording) {
    title = <b className="c-bad"><span className="rec-dot" />{canRecord ? "Grabando" : "Escuchando"} · {mmss(secs)}</b>;
    sub = <small className="muted">Dictá día por día. Tocá para terminar.</small>;
  } else if (micError) {
    title = <b>No se pudo usar el micrófono</b>;
    sub = <small className="c-bad">{micError}</small>;
  } else if (audio) {
    title = <b>Grabación lista</b>;
    sub = <small className="muted">Tocá “Armar rutina”, o grabá de nuevo para reemplazarla.</small>;
  } else {
    title = <b>{starting ? "Abriendo el micrófono…" : text.trim() ? "Tocá para seguir dictando" : "Tocá para dictar"}</b>;
    sub = <small className="muted">En español, inglés o mezclado. Podés hacer pausas.</small>;
  }

  return (
    <Sheet open={open} onClose={onClose} title="Dictar rutina">
      {busy ? (
        <div className="ai-busy"><span className="ai-orb"><Icon name="sparkle" size={30} /></span><b>Armando la rutina…</b>
          <small className="muted">{audio ? "Escuchando la grabación. Tarda unos segundos." : "Tarda unos segundos."}</small></div>
      ) : blocked ? (
        <div className="stack"><p className="muted">{blocked}</p>
          <button className="btn" onClick={onClose}>Cerrar</button></div>
      ) : (
        <div className="stack voice">
          {canRecord || canDictate ? (
            <div className="voice-hero">
              <button type="button" className={`voice-mic ${recording ? "on" : ""}`} onClick={toggleMic} disabled={starting}
                aria-label={recording ? "Terminar dictado" : "Empezar a dictar"} aria-pressed={recording}>
                <Icon name={recording ? "check" : "mic"} size={30} />
              </button>
              <div className="voice-status" aria-live="polite">
                {title}{sub}
                {recording && canRecord && <span className="voice-meter"><span ref={meterRef} /></span>}
              </div>
              {counter}
            </div>
          ) : (
            <div className="voice-hero">
              <div className="voice-status"><b>Escribí la rutina</b>
                <small className="muted">Tu navegador no permite dictar acá: usá el micrófono del teclado.</small></div>
              {counter}
            </div>
          )}

          {audio && !recording && (
            <div className="voice-audio">
              <button type="button" className="icon-btn" onClick={togglePlay} aria-label={playing ? "Pausar" : "Escuchar la grabación"}>
                <Icon name={playing ? "pause" : "play"} size={16} /></button>
              <span><Icon name="mic" size={14} /> Grabación · {mmss(audio.secs)}</span>
              <button type="button" className="voice-clear" onClick={deleteAudio}><Icon name="trash" size={14} />Borrar</button>
              <audio ref={playerRef} src={audio.url} preload="metadata" onPlay={() => setPlaying(true)}
                onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} hidden />
            </div>
          )}

          <div className="voice-text">
            <textarea className="input" rows={audio ? 3 : 6} maxLength={3000} value={text} onChange={(e) => setText(e.target.value)}
              placeholder={audio ? "Aclaración opcional (ej: descanso de 90 s en todos)" : canRecord
                ? "O escribí la rutina acá." : "Lo que dictes aparece acá. También podés escribir o corregir."} />
            {text && !recording && (
              <button type="button" className="voice-clear" onClick={() => setText("")}><Icon name="x" size={14} />Borrar</button>
            )}
          </div>
          {note && <small className="c-brand">{note}</small>}

          <div className="voice-tips">
            <button type="button" className="voice-tips-head" onClick={() => setTips((v) => !v)} aria-expanded={tips}>
              <Icon name="info" size={16} />¿Cómo dictar?<Icon name={tips ? "up" : "down"} size={16} />
            </button>
            {tips && (
              <div className="voice-tips-body">
                <ol>{TIPS.map(([t, d]) => <li key={t}><b>{t}</b><small className="muted">{d}</small></li>)}</ol>
                <p className="voice-example"><small className="muted">Ejemplo</small>{EJEMPLO}</p>
              </div>
            )}
          </div>

          {ai && left <= 0 && <small className="c-bad">Ya usaste las rutinas por voz de hoy. Mañana se renuevan.</small>}
          <div className="row"><button className="btn" onClick={onClose}>Cancelar</button>
            <button className="btn primary" style={{ flex: 1 }} disabled={!ready || recording || (ai && left <= 0)} onClick={generate}>
              <Icon name="sparkle" size={18} />Armar rutina</button></div>
          <small className="muted voice-foot">Después revisás y corregís todo antes de guardar.</small>
        </div>
      )}
    </Sheet>
  );
}
