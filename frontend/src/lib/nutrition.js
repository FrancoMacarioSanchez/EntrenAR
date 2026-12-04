// Utilidades del módulo de nutrición.
export const MEALS = [
  ["desayuno", "Desayuno"], ["almuerzo", "Almuerzo"], ["merienda", "Merienda"], ["cena", "Cena"], ["colacion", "Colación"],
];
export const MEAL_LABEL = Object.fromEntries(MEALS);
export const MACRO_COLORS = { protein: "#3b82f6", carbs: "#f59e0b", fat: "#ec4899" };

export function guessMeal(date = new Date()) {
  const h = date.getHours();
  if (h < 11) return "desayuno";
  if (h < 15.5) return "almuerzo";
  if (h < 19.5) return "merienda";
  return "cena";
}

export const r1 = (v) => Math.round((Number(v) || 0) * 10) / 10;

export function scale(per100, grams) {
  const g = (Number(grams) || 0) / 100;
  return {
    kcal: r1(per100.kcal * g), protein: r1(per100.protein * g), carbs: r1(per100.carbs * g), fat: r1(per100.fat * g),
    fiber: per100.fiber == null ? null : r1(per100.fiber * g),
  };
}

export function sum(items, pick = (i) => i) {
  const t = { kcal: 0, protein: 0, carbs: 0, fat: 0 };
  for (const it of items) { const m = pick(it); for (const k in t) t[k] += Number(m?.[k]) || 0; }
  for (const k in t) t[k] = r1(t[k]);
  return t;
}

// Ítem del borrador a partir de un alimento del catálogo.
export function itemFromFood(food, grams) {
  const g = grams ?? food.last_grams ?? food.portions?.[0]?.grams ?? 100;
  return { key: crypto.randomUUID?.() || String(Math.random()), food_id: food.id, food, name: food.name, grams: g,
    portion: "", per100: food.per100, source: "catalogo" };
}

// Ítems de la IA → borrador editable.
export function itemsFromAI(items) {
  return items.map((it) => ({ ...it, key: crypto.randomUUID?.() || String(Math.random()), original_food_id: it.food_id }));
}

// Payload para el backend (los macros de catálogo se recalculan allá; solo se mandan per100 si no hay alimento).
export function toPayload(items) {
  return items.map((it) => ({
    food_id: it.food_id || null, name: it.name, grams: Number(it.grams), portion: it.portion || "",
    per100: it.food_id ? undefined : it.per100, from_ai: it.source === "ia",
    ai_term: it.ai_term, changed: !!it.ai_term && it.food_id && it.food_id !== it.original_food_id,
  }));
}

// Achica la foto en el teléfono antes de subirla (768 px alcanzan para reconocer comida y ahorran datos).
export async function compressImage(file, max = 768, quality = 0.82) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = url; });
    const s = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(img.naturalWidth * s); c.height = Math.round(img.naturalHeight * s);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    const blob = await new Promise((res) => c.toBlob(res, "image/jpeg", quality));
    return { blob: blob || file, preview: c.toDataURL("image/jpeg", 0.7) };
  } catch {
    return { blob: file, preview: null };
  } finally { URL.revokeObjectURL(url); }
}

// Dictado por voz (Chrome / Android / Safari reciente). Devuelve null si el navegador no lo soporta.
// onText recibe todo lo dictado desde start() (confirmado + lo que se está reconociendo).
// continuous: sigue escuchando entre pausas hasta llamar a stop(). En vez del modo continuo nativo (que en
// Android repite frases y que Chrome corta solo tras un silencio) se reinicia una sesión corta cada vez que termina.
// onError recibe un mensaje legible cuando el dictado no puede seguir (permiso denegado, sin red, sin micrófono).
const DICTATION_ERRORS = {
  "not-allowed": "Permití el uso del micrófono en el navegador para dictar.",
  "service-not-allowed": "Permití el uso del micrófono en el navegador para dictar.",
  "audio-capture": "No se encontró un micrófono.",
  network: "El dictado necesita conexión a internet.",
  "language-not-supported": "Tu navegador no permite dictar en español.",
};

export const dictationSupported = () => !!(window.SpeechRecognition || window.webkitSpeechRecognition);

export function createDictation({ onText, onEnd, onError, continuous = false }) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return null;
  let finals = "";      // texto confirmado de sesiones anteriores y de la actual
  let stopped = false;
  let rec = null;
  let fails = [];       // reinicios fallidos recientes, para no entrar en bucle

  const emit = (interim = "") => onText([finals, interim].filter(Boolean).join(" ").replace(/\s+/g, " ").trim());
  const finish = () => { if (rec) { rec.onend = rec.onerror = rec.onresult = null; } rec = null; onEnd?.(); };

  const session = () => {
    const r = new SR();
    r.lang = "es-AR"; r.interimResults = true; r.continuous = false;
    let heard = false;
    r.onresult = (e) => {
      heard = true;
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript.trim();
        if (!t) continue;
        if (e.results[i].isFinal) finals = finals ? `${finals} ${t}` : t;
        else interim = interim ? `${interim} ${t}` : t;
      }
      emit(interim);
    };
    r.onerror = (e) => {
      const msg = DICTATION_ERRORS[e.error];
      if (msg) { stopped = true; onError?.(msg); }
    };
    r.onend = () => {
      emit();
      if (stopped || !continuous) { finish(); return; }
      const now = Date.now();
      fails = heard ? [] : fails.filter((t) => now - t < 4000).concat(now);
      if (fails.length > 3) { finish(); return; }   // se corta enseguida una y otra vez: no insistir
      try { rec = session(); rec.start(); } catch { finish(); }
    };
    return r;
  };

  return {
    start() {
      stopped = false; finals = ""; fails = [];
      rec = session();
      try { rec.start(); } catch { onError?.("No se pudo iniciar el dictado. Probá de nuevo."); finish(); }
    },
    stop() {
      stopped = true;
      try { rec?.stop(); } catch { finish(); }
    },
  };
}

export const barcodeSupported = () => "BarcodeDetector" in window;
export const BARCODE_FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e"];
