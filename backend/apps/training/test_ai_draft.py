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
