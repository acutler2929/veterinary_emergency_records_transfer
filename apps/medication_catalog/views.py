from django.core import signing
from django.db.models import Q
from django.db.models.functions import Lower
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from . import openfda
from .models import MedicationCatalog


SELECTION_SALT = "vert.medication-catalog"


def resolve_selection(catalog_id):
    """Read a selection issued by this server without contacting the FDA again."""
    if not isinstance(catalog_id, str) or len(catalog_id) > 4096:
        raise ValueError("Select a medication from the search results again.")
    try:
        return signing.loads(catalog_id, salt=SELECTION_SALT)
    except signing.BadSignature:
        raise ValueError("Select a medication from the search results again.") from None


def _local_matches(query, exact):
    matches = MedicationCatalog.objects.filter(available_in_catalog=True)
    if exact:
        matches = matches.filter(name__iexact=query)
    elif query:
        matches = matches.filter(Q(name__icontains=query) | Q(active_ingredient__icontains=query))
    return [
        {
            "name": row.name[:150].rstrip(),
            "active_ingredient": row.active_ingredient[:255],
            "fda_application_number": row.fda_application_number,
            "catalog_reference": row.source_key,
            "catalog_source": "green_book",
        }
        for row in matches.order_by(Lower("name"), "id")[:25]
    ]


@never_cache
@require_GET
def search_catalog(request):
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({"message": "Sign in to search the medication catalog."}, status=401)

    query = request.GET.get("q", "")
    exact = request.GET.get("exact") == "1"
    if len(query) > 255 or len(request.GET.getlist("q")) > 1 or "\x00" in query:
        return JsonResponse({"message": "Enter a single search term of at most 255 characters."}, status=400)

    query = query.strip()
    entries = _local_matches(query, exact)
    warning = None
    try:
        if not query and not exact and len(entries) < 25:
            live_matches = openfda.suggestions()
        elif len(query) >= 2:
            live_matches = openfda.search(query, exact)
        else:
            live_matches = []
        names = {item["name"].casefold() for item in entries}
        entries.extend(item for item in live_matches if item["name"].casefold() not in names)
    except openfda.OpenFDAUnavailable:
        warning = "Live FDA search is unavailable. You can enter the medication name manually."
        if not entries:
            return JsonResponse({"message": warning}, status=503)

    results = [
        {
            "id": signing.dumps(item, salt=SELECTION_SALT, compress=True),
            "name": item["name"],
            "active_ingredient": item["active_ingredient"],
            "fda_application_number": item["fda_application_number"],
            "catalog_source": item["catalog_source"],
            "clinical_attention": MedicationCatalog.ClinicalAttention.NOT_REVIEWED,
        }
        for item in entries[:25]
    ]
    response = {"results": results}
    if warning:
        response["warning"] = warning
    return JsonResponse(response)
