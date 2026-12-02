"""Solicitudes de alta: formulario público (/alta/) y revisión en el panel (Socios → Solicitudes de alta)."""
from django.contrib import messages
from django.core.cache import cache
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from apps.core.login_theme import contexto as tema_login
from apps.core.models import GymSettings
from apps.members import signup
from apps.members.models import SignupRequest

from .forms import AcceptSignupForm, RejectSignupForm, SignupForm
from .permissions import perm_required

MAX_POR_HORA = 5  # solicitudes por IP y por hora (frena el spam)


def _ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (fwd.split(",")[0].strip() if fwd else "") or request.META.get("REMOTE_ADDR")


def public_signup(request):
    """Formulario público para pedir el alta. Sin login."""
    cfg = GymSettings.get()
    ctx = {"cfg": cfg, **tema_login(request)}
    if not cfg.signup_enabled:
        return render(request, "panel/signup/public.html", {**ctx, "cerrado": True})
    form = SignupForm(request.POST or None)
    if request.method == "POST":
        clave = f"alta-ip:{request.tenant.schema_name}:{_ip(request)}"
        intentos = cache.get(clave, 0)
        if intentos >= MAX_POR_HORA:
            form.add_error(None, "Recibimos varias solicitudes desde esta conexión. Probá de nuevo en un rato.")
        elif form.is_valid():
            s = form.save(commit=False)
            s.ip = _ip(request)
            s.save()
            cache.set(clave, intentos + 1, 3600)
            signup.registrar(s)
            return render(request, "panel/signup/public.html", {**ctx, "enviada": s})
    return render(request, "panel/signup/public.html", {**ctx, "form": form})


@perm_required("members_edit")
def signup_list(request):
    estado = request.GET.get("estado", "pending")
    qs = SignupRequest.objects.select_related("plan", "reviewed_by", "member")
    if estado in SignupRequest.Status.values:
        qs = qs.filter(status=estado)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(dni__icontains=q) | Q(email__icontains=q))
    totales = dict(SignupRequest.objects.values_list("status").annotate(n=Count("id")))
    return render(request, "panel/signup/list.html", {
        "solicitudes": qs[:200], "estado": estado, "q": q, "totales": totales, "section": "socios",
        "estados": SignupRequest.Status.choices,
        "link_publico": request.build_absolute_uri("/alta/"),
    })


@perm_required("members_edit")
def signup_detail(request, pk):
    s = get_object_or_404(SignupRequest.objects.select_related("plan", "member", "reviewed_by"), pk=pk)
    existente = s.existing_member if s.status == SignupRequest.Status.PENDING else None
    primera = not (existente and existente.memberships.exists())
    aceptar = AcceptSignupForm(initial={"plan": s.plan, "start_date": s.start_date,
                                        "charge_enrollment": primera, "notify": True})
    rechazar = RejectSignupForm()
    resultado = None
    puede_vender = request.user.can("sell")

    if request.method == "POST" and s.status == SignupRequest.Status.PENDING:
        if request.POST.get("accion") == "aceptar":
            aceptar = AcceptSignupForm(request.POST)
            if aceptar.is_valid():
                d = aceptar.cleaned_data
                if d["plan"] and not puede_vender:
                    messages.error(request, "Para aceptar con un plan necesitás el permiso de vender membresías.")
                else:
                    try:
                        resultado = signup.aceptar(s, request.user, plan=d["plan"], start_date=d["start_date"],
                                                   charge_enrollment=d["charge_enrollment"], avisar=d["notify"])
                    except ValueError as e:
                        messages.error(request, str(e))
                    else:
                        resultado["total"] = sum(c.amount for c in resultado["charges"])
                        messages.success(request, f"Alta aprobada: {resultado['member']} ya es socio.")
                        s.refresh_from_db()
        elif request.POST.get("accion") == "rechazar":
            rechazar = RejectSignupForm(request.POST)
            if rechazar.is_valid():
                try:
                    signup.rechazar(s, request.user, rechazar.cleaned_data["reason"], rechazar.cleaned_data["notify"])
                except ValueError as e:
                    messages.error(request, str(e))
                else:
                    messages.success(request, "Solicitud rechazada.")
                    return redirect("panel:signups")

    return render(request, "panel/signup/detail.html", {
        "s": s, "existente": existente, "aceptar": aceptar, "rechazar": rechazar, "resultado": resultado,
        "puede_vender": puede_vender, "section": "socios",
    })
