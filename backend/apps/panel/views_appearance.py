"""Configuración → Apariencia del login: colores, tipografías, íconos, textos y fondo de los logins."""
from django.contrib import messages
from django.shortcuts import redirect, render

from apps.core import login_theme as lt
from apps.core.models import AuditLog, GymSettings

from .forms import LoginAppearanceForm
from .permissions import perm_required


@perm_required("settings")
def login_appearance(request):
    cfg = GymSettings.get()
    tema = lt.resolver(cfg, request)
    form = LoginAppearanceForm(request.POST or None, request.FILES or None, tema=tema)
    if request.method == "POST" and form.is_valid():
        if request.POST.get("accion") == "restablecer":
            cfg.login_theme = {}
            cfg.save(update_fields=["login_theme"])
            messages.success(request, "Apariencia restablecida a la original.")
            return redirect("panel:login_appearance")
        cfg.login_theme = form.tema()
        campos = ["login_theme"]
        if form.cleaned_data.get("quitar_foto") and cfg.login_image:
            cfg.login_image.delete(save=False)
            cfg.login_image = None
            campos.append("login_image")
        elif form.cleaned_data.get("login_image"):
            cfg.login_image = form.cleaned_data["login_image"]
            campos.append("login_image")
        cfg.save(update_fields=campos)
        AuditLog.log(request.user, "settings", "Actualizó la apariencia del login")
        messages.success(request, "Apariencia del login guardada. Ya la ven los alumnos y el staff.")
        return redirect("panel:login_appearance")

    familias = "&".join(f"family={nombre.replace(' ', '+')}:wght@{pesos}" for nombre, pesos in lt.FUENTES.items())
    return render(request, "panel/login_appearance.html", {
        "form": form, "tema": tema, "tema_css": lt.variables_css(tema), "section": "config",
        "fuentes_todas": f"https://fonts.googleapis.com/css2?{familias}&display=swap",
        "radios_json": lt.RADIOS, "max_tarjetas": range(1, lt.MAX_TARJETAS + 1),
        "foto_actual": tema.get("foto") or (cfg.login_image.url if cfg.login_image else ""),
    })
