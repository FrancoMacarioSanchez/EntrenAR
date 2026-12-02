"""Apariencia de los logins (app de alumnos, panel del staff y formulario de alta).

Cada gimnasio la configura en Panel → Configuración → Apariencia del login. Se guarda en
GymSettings.login_theme (JSON) + GymSettings.login_image (foto de fondo). Todo lo visual sale de variables CSS,
así la vista previa del panel y la app usan exactamente lo mismo.
"""
import re
from urllib.parse import quote_plus

# Tipografías de Google Fonts que se pueden elegir (nombre → pesos a cargar)
FUENTES = {
    "Inter": "400;600;800;900",
    "Poppins": "400;600;800;900",
    "Montserrat": "400;600;800;900",
    "Space Grotesk": "400;600;700",
    "Outfit": "400;600;800;900",
    "Sora": "400;600;800",
    "Oswald": "400;600;700",
    "Bebas Neue": "400",
    "Barlow Condensed": "500;700;800",
    "Archivo Black": "400",
    "Playfair Display": "600;800;900",
}
ESTILOS = [("escena", "Escena animada (parallax)"), ("foto", "Foto de fondo"), ("color", "Color o degradé liso")]
BORDES = [("suave", "Suaves"), ("recto", "Rectos"), ("pastilla", "Pastilla (muy redondeados)")]
RADIOS = {"suave": ("16px", "14px"), "recto": ("4px", "4px"), "pastilla": ("28px", "999px")}  # (tarjeta, botón)

# Íconos para las tarjetas flotantes (mismo nombre en la app y en el panel)
ICONOS = [
    ("fire", "Fuego / racha"), ("trophy", "Trofeo / récord"), ("chart", "Gráfico / progreso"),
    ("dumbbell", "Mancuerna"), ("heart", "Corazón / salud"), ("star", "Estrella"), ("target", "Objetivo"),
    ("cal", "Calendario / clases"), ("users", "Personas / comunidad"), ("timer", "Cronómetro"),
    ("check", "Tilde"), ("food", "Comida / nutrición"),
]
ICONOS_VALIDOS = {k for k, _ in ICONOS}

COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULT = {
    "estilo": "escena",
    "color_desde": "",          # vacío = el color principal del gimnasio
    "color_hasta": "#0b0c10",
    "color_texto": "#ffffff",
    "color_boton": "",          # vacío = el color principal
    "oscurecer_foto": 45,       # % de oscurecido sobre la foto de fondo
    "fuente_titulos": "Inter",
    "fuente_textos": "Inter",
    "bordes": "suave",
    "titulo_app": "",           # vacío = el nombre del gimnasio
    "bajada_app": "Tu entrenamiento, tus récords y tu progreso en un solo lugar.",
    "titulo_panel": "Gestioná tu gimnasio y potenciá a cada alumno.",
    "bajada_panel": "Socios, membresías, cobros, CRM, rutinas y progreso, todo en un solo lugar.",
    "animacion": True,
    "mostrar_tarjetas": True,
    "tarjetas": [
        {"icono": "fire", "titulo": "12 días", "texto": "seguidos entrenando", "color": "#f97316"},
        {"icono": "trophy", "titulo": "Nuevo récord", "texto": "Sentadilla · 100 kg", "color": "#eab308"},
        {"icono": "chart", "titulo": "+8 %", "texto": "fuerza este mes", "color": "#16a34a"},
    ],
}
MAX_TARJETAS = 3


def _color(valor, default=""):
    valor = (valor or "").strip()
    return valor if COLOR_RE.match(valor) else default


def _texto(valor, largo, default=""):
    valor = (str(valor) if valor is not None else "").strip()
    return valor[:largo] if valor else default


