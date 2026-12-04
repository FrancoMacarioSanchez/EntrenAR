// Grabación de audio del micrófono (para mandar el dictado completo a la IA).
// Funciona en Chrome, Edge, Firefox y Safari/iPhone (iOS 14.3+). Devuelve null si el navegador no puede grabar.

const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus", "audio/aac"];

const MIC_ERRORS = {
  NotAllowedError: "Permití el uso del micrófono en el navegador para dictar.",
  SecurityError: "Permití el uso del micrófono en el navegador para dictar.",
  NotFoundError: "No se encontró un micrófono.",
  NotReadableError: "El micrófono está ocupado por otra app. Cerrala y probá de nuevo.",
  AbortError: "No se pudo usar el micrófono. Probá de nuevo.",
};

export const recordingSupported = () =>
  !!(navigator.mediaDevices?.getUserMedia && typeof window.MediaRecorder !== "undefined");

export const audioExtension = (type = "") =>
  type.includes("mp4") || type.includes("aac") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";

/**
 * Empieza a grabar. Pide permiso del micrófono (lanza Error con un mensaje legible si no se puede).
 * onLevel(0..1): nivel de voz en vivo, para dibujar un medidor (se llama ~60 veces por segundo).
 * maxSecs: corta sola al llegar al tope y llama a onAutoStop.
 * Devuelve { stop(), done }: done resuelve con { blob, secs, type } cuando termina la grabación.
 */
export async function startRecording({ onLevel, maxSecs = 240, onAutoStop } = {}) {
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
  } catch (e) {
    throw new Error(MIC_ERRORS[e?.name] || "No se pudo usar el micrófono.");
  }
  const mimeType = TYPES.find((t) => window.MediaRecorder.isTypeSupported?.(t)) || "";
  let rec;
  try {
    rec = new MediaRecorder(stream, mimeType ? { mimeType, audioBitsPerSecond: 32000 } : undefined);
  } catch {
    rec = new MediaRecorder(stream);
  }
  const chunks = [];
  rec.ondataavailable = (e) => { if (e.data?.size) chunks.push(e.data); };

  // Medidor de nivel: no es imprescindible, si falla se graba igual.
  let ctx = null;
  let raf = 0;
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    ctx = new AC();
    const an = ctx.createAnalyser();
    an.fftSize = 512;
    ctx.createMediaStreamSource(stream).connect(an);
    const buf = new Uint8Array(an.fftSize);
    const tick = () => {
      an.getByteTimeDomainData(buf);
      let peak = 0;
      for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
      onLevel?.(Math.min(1, peak / 64));
      raf = requestAnimationFrame(tick);
    };
    tick();
  } catch { /* sin medidor */ }

  const t0 = Date.now();
  const done = new Promise((resolve) => {
    rec.onstop = () => {
      cancelAnimationFrame(raf);
      ctx?.close().catch(() => {});
      stream.getTracks().forEach((t) => t.stop());
      const type = (rec.mimeType || mimeType || "audio/webm").split(";")[0];
      resolve({ blob: new Blob(chunks, { type }), secs: Math.max(1, Math.round((Date.now() - t0) / 1000)), type });
    };
  });
  const timer = setTimeout(() => {
    if (rec.state !== "inactive") { rec.stop(); onAutoStop?.(); }
  }, maxSecs * 1000);
  rec.start(1000);

  return {
    done,
    stop() {
      clearTimeout(timer);
      if (rec.state !== "inactive") rec.stop();
      return done;
    },
  };
}
