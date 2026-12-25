from apps.smartphones.benchmarks import BENCHMARKS
import json
import re
from pathlib import Path
from time import sleep

import requests
from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.core.exceptions import ValidationError

from apps.smartphones.models import Brand, Chipset, Smartphone, PhoneVariant
from apps.smartphones.specs import BASE, extract
from apps.smartphones.zoomit import product_slug
from apps.smartphones.services import check_price
from apps.smartphones.public_cache import changed

SNAPSHOT = Path(__file__).resolve().parents[2] / "data" / "phones.json"


def fetch(path):
    response = requests.get(BASE + path, timeout=(5, 20), allow_redirects=False)
    if response.status_code != 200:
        raise CommandError(f"Zoomit HTTP {response.status_code} on {path}")
    return response.content.decode("utf-8")


def discover(html):
    for script in BeautifulSoup(html, "html.parser").select(
        'script[type="application/ld+json"]'
    ):
        body = json.loads(script.text)
        if not isinstance(body, dict):
            continue
        for group in body.get("@graph", [body]):
            if not isinstance(group, dict) or group.get("@type") != "ItemList":
                continue
            for item in group.get("itemListElement") or []:
                if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                    continue
                match = re.fullmatch(
                    re.escape(BASE) + r"([a-z0-9-]{1,200})/", item.get("url", "")
                )
                if match:
                    yield match[1]


@transaction.atomic
def insert(row):
    fields = row.copy()
    pairs = fields.pop("_pairs", [])
    brand_name = fields.pop("brand")
    chip_name = fields.pop("chipset")
    cores = fields.pop("cpu_cores")
    brand, _ = Brand.objects.get_or_create(name=brand_name)
    chipset, _ = Chipset.objects.get_or_create(
        name=chip_name, defaults={"cpu_cores": cores, **BENCHMARKS.get(chip_name, {})}
    )
    phone = Smartphone(brand=brand, chipset=chipset, **fields)
    phone.full_clean()
    phone.save()
    PhoneVariant.objects.bulk_create(
        [PhoneVariant(smartphone=phone, ram_gb=r, storage_gb=s) for r, s in pairs],
        ignore_conflicts=True,
    )
    return phone


class Command(BaseCommand):
    help = "Preview a curated catalog or discover Zoomit models. Add new phones with --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--live", action="store_true")
        parser.add_argument("--pages", type=int, default=1)

    def live(self, pages, known):
        seen = set()
        for page in range(1, pages + 1):
            slugs = list(
                discover(fetch("list/mobile/" + (f"?page={page}" if page > 1 else "")))
            )
            if not slugs:
                raise CommandError("No Zoomit products found")
            for slug in slugs:
                if slug in known or slug in seen:
                    continue
                seen.add(slug)
                sleep(1)
                try:
                    html = fetch(slug + "/")
                    yield extract(slug, html), html
                except CommandError as exc:
                    if not str(exc).startswith("Zoomit HTTP 404 "):
                        raise
                    self.stderr.write(str(exc))
                except ValueError as exc:
                    self.stderr.write(f"{slug}: {exc}")
            if page < pages:
                sleep(1)

    def handle(self, *args, **opts):
        if not 1 <= opts["pages"] <= 10:
            raise CommandError("Choose 1 to 10 pages.")
        known = set()
        names = set()
        extras = json.loads(
            SNAPSHOT.with_name("details.json").read_text(encoding="utf-8")
        )
        enriched = []
        for phone in Smartphone.objects.select_related("brand"):
            names.add(phone.name.casefold())
            try:
                key = product_slug(phone)
                known.add(key)
                if not opts["live"] and key in extras:
                    merged = {**extras[key], **phone.details}
                    if merged != phone.details:
                        phone.details = merged
                        enriched.append(phone)
            except ValueError:
                continue
        rows = (
            self.live(opts["pages"], known)
            if opts["live"]
            else (
                (row, None) for row in json.loads(SNAPSHOT.read_text(encoding="utf-8"))
            )
        )
        count = 0
        try:
            for row, html in rows:
                slug = row["zoomit_slug"]
                if slug in known or row["name"].casefold() in names:
                    continue
                if opts["apply"]:
                    if html is None:
                        row["details"] = extras.get(slug, {})
                    phone = insert(row)
                    if html is not None:
                        try:
                            result = check_price(phone, "zoomit", apply=True, html=html)
                            self.stdout.write(f"{slug}: {result}")
                        except ValueError as exc:
                            self.stderr.write(f"{slug}: {exc}")
                known.add(slug)
                names.add(row["name"].casefold())
                count += 1
                if not opts["apply"]:
                    self.stdout.write(
                        f'{row["name"]} {row["storage_gb"]}/{row["ram_gb"]} GB'
                    )
        except (requests.RequestException, ValidationError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        if opts["apply"] and not opts["live"]:
            if enriched:
                Smartphone.objects.bulk_update(enriched, ["details"])
                changed()
            variants = json.loads(
                SNAPSHOT.with_name("variants.json").read_text(encoding="utf-8")
            )
            PhoneVariant.objects.bulk_create(
                [
                    PhoneVariant(smartphone_id=pk, ram_gb=ram, storage_gb=size)
                    for pk, key in Smartphone.objects.filter(
                        zoomit_slug__in=list(variants)
                    ).values_list("pk", "zoomit_slug")
                    for ram, size in variants[key]
                ],
                ignore_conflicts=True,
            )
        self.stdout.write(f'{"Imported" if opts["apply"] else "Preview"}: {count}')
