"""Borrador de rutina a partir de un dictado (texto libre) usando Gemini.

Gemini arma la estructura (días, ejercicios, series, reps…) eligiendo ejercicios del catálogo del gimnasio por id.
build_draft() valida y normaliza la respuesta: nada de lo que devuelve la IA se guarda sin que el entrenador lo revise
en el armador de rutinas.
"""
import difflib
import re
import unicodedata

from django.conf import settings

from apps.nutrition import gemini

from .models import TECNICAS, Exercise

GeminiError = gemini.GeminiError

_INT0 = {"type": "integer", "minimum": 0}
_NUM0 = {"type": "number", "minimum": 0}

SCHEMA = {
    "type": "object",
    "properties": {
        "is_routine": {"type": "boolean", "description": "false si el texto no describe ejercicios ni una rutina"},
        "name": {"type": "string", "description": "Nombre corto de la rutina, ej: 'Hipertrofia PPL'"},
        "goal": {"type": "string", "description": "Objetivo si se menciona (o vacío)"},
        "notes": {"type": "string", "description": "Indicaciones generales dictadas: calentamiento, cardio, progresión"},
        "days": {
            "type": "array",
            "maxItems": 7,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Ej: 'Día A - Pecho y tríceps'"},
                    "notes": {"type": "string"},
                    "exercises": {
                        "type": "array",
                        "maxItems": 20,
                        "items": {
                            "type": "object",
                            "properties": {
                                "exercise_id": {"type": "integer", "minimum": 0,
                                                "description": "id del catálogo; 0 si no hay un equivalente"},
                                "spoken_name": {"type": "string", "description": "El ejercicio como lo dijo la persona"},
                                "sets": _INT0,
                                "reps_min": _INT0,
                                "reps_max": _INT0,
                                "to_failure": {"type": "boolean"},
                                "duration_seconds": _INT0,
                                "rest_seconds": _INT0,
                                "target_weight": _NUM0,
                                "rpe_target": _NUM0,
                                "rir_target": _INT0,
                                "tempo": {"type": "string"},
                                "superset_group": {"type": "string"},
                                "technique": {"type": "string", "enum": [""] + [k for k, _ in TECNICAS]},
                                "notes": {"type": "string"},
                            },
                            "required": ["exercise_id", "spoken_name", "sets", "reps_min", "reps_max", "to_failure",
                                         "duration_seconds", "rest_seconds", "target_weight", "rpe_target",
                                         "rir_target", "tempo", "superset_group", "technique", "notes"],
                        },
                    },
                },
                "required": ["name", "notes", "exercises"],
            },
        },
        "warnings": {"type": "array", "maxItems": 5, "items": {"type": "string"},
                     "description": "Avisos cortos para el entrenador si algo del dictado fue ambiguo"},
    },
    "required": ["is_routine", "name", "goal", "notes", "days", "warnings"],
}

SYSTEM = """Sos un entrenador personal argentino que pasa a la app del gimnasio una rutina que otro entrenador dictó.
Tu tarea: convertir el dictado en días y ejercicios con series, repeticiones y descanso.

Reglas:
- Respetá lo dictado. No agregues ejercicios, días ni series que no se mencionan.
- exercise_id: elegí SOLO ids de la lista CATÁLOGO. Aceptá sinónimos y nombres coloquiales (ej: "pecho plano" →
  press de banca plano con barra; "jalón" → jalón al pecho). Si el equipamiento dictado no coincide (mancuernas vs
  barra) preferí el que coincida. Si no hay un equivalente razonable: exercise_id=0.
- spoken_name: siempre, como lo dijo la persona.
- Días: si no se nombran, usá "Día A", "Día B"… Agregá el grupo muscular si se menciona ("Día A - Piernas").
- "4 de 10", "4 por 10", "4x10" → sets=4, reps_min=10, reps_max=10. "8 a 12" → reps_min=8, reps_max=12.
- "al fallo" → to_failure=true (reps en 0 si no se dicen). Ejercicios por tiempo ("plancha 45 segundos") →
  duration_seconds y reps en 0.
- Descanso: "minuto y medio" → 90, "2 minutos" → 120. Si se dice para todo el día o la rutina, aplicalo a cada ejercicio.
- Superseries/biseries: mismo superset_group con letra ("A", "B"…) en los ejercicios que van juntos; si no, vacío.
- Técnicas: dropset → drop, rest pause → restpause, myo reps → myo, cluster, AMRAP → amrap, negativas, parciales,
  con pausa → pausa, 21s. Si no se menciona, vacío.
- Valores no mencionados: sets=3, reps_min=8, reps_max=12, rest_seconds=90 (sin reps si es por tiempo o al fallo);
  target_weight, rpe_target y rir_target en 0; tempo y notes vacíos.
- notes del ejercicio: solo aclaraciones dictadas (agarre, ángulo, cadencia). Cortas.
- warnings: una frase por cada cosa ambigua o que no pudiste ubicar en el catálogo. Si no hay, lista vacía.
- Si el texto no describe una rutina: is_routine=false y days vacío.
Respondé siempre en español."""


def catalog_text(exercises):
    return "\n".join(f"{e.pk}|{e.name}|{e.get_muscle_group_display()}|{e.get_equipment_display()}"
                     for e in exercises)


