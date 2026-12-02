"""Fotos y videos de los ejercicios: subir archivos, pegar links de YouTube/Vimeo y armar lo que ve la app."""
import os
import re
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.db.models import Max

from .models import ExerciseMedia

IMAGENES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VIDEOS = {".mp4", ".webm", ".mov", ".m4v"}
MAX_IMAGEN_MB = 8
MAX_POR_EJERCICIO = 12
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def max_video_mb():
    return getattr(settings, "EXERCISE_VIDEO_MAX_MB", 60)


class MediaError(ValueError):
    pass


def analizar_link(url):
    """Devuelve (kind, embed_url, miniatura). YouTube y Vimeo se ven dentro de la app; el resto es un link."""
    try:
        u = urlparse((url or "").strip())
    except ValueError:
        raise MediaError("El link no es válido.")
    if u.scheme not in ("http", "https") or not u.netloc:
        raise MediaError("Pegá un link completo (https://…).")
    host = u.netloc.lower().removeprefix("www.").removeprefix("m.")
    vid = None
    if host in ("youtube.com", "youtube-nocookie.com", "music.youtube.com"):
        if u.path == "/watch":
            vid = parse_qs(u.query).get("v", [None])[0]
        elif u.path.startswith(("/embed/", "/shorts/", "/live/", "/v/")):
            vid = u.path.split("/")[2] if len(u.path.split("/")) > 2 else None
    elif host == "youtu.be":
        vid = u.path.lstrip("/").split("/")[0]
    if vid and YT_ID.match(vid):
        return (ExerciseMedia.Kind.EMBED, f"https://www.youtube-nocookie.com/embed/{vid}?rel=0&modestbranding=1&playsinline=1",
                f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg")
    if host == "vimeo.com" or host == "player.vimeo.com":
        num = next((p for p in u.path.split("/") if p.isdigit()), None)
        if num:
            return ExerciseMedia.Kind.EMBED, f"https://player.vimeo.com/video/{num}?dnt=1", None
    ext = os.path.splitext(u.path.lower())[1]
    if ext in IMAGENES:
        return ExerciseMedia.Kind.IMAGE, None, url
    if ext in VIDEOS:
        return ExerciseMedia.Kind.VIDEO, None, None
    return ExerciseMedia.Kind.LINK, None, None


def _siguiente_orden(exercise):
    return (exercise.media.aggregate(m=Max("order"))["m"] or 0) + 1


def _cupo(exercise):
    if exercise.media.count() >= MAX_POR_EJERCICIO:
        raise MediaError(f"Cada ejercicio admite hasta {MAX_POR_EJERCICIO} fotos o videos.")


def agregar_archivo(exercise, archivo, caption="", user=None):
    _cupo(exercise)
    ext = os.path.splitext(archivo.name.lower())[1]
    tipo = (getattr(archivo, "content_type", "") or "").lower()
    if ext in IMAGENES or tipo.startswith("image/"):
        if ext not in IMAGENES:
            raise MediaError("Formato de imagen no admitido (JPG, PNG, WEBP o GIF).")
        kind, limite = ExerciseMedia.Kind.IMAGE, MAX_IMAGEN_MB
    elif ext in VIDEOS or tipo.startswith("video/"):
        if ext not in VIDEOS:
            raise MediaError("Formato de video no admitido (MP4, WEBM o MOV).")
        kind, limite = ExerciseMedia.Kind.VIDEO, max_video_mb()
    else:
        raise MediaError("Solo se pueden subir imágenes (JPG, PNG, WEBP, GIF) o videos (MP4, WEBM, MOV).")
    if archivo.size > limite * 1024 * 1024:
        raise MediaError(f"El archivo pesa más de {limite} MB. Para videos largos pegá un link de YouTube.")
    return ExerciseMedia.objects.create(exercise=exercise, kind=kind, file=archivo, caption=(caption or "")[:120],
                                        order=_siguiente_orden(exercise), created_by=user)


def agregar_link(exercise, url, caption="", user=None):
    _cupo(exercise)
    kind, _, _ = analizar_link(url)
    return ExerciseMedia.objects.create(exercise=exercise, kind=kind, url=url.strip()[:500], caption=(caption or "")[:120],
                                        order=_siguiente_orden(exercise), created_by=user)


def borrar(item):
    if item.file:
        item.file.delete(save=False)
    item.delete()


def _abs(request, url):
    if not url:
        return None
    return request.build_absolute_uri(url) if request is not None and url.startswith("/") else url


def serializar(request, m):
    """Lo que necesita la app para mostrar un elemento: tipo, url para ver, embed y miniatura."""
    if m.file:
        try:
            src = _abs(request, m.file.url)
        except ValueError:
            src = None
        return {"id": m.pk, "kind": m.kind, "src": src, "embed": None, "thumb": src if m.kind == "image" else None,
                "caption": m.caption}
    try:
        kind, embed, thumb = analizar_link(m.url)
    except MediaError:
        kind, embed, thumb = ExerciseMedia.Kind.LINK, None, None
    return {"id": m.pk, "kind": kind, "src": m.url, "embed": embed, "thumb": thumb, "caption": m.caption}


def galeria(request, exercise):
    """Todo lo visual del ejercicio: los elementos cargados + la imagen y el video viejos (campos del ejercicio)."""
    items = [serializar(request, m) for m in exercise.media.all()]
    if exercise.image:
        try:
            src = _abs(request, exercise.image.url)
            items.insert(0, {"id": None, "kind": "image", "src": src, "embed": None, "thumb": src, "caption": ""})
        except ValueError:
            pass
    if exercise.video_url and not any(i["src"] == exercise.video_url for i in items):
        try:
            kind, embed, thumb = analizar_link(exercise.video_url)
        except MediaError:
            kind, embed, thumb = "link", None, None
        items.append({"id": None, "kind": kind, "src": exercise.video_url, "embed": embed, "thumb": thumb, "caption": ""})
    return items
