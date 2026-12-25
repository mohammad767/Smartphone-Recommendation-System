"""Merchant listings embedded in a verified Zoomit product, without following links."""

import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

# Separate provider IDs from direct integrations. Never fetch merchant URLs.
SHOPS = {
    "digikala": "digikala.com",
    "technolife": "technolife.com",
    "bartardigital": "bartardigital.com",
    "unitech": "unitech.ir",
    "pishromobile": "pishromobile.com",
    "moboasia": "moboasia.com",
    "avaneed": "avaneed.com",
    "yasertebat": "yasertebat.com",
    "gooshi-online": "gooshi.online",
    "gooshishop": "gooshishop.com",
    "mobit": "mobit.ir",
    "farnaa": "farnaa.com",
    "tchmarket": "tchmarket.com",
    "isatisplus": "isatisplus.com",
    "kalabala": "kalabala.ir",
    "ttaria": "ttaria.com",
}
SOURCES = tuple("z_" + k for k in SHOPS)
EXCLUDE = re.compile(
    r"کارکرده|کار کرده|استوک|دست دوم|لایو|نمایشی|بدون سیم کارت|ریپک|رفرش|"
    r"بدون (?:کد )?(?:ر[یي]?ج[یي]?ستر|ر[یي]جستر)|رجیستر نشده|ناموجود|\b(?:used|demo|refurbished|unregistered)\b",
    re.I,
)


def initial(data, slug):
    for m in re.finditer(r'"initial":(?=\{"slug":")', data):
        item, _ = json.JSONDecoder().raw_decode(data, m.end())
        if item.get("slug") == slug and isinstance(item.get("online"), list):
            return item
    return {}


def pair(tags, text, options):
    """Use only the model's declared pairs, rejecting contradictory selectors."""
    sizes = set(tags.get("storage", ()))
    rams = set(tags.get("ram", ()))
    for value, unit in re.findall(
        r"(?:ظرفیت|حافظه(?: داخلی)?)\s*[:：]?\s*(\d{1,5})\s*(ترابایت|گیگابایت|TB|GB)?",
        text,
        re.I,
    ):
        sizes.add(str(int(value) * (1024 if unit.lower() in ("ترابایت", "tb") else 1)))
    rams.update(re.findall(r"(?:رم|\bRAM)\s*[:：]?\s*(\d{1,3})\b", text, re.I))
    if len(sizes) != 1 or len(rams) > 1:
        return
    size = next(iter(sizes))
    if not re.fullmatch(r"[0-9]{1,5}", size):
        return
    size = int(size)
    allowed = options.get(size, set())
    if not rams and len(allowed) == 1:
        return next(iter(allowed)), size
    if rams and next(iter(rams)) in {str(n) for n in allowed}:
        return int(next(iter(rams))), size


def listing(row, options, now):
    price = row["price"]
    click = row["click"]
    attrs = row["attributes"]
    text = row.get("description") or ""
    text = (
        text.replace("ي", "ی")
        .replace("\u200c", " ")
        .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    )
    tags = {}
    for tag in attrs["tags"]:
        tags.setdefault(tag["key"], set()).add(tag["value"])
    if (
        row.get("kind") != "Online"
        or row.get("available") is not True
        or click.get("outOfStock") is not False
        or attrs.get("condition") != "New"
        or tags.get("condition", set()) - {"new"}
        or tags.get("registration", set()) - {"registered"}
        or EXCLUDE.search(text)
        or price.get("currency") != "IRT"
        or type(price.get("amount")) is not int
        or not 0 < price["amount"] < 2**63
    ):
        return
    checked = datetime.fromisoformat(row["checkedAt"])
    if checked.tzinfo is None or not now - timedelta(hours=24) < checked <= now:
        return
    store = row["store"]["slug"]
    host = SHOPS.get(store)
    url = click["url"]
    if not host or len(url) > 2048 or re.search(r"[\\\s\x00-\x1f]", url):
        return
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc not in (host, "www." + host)
        or len(parsed.path) < 2
    ):
        return
    memory = pair(tags, text, options)
    if memory:
        return (*memory, "z_" + store), (price["amount"], url, checked)


def extract_offers(rows, options):
    best = {}
    now = datetime.now(timezone.utc)
    for row in rows:
        try:
            item = listing(row, options, now)
        except (KeyError, AttributeError, TypeError, ValueError):
            continue
        if item:
            key, value = item
            if key not in best or value[0] < best[key][0]:
                best[key] = value
    return best


def unsuitable(row):
    """Exclude aggregate prices that can be traced to an ineligible listing."""
    attrs = row.get("attributes") or {}
    text = str(row.get("description") or "").replace("\u200c", " ")
    if not isinstance(attrs, dict) or not isinstance(attrs.get("tags", []), list):
        return True
    return (
        attrs.get("condition") not in (None, "New")
        or EXCLUDE.search(text)
        or any(
            not isinstance(t, dict) or t.get("value") in ("used", "unregistered")
            for t in attrs.get("tags", [])
        )
    )
