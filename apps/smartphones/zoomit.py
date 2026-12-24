"""Read variant-specific prices from the public product page, without running JS."""

import json
import re

import requests
from bs4 import BeautifulSoup, SoupStrainer


class Unavailable(ValueError):
    """No unambiguous in-stock price for this configuration."""


class OutOfStock(Unavailable):
    """Explicitly marked unavailable by the store."""


def slug(value):
    return re.sub("[^a-z0-9]+", "-", value.lower()).strip("-")


def product_slug(phone):
    if getattr(phone, "zoomit_slug", None):
        return phone.zoomit_slug
    name, brand = slug(phone.name), slug(phone.brand.name)
    if not name or not brand:
        raise ValueError("English model and brand required")
    return name if name.startswith(brand + "-") else brand + "-" + name


def url(phone):
    return f"https://www.zoomit.ir/product/{product_slug(phone)}/"


def product_at(page, expected_url):
    for script in page.select('script[type="application/ld+json"]'):
        data = json.loads(script.text)
        if not isinstance(data, dict):
            continue
        graph = data.get("@graph", [data])
        if not isinstance(graph, list):
            continue
        for item in graph:
            if (
                isinstance(item, dict)
                and item.get("@type") == "Product"
                and item.get("url") == expected_url
            ):
                return item
    raise ValueError("Unrecognized product page")


def read_product(page, phone):
    product = product_at(page, url(phone))
    expected = (
        slug(phone.name) if getattr(phone, "zoomit_slug", None) else product_slug(phone)
    )
    if slug(str(product.get("alternateName"))) != expected:
        raise ValueError("Model changed")
    return product


def page_data(page):
    prefix = "self.__next_f.push("
    for script in page.select("script"):
        text = script.text.strip()
        if text.startswith(prefix):
            row, _ = json.JSONDecoder().raw_decode(text, len(prefix))
            if (
                isinstance(row, list)
                and len(row) == 2
                and row[0] == 1
                and isinstance(row[1], str)
            ):
                yield row[1]


def product_variants(data, phone):
    for match in re.finditer(r'"product":(?=\{"slug":")', data):
        item, _ = json.JSONDecoder().raw_decode(data, match.end())
        if item.get("slug") != product_slug(phone):
            continue
        yield item


def parse(phone, html):
    page = BeautifulSoup(html, "html.parser", parse_only=SoupStrainer("script"))
    product = read_product(page, phone)
    data = "".join(page_data(page))
    variants = list(product_variants(data, phone))
    offers = product.get("offers")
    if (
        not offers
        and variants
        and all(item.get("inStock") is False for item in variants)
    ):
        raise OutOfStock("Out of stock")
    if (
        isinstance(offers, dict)
        and offers.get("availability") == "https://schema.org/OutOfStock"
    ):
        raise OutOfStock("Out of stock")
    if (
        not isinstance(offers, dict)
        or offers.get("availability") != "https://schema.org/InStock"
    ):
        raise Unavailable("No confirmed availability")
    if offers.get("priceCurrency") != "IRR" or type(offers.get("lowPrice")) is not int:
        raise ValueError("Unexpected price format")
    ram_options = set(
        re.findall(rf"(?<!\d){phone.storage_gb} گیگابایت / (\d+) گیگابایت رم", data)
    )
    if ram_options != {str(phone.ram_gb)}:
        raise Unavailable("Missing or ambiguous RAM configuration")
    for item in variants:
        if item.get("inStock") is not True:
            continue
        scopes = item.get("scopes")
        if (
            not isinstance(scopes, list)
            or not scopes
            or not all(isinstance(s, dict) for s in scopes)
        ):
            continue
        # The visible chart is in toman. Cross-check against the IRR aggregate.
        if (
            type(scopes[0].get("now")) is not int
            or scopes[0]["now"] * 10 != offers["lowPrice"]
        ):
            raise ValueError("Inconsistent price units")
        amounts = [
            s.get("now") for s in scopes if s.get("value") == str(phone.storage_gb)
        ]
        if (
            len(amounts) == 1
            and type(amounts[0]) is int
            and 0 < amounts[0] < 2**63
            and amounts[0] >= scopes[0]["now"]
        ):
            return amounts[0]
    raise Unavailable("No price for this storage capacity")


def quote(phone):
    response = requests.get(url(phone), timeout=(5, 15), allow_redirects=False)
    if response.status_code != 200:
        raise ValueError(f"HTTP {response.status_code}")
    return parse(phone, response.content.decode("utf-8"))
