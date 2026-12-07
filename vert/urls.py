"""
URL configuration for vert project.
"""
from django.contrib import admin
from django.urls import include, path
from apps.medication_catalog.views import search_catalog
from apps.vert_core import frontend_api, frontend_auth, provider_registration

urlpatterns = [
   path("api/frontend/dashboard/", frontend_api.dashboard, name="frontend_dashboard"),
   path("api/frontend/options/", frontend_api.options, name="frontend_options"),
   path("api/frontend/owners/", frontend_api.owners, name="frontend_owners"),
   path("api/frontend/owners/<int:pk>/", frontend_api.owner, name="frontend_owner"),
   path("api/frontend/pets/", frontend_api.pets, name="frontend_pets"),
   path("api/frontend/pets/<int:pk>/", frontend_api.pet, name="frontend_pet"),
   path("api/frontend/pets/<int:pk>/photo/", frontend_api.pet_photo, name="frontend_pet_photo"),
   path("api/frontend/clinics/", frontend_api.clinics, name="frontend_clinics"),
   path("api/frontend/clinics/<int:pk>/", frontend_api.clinic, name="frontend_clinic"),
   path("api/frontend/visits/", frontend_api.visits, name="frontend_visits"),
   path("api/frontend/visits/<int:pk>/", frontend_api.visit, name="frontend_visit"),
   path("api/frontend/medications/", frontend_api.medications, name="frontend_medications"),
   path("api/frontend/medications/<int:pk>/", frontend_api.medication, name="frontend_medication"),
   path("api/frontend/session/", frontend_auth.session, name="frontend_session"),
   path("api/frontend/register/", provider_registration.register, name="frontend_register"),
   path("api/frontend/login/", frontend_auth.login, name="frontend_login"),
   path("api/frontend/logout/", frontend_auth.logout, name="frontend_logout"),
   path("api/medications/catalog/", search_catalog, name="medication_catalog_search"),
   path("admin/", admin.site.urls),
   path("accounts/", include("allauth.urls")),
   path("", include("apps.vert_core.urls")),
]
