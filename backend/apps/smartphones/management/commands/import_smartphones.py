import json
import re
from pathlib import Path
from time import sleep

import requests
from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone

from config.observability import event
from apps.smartphones.benchmarks import BENCHMARKS
from apps.recommendation.scoring import camera_score
from apps.smartphones.catalog import verified_catalog
from apps.smartphones.models import (
    Brand,
    Chipset,
    DiscoveryRun,
    Smartphone,
    PhoneVariant,
)
from apps.smartphones.specs import BASE, extract
from apps.smartphones.zoomit import product_slug
from apps.smartphones.services import check_price, sync_lock
from apps.smartphones.public_cache import changed

SNAPSHOT = Path(__file__).resolve().parents[2] / "data" / "phones.json"
IMPORT_LOCK = 0x494D504F5254


class TemporaryImportError(CommandError):
    """The scheduled task can safely retry after a transient source failure."""


def fetch(path):
    try:
        response = requests.get(BASE + path, timeout=(5, 20), allow_redirects=False)
    except (requests.Timeout, requests.ConnectionError) as exc:
        raise TemporaryImportError(f"Zoomit unavailable on {path}") from exc
    if response.status_code == 429 or 500 <= response.status_code < 600:
        raise TemporaryImportError(f"Zoomit HTTP {response.status_code} on {path}")
    if response.status_code != 200:
        raise CommandError(f"Zoomit HTTP {response.status_code} on {path}")
    return response.content.decode("utf-8")


def discover(html, include_newest=False):
    page = BeautifulSoup(html, "html.parser")
    if include_newest:
        # The newest-products rail can update before the paginated results.
        for link in page.select('[aria-label="جدیدترین محصولات"] a[href]'):
            match = re.fullmatch(r"/product/([a-z0-9-]{1,200})/", link["href"])
            if match:
                yield match[1]
    for script in page.select('script[type="application/ld+json"]'):
        try:
            body = json.loads(script.text)
        except json.JSONDecodeError:
            continue
        if not isinstance(body, dict):
            continue
        graph = body.get("@graph", [body])
        if not isinstance(graph, list):
            continue
        for group in graph:
            if not isinstance(group, dict) or group.get("@type") != "ItemList":
                continue
            items = group.get("itemListElement")
            if not isinstance(items, list):
                continue
            for item in items:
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
        parser.add_argument(
            "--include-newest",
            action="store_true",
            help="Also scan Zoomit's newest mobile list and latest product links.",
        )

    def live(self, pages, known, include_newest, run):
        seen = set()
        paths = ["list/mobile/"] + [
            f"list/mobile/?page={n}" for n in range(2, pages + 1)
        ]
        if include_newest:
            paths.insert(0, "list/mobile/?sort=Newest")
        for index, path in enumerate(paths):
            if index:
                sleep(1)
            html = fetch(path)
            slugs = list(discover(html, include_newest))
            if not slugs:
                raise CommandError(f"No Zoomit products found on {path}")
            for slug in slugs:
                if slug in known or slug in seen:
                    continue
                seen.add(slug)
                if run:
                    run.examined += 1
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

    def handle(self, *args, **opts):
        if not 1 <= opts["pages"] <= 10:
            raise CommandError("Choose 1 to 10 pages.")
        if opts["include_newest"] and not opts["live"]:
            raise CommandError("--include-newest requires --live.")
        if not opts["apply"]:
            return self.import_rows(opts)
        with sync_lock(IMPORT_LOCK) as acquired:
            if not acquired:
                raise CommandError("Another catalog import is running.")
            if not opts["live"]:
                return self.import_rows(opts)
            run = DiscoveryRun.objects.create()
            try:
                self.import_rows(opts, run)
                run.status = "success"
            except Exception:
                run.status = "failed"
                raise
            finally:
                run.finished_at = timezone.now()
                run.save()
                event(
                    "catalog_discovery",
                    run_id=run.pk,
                    status=run.status,
                    examined=run.examined,
                    added=len(run.added_names),
                    priced=run.priced,
                )

    def import_rows(self, opts, run=None):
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
            self.live(opts["pages"], known, opts["include_newest"], run)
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
                    try:
                        phone = insert(row)
                    except ValidationError as exc:
                        if not run:
                            raise
                        self.stderr.write(f"{slug}: {exc}")
                        continue
                    if html is not None:
                        run.added_names.append(phone.name)
                        try:
                            result = check_price(phone, "zoomit", apply=True, html=html)
                            self.stdout.write(f"{slug}: {result}")
                            if verified_catalog().filter(pk=phone.pk).exists():
                                run.priced += 1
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
                for phone in enriched:
                    phone.camera_score = camera_score(phone)
                Smartphone.objects.bulk_update(enriched, ["details", "camera_score"])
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
