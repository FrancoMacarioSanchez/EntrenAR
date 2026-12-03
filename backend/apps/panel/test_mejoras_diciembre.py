"""Tests de: precio $0, datos obligatorios del socio, contraseña por mail, agua y técnicas avanzadas."""
import re
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.core import mail
from django.core.cache import cache
from django.utils import timezone
from django_tenants.test.cases import TenantTestCase
from django_tenants.test.client import TenantClient
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.accounts.models import User
from apps.billing.models import Charge, Payment, PaymentMethod
from apps.crm.models import Lead
from apps.members.models import Member
from apps.members.services import ensure_app_access
from apps.memberships.models import Plan
from apps.memberships.services import sell_membership
from apps.nutrition import water as W
from apps.nutrition.models import WaterLog
from apps.training.models import Exercise, Routine, SetLog
from apps.training.services import save_routine, save_session


class Base(TenantTestCase):
    @classmethod
    def setup_tenant(cls, tenant):
        tenant.name = "Demo"
        tenant.slug = "demo-dic"
        return tenant

    def setUp(self):
        super().setUp()
        cache.clear()
        self.c = TenantClient(self.tenant)
        self.owner = User.objects.create_user("duenio", password="x", role=User.Role.OWNER, email="duenio@gym.com")
        self.socio = Member.objects.create(first_name="Ana", last_name="Gómez", dni="30111222", email="ana@mail.com",
                                           birth_date=date(1995, 5, 4))


# ---------------------------------------------------------------------------- membresía de $0
class PrecioCeroTests(Base):
    def test_plan_gratis_con_pago_no_explota_y_queda_saldado(self):
        gratis = Plan.objects.create(name="Cortesía", price=Decimal("0"))
        metodo = PaymentMethod.objects.create(name="Efectivo", kind="cash")
        m, cargos, pagos = sell_membership(self.socio, gratis, pay_method=metodo, charge_enrollment=False)
        self.assertEqual(pagos, [])
        self.assertEqual(cargos[0].status, Charge.Status.PAID)
        self.assertEqual(Payment.objects.count(), 0)

    def test_vender_desde_el_panel(self):
        gratis = Plan.objects.create(name="Cortesía", price=Decimal("0"))
        metodo = PaymentMethod.objects.create(name="Efectivo", kind="cash")
        self.c.force_login(self.owner)
        r = self.c.post("/membresias/vender/", {"member": self.socio.pk, "plan": gratis.pk, "discount_percent": "0",
                                                "auto_renew": "", "pay_now": "on", "pay_method": metodo.pk,
                                                "pay_amount": "", "notes": ""})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.socio.memberships.get().plan, gratis)

    def test_cien_por_ciento_de_descuento(self):
        plan = Plan.objects.create(name="Mensual", price=Decimal("30000"))
        metodo = PaymentMethod.objects.create(name="Efectivo", kind="cash")
        _, cargos, pagos = sell_membership(self.socio, plan, discount_percent=100, pay_method=metodo, charge_enrollment=False)
        self.assertEqual((cargos[0].amount, cargos[0].status, pagos), (Decimal("0.00"), Charge.Status.PAID, []))


# ---------------------------------------------------------------------------- datos obligatorios
class ObligatoriosTests(Base):
    def test_alta_de_socio_pide_dni_mail_y_nacimiento(self):
        self.c.force_login(self.owner)
        r = self.c.post("/socios/nuevo/", {"first_name": "Leo", "last_name": "Paz", "status": "active",
                                           "joined_at": timezone.localdate().isoformat()})
        self.assertEqual(r.status_code, 200)
        errores = r.context["form"].errors
        for campo in ("dni", "email", "birth_date"):
            self.assertIn(campo, errores)
        self.assertFalse(Member.objects.filter(first_name="Leo").exists())

    def test_convertir_un_interesado_exige_los_datos(self):
        lead = Lead.objects.create(name="Leo Paz", phone="1155", email="leo@mail.com")
        self.c.force_login(self.owner)
        self.c.post(f"/crm/leads/{lead.pk}/", {"action": "convert", "dni": "40111222"})
        self.assertFalse(Member.objects.filter(dni="40111222").exists())
        self.c.post(f"/crm/leads/{lead.pk}/", {"action": "convert", "dni": "40.111.222", "email": "leo@mail.com",
                                               "birth_date": "2000-01-02"})
        nuevo = Member.objects.get(dni="40111222")
        self.assertEqual((nuevo.email, nuevo.birth_date), ("leo@mail.com", date(2000, 1, 2)))


