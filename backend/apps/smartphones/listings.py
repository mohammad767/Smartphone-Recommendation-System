"""Bounded public listing pages. Reject partial model matches and unknown variants."""

import re
from time import sleep
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from django.db import transaction
from django.utils import timezone

from .models import PhoneVariant, VariantOffer
from .zoomit import slug
from .tracking import observe
from .quality import accept
from .public_cache import changed

URLS = {
    "torob": "https://torob.com/browse/94/گوشی-موبایل-mobile/",
    "technolife": "https://www.technolife.com/category/mobile/mobile-phone",
}
BRANDS = {
    "سامسونگ": "Samsung Galaxy",
    "شیائومی": "Xiaomi",
    "پوکو": "Xiaomi Poco",
    "آنر": "Honor",
    "موتورولا": "Motorola",
    "ریلمی": "Realme",
    "ناتینگ": "Nothing",
    "گوگل": "Google",
}
PRICE = r"([1-9][0-9]{0,2}(?:[,٫٬][0-9]{3}){2,3}) تومان"


def parse_listing(source, html):
    page = BeautifulSoup(html, "html.parser")
    for link in page.select("a[href]"):
        path = link["href"]
        title = (
            link.get_text(" ", strip=True)
            .replace("ي", "ی")
            .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        )
        if source == "torob":
            if not re.match(r"^/p/[a-f0-9-]{36}/", path):
                continue
            match = re.fullmatch(
                r"گوشی (\S+) (?:\((?:ویتنام|چین|هند)\) )?([A-Za-z0-9 +]+) \| حافظه (\d{1,4}) رم (\d{1,2}) گیگابایت (?:از )?"
                + PRICE,
                title,
            )
            if not match:
                continue
            brand, model, size, ram, amount = match.groups()
        else:
            if not re.match(r"^/product-\d+/", path):
                continue
            match = re.fullmatch(
                r"گوشی موبایل (\S+) (?:مدل )?([A-Za-z0-9 +]+) (?:دو سیم کارت )?ظرفیت (\d{1,4}) گیگابایت رم (\d{1,2}) گیگابایت(?: - (?:ویتنام|چین|هند))?",
                title,
            )
            section = link.find_parent("section")
            if not match or not section:
                continue
            for old in section.select(".line-through"):
                old.decompose()
            text = section.get_text(" ", strip=True)
            prices = re.findall(PRICE, text)
            if len(prices) != 1 or "ناموجود" in text:
                continue
            amount = prices[0]
            brand, model, size, ram = match.groups()
        if brand not in BRANDS or "+" in model or len(path) > 1900:
            continue
        model = model.removeprefix("Galaxy ") if brand == "سامسونگ" else model
        key = (slug(BRANDS[brand] + " " + model), int(ram), int(size))
        yield key, (int(re.sub(r"\D", "", amount)), urljoin(URLS[source], path))


def fetch_page(source, page):
    url = URLS[source] + (f"?page={page}" if page > 1 else "")

    response = requests.get(url, timeout=(5, 20), allow_redirects=False)
    if response.status_code != 200:
        raise ValueError(f"{source} HTTP {response.status_code}")
    rows = list(parse_listing(source, response.content.decode("utf-8")))
    if not rows:
        raise ValueError(f"No recognizable {source} offers")
    return rows


def sync_listing(source, phones, apply, pages=1):
    rows = []
    for page in range(1, pages + 1):
        if page > 1:
            sleep(1)
        rows.extend(fetch_page(source, page))
    with transaction.atomic():
        variants = PhoneVariant.objects.filter(smartphone__in=phones).select_related(
            "smartphone__brand"
        )
        if apply:
            variants = variants.select_for_update()
        known = {}
        for v in variants:
            name = slug(v.smartphone.name)
            brand = slug(v.smartphone.brand.name)
            if not name.startswith(brand + "-"):
                name = brand + "-" + name
            key = (name, v.ram_gb, v.storage_gb)
            known[key] = None if key in known else v
        best = {}
        for key, pair in rows:
            if known.get(key):
                best[key] = min(pair, best.get(key, pair))
        if apply:
            VariantOffer.objects.filter(
                source=source, variant__smartphone__in=phones
            ).delete()
            best = {k: v for k, v in best.items() if accept(known[k], source, v[0])}
            for key, (amount, url) in best.items():
                observe(known[key], source, amount, url)
            VariantOffer.objects.bulk_create(
                [
                    VariantOffer(
                        variant=known[key],
                        source=source,
                        source_url=url,
                        price=amount,
                        checked_at=timezone.now(),
                    )
                    for key, (amount, url) in best.items()
                ]
            )
            changed()
        return len(best)
