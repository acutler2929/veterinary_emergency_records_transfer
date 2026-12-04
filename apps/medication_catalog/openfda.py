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
SUGGESTIONS_CACHE_KEY = "vert:openfda:suggestions:v1"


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


def _entry(name, ingredient):
    key = (name.casefold(), ingredient.casefold())
    reference = hashlib.sha256("\0".join(key).encode()).hexdigest()
    return {
        "name": name,
        "active_ingredient": ingredient,
        "fda_application_number": "",
        "catalog_source": "openfda",
        "catalog_reference": reference,
    }


def _products(reports, words, exact):
    products = {}
    for report in reports:
        if not isinstance(report, dict) or not isinstance(report.get("drug"), list):
            continue
        for drug in report["drug"]:
            if not isinstance(drug, dict):
                continue
            brand = _reported_name(drug.get("brand_name"))
            raw_ingredients = drug.get("active_ingredients")
            if not isinstance(raw_ingredients, list):
                raw_ingredients = []
            ingredients = list(dict.fromkeys(
                name for item in raw_ingredients
                if isinstance(item, dict) and (name := _reported_name(item.get("name")))
            ))
            matching_ingredients = [name for name in ingredients if _matches(name, words, exact)]
            if brand and (_matches(brand, words, exact) or (matching_ingredients and not exact)):
                candidates = [(brand, ", ".join(ingredients)[:255])]
            else:
                candidates = [(name, name) for name in matching_ingredients]
            for name, ingredient in candidates:
                key = (name.casefold(), ingredient.casefold())
                if key not in products:
                    products[key] = _entry(name, ingredient)
    return sorted(products.values(), key=lambda item: item["name"].casefold())[:25]


def _results(params):
    api_key = getattr(settings, "OPENFDA_API_KEY", "")
    if api_key:
        params = {**params, "api_key": api_key}
    try:
        with urlopen(f"{ENDPOINT}?{urlencode(params)}", timeout=4) as response:
            body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise OpenFDAUnavailable
        payload = json.loads(body)
        results = payload["results"]
        if not isinstance(results, list):
            raise OpenFDAUnavailable
        return results
    except HTTPError as error:
        if error.code != 404:
            raise OpenFDAUnavailable from None
        return []
    except (URLError, OSError, AttributeError, KeyError, TypeError, ValueError):
        raise OpenFDAUnavailable from None


def suggestions():
    cached = cache.get(SUGGESTIONS_CACHE_KEY)
    if cached is not None:
        return cached

    # The FDA masks many trade names. Use disclosed ingredient names and sort
    # them alphabetically without displaying adverse-event counts or rankings.
    rows = _results({"count": "drug.active_ingredients.name.exact", "limit": 40})
    names = {}
    for row in rows:
        if isinstance(row, dict) and (name := _reported_name(row.get("term"))):
            names.setdefault(name.casefold(), name)
    products = [_entry(names[key], names[key]) for key in sorted(names)[:25]]
    cache.set(SUGGESTIONS_CACHE_KEY, products, timeout=6 * 60 * 60)
    return products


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
    reports = _results({
        "search": f"(drug.brand_name:{token}* OR drug.active_ingredients.name:{token}*)",
        "limit": 30,
    })
    products = _products(reports, words, exact)
    cache.set(key, products, timeout=600)
    return products
