"""Tests de: apariencia del login, solicitudes de alta y fotos/videos de ejercicios."""
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from django_tenants.test.cases import TenantTestCase
from django_tenants.test.client import TenantClient

from apps.accounts.models import User
from apps.billing.models import Charge
from apps.core import login_theme as lt
from apps.core.models import GymSettings
from apps.members.models import Member, SignupRequest
from apps.memberships.models import Membership, Plan
from apps.training import media as M
from apps.training.models import Exercise, ExerciseMedia


class Base(TenantTestCase):
    @classmethod
    def setup_tenant(cls, tenant):
        tenant.name = "Demo"
        tenant.slug = "demo-test"
        return tenant

    def setUp(self):
        super().setUp()
        self.c = TenantClient(self.tenant)
        self.owner = User.objects.create_user("duenio", password="x", role=User.Role.OWNER)
        self.recepcion = User.objects.create_user("recepcion", password="x", role=User.Role.RECEPTION)
        self.plan = Plan.objects.create(name="Mensual", price=Decimal("30000"))
        self.cfg = GymSettings.get()
        from django.core.cache import cache
        cache.clear()  # el límite de solicitudes por IP vive en la caché


# ---------------------------------------------------------------------------- apariencia del login
class TemaTests(Base):
    def test_normalizar_descarta_valores_peligrosos(self):
        t = lt.normalizar({"estilo": "hack", "color_texto": "red;}</style>", "fuente_titulos": "Comic Sans",
                           "tarjetas": [{"icono": "<script>", "titulo": "Hola", "color": "x"}] * 5,
                           "oscurecer_foto": 500})
        self.assertEqual(t["estilo"], "escena")
        self.assertEqual(t["color_texto"], "#ffffff")
        self.assertEqual(t["fuente_titulos"], "Inter")
        self.assertEqual(len(t["tarjetas"]), 3)
        self.assertEqual(t["tarjetas"][0]["icono"], "star")
        self.assertEqual(t["oscurecer_foto"], 90)
        self.assertNotIn("<", lt.variables_css(lt.resolver(self.cfg)))

    def test_pantalla_guarda_y_el_login_lo_usa(self):
        self.c.force_login(self.owner)
        r = self.c.get("/configuracion/login/")
        self.assertEqual(r.status_code, 200)
        datos = {"estilo": "color", "usar_marca": "", "color_desde": "#112233", "color_hasta": "#000000",
                 "color_texto": "#fafafa", "usar_marca_boton": "on", "color_boton": "#ff0000", "oscurecer_foto": 40,
                 "fuente_titulos": "Bebas Neue", "fuente_textos": "Poppins", "bordes": "pastilla",
                 "titulo_app": "Iron Gym", "bajada_app": "Entrená distinto", "titulo_panel": "Hola equipo",
                 "bajada_panel": "A laburar", "animacion": "", "mostrar_tarjetas": "on",
                 "t1_icono": "heart", "t1_titulo": "Comunidad", "t1_texto": "300 socios", "t1_color": "#ec4899",
                 "t2_icono": "fire", "t2_titulo": "", "t2_texto": "", "t2_color": "#000000",
                 "t3_icono": "fire", "t3_titulo": "", "t3_texto": "", "t3_color": "#000000"}
        r = self.c.post("/configuracion/login/", datos)
        self.assertEqual(r.status_code, 302)
        self.cfg.refresh_from_db()
        t = lt.normalizar(self.cfg.login_theme)
        self.assertEqual((t["estilo"], t["color_desde"], t["color_boton"], t["fuente_titulos"]), ("color", "#112233", "", "Bebas Neue"))
        self.assertFalse(t["animacion"])
        self.assertEqual([c["titulo"] for c in t["tarjetas"]], ["Comunidad"])
        self.c.logout()
        r = self.c.get("/login/")
        self.assertContains(r, "Hola equipo")
        self.assertContains(r, "Bebas+Neue")
        self.assertContains(r, "estilo-color")
        self.assertContains(r, "quieto")
        self.assertContains(r, "Comunidad")

    def test_configuracion_general_no_pisa_el_tema(self):
        self.cfg.login_theme = {"estilo": "color"}
        self.cfg.save()
        from apps.panel.forms import GymSettingsForm
        self.assertNotIn("login_theme", GymSettingsForm().fields)

    def test_api_publica_manda_el_tema(self):
        self.cfg.login_theme = {"titulo_app": "Iron", "estilo": "foto"}
        self.cfg.save()
        r = self.c.get("/api/v1/auth/info/")
        self.assertEqual(r.status_code, 200)
        login = r.json()["gym"]["login"]
        self.assertEqual(login["titulo"], "Iron")
        self.assertIn("fonts.googleapis.com", login["fuentes_url"])
        self.assertTrue(r.json()["gym"]["signup_enabled"])


