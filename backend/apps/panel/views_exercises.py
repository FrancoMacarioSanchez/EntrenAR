"""Fotos y videos de un ejercicio (Socios → Ejercicios → «Fotos y videos»)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.models import AuditLog
from apps.training import media as M
from apps.training.models import Exercise, ExerciseMedia

from .permissions import perm_required


@perm_required("exercises")
def exercise_media(request, pk):
    e = get_object_or_404(Exercise, pk=pk)
    if request.method == "POST":
        try:
            if request.FILES.getlist("files"):
                for f in request.FILES.getlist("files"):
                    M.agregar_archivo(e, f, request.POST.get("caption", ""), request.user)
                messages.success(request, "Archivo(s) agregado(s).")
            elif request.POST.get("url", "").strip():
                M.agregar_link(e, request.POST["url"], request.POST.get("caption", ""), request.user)
                messages.success(request, "Link agregado.")
            else:
                messages.error(request, "Elegí un archivo o pegá un link.")
        except M.MediaError as err:
            messages.error(request, str(err))
        else:
            AuditLog.log(request.user, "exercise", f"Agregó fotos/videos a {e}")
        return redirect("panel:exercise_media", pk=e.pk)
    return render(request, "panel/exercises/media.html", {
        "e": e, "items": M.galeria(request, e), "max_video": M.max_video_mb(), "max_imagen": M.MAX_IMAGEN_MB,
        "max_items": M.MAX_POR_EJERCICIO, "section": "socios",
    })


@require_POST
@perm_required("exercises")
def exercise_media_delete(request, pk, media_id):
    item = get_object_or_404(ExerciseMedia, pk=media_id, exercise_id=pk)
    M.borrar(item)
    messages.success(request, "Eliminado.")
    return redirect("panel:exercise_media", pk=pk)


@require_POST
@perm_required("exercises")
def exercise_media_order(request, pk):
    """Recibe ids=1,5,3 en el orden nuevo."""
    ids = [int(x) for x in request.POST.get("ids", "").split(",") if x.strip().isdigit()]
    for i, mid in enumerate(ids, start=1):
        ExerciseMedia.objects.filter(pk=mid, exercise_id=pk).update(order=i)
    return redirect("panel:exercise_media", pk=pk)
