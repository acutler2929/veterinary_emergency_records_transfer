import json
from uuid import uuid4

from allauth.account.adapter import get_adapter
from allauth.account.models import EmailAddress
from allauth.core import ratelimit
from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from .normalize import normalize_email


PENDING_MESSAGE = "If this request can be accepted, it will be reviewed before clinic access is granted."


class ProviderRegistrationForm(forms.Form):
    name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=254)
    clinic_id = forms.CharField(max_length=150)
    password = forms.CharField(max_length=256, strip=False, widget=forms.PasswordInput)
    confirm_password = forms.CharField(max_length=256, strip=False, widget=forms.PasswordInput)

    def __init__(self, data, *, request, adapter):
        super().__init__(data)
        self.adapter = adapter
        self.user = adapter.new_user(request)

    def clean_email(self):
        email = normalize_email(self.cleaned_data["email"])
        return self.adapter.clean_email(email)

    @sensitive_variables()
    def clean(self):
        data = super().clean()
        self.user.first_name, _, self.user.last_name = " ".join(data.get("name", "").split()).partition(" ")
        self.user.email = data.get("email", "")
        password, confirmation = data.get("password"), data.get("confirm_password")
        if password and confirmation and password != confirmation:
            self.add_error("confirm_password", "Passwords must match.")
        if password:
            try:
                self.adapter.clean_password(password, user=self.user)
            except ValidationError as error:
                self.add_error("password", error)
        return data


def email_in_use(email):
    # Preserve existing email and email-like username sign-ins.
    users = get_user_model().objects
    return users.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists() or (
        EmailAddress.objects.filter(email__iexact=email).exists()
    )


@sensitive_variables()
def save_pending_account(form):
    user = form.user
    user.username = f"provider_{uuid4().hex}"
    # Hash on duplicate requests too to reduce timing differences between responses.
    user.set_password(form.cleaned_data["password"])
    if email_in_use(user.email):
        return
    try:
        with transaction.atomic():
            user.save()
            profile = user.profile
            profile.requested_clinic = form.cleaned_data["clinic_id"]
            profile.save(update_fields=["requested_clinic", "updated_at"])
            EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=False)
    except IntegrityError:
        # The case-insensitive email constraint also covers concurrent registrations.
        if not email_in_use(user.email):
            raise


@never_cache
@require_POST
@csrf_protect
@sensitive_variables()
def register(request):
    if request.user.is_authenticated:
        return JsonResponse({"message": "Sign out before requesting a new provider account."}, status=403)
    adapter = get_adapter(request)
    if not adapter.is_open_for_signup(request):
        return JsonResponse({"message": "Provider registration is currently closed."}, status=403)
    if not ratelimit.consume(request, action="signup"):
        return JsonResponse({"message": "Too many registration attempts. Try again later."}, status=429)
    if request.content_type != "application/json":
        return JsonResponse({"message": "Send a JSON object."}, status=415)
    try:
        body = request.body
    except RequestDataTooBig:
        return JsonResponse({"message": "Request is too large."}, status=413)
    if len(body) > 10000:
        return JsonResponse({"message": "Request is too large."}, status=413)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict) or set(data) - ProviderRegistrationForm.base_fields.keys() or any(
        not isinstance(value, str) for value in data.values()
    ):
        return JsonResponse({"message": "Send a JSON object containing the registration fields."}, status=400)

    form = ProviderRegistrationForm(data, request=request, adapter=adapter)
    if not form.is_valid():
        return JsonResponse({
            "message": "Check the highlighted registration fields.",
            "errors": {
                field: [error["message"] for error in errors]
                for field, errors in form.errors.get_json_data().items()
            },
        }, status=400)
    save_pending_account(form)
    return JsonResponse({"confirmed": True, "status": "pending", "message": PENDING_MESSAGE}, status=202)
