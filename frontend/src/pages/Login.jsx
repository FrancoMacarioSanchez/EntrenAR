import { useEffect, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import Icon from "../components/Icon";
import { useParallax } from "../components/Parallax";
import { useAuth } from "../state/auth";

// Si el servidor todavía no manda el tema (versión vieja de la API), el login se ve como siempre.
const TEMA_BASE = {
  estilo: "escena", animacion: true, mostrar_tarjetas: true, bajada: "Tu entrenamiento, tus récords y tu progreso en un solo lugar.",
  tarjetas: [
    { icono: "fire", titulo: "12 días", texto: "seguidos entrenando", color: "#f97316" },
    { icono: "trophy", titulo: "Nuevo récord", texto: "Sentadilla · 100 kg", color: "#eab308" },
    { icono: "chart", titulo: "+8 %", texto: "fuerza este mes", color: "#16a34a" },
  ],
};

/** Variables CSS del tema que configura el gimnasio en el panel (Configuración → Apariencia del login). */
function variables(t) {
  const v = {};
  if (t.desde) v["--login-from"] = t.desde;
  if (t.color_hasta) v["--login-to"] = t.color_hasta;
  if (t.color_texto) v["--login-ink"] = t.color_texto;
  if (t.boton) v["--login-btn"] = t.boton;
  if (t.fuente_titulos) v["--login-font-title"] = `'${t.fuente_titulos}'`;
  if (t.fuente_textos) v["--login-font"] = `'${t.fuente_textos}'`;
  if (t.radio_tarjeta) v["--login-r-card"] = t.radio_tarjeta;
  if (t.radio_boton) v["--login-r-btn"] = t.radio_boton;
  if (t.oscurecer_foto != null) v["--login-shade"] = (t.oscurecer_foto / 100).toFixed(2);
  if (t.foto) v["--login-photo"] = `url("${t.foto}")`;
  return v;
}

function useFuentes(url) {
  useEffect(() => {
    if (!url) return;
    let link = document.getElementById("login-fonts");
    if (!link) {
      link = document.createElement("link");
      link.id = "login-fonts"; link.rel = "stylesheet";
      document.head.appendChild(link);
    }
    link.href = url;
  }, [url]);
}

export default function Login() {
  const { me, login, gym } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const tema = { ...TEMA_BASE, ...(gym?.login || {}) };
  const scene = useParallax(tema.animacion !== false);
  useFuentes(tema.fuentes_url);
  const from = loc.state?.from || "/";
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  if (me) return <Navigate to={from} replace />;

  const checkin = from.startsWith("/ingreso");
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try { await login(u.trim(), p); nav(from, { replace: true }); }
    catch (e2) { setErr(e2.message); }
    finally { setBusy(false); }
  };
  return (
    <div className="login tema" ref={scene} style={variables(tema)}>
      <section className={`login-art estilo-${tema.estilo}${tema.animacion === false ? " quieto" : ""}`}>
        {/* capas del parallax: más profundidad = se mueve más */}
        <div className="px l-photo" style={{ "--d": 6, "--s": 0.25 }} />
        <div className="px l-glow" style={{ "--d": 10, "--s": 0.15 }} />
        <div className="px l-grid" style={{ "--d": 6, "--s": 0.3 }} />
        <div className="px l-blobs" style={{ "--d": 22, "--s": 0.2 }}><i className="blob b1" /><i className="blob b2" /><i className="blob b3" /></div>
        <div className="px l-rings" style={{ "--d": 36, "--s": 0.35 }}><i className="ring r1" /><i className="ring r2" /></div>
        {tema.mostrar_tarjetas && tema.tarjetas?.length > 0 && (
          <div className="px l-cards" style={{ "--d": 54, "--s": 0.5 }} aria-hidden="true">
            {tema.tarjetas.map((c, i) => (
              <div key={i} className={`glass g${i + 1}`}>
                <span className="gi" style={{ background: c.color }}><Icon name={c.icono} size={16} /></span>
                <span><b>{c.titulo}</b>{c.texto && <small>{c.texto}</small>}</span>
              </div>
            ))}
          </div>
        )}
        <div className="login-brand">
          {gym?.logo ? <img src={gym.logo} alt="" className="login-logo" /> : <div className="login-logo letter">{gym?.name?.[0] || "E"}</div>}
          <h1>{tema.titulo || gym?.name || "EntrenAR"}</h1>
          <p>{checkin ? "Ingresá con tu usuario para registrar tu entrada al gimnasio." : tema.bajada}</p>
        </div>
      </section>

      <div className="login-side">
        <form className="login-form" onSubmit={submit}>
          <div className="login-head">
            <h2>{checkin ? "Registrá tu entrada" : "Ingresá"}</h2>
            <p className="muted">{checkin ? "Con tu usuario o DNI." : "Alumnos y entrenadores del gimnasio."}</p>
          </div>
          <label className="field"><span>Usuario, email o DNI</span>
            <input className="input lg" value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" autoCapitalize="none" required /></label>
          <label className="field"><span>Contraseña</span>
            <div className="pass"><input className="input lg" type={show ? "text" : "password"} value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required />
              <button type="button" className="icon-btn" onClick={() => setShow(!show)} aria-label={show ? "Ocultar contraseña" : "Mostrar contraseña"}><Icon name={show ? "x" : "info"} size={18} /></button></div></label>
          {err && <div className="alert bad">{err}</div>}
          <button className="btn primary lg block" disabled={busy}>{busy ? "Ingresando…" : "Ingresar"}</button>
          <a className="forgot-link" href="/cuenta/olvide/?app=1">¿Olvidaste tu contraseña?</a>
          <small className="muted center">¿Primera vez? Tu usuario y contraseña inicial es tu DNI. Si no funciona, pedilo en recepción.</small>
          {gym?.signup_enabled && !checkin && (
            <a className="signup-link" href="/alta/"><Icon name="user" size={18} /><span><b>¿Todavía no sos socio?</b><small>Pedí tu alta online y elegí tu plan</small></span><Icon name="next" size={18} /></a>
          )}
        </form>
      </div>
    </div>
  );
}
