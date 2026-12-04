"""Normalización del borrador de rutina por voz (no usa base de datos ni la IA)."""
from django.test import SimpleTestCase

from .ai_draft import build_draft
from .models import Exercise


def ex(pk, name, tracking="weight_reps"):
    return Exercise(pk=pk, name=name, muscle_group="chest", tracking=tracking)


CATALOG = [ex(1, "Press de banca plano con barra"), ex(2, "Sentadilla con barra"), ex(3, "Plancha", tracking="time")]


def item(**kw):
    base = {"exercise_id": 0, "spoken_name": "", "sets": 3, "reps_min": 8, "reps_max": 12, "to_failure": False,
            "duration_seconds": 0, "rest_seconds": 90, "target_weight": 0, "rpe_target": 0, "rir_target": 0,
            "tempo": "", "superset_group": "", "technique": "", "notes": ""}
    return {**base, **kw}


def draft(*exercises, days=None):
    data = {"is_routine": True, "name": "R", "goal": "", "notes": "", "warnings": [],
            "days": days if days is not None else [{"name": "Día A", "notes": "", "exercises": list(exercises)}]}
    return build_draft(data, CATALOG, lambda e: {"id": e.pk, "name": e.name, "tracking": e.tracking})


class BuildDraftTests(SimpleTestCase):
    def test_match_by_id(self):
        d = draft(item(exercise_id=2, spoken_name="sentadilla"))
        self.assertEqual(d["days"][0]["exercises"][0]["exercise"]["id"], 2)
        self.assertEqual(d["unmatched_count"], 0)

    def test_unknown_id_falls_back_to_fuzzy_name(self):
        d = draft(item(exercise_id=999, spoken_name="Press de banca plano con barra."))
        self.assertEqual(d["days"][0]["exercises"][0]["exercise"]["id"], 1)

    def test_unmatched_keeps_spoken_name(self):
        d = draft(item(exercise_id=0, spoken_name="Hip thrust en máquina rara"))
        e = d["days"][0]["exercises"][0]
        self.assertIsNone(e["exercise"])
        self.assertEqual(e["missing_name"], "Hip thrust en máquina rara")
        self.assertEqual(d["unmatched_count"], 1)

    def test_clamps_and_cleans_values(self):
        e = draft(item(exercise_id=1, sets=99, reps_min=15, reps_max=6, rest_seconds=5000, technique="inventada",
                       superset_group="a", rpe_target=12, notes="x" * 400))["days"][0]["exercises"][0]
        self.assertEqual(e["sets"], 20)
        self.assertEqual((e["reps_min"], e["reps_max"]), (6, 15))
        self.assertEqual(e["rest_seconds"], 600)
        self.assertEqual(e["technique"], "")
        self.assertEqual(e["superset_group"], "A")
        self.assertEqual(e["rpe_target"], 10)
        self.assertEqual(len(e["notes"]), 250)

    def test_zero_means_empty(self):
        e = draft(item(exercise_id=1, target_weight=0, rir_target=0, reps_min=10, reps_max=0))["days"][0]["exercises"][0]
        self.assertIsNone(e["target_weight"])
        self.assertIsNone(e["rir_target"])
        self.assertEqual((e["reps_min"], e["reps_max"]), (10, 10))

    def test_timed_exercise_uses_duration(self):
        e = draft(item(exercise_id=3, reps_min=10, reps_max=12, duration_seconds=0))["days"][0]["exercises"][0]
        self.assertIsNone(e["reps_min"])
        self.assertEqual(e["duration_seconds"], 45)

    def test_empty_days_dropped_and_unnamed_days_lettered(self):
        d = draft(days=[{"name": "Vacío", "notes": "", "exercises": []},
                        {"name": "", "notes": "", "exercises": [item(exercise_id=1)]}])
        self.assertEqual(len(d["days"]), 1)
        self.assertEqual(d["days"][0]["name"], "Día B")


