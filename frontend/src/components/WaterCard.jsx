import { useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import Icon from "./Icon";
import { useToast } from "./Toast";
import { Sheet, Stepper } from "./ui";

const TOMAS = [[250, "Vaso"], [500, "Botella"], [750, "Botella grande"]];
const litros = (ml) => (ml >= 1000 ? `${(ml / 1000).toFixed(ml % 1000 ? 2 : 0).replace(".", ",").replace(/,?0+$/, "")} L` : `${ml} ml`);
const DIAS = ["D", "L", "M", "M", "J", "V", "S"];

/** Seguimiento de agua: vaso que se llena, botones rápidos y detalle con la semana y la meta. */
export default function WaterCard() {
  const toast = useToast();
  const { data, setData } = useApi("/me/water/");
  const [abierto, setAbierto] = useState(false);
  const [busy, setBusy] = useState(false);
  const [meta, setMeta] = useState("");
  if (!data) return null;

  const llamar = async (path, opts) => {
    setBusy(true);
    try {
      const r = await api(path, opts);
      const llego = r.total_ml >= r.goal_ml && data.total_ml < data.goal_ml;
      setData(r);
      if (llego) { toast("💧 ¡Meta de agua cumplida!", "success"); navigator.vibrate?.([40, 40, 80]); }
      return r;
    } catch (e) { toast(e.message, "error"); } finally { setBusy(false); }
  };
  const sumar = (ml) => { navigator.vibrate?.(15); return llamar("/me/water/", { method: "POST", body: { ml } }); };
  const deshacer = () => { const u = data.logs[data.logs.length - 1]; if (u) llamar(`/me/water/${u.id}/`, { method: "DELETE" }); };
  const guardarMeta = async (valor) => { await llamar("/me/water/goal/", { method: "POST", body: { goal_ml: valor } }); toast("Meta actualizada", "success"); };

  const pct = Math.min(100, data.pct);
  const max = Math.max(data.goal_ml, ...data.week.map((d) => d.ml));
  return (
    <>
      <section className="card water">
        <button type="button" className="water-glass" onClick={() => { setMeta(String(data.goal_ml)); setAbierto(true); }} aria-label="Ver detalle del agua">
          <span className="water-fill" style={{ height: `${pct}%` }}><i /></span>
          <Icon name="drop" size={20} />
        </button>
        <div className="grow water-info">
          <b>Agua de hoy</b>
          <small className="muted"><b className="ink">{litros(data.total_ml)}</b> de {litros(data.goal_ml)}{data.streak > 1 ? ` · 🔥 ${data.streak} días seguidos` : ""}</small>
          <div className="water-btns">
            {TOMAS.slice(0, 2).map(([ml, nombre]) => (
              <button key={ml} type="button" className="chip" disabled={busy} onClick={() => sumar(ml)} title={nombre}>+{ml} ml</button>
            ))}
            {data.logs.length > 0 && <button type="button" className="chip ghost" disabled={busy} onClick={deshacer} aria-label="Deshacer la última toma"><Icon name="undo" size={14} /></button>}
          </div>
        </div>
      </section>

      <Sheet open={abierto} onClose={() => setAbierto(false)} title="Agua">
        <div className="stack">
          <div className="water-big">
            <b>{litros(data.total_ml)}</b><small className="muted">de {litros(data.goal_ml)} · {data.pct}%</small>
          </div>
          <div className="water-btns center">
            {TOMAS.map(([ml, nombre]) => (
              <button key={ml} type="button" className="chip" disabled={busy} onClick={() => sumar(ml)}><Icon name="drop" size={14} />{nombre} · {ml} ml</button>
            ))}
          </div>
          <div className="water-week" aria-label="Últimos 7 días">
            {data.week.map((d) => {
              const dia = new Date(`${d.date}T12:00`);
              return (
                <div key={d.date} className={d.ml >= data.goal_ml ? "ok" : ""}>
                  <span style={{ height: `${max ? Math.max(4, (d.ml / max) * 100) : 4}%` }} title={litros(d.ml)} />
                  <small>{DIAS[dia.getDay()]}</small>
                </div>
              );
            })}
          </div>
          {data.logs.length > 0 && <div className="list card flat">
            {[...data.logs].reverse().map((t) => (
              <div key={t.id} className="li"><span><Icon name="drop" size={15} /> {t.ml} ml</span>
                <span className="row" style={{ gap: 8 }}><small className="muted">{t.time}</small>
                  <button type="button" className="icon-btn sm" aria-label="Borrar" onClick={() => llamar(`/me/water/${t.id}/`, { method: "DELETE" })}><Icon name="x" size={15} /></button></span></div>
            ))}
          </div>}
          <div className="water-meta">
            <span><b>Meta diaria</b><small className="muted block">{data.custom_goal ? "Elegida por vos" : "Calculada con tu peso (35 ml por kg)"}</small></span>
            <Stepper value={meta} onChange={setMeta} step={250} inputMode="numeric" suffix="ml" />
          </div>
          <div className="row">
            <button className="btn primary grow" disabled={busy || !meta} onClick={() => guardarMeta(Number(meta))}>Guardar meta</button>
            {data.custom_goal && <button className="btn ghost" disabled={busy} onClick={() => guardarMeta(null)}>Usar la automática</button>}
          </div>
        </div>
      </Sheet>
    </>
  );
}
