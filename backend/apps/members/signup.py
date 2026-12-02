"""Solicitudes de alta desde la web: crear, aceptar (socio + acceso a la app + membresía + primer cargo) y rechazar."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import AuditLog, GymSettings
from apps.core.notify import notify

from .models import Member, SignupRequest
from .services import ensure_app_access

log = logging.getLogger(__name__)
CAMPOS_SOCIO = ("first_name", "last_name", "email", "phone", "birth_date", "sex", "goal", "medical_notes",
                "emergency_name", "emergency_phone")


def staff_que_revisa():
    """Quiénes reciben el aviso de una solicitud nueva: el staff que puede dar de alta socios."""
    staff = User.objects.filter(is_active=True, role__in=[User.Role.OWNER, User.Role.ADMIN, User.Role.RECEPTION])
    return [u for u in staff if u.can("members_edit")]


def registrar(solicitud):
    """Después de guardar una solicitud nueva: aviso (en el panel + push) a recepción."""
    for u in staff_que_revisa():
        notify(u, "Nueva solicitud de alta",
               f"{solicitud.full_name}" + (f" · {solicitud.plan.name}" if solicitud.plan else ""),
               url=f"/socios/solicitudes/{solicitud.pk}/", kind="info")


def _mail(destino, asunto, cuerpo):
    if not destino:
        return
    try:
        send_mail(asunto, cuerpo, settings.DEFAULT_FROM_EMAIL, [destino], fail_silently=True)
    except Exception:  # noqa: BLE001 - un mail que falla no deshace el alta
        log.exception("No se pudo mandar el mail de la solicitud")


@transaction.atomic
def aceptar(solicitud, usuario, *, plan=None, start_date=None, charge_enrollment=None, avisar=True):
    """Crea (o reutiliza por DNI) el socio, su acceso a la app y, si hay plan, la membresía con su primer cargo.

    Devuelve {"member", "membership", "charges", "username", "password"}. password es None si ya tenía usuario.
    """
    from apps.memberships.services import sell_membership

    solicitud = SignupRequest.objects.select_for_update().get(pk=solicitud.pk)
    if solicitud.status != SignupRequest.Status.PENDING:
        raise ValueError("La solicitud ya fue revisada.")

    member = solicitud.existing_member
    if member is None:
        member = Member.objects.create(dni=solicitud.dni or None, source="Formulario web",
                                       **{c: getattr(solicitud, c) for c in CAMPOS_SOCIO})
    else:  # completa lo que le falte, sin pisar lo que ya cargó recepción
        cambios = [c for c in CAMPOS_SOCIO if not getattr(member, c) and getattr(solicitud, c)]
        for c in cambios:
            setattr(member, c, getattr(solicitud, c))
        if cambios:
            member.save(update_fields=cambios)

    user, password = ensure_app_access(member)
    membership, charges = None, []
    plan = plan or solicitud.plan
    if plan is not None:
        membership, charges, _ = sell_membership(member, plan, start_date=start_date or solicitud.start_date,
                                                 user=usuario, charge_enrollment=charge_enrollment)

    solicitud.status = SignupRequest.Status.ACCEPTED
    solicitud.member = member
    solicitud.reviewed_by = usuario
    solicitud.reviewed_at = timezone.now()
    solicitud.save(update_fields=["status", "member", "reviewed_by", "reviewed_at"])
    AuditLog.log(usuario, "member", f"Aceptó la solicitud de alta de {member}")

    if avisar:
        cfg = GymSettings.get()
        acceso = (f"Usuario: {user.username}\nContraseña inicial: tu DNI (la vas a cambiar al entrar)."
                  if password else f"Usuario: {user.username}")
        plan_txt = f"\nPlan: {plan.name}. El primer pago lo podés hacer en recepción o desde la app." if plan else ""
        transaction.on_commit(lambda: _mail(
            solicitud.email, f"¡Bienvenido/a a {cfg.display_name}!",
            f"Hola {solicitud.first_name}, tu alta fue aprobada.{plan_txt}\n\nEntrá a la app en /app/ con:\n{acceso}\n\n"
            f"{cfg.display_name}"))
        transaction.on_commit(lambda: notify(user, f"¡Bienvenido/a a {cfg.display_name}!",
                                             "Tu alta fue aprobada. Ya podés usar la app.", url="/app/", kind="success"))
    return {"member": member, "membership": membership, "charges": charges, "username": user.username,
            "password": password}


def rechazar(solicitud, usuario, motivo="", avisar=False):
    if solicitud.status != SignupRequest.Status.PENDING:
        raise ValueError("La solicitud ya fue revisada.")
    solicitud.status = SignupRequest.Status.REJECTED
    solicitud.reject_reason = (motivo or "")[:200]
    solicitud.reviewed_by = usuario
    solicitud.reviewed_at = timezone.now()
    solicitud.save(update_fields=["status", "reject_reason", "reviewed_by", "reviewed_at"])
    AuditLog.log(usuario, "member", f"Rechazó la solicitud de alta de {solicitud.full_name}")
    if avisar:
        cfg = GymSettings.get()
        _mail(solicitud.email, f"Tu solicitud en {cfg.display_name}",
              f"Hola {solicitud.first_name}, no pudimos aprobar tu solicitud de alta."
              + (f"\nMotivo: {solicitud.reject_reason}" if solicitud.reject_reason else "")
              + f"\nSi tenés dudas, escribinos o acercate a recepción.\n\n{cfg.display_name}")
