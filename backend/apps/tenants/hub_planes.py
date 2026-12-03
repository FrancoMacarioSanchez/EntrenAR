"""
Planes de EntrenAR publicados en el Hub de CoreX (Hub → Planes). La landing los muestra y el botón
«Elegir plan» lleva al registro + pago del Hub; cuando se acredita el pago, el Hub crea el gimnasio
por la API CoreX (POST /corex/v1/tenants/).

    GET {HUB_URL}/api/v1/planes/{HUB_SERVICIO}/   (público, sin token)
"""
import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)
CLAVE = "entrenar:planes-hub"


def activo():
    return bool(settings.HUB_URL) and getattr(settings, "SIGNUP_VIA_HUB", True)


def planes_hub():
    """Lista de planes del Hub (dicts listos para la landing) o None si el Hub no responde."""
    if not activo():
        return None
    datos = cache.get(CLAVE)
    if datos is None:
        url = f"{settings.HUB_URL.rstrip('/')}/api/v1/planes/{getattr(settings, 'HUB_SERVICIO', 'entrenar')}/"
        try:
            r = requests.get(url, timeout=4)
            r.raise_for_status()
            datos = [_plan(p) for p in r.json().get("planes", [])]
            cache.set(CLAVE, datos, 300)
        except (requests.RequestException, ValueError) as e:
            log.warning("No se pudieron traer los planes del Hub (%s): %s", url, e)
            cache.set(CLAVE, [], 60)   # no martillar al Hub si está caído
            datos = []
    return datos or None


def _plan(p):
    mensual, anual = Decimal(str(p.get("precio_mensual") or 0)), Decimal(str(p.get("precio_anual") or 0))
    ahorro = None
    if mensual > 0 and anual > 0 and mensual * 12 > anual:
        ahorro = round((mensual * 12 - anual) * 100 / (mensual * 12))
    return {
        "name": p.get("nombre", ""), "price_monthly": mensual, "price_yearly": anual, "free": bool(p.get("gratis")),
        "lines": p.get("lineas") or [], "url": p.get("url_mensual") or "", "url_yearly": p.get("url_anual") or "",
        "saving": ahorro,
    }


def url_registro():
    """A dónde mandar «Probar gratis»: el plan gratis del Hub o la sección de precios."""
    planes = planes_hub() or []
    gratis = next((p for p in planes if p["free"]), None)
    return gratis["url"] if gratis else None
