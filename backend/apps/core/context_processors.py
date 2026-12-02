def gym(request):
    tenant = getattr(request, "tenant", None)
    if tenant is None or tenant.is_public:
        return {"tenant": tenant}
    from .models import GymSettings

    user = getattr(request, "user", None)
    return {"tenant": tenant, "gym_settings": GymSettings.get(), "perm": PermProxy(user),
            "solicitudes_pendientes": SolicitudesPendientes(user)}


class SolicitudesPendientes:
    """Cantidad de solicitudes de alta pendientes, solo si el template la usa (menú del panel)."""

    def __init__(self, user):
        self.user = user

    def __str__(self):
        return str(self.cantidad or "")

    def __bool__(self):
        return bool(self.cantidad)

    @property
    def cantidad(self):
        if not hasattr(self, "_n"):
            u = self.user
            self._n = 0
            if u and u.is_authenticated and hasattr(u, "can") and u.can("members_edit"):
                from apps.members.models import SignupRequest
                self._n = SignupRequest.objects.filter(status=SignupRequest.Status.PENDING).count()
        return self._n


class PermProxy:
    """En templates: {% if perm.see_finance %} … {% endif %}"""

    def __init__(self, user):
        self.user = user

    def __getitem__(self, code):
        u = self.user
        return bool(u and u.is_authenticated and hasattr(u, "can") and u.can(code))

    def __contains__(self, code):
        return self[code]