def generate(text, exercises):
    """Llama a Gemini con el dictado y el catálogo. Devuelve (data, meta)."""
    if not gemini.is_configured():
        if settings.DEBUG:
            return demo_response(exercises), {"model": "demo", "tokens_in": 0, "tokens_out": 0, "latency_ms": 0,
                                              "demo": True}
        raise GeminiError("La IA no está configurada en este servidor.")
    prompt = (f"CATÁLOGO (id|nombre|grupo|equipamiento):\n{catalog_text(exercises)}\n\n"
              f"DICTADO DEL ENTRENADOR:\n«{text}»")
    return gemini.call([prompt], SYSTEM, SCHEMA, max_output_tokens=8192, messages={
        "timeout": "La IA tardó demasiado en responder. Probá de nuevo en un momento o armá la rutina a mano.",
        "failed": "No se pudo armar la rutina. Probá de nuevo o armala a mano.",
        "bad_json": "La IA no pudo interpretar el dictado. Probá dictarlo de nuevo con más detalle.",
    })


# ------------------------------------------------------------------ normalización

def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _int(v, lo, hi):
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    if n <= 0:
        return None
    return max(lo, min(hi, n))


def _num(v, lo, hi, step=0.5):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n <= 0:
        return None
    return round(max(lo, min(hi, n)) / step) * step


def _txt(v, n):
    return str(v or "").strip()[:n]


def match_exercise(item, by_id, by_name):
    """Ejercicio del catálogo para un ítem de la IA: por id; si no, por nombre parecido; si no, None."""
    ex = by_id.get(item.get("exercise_id") or 0)
    if ex:
        return ex
    spoken = _norm(item.get("spoken_name"))
    if not spoken:
        return None
    if spoken in by_name:
        return by_name[spoken]
    close = difflib.get_close_matches(spoken, list(by_name), n=1, cutoff=0.85)
    return by_name[close[0]] if close else None


def build_draft(data, exercises, exercise_json):
    """Normaliza la respuesta de la IA al formato del armador de rutinas.

    exercise_json: función ex → dict (la del API) para que el frontend reciba el ejercicio completo.
    Los ejercicios sin equivalente quedan con exercise=None y missing_name para que el entrenador los resuelva.
    """
    by_id = {e.pk: e for e in exercises}
    by_name = {_norm(e.name): e for e in exercises}
    valid_tech = {k for k, _ in TECNICAS}
    days = []
    for d_i, d in enumerate((data.get("days") or [])[:7]):
        items = []
        for it in (d.get("exercises") or [])[:20]:
            ex = match_exercise(it, by_id, by_name)
            timed = bool(ex and ex.tracking in (Exercise.Tracking.TIME, Exercise.Tracking.DISTANCE_TIME))
            duration = _int(it.get("duration_seconds"), 5, 3600)
            if timed and not duration:
                duration = 45
            reps_min = None if timed else _int(it.get("reps_min"), 1, 100)
            reps_max = None if timed else _int(it.get("reps_max"), 1, 100)
            if reps_min and reps_max and reps_max < reps_min:
                reps_min, reps_max = reps_max, reps_min
            reps_min = reps_min or reps_max
            reps_max = reps_max or reps_min
            tech = str(it.get("technique") or "")
            items.append({
                "exercise": exercise_json(ex) if ex else None,
                "missing_name": "" if ex else _txt(it.get("spoken_name"), 100),
                "sets": _int(it.get("sets"), 1, 20) or 3,
                "reps_min": reps_min, "reps_max": reps_max,
                "to_failure": bool(it.get("to_failure")),
                "target_weight": _num(it.get("target_weight"), 0.5, 999, step=0.25),
                "duration_seconds": duration,
                "rest_seconds": _int(it.get("rest_seconds"), 10, 600) or 90,
                "tempo": _txt(it.get("tempo"), 12),
                "rpe_target": _num(it.get("rpe_target"), 1, 10),
                "rir_target": _int(it.get("rir_target"), 1, 10),
                "superset_group": _txt(it.get("superset_group"), 2).upper(),
                "technique": tech if tech in valid_tech else "",
                "notes": _txt(it.get("notes"), 250),
            })
        if items:
            days.append({"name": _txt(d.get("name"), 60) or f"Día {chr(65 + d_i)}",
                         "notes": _txt(d.get("notes"), 200), "exercises": items})
    warnings = [_txt(w, 200) for w in (data.get("warnings") or [])[:5] if str(w or "").strip()]
    return {
        "name": _txt(data.get("name"), 100), "goal": _txt(data.get("goal"), 120),
        "notes": _txt(data.get("notes"), 2000), "days": days, "warnings": warnings,
        "unmatched_count": sum(1 for d in days for e in d["exercises"] if e["exercise"] is None),
    }


def demo_response(exercises):
    """Respuesta fija para desarrollar sin API key (solo con DEBUG=1)."""
    ids = [e.pk for e in list(exercises)[:4]]
    ids += [0] * (4 - len(ids))
    row = {"sets": 3, "reps_min": 8, "reps_max": 12, "to_failure": False, "duration_seconds": 0, "rest_seconds": 90,
           "target_weight": 0, "rpe_target": 0, "rir_target": 0, "tempo": "", "superset_group": "", "technique": "",
           "notes": ""}
    return {
        "is_routine": True, "name": "Rutina demo", "goal": "", "notes": "Modo demo: configurá GEMINI_API_KEY.",
        "days": [
            {"name": "Día A", "notes": "", "exercises": [
                {**row, "exercise_id": ids[0], "spoken_name": "ejercicio 1", "sets": 4},
                {**row, "exercise_id": ids[1], "spoken_name": "ejercicio 2"},
            ]},
            {"name": "Día B", "notes": "", "exercises": [
                {**row, "exercise_id": ids[2], "spoken_name": "ejercicio 3", "to_failure": True},
                {**row, "exercise_id": 0, "spoken_name": "Ejercicio inventado demo"},
            ]},
        ],
        "warnings": ["Respuesta de demostración."],
    }
