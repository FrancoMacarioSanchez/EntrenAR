import { useRef, useState } from "react";
import { api, del } from "../lib/api";
import Icon from "./Icon";
import { useToast } from "./Toast";

/** Galería de técnica: fotos, videos subidos y videos de YouTube/Vimeo, uno grande y miniaturas abajo. */
export function MediaGallery({ items = [] }) {
  const [i, setI] = useState(0);
  if (!items.length) return null;
  const actual = items[Math.min(i, items.length - 1)];
  return (
    <div className="mg">
      <div className="mg-stage" key={`${actual.kind}-${actual.src}`}>
        <MediaView item={actual} />
      </div>
      {actual.caption && <small className="mg-caption">{actual.caption}</small>}
      {items.length > 1 && (
        <div className="mg-thumbs" role="tablist">
          {items.map((m, k) => (
            <button key={k} type="button" role="tab" aria-selected={k === i} className={`mg-thumb ${k === i ? "on" : ""}`} onClick={() => setI(k)}
              aria-label={m.caption || (m.kind === "image" ? "Foto" : "Video")}>
              {m.thumb ? <img src={m.thumb} alt="" loading="lazy" /> : <Icon name={m.kind === "link" ? "link" : "play"} size={18} />}
              {(m.kind === "video" || m.kind === "embed") && m.thumb && <span className="mg-play"><Icon name="play" size={12} /></span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function MediaView({ item }) {
  if (item.kind === "image") return <img src={item.src} alt={item.caption || ""} />;
  if (item.kind === "video") return <video src={item.src} controls playsInline preload="metadata" />;
  if (item.kind === "embed") {
    return <iframe src={item.embed} title={item.caption || "Video del ejercicio"} loading="lazy"
      allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen" allowFullScreen />;
  }
  return <a className="mg-link" href={item.src} target="_blank" rel="noreferrer"><Icon name="link" size={18} />Abrir el link</a>;
}

/** Para el entrenador: subir fotos o videos, pegar links y borrar. onChange(exercise actualizado). */
export function MediaManager({ exercise, onChange }) {
  const toast = useToast();
  const file = useRef();
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const items = exercise.media || [];

  const enviar = async (form) => {
    setBusy(true);
    try {
      const r = await api(`/trainer/exercises/${exercise.id}/media/`, { method: "POST", form });
      onChange?.(r.exercise); toast("Agregado", "success");
    } catch (e) { toast(e.message, "error"); }
    finally { setBusy(false); }
  };
  const subir = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const form = new FormData(); form.append("file", f);
    enviar(form); e.target.value = "";
  };
  const link = () => {
    if (!url.trim()) return;
    const form = new FormData(); form.append("url", url.trim());
    enviar(form).then(() => setUrl(""));
  };
  const borrar = async (m) => {
    if (!window.confirm("¿Eliminar?")) return;
    try { const r = await del(`/trainer/exercises/${exercise.id}/media/${m.id}/`); onChange?.(r.exercise); }
    catch (e) { toast(e.message, "error"); }
  };

  return (
    <div className="mm stack">
      <b>Fotos y videos de la técnica</b>
      {items.length > 0 && (
        <div className="mm-list">
          {items.map((m, k) => (
            <div key={m.id ?? `v${k}`} className="mm-item">
              {m.thumb ? <img src={m.thumb} alt="" /> : <span className="mm-ico"><Icon name={m.kind === "link" ? "link" : "play"} size={18} /></span>}
              <span className="grow"><b>{m.kind === "image" ? "Foto" : m.kind === "video" ? "Video" : m.kind === "embed" ? "YouTube / Vimeo" : "Link"}</b>
                <small className="muted block">{m.caption || (m.id ? "" : "Cargado en la ficha del ejercicio")}</small></span>
              {m.id && <button type="button" className="icon-btn" onClick={() => borrar(m)} aria-label="Eliminar"><Icon name="trash" size={18} /></button>}
            </div>
          ))}
        </div>
      )}
      <div className="row">
        <button type="button" className="btn grow" disabled={busy} onClick={() => file.current?.click()}><Icon name="camera" size={18} />{busy ? "Subiendo…" : "Subir foto o video"}</button>
        <input ref={file} type="file" hidden accept="image/*,video/mp4,video/webm,video/quicktime" onChange={subir} />
      </div>
      <div className="row">
        <input className="input grow" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="Link de YouTube o Vimeo" inputMode="url" />
        <button type="button" className="btn" disabled={busy || !url.trim()} onClick={link}><Icon name="plus" size={18} /></button>
      </div>
    </div>
  );
}