# ---------------------------------------------------------------------------- contraseña por mail
class RestablecerTests(Base):
    def test_alumno_pide_con_su_dni_y_cambia_la_contrasena(self):
        usuario = ensure_app_access(self.socio)[0]
        r = self.c.post("/cuenta/olvide/", {"ident": "30111222", "app": "1"})
        self.assertContains(r, "Revisá tu mail")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ana@mail.com"])
        link = re.search(r"https?://\S+/cuenta/restablecer/\S+/", mail.outbox[0].body).group(0)
        ruta = "/" + link.split("/", 3)[3]
        r = self.c.get(ruta, follow=True)
        r = self.c.post(r.redirect_chain[-1][0] if r.redirect_chain else ruta,
                        {"new_password1": "Nueva-Clave-2026", "new_password2": "Nueva-Clave-2026"})
        self.assertRedirects(r, "/cuenta/restablecida/", fetch_redirect_response=False)
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password("Nueva-Clave-2026"))

    def test_no_revela_si_la_cuenta_existe_y_limita_pedidos(self):
        r = self.c.post("/cuenta/olvide/", {"ident": "nadie@mail.com"})
        self.assertContains(r, "Revisá tu mail")
        self.assertEqual(len(mail.outbox), 0)
        for _ in range(5):
            self.c.post("/cuenta/olvide/", {"ident": "nadie@mail.com"})
        self.assertContains(self.c.post("/cuenta/olvide/", {"ident": "x"}), "muchos pedidos")

    def test_login_tiene_el_link(self):
        self.assertContains(self.c.get("/login/"), "/cuenta/olvide/")


# ---------------------------------------------------------------------------- agua
class AguaTests(Base):
    def setUp(self):
        super().setUp()
        self.usuario = ensure_app_access(self.socio)[0]
        self.f = APIRequestFactory()

    def llamar(self, vista, metodo="get", datos=None, **kw):
        req = getattr(self.f, metodo)("/api/v1/me/water/", datos or {}, format="json")
        force_authenticate(req, user=self.usuario)
        return vista(req, **kw)

    def test_sumar_deshacer_y_meta(self):
        r = self.llamar(W.agua)
        self.assertEqual((r.data["total_ml"], r.data["goal_ml"]), (0, W.META_POR_DEFECTO))
        self.llamar(W.agua, "post", {"ml": 250})
        r = self.llamar(W.agua, "post", {"ml": 500})
        self.assertEqual(r.data["total_ml"], 750)
        r = self.llamar(W.agua_borrar, "delete", pk=r.data["logs"][-1]["id"])
        self.assertEqual(r.data["total_ml"], 250)
        self.assertEqual(self.llamar(W.agua, "post", {"ml": 5000}).status_code, 400)
        r = self.llamar(W.agua_meta, "post", {"goal_ml": 3000})
        self.assertEqual((r.data["goal_ml"], r.data["custom_goal"]), (3000, True))
        r = self.llamar(W.agua_meta, "post", {"goal_ml": None})
        self.assertFalse(r.data["custom_goal"])

    def test_meta_por_peso_y_racha(self):
        from apps.body.models import BodyMeasurement
        BodyMeasurement.objects.create(member=self.socio, date=timezone.localdate(), weight_kg=Decimal("80"))
        self.assertEqual(W.meta(self.socio), 2750)   # 80 kg × 35 ml = 2800 → redondeado a 250
        hoy = timezone.localdate()
        for d in (1, 2):
            WaterLog.objects.create(member=self.socio, date=hoy - timedelta(days=d), ml=3000)
        WaterLog.objects.create(member=self.socio, date=hoy, ml=3000)
        r = W.resumen(self.socio, hoy)
        self.assertEqual(r["streak"], 3)
        self.assertEqual(len(r["week"]), 7)

    def test_no_se_puede_borrar_lo_de_otro(self):
        otro = Member.objects.create(first_name="Leo", last_name="Paz", dni="40111222")
        ajeno = WaterLog.objects.create(member=otro, date=timezone.localdate(), ml=250)
        self.assertEqual(self.llamar(W.agua_borrar, "delete", pk=ajeno.pk).status_code, 404)


