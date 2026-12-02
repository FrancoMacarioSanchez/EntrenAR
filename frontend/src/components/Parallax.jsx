import { useEffect, useRef } from "react";

/**
 * Parallax liviano: deja en el elemento las variables CSS --px y --py (posición del mouse, de -1 a 1)
 * y --sy (scroll en px). Cada capa se mueve según su profundidad con
 *   transform: translate3d(calc(var(--px) * var(--d) * 1px), calc(var(--py) * var(--d) * 1px + var(--sy) * var(--s)), 0)
 * Con «reducir movimiento» queda quieto. En el celular (sin mouse) usa solo el scroll.
 */
export function useParallax(enabled = true) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || !enabled || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let tx = 0, ty = 0, x = 0, y = 0, sy = window.scrollY, raf = 0;
    const tick = () => {
      x += (tx - x) * 0.08; y += (ty - y) * 0.08; // suavizado
      el.style.setProperty("--px", x.toFixed(4));
      el.style.setProperty("--py", y.toFixed(4));
      el.style.setProperty("--sy", `${sy}px`);
      raf = Math.abs(tx - x) + Math.abs(ty - y) > 0.001 ? requestAnimationFrame(tick) : 0;
    };
    const kick = () => { if (!raf) raf = requestAnimationFrame(tick); };
    const move = (e) => {
      if (e.pointerType && e.pointerType !== "mouse") return;
      tx = (e.clientX / window.innerWidth) * 2 - 1;
      ty = (e.clientY / window.innerHeight) * 2 - 1;
      kick();
    };
    const scroll = () => { sy = window.scrollY; kick(); };
    window.addEventListener("pointermove", move, { passive: true });
    window.addEventListener("scroll", scroll, { passive: true });
    kick();
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("scroll", scroll);
      cancelAnimationFrame(raf);
      ["--px", "--py", "--sy"].forEach((v) => el.style.removeProperty(v));
    };
  }, [enabled]);
  return ref;
}
