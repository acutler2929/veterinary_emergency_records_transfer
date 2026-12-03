from django.urls import path

from . import frontend_api


urlpatterns = [
    path("dashboard/", frontend_api.dashboard, name="frontend_dashboard"),
    path("options/", frontend_api.options, name="frontend_options"),
]

for resource in ("owners", "pets", "clinics", "visits", "medications"):
    singular = resource[:-1]
    urlpatterns.extend([
        path(f"{resource}/", frontend_api.collection, {"resource": resource}, name=f"frontend_{resource}"),
        path(
            f"{resource}/<int:record_id>/", frontend_api.detail,
            {"resource": resource}, name=f"frontend_{singular}_detail",
        ),
    ])