# ---------------------------------------------------------------------------- técnicas avanzadas
class TecnicasTests(Base):
    def test_dropset_rest_pause_tempo_y_volumen(self):
        ex = Exercise.objects.create(name="Press banca", muscle_group="chest")
        u = [str(uuid.uuid4()) for _ in range(4)]
        sesion, _, _ = save_session(self.socio, {"client_uuid": str(uuid.uuid4()), "date": "2026-12-03", "sets": [
            {"client_uuid": u[0], "exercise": ex.pk, "set_number": 1, "reps": 10, "weight": 40, "set_type": "warmup"},
            {"client_uuid": u[1], "exercise": ex.pk, "set_number": 2, "reps": 8, "weight": 80, "set_type": "drop",
             "tempo": "3-1-1-0", "parts": [{"weight": 64, "reps": 6}, {"weight": 50, "reps": 5}, {"reps": "x"}]},
            {"client_uuid": u[2], "exercise": ex.pk, "set_number": 3, "reps": 6, "weight": 80, "set_type": "restpause",
             "tempo": "lento", "parts": [{"reps": 3, "weight": 999}, {"reps": 2}]},
            {"client_uuid": u[3], "exercise": ex.pk, "set_number": 4, "reps": 8, "weight": 80, "set_type": "hack", "is_warmup": True},
        ]})
        s = {str(x.client_uuid): x for x in sesion.sets.all()}
        self.assertTrue(s[u[0]].is_warmup)
        self.assertEqual(s[u[1]].parts, [{"reps": 6, "weight": 64.0}, {"reps": 5, "weight": 50.0}])
        self.assertEqual(s[u[1]].tempo, "3-1-1-0")
        self.assertEqual(s[u[1]].volume, 80 * 8 + 64 * 6 + 50 * 5)
        self.assertEqual(s[u[2]].parts, [{"reps": 3}, {"reps": 2}])   # rest-pause: mismo peso
        self.assertEqual(s[u[2]].tempo, "")
        self.assertEqual(s[u[2]].total_reps, 11)
        self.assertEqual((s[u[3]].set_type, s[u[3]].is_warmup), ("warmup", True))
        self.assertEqual(sesion.volume, 80 * 8 + 64 * 6 + 50 * 5 + 80 * 11)

    def test_la_rutina_guarda_la_tecnica(self):
        ex = Exercise.objects.create(name="Sentadilla", muscle_group="legs")
        trainer = User.objects.create_user("profe", password="x", role=User.Role.TRAINER)
        r = save_routine({"name": "Fuerza", "member": self.socio.pk, "days": [{"name": "A", "exercises": [
            {"exercise": ex.pk, "sets": 4, "technique": "drop", "rir_target": 2},
            {"exercise": ex.pk, "sets": 3, "technique": "inventada"}]}]}, trainer=trainer)
        a, b = Routine.objects.get(pk=r.pk).days.get().exercises.all()
        self.assertEqual((a.technique, a.rir_target, b.technique), ("drop", 2, ""))
