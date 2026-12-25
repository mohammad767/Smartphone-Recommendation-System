"""Extract factual mobile specifications from Zoomit product pages."""

from datetime import date
import json
import re


from bs4 import BeautifulSoup, SoupStrainer
from .zoomit import page_data, product_at, memory_options

BASE = "https://www.zoomit.ir/product/"


def panel(text):
    text = text.upper()
    for name in (
        "SUPER RETINA XDR",
        "DYNAMIC AMOLED 2X",
        "SUPER AMOLED",
        "LTPO AMOLED",
        "AMOLED",
        "POLED",
        "LTPO OLED",
        "OLED",
        "IPS LCD",
        "TFT",
        "LCD",
    ):
        if name in text.replace("DYNAMIC LTPO", "DYNAMIC"):
            return name.replace(" ", "_")
    raise ValueError("Unsupported display")


def capacity(text):
    variants = memory_options(text)
    if not variants:
        raise ValueError("No matching storage/RAM pair")
    # Prefer the smallest capacity with unambiguous RAM for price matching.
    size = min(variants, key=lambda n: (len(variants[n]) > 1, n))
    return size, min(variants[size])


def extract(slug, html):
    if not re.fullmatch("[a-z0-9-]{1,200}", slug):
        raise ValueError("Invalid slug")
    page = BeautifulSoup(html, "html.parser", parse_only=SoupStrainer("script"))
    product = product_at(page, BASE + slug + "/")
    name = product.get("alternateName")
    metadata = product.get("brand")
    brand = metadata.get("alternateName") if isinstance(metadata, dict) else None
    if (
        not isinstance(name, str)
        or not isinstance(brand, str)
        or not name.strip()
        or not brand.strip()
        or len(name) > 200
        or len(brand) > 100
    ):
        raise ValueError("Missing identity")
    text = "".join(page_data(page))
    fields = {}
    decoder = json.JSONDecoder()
    for match in re.finditer(r'\{"id":124\d\d,"title":', text):
        field, _ = decoder.raw_decode(text, match.start())
        if isinstance(field.get("value"), str):
            fields[field["id"]] = field["value"].strip()

    def number(key, unit, optional=False):
        match = re.match(r"^~?(\d+)\s*" + unit, fields.get(key, ""))
        if match and int(match[1]) > 0:
            return int(match[1])
        if not optional:
            raise ValueError(f"Missing field {key}")

    if fields.get(12428) != "عرضه شده":
        raise ValueError("Release not confirmed")
    months = (
        "ژانویه فوریه مارس آوریل مه ژوئن ژوئیه اوت سپتامبر اکتبر نوامبر دسامبر".split()
    )
    try:
        day, month, year = fields.get(12429, "").split()
        release = date(int(year), months.index(month) + 1, int(day)).isoformat()
    except ValueError:
        release = None
    storage, ram = capacity(fields.get(12458, ""))
    chip = fields.get(12452, "")
    if not chip or len(chip) > 100 or "\n" in chip:
        raise ValueError("Ambiguous chipset")
    kind = fields.get(12461, "").lower().replace(" ", "").replace(".", "_")
    if kind.startswith("emmc"):
        kind = "emmc"
    if kind not in {
        "emmc",
        "nvme",
        "ufs",
        "ufs2_1",
        "ufs2_2",
        "ufs3_0",
        "ufs3_1",
        "ufs4_0",
        "ufs4_1",
    }:
        kind = ""
    return dict(
        details=details(product, fields),
        _pairs=sorted(
            (r, s) for s, rs in memory_options(fields[12458]).items() for r in rs
        ),
        name=name,
        brand=brand,
        release_date=release,
        zoomit_slug=slug,
        chipset=chip,
        cpu_cores=number(12454, "هسته", True),
        storage_gb=storage,
        ram_gb=ram,
        storage_type=kind,
        display_type=panel(fields.get(12442, "")),
        display_ppi=number(12445, "پیکسل"),
        display_refresh_hz=number(12443, "هرتز"),
        battery_mah=number(12488, "میلی"),
        fast_charging_w=number(12492, "وات", True),
        main_camera_mp=number(12466, "مگاپیکسل"),
    )


def details(product, fields):
    """Only copy factual fields and product images from the matched product."""
    images = product.get("image", [])
    if isinstance(images, str):
        images = [images]
    if not isinstance(images, list):
        images = []
    photos = list(
        dict.fromkeys(
            u
            for u in images
            if isinstance(u, str)
            and re.fullmatch(r"https://api2\.zoomit\.ir/media/[a-zA-Z0-9._-]{8,300}", u)
        )
    )[:5]
    keys = {
        12433: "os",
        12436: "weight",
        12441: "screen_size",
        12444: "resolution",
        12456: "gpu",
        12480: "selfie",
        12494: "wireless_charging",
        12498: "port",
    }
    return {
        "photos": photos,
        **{
            key: fields[i]
            for i, key in keys.items()
            if fields.get(i) and len(fields[i]) <= 120
        },
    }
