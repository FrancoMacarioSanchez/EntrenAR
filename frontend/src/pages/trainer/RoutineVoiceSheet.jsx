import { useEffect, useRef, useState } from "react";
import Icon from "../../components/Icon";
import { useToast } from "../../components/Toast";
import { Sheet } from "../../components/ui";
import { api, post } from "../../lib/api";
import { createDictation, dictationSupported } from "../../lib/nutrition";

const EJEMPLO = "Día A pecho y tríceps: press banca 4 de 8 a 10 con 2 minutos de descanso, aperturas con mancuernas 3 de 12, "
  + "superserie de fondos y extensión en polea 3 de 12. Día B piernas: sentadilla 5 de 5, prensa 4 de 10 al fallo, plancha 3 de 45 segundos.";

const BLOCKED = {
  not_enabled: "Las rutinas por voz usan el complemento de IA del gimnasio, que no está activado. Pedile al administrador que lo active en Configuración → Complementos.",
  not_configured: "La IA todavía no está configurada en este servidor.",
  budget: "La IA del gimnasio está pausada hasta el mes que viene (se llegó al tope de gasto).",
};

const TIPS = [
  ["Nombrá el día", "“Día A, pecho y tríceps”"],
  ["Ejercicio y volumen", "“press banca 4 de 8 a 10”"],
  ["Detalles opcionales", "descanso, al fallo, superserie, segundos"],
];

const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

// Dictado (o texto) → borrador de rutina generado por IA. onDraft recibe { name, goal, notes, days, warnings, unmatched_count }.
export default function RoutineVoiceSheet({ open, onClose, onDraft }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [secs, setSecs] = useState(0);
  const [micError, setMicError] = useState("");
  const [tips, setTips] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState(null);
  const recRef = useRef(null);
  const canDictate = dictationSupported();

  useEffect(() => {
    if (!open) { recRef.current?.stop(); return; }
    setMicError("");
    api("/routines/ai-draft/").then((r) => setAi(r.ai)).catch(() => setAi(null));
  }, [open]);

  useEffect(() => () => recRef.current?.stop(), []);

  useEffect(() => {
    if (!listening) return undefined;
    setSecs(0);
    const t = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [listening]);

  const toggleMic = () => {
    if (listening) { recRef.current?.stop(); return; }
    setMicError("");
    const base = text.trim();
    const rec = createDictation({
      continuous: true,
      onText: (t) => setText([base, t].filter(Boolean).join(" ")),
      onEnd: () => { setListening(false); recRef.current = null; },
      onError: (msg) => { setMicError(msg); toast(msg, "error"); },
    });
    if (!rec) { toast("Tu navegador no permite dictar. Usá el micrófono del teclado.", "info"); return; }
    recRef.current = rec; setListening(true); rec.start();
  };

  const generate = async () => {
    recRef.current?.stop();
    setBusy(true);
    try {
      const r = await post("/routines/ai-draft/", { text: text.trim() });
      setAi(r.ai);
      onDraft(r.draft, { demo: r.demo });
      setText("");
    } catch (e) {
      if (e.data?.ai) setAi(e.data.ai);
      toast(e.message, "error");
    } finally { setBusy(false); }
  };

  const blocked = ai && ai.reason && ai.reason !== "limit" ? BLOCKED[ai.reason] : null;
  const left = ai ? Math.max(0, ai.limit - ai.used) : null;
  const short = text.trim().length < 10;

  return (
    <Sheet open={open} onClose={onClose} title="Dictar rutina">
      {busy ? (
        <div className="ai-busy"><span className="ai-orb"><Icon name="sparkle" size={30} /></span><b>Armando la rutina…</b>
          <small className="muted">Tarda unos segundos.</small></div>
      ) : blocked ? (
        <div className="stack"><p className="muted">{blocked}</p>
          <button className="btn" onClick={onClose}>Cerrar</button></div>
      ) : (
        <div className="stack voice">
          {canDictate ? (
            <div className="voice-hero">
              <button type="button" className={`voice-mic ${listening ? "on" : ""}`} onClick={toggleMic}
                aria-label={listening ? "Terminar dictado" : "Empezar a dictar"} aria-pressed={listening}>
                <Icon name={listening ? "check" : "mic"} size={30} />
              </button>
              <div className="voice-status" aria-live="polite">
                {listening
                  ? <><b className="c-bad"><span className="rec-dot" />Escuchando · {mmss(secs)}</b><small className="muted">Dictá día por día. Tocá para terminar.</small></>
                  : micError
                    ? <><b>No se pudo dictar</b><small className="c-bad">{micError}</small></>
                    : <><b>{text.trim() ? "Tocá para seguir dictando" : "Tocá para dictar"}</b><small className="muted">Podés hacer pausas, sigue escuchando.</small></>}
              </div>
              {ai && <span className={`pill xs ${left > 0 ? "" : "bad"}`} title="Rutinas por voz que quedan hoy">{left}/{ai.limit} hoy</span>}
            </div>
          ) : (
            <div className="voice-hero">
              <div className="voice-status"><b>Escribí la rutina</b>
                <small className="muted">Tu navegador no permite dictar acá: usá el micrófono del teclado.</small></div>
              {ai && <span className={`pill xs ${left > 0 ? "" : "bad"}`}>{left}/{ai.limit} hoy</span>}
            </div>
          )}

          <div className="voice-text">
            <textarea className="input" rows={6} maxLength={3000} value={text} onChange={(e) => setText(e.target.value)}
              placeholder="Lo que dictes aparece acá. También podés escribir o corregir." />
            {text && !listening && (
              <button type="button" className="voice-clear" onClick={() => setText("")}><Icon name="x" size={14} />Borrar</button>
            )}
          </div>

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
            <button className="btn primary" style={{ flex: 1 }} disabled={short || (ai && left <= 0)} onClick={generate}>
              <Icon name="sparkle" size={18} />Armar rutina</button></div>
          <small className="muted voice-foot">Después revisás y corregís todo antes de guardar.</small>
        </div>
      )}
    </Sheet>
  );
}