# ---------------------------------------------------------------------------- solicitudes de alta
class AltaTests(Base):
    DATOS = {"first_name": "Ana", "last_name": "Pérez", "dni": "30.123.456", "email": "ana@mail.com", "phone": "11 5555",
             "birth_date": "1995-04-02", "sex": "F", "goal": "health", "start_date": "", "medical_notes": "",
             "emergency_name": "", "emergency_phone": "", "message": "", "accepted_terms": "on", "website": ""}

    def pedir(self, **extra):
        return self.c.post("/alta/", {**self.DATOS, "plan": self.plan.pk, **extra}, REMOTE_ADDR="10.0.0.1")

    def test_formulario_publico_crea_la_solicitud_y_avisa(self):
        r = self.c.get("/alta/")
        self.assertContains(r, "Pedí tu alta")
        r = self.pedir()
        self.assertContains(r, "Recibimos tu solicitud")
        s = SignupRequest.objects.get()
        self.assertEqual((s.dni, s.plan, s.status), ("30123456", self.plan, "pending"))
        self.assertTrue(self.recepcion.notifications.filter(title__icontains="solicitud").exists())

    def test_no_acepta_dni_duplicado_bots_ni_terminos_sin_aceptar(self):
        self.pedir()
        r = self.pedir()
        self.assertContains(r, "Ya hay una solicitud pendiente")
        self.pedir(dni="40111222", website="spam")
        self.pedir(dni="40111223", accepted_terms="")
        self.assertEqual(SignupRequest.objects.count(), 1)

    def test_formulario_cerrado(self):
        self.cfg.signup_enabled = False
        self.cfg.save()
        self.assertContains(self.c.get("/alta/"), "Las altas online están cerradas")

    def test_aceptar_crea_socio_usuario_membresia_y_cargo(self):
        self.cfg.enrollment_fee = Decimal("5000")
        self.cfg.save()
        self.pedir()
        s = SignupRequest.objects.get()
        self.c.force_login(self.owner)
        self.assertContains(self.c.get("/socios/solicitudes/"), "Ana Pérez")
        with self.captureOnCommitCallbacks(execute=True):
            r = self.c.post(f"/socios/solicitudes/{s.pk}/", {"accion": "aceptar", "plan": self.plan.pk, "start_date": "",
                                                              "charge_enrollment": "on", "notify": "on"})
        self.assertContains(r, "Alta aprobada")
        s.refresh_from_db()
        m = s.member
        self.assertEqual((s.status, m.dni, m.first_name, m.source), ("accepted", "30123456", "Ana", "Formulario web"))
        self.assertEqual(m.user.username, "30123456")
        self.assertTrue(m.user.check_password("30123456"))
        self.assertEqual(Membership.objects.get(member=m).plan, self.plan)
        self.assertEqual(sorted(Charge.objects.filter(member=m).values_list("amount", flat=True)), [Decimal("5000"), Decimal("30000")])
        self.assertTrue(m.user.notifications.exists())

    def test_aceptar_reutiliza_el_socio_existente(self):
        viejo = Member.objects.create(first_name="Ana", last_name="P", dni="30123456", phone="")
        self.pedir()
        s = SignupRequest.objects.get()
        self.c.force_login(self.owner)
        self.c.post(f"/socios/solicitudes/{s.pk}/", {"accion": "aceptar", "plan": "", "start_date": ""})
        s.refresh_from_db()
        self.assertEqual(s.member, viejo)
        viejo.refresh_from_db()
        self.assertEqual(viejo.phone, "11 5555")       # completa lo que faltaba
        self.assertEqual(viejo.last_name, "P")         # no pisa lo cargado
        self.assertEqual(Member.objects.count(), 1)

    def test_recepcion_sin_permiso_de_venta_no_puede_aceptar_con_plan(self):
        self.pedir()
        s = SignupRequest.objects.get()
        with mock.patch.object(User, "can", lambda u, *codes: "sell" not in codes):
            self.c.force_login(self.recepcion)
            r = self.c.post(f"/socios/solicitudes/{s.pk}/", {"accion": "aceptar", "plan": self.plan.pk, "start_date": ""})
        self.assertContains(r, "permiso de vender")
        s.refresh_from_db()
        self.assertEqual(s.status, "pending")

    def test_rechazar(self):
        self.pedir()
        s = SignupRequest.objects.get()
        self.c.force_login(self.owner)
        r = self.c.post(f"/socios/solicitudes/{s.pk}/", {"accion": "rechazar", "reason": "Cupo completo"})
        self.assertEqual(r.status_code, 302)
        s.refresh_from_db()
        self.assertEqual((s.status, s.reject_reason), ("rejected", "Cupo completo"))
        self.assertFalse(Member.objects.exists())

    def test_limite_por_ip(self):
        for i in range(6):
            self.pedir(dni=f"4000000{i}")
        self.assertEqual(SignupRequest.objects.count(), 5)


