"""«Olvidé mi contraseña»: pedido por mail y pantalla para elegir una nueva (staff, entrenadores y alumnos)."""
from django.conf import settings
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import connection
from django.db.models import Q
from django.shortcuts import render
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.accounts.models import User
from apps.core.login_theme import contexto as tema_login
from apps.core.models import GymSettings

from .forms_utils import style_widget

POR_HORA = 5   # pedidos por conexión y por hora


def _ip(request):
    return (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()


def usuarios_para(ident):
    """Usuarios activos que coinciden con el email, usuario o DNI ingresado (y tienen a dónde mandar el mail)."""
    ident = (ident or "").strip()
    if not ident:
        return []
    q = Q(username__iexact=ident) | Q(email__iexact=ident) | Q(member__email__iexact=ident)
    if connection.schema_name != settings.PUBLIC_SCHEMA_NAME:
        q |= Q(member__dni=ident.replace(".", ""))
    usuarios = []
    for u in User.objects.filter(q, is_active=True).select_related("member").distinct()[:5]:
        if _email_de(u):
            usuarios.append(u)
    return usuarios


def _email_de(user):
    socio = getattr(user, "member", None)
    return user.email or (socio.email if socio else "")


def enviar_link(request, user):
    nombre_gym = GymSettings.get().display_name or "EntrenAR"
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = request.build_absolute_uri(f"/cuenta/restablecer/{uid}/{default_token_generator.make_token(user)}/")
    cuerpo = (
        f"Hola {user.first_name or user.username},\n\n"
        f"Pediste restablecer tu contraseña de {nombre_gym}. Entrá a este link para elegir una nueva:\n\n{link}\n\n"
        f"Tu usuario es: {user.username}\n"
        "El link sirve una sola vez y vence en 3 días. Si no lo pediste vos, ignorá este mail: tu contraseña no cambia.\n"
    )
    send_mail(f"Restablecer tu contraseña · {nombre_gym}", cuerpo, None, [_email_de(user)], fail_silently=True)


def pedir(request):
    """Pide email, usuario o DNI. Siempre responde lo mismo, para no revelar quién tiene cuenta."""
    enviado, error = False, ""
    ident = request.POST.get("ident", "").strip()
    if request.method == "POST":
        clave = f"reset-pw:{connection.schema_name}:{_ip(request)}"
        intentos = cache.get(clave, 0)
        if not ident:
            error = "Escribí tu email, usuario o DNI."
        elif intentos >= POR_HORA:
            error = "Hiciste muchos pedidos seguidos. Probá de nuevo en una hora."
        else:
            cache.set(clave, intentos + 1, 3600)
            for u in usuarios_para(ident):
                enviar_link(request, u)
            enviado = True
    volver = "/app/login" if request.GET.get("app") or request.POST.get("app") else "/login/"
    return render(request, "panel/password_reset.html", {
        "enviado": enviado, "error": error, "ident": ident, "volver": volver,
        "desde_app": bool(request.GET.get("app") or request.POST.get("app")), **tema_login(request)})


class _Form(SetPasswordForm):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for f in self.fields.values():
            style_widget(f)


def confirmar(request, uidb64, token):
    view = auth_views.PasswordResetConfirmView.as_view(
        template_name="panel/password_reset_confirm.html", success_url="/cuenta/restablecida/",
        post_reset_login=False, form_class=_Form, extra_context=tema_login(request))
    return view(request, uidb64=uidb64, token=token)


def listo(request):
    return render(request, "panel/password_reset.html", {"cambiada": True, **tema_login(request)})
