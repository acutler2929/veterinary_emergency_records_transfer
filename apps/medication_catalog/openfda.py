"""Extract names from the public animal adverse event dataset for lookup."""

import hashlib
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings
from django.core.cache import cache


ENDPOINT = "https://api.fda.gov/animalandveterinary/event.json"


class OpenFDAUnavailable(Exception):
    pass


def _words(value):
    return re.findall(r"[a-z0-9]+", value.casefold(), flags=re.ASCII)


def _reported_name(value):
    name = " ".join(value.split())[:150] if isinstance(value, str) else ""
    return "" if name.casefold() in {"msk", "unk", "unknown", "not reported"} else name


def _matches(value, words, exact=False):
    candidate = _words(value)
    if exact:
        return candidate == words
    return all(any(word.startswith(term) for word in candidate) for term in words)


def _products(reports, words, exact):
    products = {}
    for report in reports:
        for drug in report.get("drug", []):
            brand = _reported_name(drug.get("brand_name"))
            ingredients = list(dict.fromkeys(filter(None, (
                _reported_name(item.get("name")) for item in drug.get("active_ingredients", []) or []
            ))))
            matching_ingredients = [name for name in ingredients if _matches(name, words, exact)]
            if brand and (_matches(brand, words, exact) or (matching_ingredients and not exact)):
                candidates = [(brand, ", ".join(ingredients)[:255])]
            else:
                candidates = [(name, name) for name in matching_ingredients]
            for name, ingredient in candidates:
                key = (name.casefold(), ingredient.casefold())
                reference = hashlib.sha256("\0".join(key).encode()).hexdigest()
                products.setdefault(key, {
                    "name": name,
                    "active_ingredient": ingredient,
                    "fda_application_number": "",
                    "catalog_source": "openfda",
                    "catalog_reference": reference,
                })
    return sorted(products.values(), key=lambda item: item["name"].casefold())[:25]


def search(query, exact=False):
    words = _words(query)
    if not words or max(map(len, words)) < 2:
        return []
    token = max(words, key=len)
    key = "vert:openfda:" + hashlib.sha256(repr((words, exact)).encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached

    # Search the upstream text index, then check each product individually.
    # A matching report can contain other drugs that did not match the search.
    params = {
        "search": f"(drug.brand_name:{token}* OR drug.active_ingredients.name:{token}*)",
        "limit": 30,
    }
    api_key = getattr(settings, "OPENFDA_API_KEY", "")
    if api_key:
        params["api_key"] = api_key
    try:
        with urlopen(f"{ENDPOINT}?{urlencode(params)}", timeout=4) as response:
            body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise OpenFDAUnavailable
        payload = json.loads(body)
        products = _products(payload["results"], words, exact)
    except HTTPError as error:
        if error.code != 404:
            raise OpenFDAUnavailable from None
        products = []
    except (URLError, OSError, AttributeError, KeyError, TypeError, ValueError):
        raise OpenFDAUnavailable from None

    cache.set(key, products, timeout=600)
    return products
