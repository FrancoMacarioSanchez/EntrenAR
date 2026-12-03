import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, del } from "../lib/api";
import Icon from "./Icon";
import { useToast } from "./Toast";

/** Galería de técnica: fotos, videos subidos y videos de YouTube/Vimeo, uno grande y miniaturas abajo. */
export function MediaGallery({ items = [] }) {
  const [i, setI] = useState(0);
  const [grande, setGrande] = useState(null);
  if (!items.length) return null;
  const k0 = Math.min(i, items.length - 1);
  const actual = items[k0];
  return (
    <div className="mg">
      <div className="mg-stage" key={`${actual.kind}-${actual.src}`}>
        <MediaView item={actual} onOpen={() => setGrande(k0)} />
        {actual.kind !== "link" && <button type="button" className="mg-expand" onClick={() => setGrande(k0)} aria-label="Ver en pantalla completa">
          <Icon name="expand" size={16} /></button>}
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
      {grande != null && <MediaLightbox items={items} start={grande} onClose={() => setGrande(null)} />}
    </div>
  );
}

/** Miniaturas chicas en fila; tocar una abre la vista previa en pantalla completa. */
export function MediaStrip({ items = [], max = 4 }) {
  const [grande, setGrande] = useState(null);
  if (!items.length) return null;
  const visibles = items.slice(0, max);
  return (
    <div className="mstrip">
      {visibles.map((m, k) => (
        <button key={k} type="button" className="mstrip-it" onClick={() => setGrande(k)}
          aria-label={`Ver ${m.kind === "image" ? "foto" : "video"} ${k + 1} de ${items.length}`}>
          {m.thumb ? <img src={m.thumb} alt="" loading="lazy" /> : <Icon name={m.kind === "image" ? "image" : m.kind === "link" ? "link" : "play"} size={18} />}
          {(m.kind === "video" || m.kind === "embed") && <span className="mg-play"><Icon name="play" size={11} /></span>}
          {k === visibles.length - 1 && items.length > max && <span className="mstrip-more">+{items.length - max}</span>}
        </button>
      ))}
      {grande != null && <MediaLightbox items={items} start={grande} onClose={() => setGrande(null)} />}
    </div>
  );
}

/** Vista previa a pantalla completa: flechas, deslizar con el dedo, Escape para cerrar. */
export function MediaLightbox({ items, start = 0, onClose }) {
  const [i, setI] = useState(start);
  const toque = useRef(null);
  const n = items.length;
  const ir = (d) => setI((x) => (x + d + n) % n);
  useEffect(() => {
    const k = (e) => {
      if (e.key === "Escape") { e.stopPropagation(); onClose(); }
      else if (e.key === "ArrowRight") ir(1);
      else if (e.key === "ArrowLeft") ir(-1);
    };
    document.addEventListener("keydown", k, true);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", k, true); document.body.style.overflow = prev; };
  }, [onClose]); // eslint-disable-line react-hooks/exhaustive-deps
  const it = items[i];
  return createPortal(
    <div className="lbox" role="dialog" aria-modal="true" aria-label="Vista previa"
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onTouchStart={(e) => { toque.current = e.touches[0].clientX; }}
      onTouchEnd={(e) => {
        if (toque.current == null || n < 2) return;
        const dx = e.changedTouches[0].clientX - toque.current;
        toque.current = null;
        if (Math.abs(dx) > 50) ir(dx < 0 ? 1 : -1);
      }}>
      <button type="button" className="lbox-x" onClick={onClose} aria-label="Cerrar"><Icon name="x" /></button>
      <div className="lbox-stage" key={i} onClick={(e) => e.target === e.currentTarget && onClose()}>
        <MediaView item={it} grande />
      </div>
      {(it.caption || n > 1) && <div className="lbox-pie">
        {it.caption && <span>{it.caption}</span>}
        {n > 1 && <small>{i + 1} / {n}</small>}
      </div>}
      {n > 1 && <>
        <button type="button" className="lbox-nav prev" onClick={() => ir(-1)} aria-label="Anterior"><Icon name="back" /></button>
        <button type="button" className="lbox-nav next" onClick={() => ir(1)} aria-label="Siguiente"><Icon name="next" /></button>
      </>}
    </div>,
    document.body,
  );
}

function MediaView({ item, onOpen, grande }) {
  if (item.kind === "image") return <img src={item.src} alt={item.caption || ""} onClick={onOpen} style={onOpen ? { cursor: "zoom-in" } : undefined} />;
  if (item.kind === "video") return <video src={item.src} controls playsInline preload="metadata" autoPlay={!!grande} />;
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
  const [grande, setGrande] = useState(null);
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
              <button type="button" className="mm-prev" onClick={() => setGrande(k)} aria-label="Vista previa">
                {m.thumb ? <img src={m.thumb} alt="" /> : <span className="mm-ico"><Icon name={m.kind === "link" ? "link" : "play"} size={18} /></span>}
              </button>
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
      {grande != null && <MediaLightbox items={items} start={grande} onClose={() => setGrande(null)} />}
    </div>
  );
}
