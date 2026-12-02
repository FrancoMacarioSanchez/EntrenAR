import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import Icon from "../components/Icon";
import { useParallax } from "../components/Parallax";
import { useAuth } from "../state/auth";

export default function Login() {
  const { me, login, gym } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const scene = useParallax();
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
    <div className="login" ref={scene}>
      <section className="login-art">
        {/* capas del parallax: más profundidad = se mueve más */}
        <div className="px l-glow" style={{ "--d": 10, "--s": 0.15 }} />
        <div className="px l-grid" style={{ "--d": 6, "--s": 0.3 }} />
        <div className="px l-blobs" style={{ "--d": 22, "--s": 0.2 }}><i className="blob b1" /><i className="blob b2" /><i className="blob b3" /></div>
        <div className="px l-rings" style={{ "--d": 36, "--s": 0.35 }}><i className="ring r1" /><i className="ring r2" /></div>
        <div className="px l-cards" style={{ "--d": 54, "--s": 0.5 }} aria-hidden="true">
          <div className="glass g1"><span className="gi fire"><Icon name="fire" size={16} /></span><span><b>12 días</b><small>seguidos entrenando</small></span></div>
          <div className="glass g2"><span className="gi gold"><Icon name="trophy" size={16} /></span><span><b>Nuevo récord</b><small>Sentadilla · 100 kg</small></span></div>
          <div className="glass g3"><span className="gi ok"><Icon name="chart" size={16} /></span><span><b>+8 %</b><small>fuerza este mes</small></span></div>
        </div>
        <div className="login-brand">
          {gym?.logo ? <img src={gym.logo} alt="" className="login-logo" /> : <div className="login-logo letter">{gym?.name?.[0] || "E"}</div>}
          <h1>{gym?.name || "EntrenAR"}</h1>
          <p>{checkin ? "Ingresá con tu usuario para registrar tu entrada al gimnasio." : "Tu entrenamiento, tus récords y tu progreso en un solo lugar."}</p>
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
          <small className="muted center">¿Primera vez? Tu usuario y contraseña inicial es tu DNI. Si no funciona, pedilo en recepción.</small>
        </form>
      </div>
    </div>
  );
}
