from unittest import mock

from django.core.cache import cache
from django.test import RequestFactory, override_settings
from django.urls import set_urlconf
from django_tenants.test.cases import TenantTestCase

from apps.tenants import public_views

PLANES = {"ok": True, "planes": [
    {"id": 1, "nombre": "Free", "lineas": ["Hasta 30 socios"], "precio_mensual": 0, "precio_anual": 0, "gratis": True,
     "url_mensual": "https://hub.x/registro/1/mensual/", "url_anual": None},
    {"id": 2, "nombre": "Pro", "lineas": ["Socios ilimitados", "CRM"], "precio_mensual": 30000, "precio_anual": 300000,
     "gratis": False, "url_mensual": "https://hub.x/registro/2/mensual/", "url_anual": "https://hub.x/registro/2/anual/"},
]}


class Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(self.status_code)


class LandingHubTests(TenantTestCase):
    def setUp(self):
        ajustes = override_settings(HUB_URL="https://hub.x", SAAS_ALLOW_SIGNUP=True)
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        cache.clear()
        self.rf = RequestFactory()
        set_urlconf("config.urls_public")
        self.addCleanup(set_urlconf, None)

    def test_muestra_planes_del_hub(self):
        with mock.patch("apps.tenants.hub_planes.requests.get", return_value=Resp(PLANES)) as get:
            html = public_views.landing(self.rf.get("/")).content.decode()
            public_views.landing(self.rf.get("/"))
        self.assertEqual(get.call_count, 1)  # cacheado
        self.assertIn("https://hub.x/api/v1/planes/entrenar/", get.call_args.args[0])
        self.assertIn("https://hub.x/registro/2/mensual/", html)
        self.assertIn("https://hub.x/registro/2/anual/", html)
        self.assertIn("ahorrás 17%", html)
        self.assertIn('href="https://hub.x/registro/1/mensual/"', html)  # «Probar gratis» va al plan gratis

    def test_signup_redirige_al_hub(self):
        with mock.patch("apps.tenants.hub_planes.requests.get", return_value=Resp(PLANES)):
            r = public_views.signup(self.rf.get("/registro/"))
        self.assertEqual((r.status_code, r.url), (302, "https://hub.x/registro/1/mensual/"))

    def test_hub_caido_usa_planes_locales(self):
        import requests
        with mock.patch("apps.tenants.hub_planes.requests.get", side_effect=requests.ConnectionError("x")):
            r = public_views.landing(self.rf.get("/"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("/registro/", r.content.decode())
