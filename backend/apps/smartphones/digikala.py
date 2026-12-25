"""Read-only Digikala requests. Never fetch a URL supplied by a catalog record."""

import re

import requests


def fetch(path, **params):
    response = requests.get(
        "https://api.digikala.com/v1/" + path,
        params=params,
        timeout=(4, 12),
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise ValueError(f"HTTP {response.status_code}")
    body = response.json()
    if not isinstance(body, dict) or not isinstance(body.get("data"), dict):
        raise ValueError("Unexpected response")
    return body["data"]


def matches(phone, product):
    if not isinstance(product, dict) or not isinstance(product.get("title_en"), str):
        return False
    title = re.sub(r"[-,()/]+", " ", product["title_en"].lower())
    title = " ".join(title.split())
    brand = re.escape(phone.brand.name.lower())
    name = phone.name.lower().removeprefix(phone.brand.name.lower() + " ")
    model = re.escape(name).replace(r"\ ", r"\s*")
    # Require the exact model prefix, not e.g. Pro Max for Pro.
    if not re.match(
        rf"^{brand} +{model}(?= (?:dual|single|mobile|5g|4g|\d+ *gb)\b)", title
    ):
        return False
    capacities = re.findall(r"\b(\d+) *(?:gb|gigabytes?)\b", title)
    return (
        sorted(map(int, capacities)) == sorted([phone.ram_gb, phone.storage_gb])
        and re.search(
            rf"\b(?:{phone.ram_gb} *gb *ram|ram *{phone.ram_gb} *gb)\b", title
        )
        is not None
    )


def discover(phone):
    name = phone.name
    if not name.casefold().startswith(phone.brand.name.casefold() + " "):
        name = f"{phone.brand.name} {name}"
    data = fetch("search/", q=f"{name} {phone.storage_gb}GB")
    products = data.get("products")
    if not isinstance(products, list):
        raise ValueError("Missing search results")
    return [
        p
        for p in products
        if matches(phone, p) and type(p.get("id")) is int and p["id"] > 0
    ]


def quote(phone):
    product = fetch(f"product/{phone.digikala_id}/").get("product")
    if not matches(phone, product) or product.get("id") != phone.digikala_id:
        raise ValueError("Product ID, brand, model or memory mismatch")
    variant = product.get("default_variant")
    price = variant.get("price") if isinstance(variant, dict) else None
    if product.get("status") != "marketable" or not isinstance(price, dict):
        raise ValueError("No marketable variant")
    rials = price.get("selling_price")
    if (
        type(rials) is not int
        or not 0 < rials < 2**63
        or rials % 10
        or price.get("currency", "IRR") != "IRR"
    ):
        raise ValueError("Invalid rial amount or currency")
    return rials // 10
