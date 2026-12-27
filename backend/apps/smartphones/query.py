"""Parse model names, explicit hardware requirements and shopping intent."""

import re
from decimal import Decimal
import unicodedata
from dataclasses import dataclass

ALIASES = {
    "سامسونگ": "samsung",
    "گلکسی": "galaxy",
    "اپل": "apple",
    "ایفون": "iphone",
    "شیائومی": "xiaomi",
    "ردمی": "redmi",
    "پوکو": "poco",
    "پیکسل": "pixel",
    "گوگل": "google",
    "وانپلاس": "oneplus",
    "هواوی": "huawei",
    "انر": "honor",
    "نوکیا": "nokia",
    "موتورولا": "motorola",
    "ریلمی": "realme",
    "ناتینگ": "nothing",
    "اسنپدراگون": "snapdragon",
    "دایمنسیتی": "dimensity",
    "اگزینوس": "exynos",
    "الترا": "ultra",
    "اولترا": "ultra",
    "پرو": "pro",
    "مکس": "max",
    "پلاس": "plus",
    "نوت": "note",
    "لایت": "lite",
    "مینی": "mini",
    "فولد": "fold",
    "فلیپ": "flip",
    "گلوبال": "global",
    "اس": "s",
    "ای": "a",
    "زد": "z",
    "اف": "f",
    "شیامی": "xiaomi",
    "شیاومی": "xiaomi",
    "گالکسی": "galaxy",
}
INTENTS = {
    "گیمینگ": "performance",
    "بازی": "performance",
    "gaming": "performance",
    "عکاسی": "camera",
    "دوربین": "camera",
    "باتری": "battery",
    "نمایشگر": "display",
}
IGNORE = {
    "برای",
    "گوشی",
    "موبایل",
    "خرید",
    "با",
    "و",
    "مناسب",
    "قوی",
    "بهترین",
    "قیمت",
    "تومان",
    "تومن",
    "مدل",
}
TABLE = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يكىآ٫", "01234567890123456789یکیا.")


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold().translate(TABLE)
    text = re.sub("[\u064b-\u065fـ]", "", text).replace("‌", " ").replace("+", " plus ")
    for pattern, replacement in [
        (r"ای\s*فون", "ایفون"),
        (r"شیائ?و?می", "شیائومی"),
        (r"شیایومی", "شیائومی"),
        (r"وان\s*پلاس", "وانپلاس"),
        (r"اسنپ\s*دراگون", "اسنپدراگون"),
        (r"پرو\s*مکس", "پرو مکس"),
        (r"one\s+plus", "oneplus"),
    ]:
        text = re.sub(pattern, replacement, text)
    return text


def tokens(text):
    return [ALIASES.get(t, t) for t in re.findall(r"\d+|[^\W\d_]+", text)]


@dataclass
class Query:
    terms: list
    intents: set
    maximum: int | None
    ram: int | None
    storage: int | None

    def relevance(self, phone):
        if not self.terms:
            return 0
        name = tokens(normalize(phone.name))
        brand = tokens(normalize(phone.brand.name))
        chip = tokens(normalize(phone.chipset.name))
        product = brand + name

        # Numbers and single-letter families must match whole tokens.
        def matches(term, fields):
            return term in fields or (
                len(term) >= 3
                and not term.isdigit()
                and any(t.startswith(term) for t in fields)
            )

        if not all(matches(t, product) for t in self.terms):
            # A chipset number alone must never complete a partial model name.
            remaining = [t for t in self.terms if not matches(t, product)]
            if not any(t.isalpha() for t in remaining):
                return None
            if not all(matches(t, chip) for t in remaining):
                return None
            return 1
        if self.terms == name or self.terms == product:
            return 4
        if all(t in product for t in self.terms):
            return 3
        return 2


def parse(text):
    text = normalize(text)
    constraints = {}

    def take(match):
        key = match.lastgroup
        value = match.group(key)
        if key == "maximum":
            amount = int(Decimal(value) * 1000000)
        else:
            amount = int(value)
        if not 0 < amount <= {"maximum": 10**15, "ram": 256, "storage": 16384}[key]:
            raise ValueError("Invalid quantity")
        if key in constraints and constraints[key] != amount:
            raise ValueError("Conflicting requirements")
        constraints[key] = amount
        return " "

    text = re.sub(r"(?:تا|حداکثر)\s*(?P<maximum>\d+(?:\.\d+)?)\s*میلیون", take, text)
    text = re.sub(r"(?P<ram>\d+)\s*(?:گیگابایت|گیگ|gb)\s*(?:رم|ram)\b", take, text)
    text = re.sub(r"(?:رم|ram)\s*(?P<ram>\d+)\s*(?:گیگابایت|گیگ|gb)?", take, text)
    text = re.sub(
        r"(?:حافظه|storage)\s*(?P<storage>\d+)\s*(?:گیگابایت|گیگ|gb)?", take, text
    )
    text = re.sub(r"(?P<storage>\d+)\s*(?:گیگابایت|گیگ|gb)\b", take, text)
    words = tokens(text)
    if not words and text.strip() and not constraints:
        raise ValueError("Invalid search")
    intents = {INTENTS[w] for w in words if w in INTENTS}
    terms = [w for w in words if w not in IGNORE and w not in INTENTS]
    return Query(
        terms,
        intents,
        constraints.get("maximum"),
        constraints.get("ram"),
        constraints.get("storage"),
    )