# ---------------------------------------------------------------------------- fotos y videos
class MediaTests(Base):
    def setUp(self):
        super().setUp()
        self.ex = Exercise.objects.create(name="Sentadilla", muscle_group="quads")

    def test_links(self):
        self.assertEqual(M.analizar_link("https://youtu.be/dQw4w9WgXcQ")[0], "embed")
        self.assertIn("youtube-nocookie.com/embed/dQw4w9WgXcQ", M.analizar_link("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3")[1])
        self.assertIn("embed/dQw4w9WgXcQ", M.analizar_link("https://youtube.com/shorts/dQw4w9WgXcQ")[1])
        self.assertEqual(M.analizar_link("https://vimeo.com/123456")[1], "https://player.vimeo.com/video/123456?dnt=1")
        self.assertEqual(M.analizar_link("https://ejemplo.com/foto.jpg")[0], "image")
        self.assertEqual(M.analizar_link("https://ejemplo.com/pagina")[0], "link")
        with self.assertRaises(M.MediaError):
            M.analizar_link("javascript:alert(1)")

    def test_archivos_validos_e_invalidos(self):
        img = SimpleUploadedFile("a.png", b"\x89PNG fake", content_type="image/png")
        self.assertEqual(M.agregar_archivo(self.ex, img).kind, "image")
        vid = SimpleUploadedFile("a.mp4", b"0" * 100, content_type="video/mp4")
        self.assertEqual(M.agregar_archivo(self.ex, vid).kind, "video")
        with self.assertRaises(M.MediaError):
            M.agregar_archivo(self.ex, SimpleUploadedFile("a.exe", b"MZ", content_type="application/octet-stream"))
        with self.assertRaises(M.MediaError):
            M.agregar_archivo(self.ex, SimpleUploadedFile("a.html", b"<script>", content_type="image/png"))
        grande = SimpleUploadedFile("b.jpg", b"0", content_type="image/jpeg")
        grande.size = (M.MAX_IMAGEN_MB + 1) * 1024 * 1024
        with self.assertRaises(M.MediaError):
            M.agregar_archivo(self.ex, grande)

    def test_galeria_incluye_los_campos_viejos(self):
        self.ex.video_url = "https://youtu.be/dQw4w9WgXcQ"
        self.ex.save()
        M.agregar_link(self.ex, "https://vimeo.com/1", "lateral")
        g = M.galeria(None, self.ex)
        self.assertEqual([i["kind"] for i in g], ["embed", "embed"])
        self.assertEqual(g[0]["caption"], "lateral")

    def test_panel_sube_y_borra(self):
        self.c.force_login(self.owner)
        r = self.c.post(f"/ejercicios/{self.ex.pk}/fotos-y-videos/", {"url": "https://youtu.be/dQw4w9WgXcQ", "caption": "frente"})
        self.assertEqual(r.status_code, 302)
        item = ExerciseMedia.objects.get()
        r = self.c.get(f"/ejercicios/{self.ex.pk}/fotos-y-videos/")
        self.assertContains(r, "youtube-nocookie.com/embed/dQw4w9WgXcQ")
        self.assertContains(self.c.get("/ejercicios/"), "1 cargados")
        self.c.post(f"/ejercicios/{self.ex.pk}/fotos-y-videos/{item.pk}/borrar/")
        self.assertFalse(ExerciseMedia.objects.exists())

    def test_api_del_entrenador(self):
        from rest_framework.test import APIClient
        trainer = User.objects.create_user("profe", password="x", role=User.Role.TRAINER)
        api = APIClient(HTTP_HOST=self.domain.domain)
        api.force_authenticate(trainer)
        r = api.post(f"/api/v1/trainer/exercises/{self.ex.pk}/media/", {"url": "https://youtu.be/dQw4w9WgXcQ"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["exercise"]["media"][0]["kind"], "embed")
        r = api.post(f"/api/v1/trainer/exercises/{self.ex.pk}/media/", {"url": "ftp://x"})
        self.assertEqual(r.status_code, 400)
        mid = ExerciseMedia.objects.get().pk
        self.assertEqual(api.delete(f"/api/v1/trainer/exercises/{self.ex.pk}/media/{mid}/").status_code, 200)
        alumno = User.objects.create_user("alu", password="x", role=User.Role.STUDENT)
        api.force_authenticate(alumno)
        self.assertEqual(api.post(f"/api/v1/trainer/exercises/{self.ex.pk}/media/", {"url": "https://youtu.be/dQw4w9WgXcQ"}).status_code, 403)


# ---------------------------------------------------------------------------- métricas avanzadas
class MetricasAvanzadasTests(Base):
    def test_rir_rpe_y_calentamiento(self):
        import uuid

        from apps.training.services import save_session
        ex = Exercise.objects.create(name="Press banca", muscle_group="chest")
        socio = Member.objects.create(first_name="Ana", last_name="Gómez", dni="30111222")
        u1, u2, u3 = (str(uuid.uuid4()) for _ in range(3))
        base = {"exercise": ex.pk, "reps": 8, "weight": 60}
        sesion, _, _ = save_session(socio, {"client_uuid": str(uuid.uuid4()), "date": "2026-12-02", "sets": [
            {**base, "client_uuid": u1, "set_number": 1, "is_warmup": True, "weight": 40},
            {**base, "client_uuid": u2, "set_number": 2, "rir": 2, "rpe": 8.5},
            {**base, "client_uuid": u3, "set_number": 3, "rir": 99},  # fuera de rango: se descarta
        ]})
        sets = {str(s.client_uuid): s for s in sesion.sets.all()}
        self.assertTrue(sets[u1].is_warmup)
        self.assertEqual((sets[u2].rir, sets[u2].rpe), (2, Decimal("8.5")))
        self.assertIsNone(sets[u3].rir)
        from apps.api.data import set_json
        self.assertEqual(set_json(sets[u2])["rir"], 2)
