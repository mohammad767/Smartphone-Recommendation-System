import math
import re

from apps.smartphones.models import Smartphone


STORAGE_SPEED_RANK = {
    "emmc": 1,
    "ufs2_1": 2,
    "ufs2_2": 2,
    "ufs3_0": 3,
    "ufs4_1": 4,
    "nvme": 4,
    "ufs3_1": 3,
    "ufs4_0": 4,
}


DISPLAY_TYPE_RANK = {
    "TFT": 1.0,
    "LCD": 1.5,
    "IPS_LCD": 2.0,
    "LTPS_LCD": 2.5,
    "OLED": 3.0,
    "POLED": 3.5,
    "AMOLED": 4.0,
    "SUPER_AMOLED": 4.5,
    "DYNAMIC_AMOLED": 5.0,
    "DYNAMIC_AMOLED_2X": 5.5,
    "LTPO_OLED": 5.5,
    "LTPO_AMOLED": 6.0,
    "RETINA_XDR": 5.0,
    "XDR_OLED": 5.0,
    "SUPER_RETINA_XDR": 5.5,
}


REFERENCE_MAX = {
    "antutu": 2200000,
    "geekbench_single": 4000,
    "geekbench_multi": 15000,
    "cpu_cores": 12,
    "cpu_frequency_ghz": 5,
    "gpu_frequency_mhz": 1600,
    "ram": 24,
    "storage_speed": 4,
    "battery": 6000,
    "charging": 240,
    "display_type": 6,
    "refresh": 165,
    "ppi": 550,
    "camera": 200,
}


def _scale(value, max_reference):
    if value is None:
        return 0

    return min(100, (value / max_reference) * 100)


def performance_score(phone):
    chipset = phone.chipset

    antutu = _scale(
        chipset.antutu_score,
        REFERENCE_MAX["antutu"],
    )

    geekbench_single = _scale(
        chipset.geekbench_single,
        REFERENCE_MAX["geekbench_single"],
    )

    geekbench_multi = _scale(
        chipset.geekbench_multi,
        REFERENCE_MAX["geekbench_multi"],
    )

    cpu_frequency = _scale(
        chipset.cpu_frequency_ghz,
        REFERENCE_MAX["cpu_frequency_ghz"],
    )

    cpu_cores = _scale(
        chipset.cpu_cores,
        REFERENCE_MAX["cpu_cores"],
    )

    gpu_frequency = _scale(
        chipset.gpu_frequency_mhz,
        REFERENCE_MAX["gpu_frequency_mhz"],
    )

    # Missing benchmark components are not zero scores.
    measured = [(antutu, 45)]
    for raw, scaled, weight in (
        (chipset.geekbench_multi, geekbench_multi, 20),
        (chipset.geekbench_single, geekbench_single, 15),
        (chipset.gpu_frequency_mhz, gpu_frequency, 10),
        (chipset.cpu_frequency_ghz, cpu_frequency, 5),
        (chipset.cpu_cores, cpu_cores, 5),
    ):
        if raw:
            measured.append((scaled, weight))
    chipset_score = sum(s * w for s, w in measured) / sum(w for _, w in measured)

    ram = _scale(
        phone.ram_gb,
        REFERENCE_MAX["ram"],
    )

    storage = _scale(
        STORAGE_SPEED_RANK.get(phone.storage_type, 1),
        REFERENCE_MAX["storage_speed"],
    )

    if (
        chipset.antutu_score is None
        and chipset.geekbench_single
        and chipset.geekbench_multi
    ):
        cpu = 0.4 * geekbench_single + 0.6 * geekbench_multi
        extras = [
            (s, w)
            for raw, s, w in (
                (chipset.gpu_frequency_mhz, gpu_frequency, 10),
                (chipset.cpu_frequency_ghz, cpu_frequency, 5),
            )
            if raw
        ]
        cpu = (cpu * 85 + sum(s * w for s, w in extras)) / (
            85 + sum(w for _, w in extras)
        )
        return round(cpu * 0.85 + ram * 0.10 + storage * 0.05, 2)

    if chipset.antutu_score is None:
        # Without benchmark data use only the known hardware proxies.
        parts = [(ram, 2)]
        if chipset.gpu_frequency_mhz:
            parts.append((gpu_frequency, 1))
        if chipset.cpu_frequency_ghz:
            parts.append((cpu_frequency, 1))
        if chipset.cpu_cores:
            parts.append((cpu_cores, 1))
        if phone.storage_type in STORAGE_SPEED_RANK:
            parts.append((storage, 1))
        return round(
            sum(score * weight for score, weight in parts)
            / sum(weight for _, weight in parts),
            2,
        )

    return round(
        chipset_score * 0.85 + ram * 0.10 + storage * 0.05,
        2,
    )


def battery_score(phone):
    capacity = _scale(
        phone.battery_mah,
        REFERENCE_MAX["battery"],
    )

    if not phone.fast_charging_w:
        return round(capacity, 2)

    charging = _scale(
        phone.fast_charging_w,
        REFERENCE_MAX["charging"],
    )

    return round(
        capacity * 0.8 + math.sqrt(charging * 100) * 0.2,
        2,
    )


def display_score(phone):
    panel = DISPLAY_TYPE_RANK.get(
        phone.display_type,
        1,
    )

    panel_score = _scale(
        panel,
        REFERENCE_MAX["display_type"],
    )

    refresh = _scale(
        phone.display_refresh_hz,
        REFERENCE_MAX["refresh"],
    )

    ppi = _scale(
        phone.display_ppi,
        REFERENCE_MAX["ppi"],
    )

    return round(
        refresh * 0.35 + ppi * 0.35 + panel_score * 0.30,
        2,
    )


def selfie_mp(phone):
    value = (phone.details or {}).get("selfie")
    match = re.match(r"^(\d+)\s*مگاپیکسل", value) if isinstance(value, str) else None
    return int(match[1]) if match else None


def camera_score(phone):
    # Resolution proxy only. Sensor size, processing and optics are not measured.
    main = 100 * math.log1p(min(phone.main_camera_mp, 200)) / math.log1p(200)
    selfie = selfie_mp(phone)
    if selfie:
        front = 100 * math.log1p(min(selfie, 64)) / math.log1p(64)
        return round(0.8 * main + 0.2 * front, 2)
    return round(main, 2)


def compute_scores(phone):
    """Pure function: compute scores without touching the DB."""

    return {
        "performance_score": performance_score(phone),
        "battery_score": battery_score(phone),
        "display_score": display_score(phone),
        "camera_score": camera_score(phone),
    }


def calculate_and_save_scores(phone):
    """Single-phone convenience wrapper."""

    scores = compute_scores(phone)

    for field, value in scores.items():
        setattr(phone, field, value)

    Smartphone.objects.filter(pk=phone.pk).update(**scores)


def calculate_and_save_scores_bulk(phones):
    """
    Efficient bulk path for recalculating many phones at once.

    Note:
        bulk_update bypasses save() and signals.
    """

    phones = list(phones)

    for phone in phones:
        scores = compute_scores(phone)

        for field, value in scores.items():
            setattr(phone, field, value)

    Smartphone.objects.bulk_update(
        phones,
        [
            "performance_score",
            "battery_score",
            "display_score",
            "camera_score",
        ],
        batch_size=500,
    )


def get_phone_scores(phone):
    return {
        "performance": phone.performance_score,
        "battery": phone.battery_score,
        "display": phone.display_score,
        "camera": phone.camera_score,
    }
