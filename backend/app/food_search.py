"""Food search for the Kitchen (Phase 4, slice D): Open Food Facts, free and keyless. Australian products first,
kilojoules as printed on the label. Not AI. If it can't be reached, the Kitchen still works from his own foods,
recent ones, saved meals and quick add.
"""
from __future__ import annotations

import httpx

SEARCH_URL = "https://au.openfoodfacts.org/cgi/search.pl"
PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{code}.json"
FIELDS = "code,product_name,product_name_en,generic_name,brands,nutriments,serving_size,serving_quantity,countries_tags"
HEADERS = {"User-Agent": "Starship-Kitchen/1.0 (personal app)"}  # Open Food Facts asks apps to name themselves
KCAL_TO_KJ = 4.184


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def parse_product(product: dict) -> dict | None:
    """One Open Food Facts product as a Kitchen food (values per 100 g), or None if it has no name or energy."""
    name = (product.get("product_name_en") or product.get("product_name") or product.get("generic_name") or "").strip()
    nutriments = product.get("nutriments") or {}
    kj = _number(nutriments.get("energy-kj_100g"))
    if kj is None:
        kcal = _number(nutriments.get("energy-kcal_100g"))
        kj = kcal * KCAL_TO_KJ if kcal is not None else _number(nutriments.get("energy_100g"))  # energy_100g is kJ
    if not name or kj is None or kj > 4000:  # nothing is more than ~3,800 kJ per 100 g (pure fat)
        return None
    serving = _number(product.get("serving_quantity"))
    return {
        "name": name[:200],
        "brand": (product.get("brands") or "").split(",")[0].strip()[:120],
        "code": str(product.get("code") or "")[:40],
        "kj_100g": round(kj, 1),
        "protein_100g": round(_number(nutriments.get("proteins_100g")) or 0, 1),
        "carbs_100g": round(_number(nutriments.get("carbohydrates_100g")) or 0, 1),
        "fat_100g": round(_number(nutriments.get("fat_100g")) or 0, 1),
        "serving_g": serving if serving and 0 < serving <= 2000 else None,
        "serving_label": (product.get("serving_size") or "").strip()[:60],
        "australian": "en:australia" in (product.get("countries_tags") or []),
        "source": "off",
    }


def parse_search(payload: dict) -> list[dict]:
    foods = [food for food in (parse_product(item) for item in payload.get("products") or []) if food]
    foods.sort(key=lambda food: not food["australian"])  # Australian products first, otherwise Open Food Facts' order
    return foods


async def search(query: str, limit: int = 20) -> list[dict]:
    params = {"search_terms": query, "search_simple": 1, "action": "process", "json": 1, "page_size": limit, "fields": FIELDS}
    async with httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=4.0), headers=HEADERS, follow_redirects=True) as client:
        response = await client.get(SEARCH_URL, params=params)
        response.raise_for_status()
        return parse_search(response.json())


async def barcode(code: str) -> dict | None:
    async with httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=4.0), headers=HEADERS, follow_redirects=True) as client:
        response = await client.get(PRODUCT_URL.format(code=code), params={"fields": FIELDS})
        if response.status_code == 404:
            return None
        response.raise_for_status()
        payload = response.json()
        return parse_product(payload.get("product") or {}) if payload.get("status") == 1 else None
