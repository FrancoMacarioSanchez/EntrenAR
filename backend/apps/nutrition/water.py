"""Registro de agua del alumno: vasos del día, meta diaria y la última semana."""
from datetime import timedelta

from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.api.permissions import IsStudent

from .models import NutritionProfile, WaterLog

ML_POR_KG = 35
META_POR_DEFECTO = 2500
MIN_TOMA, MAX_TOMA = 50, 2000


def meta(member):
    """Meta en ml: la que fijó el alumno/entrenador, o 35 ml por kg de peso (redondeada a 250 ml)."""
    perfil = NutritionProfile.objects.filter(member=member).first()
    if perfil and perfil.water_ml:
        return perfil.water_ml
    ultima = member.measurements.exclude(weight_kg__isnull=True).order_by("-date", "-pk").first() \
        if hasattr(member, "measurements") else None
    peso = (ultima.weight_kg if ultima else None) or (perfil.weight_kg if perfil else None)
    if not peso:
        return META_POR_DEFECTO
    return int(min(max(round(float(peso) * ML_POR_KG / 250) * 250, 1500), 4500))


def resumen(member, dia):
    tomas = list(WaterLog.objects.filter(member=member, date=dia))
    objetivo = meta(member)
    desde = dia - timedelta(days=6)
    por_dia = dict(WaterLog.objects.filter(member=member, date__gte=desde, date__lte=dia)
                   .values_list("date").annotate(t=Sum("ml")))
    semana = [{"date": d, "ml": por_dia.get(d, 0)} for d in (desde + timedelta(days=i) for i in range(7))]
    racha, d = 0, dia - timedelta(days=1)
    totales = dict(WaterLog.objects.filter(member=member, date__gte=dia - timedelta(days=60), date__lt=dia)
                   .values_list("date").annotate(t=Sum("ml")))
    while totales.get(d, 0) >= objetivo:
        racha += 1
        d -= timedelta(days=1)
    total = sum(t.ml for t in tomas)
    if total >= objetivo:
        racha += 1
    perfil = NutritionProfile.objects.filter(member=member).only("water_ml").first()
    return {
        "date": dia, "total_ml": total, "goal_ml": objetivo, "custom_goal": bool(perfil and perfil.water_ml),
        "pct": min(round(total * 100 / objetivo), 100) if objetivo else 0,
        "logs": [{"id": t.pk, "ml": t.ml, "time": timezone.localtime(t.created_at).strftime("%H:%M")} for t in tomas],
        "week": semana, "streak": racha,
    }


def _dia(request):
    d = parse_date(str(request.query_params.get("date") or request.data.get("date") or "")) if request else None
    hoy = timezone.localdate()
    return min(d, hoy) if d else hoy


@api_view(["GET", "POST"])
@permission_classes([IsStudent])
def agua(request):
    member = request.user.member
    dia = _dia(request)
    if request.method == "POST":
        try:
            ml = int(request.data.get("ml"))
        except (TypeError, ValueError):
            return Response({"detail": "Indicá cuántos ml tomaste."}, status=400)
        if not MIN_TOMA <= ml <= MAX_TOMA:
            return Response({"detail": f"Entre {MIN_TOMA} y {MAX_TOMA} ml por vez."}, status=400)
        WaterLog.objects.create(member=member, date=dia, ml=ml)
    return Response(resumen(member, dia))


@api_view(["DELETE"])
@permission_classes([IsStudent])
def agua_borrar(request, pk):
    toma = get_object_or_404(WaterLog, pk=pk, member=request.user.member)
    dia = toma.date
    toma.delete()
    return Response(resumen(request.user.member, dia))


@api_view(["POST"])
@permission_classes([IsStudent])
def agua_meta(request):
    """{"goal_ml": 3000} fija la meta; {"goal_ml": null} vuelve a la automática."""
    member = request.user.member
    valor = request.data.get("goal_ml")
    if valor in (None, ""):
        nuevo = None
    else:
        try:
            nuevo = int(valor)
        except (TypeError, ValueError):
            return Response({"detail": "Meta inválida."}, status=400)
        if not 500 <= nuevo <= 8000:
            return Response({"detail": "La meta tiene que estar entre 500 y 8000 ml."}, status=400)
    perfil, _ = NutritionProfile.objects.get_or_create(member=member)
    perfil.water_ml = nuevo
    perfil.save(update_fields=["water_ml", "updated_at"])
    return Response(resumen(member, _dia(request)))
