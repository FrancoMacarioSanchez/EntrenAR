"""API CoreX (Hub -> EntrenAR). Se monta en el urlconf público como /corex/v1/."""
from django.urls import path

from . import corex_api as v

urlpatterns = [
    path("health/", v.health),
    path("tenants/", v.tenants),
    path("tenants/<str:schema>/", v.tenant_detail),
    path("tenants/<str:schema>/metricas/", v.metrics),
    path("tenants/<str:schema>/suspender/", v.suspend),
    path("tenants/<str:schema>/reactivar/", v.reactivate),
    path("tenants/<str:schema>/plan/", v.plan),
    # Inspección de la base de solo lectura (panel dev del Hub)
    path("db/", v.db_general),
    path("db/<str:tabla>/", v.db_general_tabla),
    path("db/<str:tabla>/<str:pk>/", v.db_general_fila),
    path("tenants/<str:schema>/db/", v.db_tenant),
    path("tenants/<str:schema>/db/<str:tabla>/", v.db_tenant_tabla),
    path("tenants/<str:schema>/db/<str:tabla>/<str:pk>/", v.db_tenant_fila),
]
