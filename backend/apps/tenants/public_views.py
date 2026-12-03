from django import forms
from django.conf import settings
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.text import slugify

from .hub_planes import planes_hub, url_registro
from .models import Gym, SaasPlan
from .services import RESERVED, create_gym


class SignupForm(forms.Form):
    gym_name = forms.CharField(label="Nombre del gimnasio", max_length=120)
    slug = forms.SlugField(label="Subdominio", max_length=40,
                           help_text=f"Tu gimnasio quedará en <subdominio>.{settings.BASE_DOMAIN}")
    plan = forms.ModelChoiceField(label="Plan", queryset=SaasPlan.objects.filter(is_active=True), required=False)
    full_name = forms.CharField(label="Tu nombre y apellido", max_length=120)
    email = forms.EmailField(label="Email")
    phone = forms.CharField(label="WhatsApp", max_length=40, required=False)
    username = forms.CharField(label="Usuario", max_length=60)
    password = forms.CharField(label="Contraseña", widget=forms.PasswordInput, min_length=8)

    def clean_slug(self):
        s = slugify(self.cleaned_data["slug"])
        if s in RESERVED or Gym.objects.filter(slug=s).exists():
            raise forms.ValidationError("Ese subdominio no está disponible.")
        return s


def _planes_locales():
    planes = []
    for p in SaasPlan.objects.filter(is_active=True):
        f = p.features or {}
        planes.append({
            "name": p.name, "price_monthly": p.price_monthly, "price_yearly": 0, "free": p.price_monthly <= 0,
            "lines": [f"Hasta {p.max_members} socios activos" if p.max_members else "Socios ilimitados",
                      f"{p.max_staff} usuarios de staff" if p.max_staff else "Staff ilimitado",
                      "App para alumnos y entrenadores con avatar 3D", "Permisos a medida por empleado"]
                     + [t for k, t in (("mercadopago", "Cobros con Mercado Pago"), ("crm", "CRM, retención y campañas"),
                                      ("arca", "Facturación electrónica ARCA")) if f.get(k) is not False],
            "url": f"{reverse('signup')}?plan={p.pk}", "url_yearly": "", "saving": None,
        })
    return planes


def landing(request):
    hub = planes_hub()
    return render(request, "public/landing.html", {
        "plans": hub or _planes_locales(), "via_hub": bool(hub),
        "signup_url": (url_registro() if hub else None) or ("#precios" if hub else reverse("signup")),
    })


def signup(request):
    if not settings.SAAS_ALLOW_SIGNUP:
        raise Http404
    if planes_hub():
        # El alta y el pago se hacen en el Hub: elegís el plan en la landing.
        return redirect(url_registro() or reverse("landing") + "#precios")
    form = SignupForm(request.POST or None, initial={"plan": request.GET.get("plan")})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        gym, _ = create_gym(
            name=d["gym_name"], slug=d["slug"], plan_code=d["plan"].code if d["plan"] else None,
            admin_username=d["username"], admin_email=d["email"], admin_password=d["password"],
            admin_name=d["full_name"], phone=d.get("phone", ""),
        )
        return redirect("signup_done", slug=gym.slug)
    return render(request, "public/signup.html", {"form": form})


def signup_done(request, slug):
    gym = Gym.objects.filter(slug=slug).first()
    if not gym:
        raise Http404
    return render(request, "public/signup_done.html", {"gym": gym, "url": gym.primary_url()})


def healthz(request):
    """Para el monitoreo y el balanceador: verifica la base."""
    from django.db import connection

    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        return JsonResponse({"ok": True})
    except Exception as e:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(e)[:200]}, status=503)
