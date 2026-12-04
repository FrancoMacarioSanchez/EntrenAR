import { useEffect, useRef, useState } from "react";
import Icon from "../../components/Icon";
import { useToast } from "../../components/Toast";
import { Sheet } from "../../components/ui";
import { api, post } from "../../lib/api";
import { createDictation } from "../../lib/nutrition";

const EJEMPLO = "Día A pecho y tríceps: press banca 4 de 8 a 10 con 2 minutos de descanso, aperturas con mancuernas 3 de 12, "
  + "superserie de fondos y extensión en polea 3 de 12. Día B piernas: sentadilla 5 de 5, prensa 4 de 10 al fallo, plancha 3 de 45 segundos.";

const BLOCKED = {
  not_enabled: "Las rutinas por voz usan el complemento de IA del gimnasio, que no está activado. Pedile al administrador que lo active en Configuración → Complementos.",
  not_configured: "La IA todavía no está configurada en este servidor.",
  budget: "La IA del gimnasio está pausada hasta el mes que viene (se llegó al tope de gasto).",
};

// Dictado (o texto) → borrador de rutina generado por IA. onDraft recibe { name, goal, notes, days, warnings, unmatched_count }.
export default function RoutineVoiceSheet({ open, onClose, onDraft }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState(null);
  const recRef = useRef(null);

  useEffect(() => {
    if (!open) { recRef.current?.stop(); return; }
    api("/routines/ai-draft/").then((r) => setAi(r.ai)).catch(() => setAi(null));
  }, [open]);

  useEffect(() => () => recRef.current?.stop(), []);

  const toggleMic = () => {
    if (listening) { recRef.current?.stop(); return; }
    const base = text ? text.trim() + " " : "";
    const rec = createDictation({ continuous: true, onText: (t) => setText(base + t), onEnd: () => setListening(false) });
    if (!rec) { toast("Tu navegador no permite dictar. Usá el micrófono del teclado.", "info"); return; }
    recRef.current = rec; rec.start(); setListening(true);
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

  return (
    <Sheet open={open} onClose={onClose} title="Dictar rutina">
      {busy ? (
        <div className="ai-busy"><span className="ai-orb"><Icon name="sparkle" size={30} /></span><b>Armando la rutina…</b>
          <small className="muted">Tarda unos segundos.</small></div>
      ) : blocked ? (
        <div className="stack"><p className="muted">{blocked}</p>
          <button className="btn" onClick={onClose}>Cerrar</button></div>
      ) : (
        <div className="stack">
          <div className="dictate">
            <textarea className="input" rows={7} maxLength={3000} value={text} onChange={(e) => setText(e.target.value)}
              placeholder={`Ej: ${EJEMPLO}`} />
            <button type="button" className={`mic ${listening ? "on" : ""}`} onClick={toggleMic} aria-label="Dictar"><Icon name="mic" size={22} /></button>
          </div>
          {listening
            ? <small className="c-brand">Escuchando… dictá día por día. Tocá el micrófono para terminar.</small>
            : <small className="muted">Nombrá cada día y sus ejercicios con series, repeticiones y descanso. Después revisás todo antes de guardar.</small>}
          {ai && <small className="muted">{left > 0 ? `Te quedan ${left} de ${ai.limit} hoy.` : "Ya usaste las rutinas por voz de hoy."}</small>}
          <div className="row"><button className="btn" onClick={onClose}>Cancelar</button>
            <button className="btn primary" style={{ flex: 1 }} disabled={text.trim().length < 10 || (ai && left <= 0)} onClick={generate}>
              <Icon name="sparkle" size={18} />Armar rutina</button></div>
        </div>
      )}
    </Sheet>
  );
}