def normalizar(datos):
    """Devuelve un tema completo y seguro a partir de lo guardado (cualquier cosa rara vuelve al default)."""
    datos = datos if isinstance(datos, dict) else {}
    t = {}
    t["estilo"] = datos.get("estilo") if datos.get("estilo") in dict(ESTILOS) else DEFAULT["estilo"]
    t["color_desde"] = _color(datos.get("color_desde"))
    t["color_hasta"] = _color(datos.get("color_hasta"), DEFAULT["color_hasta"])
    t["color_texto"] = _color(datos.get("color_texto"), DEFAULT["color_texto"])
    t["color_boton"] = _color(datos.get("color_boton"))
    try:
        t["oscurecer_foto"] = max(0, min(90, int(datos.get("oscurecer_foto", DEFAULT["oscurecer_foto"]))))
    except (TypeError, ValueError):
        t["oscurecer_foto"] = DEFAULT["oscurecer_foto"]
    t["fuente_titulos"] = datos.get("fuente_titulos") if datos.get("fuente_titulos") in FUENTES else DEFAULT["fuente_titulos"]
    t["fuente_textos"] = datos.get("fuente_textos") if datos.get("fuente_textos") in FUENTES else DEFAULT["fuente_textos"]
    t["bordes"] = datos.get("bordes") if datos.get("bordes") in RADIOS else DEFAULT["bordes"]
    for clave, largo in (("titulo_app", 80), ("bajada_app", 160), ("titulo_panel", 90), ("bajada_panel", 180)):
        t[clave] = _texto(datos.get(clave), largo, "" if clave == "titulo_app" else DEFAULT[clave]) \
            if clave in datos else DEFAULT[clave]
    t["animacion"] = bool(datos.get("animacion", DEFAULT["animacion"]))
    t["mostrar_tarjetas"] = bool(datos.get("mostrar_tarjetas", DEFAULT["mostrar_tarjetas"]))
    tarjetas = []
    for c in (datos.get("tarjetas") if isinstance(datos.get("tarjetas"), list) else DEFAULT["tarjetas"])[:MAX_TARJETAS]:
        if not isinstance(c, dict) or not _texto(c.get("titulo"), 40):
            continue
        tarjetas.append({
            "icono": c.get("icono") if c.get("icono") in ICONOS_VALIDOS else "star",
            "titulo": _texto(c.get("titulo"), 40),
            "texto": _texto(c.get("texto"), 60),
            "color": _color(c.get("color"), "#f97316"),
        })
    t["tarjetas"] = tarjetas
    return t


def resolver(cfg, request=None):
    """Tema listo para usar: colores finales (con el principal del gimnasio como respaldo), radios y foto."""
    t = normalizar(getattr(cfg, "login_theme", None))
    marca = _color(cfg.primary_color, "#ff5a1f")
    t["marca"] = marca
    t["desde"] = t["color_desde"] or marca
    t["boton"] = t["color_boton"] or marca
    t["radio_tarjeta"], t["radio_boton"] = RADIOS[t["bordes"]]
    t["titulo_app_final"] = t["titulo_app"] or cfg.display_name
    foto = getattr(cfg, "login_image", None)
    url = None
    if foto:
        try:
            url = foto.url
            if request is not None:
                url = request.build_absolute_uri(url)
        except ValueError:
            url = None
    t["foto"] = url if t["estilo"] == "foto" else None
    t["fuentes_url"] = fuentes_url(t)
    return t


def fuentes_url(t):
    familias = []
    for nombre in dict.fromkeys([t["fuente_titulos"], t["fuente_textos"]]):
        familias.append(f"family={quote_plus(nombre)}:wght@{FUENTES[nombre]}")
    return "https://fonts.googleapis.com/css2?" + "&".join(familias) + "&display=swap"


def variables_css(t):
    """Bloque `--login-…: valor;` para un atributo style (los valores ya están validados)."""
    pares = {
        "--login-from": t["desde"], "--login-to": t["color_hasta"], "--login-ink": t["color_texto"],
        "--login-btn": t["boton"], "--login-font-title": f"'{t['fuente_titulos']}'", "--login-font": f"'{t['fuente_textos']}'",
        "--login-r-card": t["radio_tarjeta"], "--login-r-btn": t["radio_boton"],
        "--login-shade": f"{t['oscurecer_foto'] / 100:.2f}",
    }
    if t.get("foto"):
        pares["--login-photo"] = f"url('{t['foto']}')"
    return "; ".join(f"{k}: {v}" for k, v in pares.items())


def para_api(cfg, request):
    """Lo que necesita la app (React) para dibujar su login."""
    t = resolver(cfg, request)
    return {k: t[k] for k in ("estilo", "desde", "color_hasta", "color_texto", "boton", "oscurecer_foto",
                              "fuente_titulos", "fuente_textos", "radio_tarjeta", "radio_boton", "animacion",
                              "mostrar_tarjetas", "tarjetas", "foto", "fuentes_url")} | {
        "titulo": t["titulo_app_final"], "bajada": t["bajada_app"]}


def contexto(request):
    """Para los templates de los logins del panel y del formulario de alta: {'tema', 'tema_css'}."""
    from .models import GymSettings

    t = resolver(GymSettings.get(), request)
    return {"tema": t, "tema_css": variables_css(t)}
