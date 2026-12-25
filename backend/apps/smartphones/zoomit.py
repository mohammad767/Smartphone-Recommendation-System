"""Read variant-specific prices from the public product page, without running JS."""

import json
import re

from . import merchants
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


class Quotes(dict):
    """Memory pairs, with separately attributed merchant quotes and diagnostics."""

    def __init__(self, pairs, sellers, reason):
        super().__init__(pairs)
        self.sellers = sellers
        self.reason = reason


def parse_variants(phone, html):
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
    # Only the model's specifications describe its actual RAM/storage pairs.
    memory = [
        json.JSONDecoder().raw_decode(data, m.start())[0].get("value")
        for m in re.finditer(r'\{"id":12458,"title":', data)
    ]
    if any(not isinstance(value, str) for value in memory):
        raise ValueError("Invalid memory specifications")
    # Older pages expose a dedicated memory string instead of the field ID.
    if not memory:
        memory = [
            json.JSONDecoder().raw_decode(data, m.end())[0]
            for m in re.finditer(r'"memory":\s*(?=")', data)
        ]
    options = memory_options(" ".join(memory))
    initial = merchants.initial(data, product_slug(phone))
    rows = initial.get("online", [])
    blocked = {
        row["price"]["amount"]
        for row in rows
        if isinstance(row, dict)
        and isinstance(row.get("price"), dict)
        and type(row["price"].get("amount")) is int
        and merchants.unsuitable(row)
    }
    prices = {}
    reason = "missing_variants"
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
        reason = "aggregate_only" if len(scopes) == 1 else "no_storage_scope"
        for size, rams in options.items():
            amounts = [s.get("now") for s in scopes if s.get("value") == str(size)]
            if amounts and len(rams) != 1:
                reason = "ambiguous_ram"
            if len(rams) != 1 or len(amounts) != 1:
                continue
            amount = amounts[0]
            key = (next(iter(rams)), size)
            if type(amount) is int and amount in blocked:
                reason = "ineligible_offer"
                continue
            if (
                type(amount) is int
                and 0 < amount < 2**63
                and amount >= scopes[0]["now"]
            ):
                if prices.setdefault(key, amount) != amount:
                    raise ValueError("Conflicting variant prices")
    pairs = {
        (ram, size): prices.get((ram, size))
        for size, rams in options.items()
        for ram in rams
    }
    sellers = merchants.extract_offers(rows, options)
    if not pairs:
        reason = "missing_memory"
    elif prices or sellers:
        reason = "alternate_offers"
    return Quotes(pairs, sellers, reason)


def memory_options(text):
    options = {}
    for size, unit, ram in re.findall(
        r"(\d+) (گیگابایت|ترابایت) / (\d+) گیگابایت رم", text
    ):
        size = int(size) * (1024 if unit == "ترابایت" else 1)
        if 0 < size <= 16384 and 0 < int(ram) <= 256:
            options.setdefault(size, set()).add(int(ram))
    return options


def parse(phone, html):
    amount = parse_variants(phone, html).get((phone.ram_gb, phone.storage_gb))
    if not amount:
        raise Unavailable("No unambiguous price for this configuration")
    return amount


def quote(phone):
    response = requests.get(url(phone), timeout=(5, 15), allow_redirects=False)
    if response.status_code != 200:
        raise ValueError(f"HTTP {response.status_code}")
    return parse_variants(phone, response.content.decode("utf-8"))