# ------------------------------------------------------------------ esquema y llamada a Gemini
def _walk(node, depth=0):
    """Recorre el esquema devolviendo (nodo, profundidad de objetos)."""
    if isinstance(node, dict):
        yield node, depth
        for k, v in node.items():
            yield from _walk(v, depth + (1 if k == "properties" else 0))
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, depth)


class SchemaTests(SimpleTestCase):
    def test_schema_sin_enums_ni_restricciones(self):
        from .ai_draft import SCHEMA

        for node, _ in _walk(SCHEMA):
            self.assertNotIn("enum", node)
            for k in ("minimum", "maximum", "maxItems", "minItems", "pattern"):
                self.assertNotIn(k, node)

    def test_schema_profundidad_acotada(self):
        from .ai_draft import SCHEMA

        self.assertLessEqual(max(d for _, d in _walk(SCHEMA)), 3)


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes, self.configs = list(outcomes), []

    def generate_content(self, model, contents, config):
        self.configs.append(config.response_json_schema)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


class FakeResp:
    def __init__(self, text):
        self.text, self.usage_metadata, self.candidates = text, None, []


def _api_error(code, message):
    from google.genai import errors

    return errors.APIError(code, {"error": {"code": code, "message": message, "status": "X"}})


class CallTests(SimpleTestCase):
    def run_call(self, outcomes):
        from unittest import mock

        from apps.nutrition import gemini

        fake = mock.Mock()
        fake.models = FakeModels(outcomes)
        with mock.patch.object(gemini, "_get_client", return_value=fake), \
                self.settings(GEMINI_MODEL="m", GEMINI_FALLBACK_MODEL="", GEMINI_THINKING_LEVEL="",
                              GEMINI_TIMEOUT_S=30):
            return gemini.call(["hola"], "sys", {"type": "object"}, messages={"failed": "falló"}), fake.models

    def test_reintenta_sin_esquema_si_gemini_lo_rechaza(self):
        (data, _), models = self.run_call([_api_error(400, "Invalid schema: enum value cannot be empty"),
                                           FakeResp('```json\n{"is_routine": true}\n```')])
        self.assertEqual(data, {"is_routine": True})
        self.assertEqual(models.configs[0], {"type": "object"})
        self.assertIsNone(models.configs[1])

    def test_error_guarda_detalle_tecnico(self):
        from apps.nutrition.gemini import GeminiError

        with self.assertRaises(GeminiError) as cm:
            self.run_call([_api_error(400, "Request contains an invalid argument."),
                           _api_error(400, "Request contains an invalid argument.")])
        self.assertEqual(str(cm.exception), "falló")
        self.assertIn("400", cm.exception.detail)
        self.assertIn("invalid argument", cm.exception.detail)

    def test_clave_invalida_mensaje_claro(self):
        from apps.nutrition.gemini import GeminiError

        with self.assertRaises(GeminiError) as cm:
            self.run_call([_api_error(403, "API key not valid")])
        self.assertIn("clave", str(cm.exception))


class LooseJsonTests(SimpleTestCase):
    def test_tipos_sueltos_sin_esquema(self):
        d = draft(item(exercise_id="2", sets="2", reps_min="3", reps_max="3", to_failure="false"),
                  "texto suelto", days=None)
        e = d["days"][0]["exercises"][0]
        self.assertEqual(e["exercise"]["id"], 2)
        self.assertEqual((e["sets"], e["reps_min"], e["reps_max"], e["to_failure"]), (2, 3, 3, False))
        self.assertEqual(len(d["days"][0]["exercises"]), 1)

    def test_transcript_en_borrador(self):
        data = {"is_routine": True, "transcript": "Sentadilla 4 de 8", "days": [
            {"name": "Día A", "exercises": [item(exercise_id=2)]}]}
        d = build_draft(data, CATALOG, lambda e: {"id": e.pk})
        self.assertEqual(d["transcript"], "Sentadilla 4 de 8")

    def test_days_no_lista(self):
        d = build_draft({"is_routine": True, "days": "nada", "warnings": "x"}, CATALOG, lambda e: {"id": e.pk})
        self.assertEqual((d["days"], d["warnings"]), ([], []))
