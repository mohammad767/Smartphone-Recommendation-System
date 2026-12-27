from django.conf import settings
from django.db import models


class Brand(models.Model):

    name = models.CharField(
        max_length=100,
        unique=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )


    class Meta:
        ordering = ["name"]
        verbose_name = "Brand"
        verbose_name_plural = "Brands"


    def __str__(self):
        return self.name


class Chipset(models.Model):
    benchmark_url = models.URLField(blank=True)
    name = models.CharField(max_length=100, unique=True)

    antutu_score = models.PositiveIntegerField(
        null=True,blank=True,help_text="AnTuTu v10 benchmark score"
    )

    geekbench_single = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    geekbench_multi = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    cpu_cores = models.PositiveSmallIntegerField(
        null=True,
        blank=True
    )

    cpu_frequency_ghz = models.FloatField(
        null=True,
        blank=True
    )

    gpu = models.CharField(
        max_length=100,
        null=True,
        blank=True
    )

    gpu_frequency_mhz = models.PositiveIntegerField(
        null=True,
        blank=True
    )


class Smartphone(models.Model):
    @property
    def effective_check(self):
        return getattr(self, "selected_check", getattr(self, "price_check", None))

    

    DISPLAY_TYPE = (
    
    ("LCD", "LCD"),
    ("IPS_LCD", "IPS LCD"),
    ("TFT", "TFT"),
    ("LTPS_LCD", "LTPS LCD"),

   
    ("OLED", "OLED"),
    ("POLED", "P-OLED"),
    ("AMOLED", "AMOLED"),
    ("SUPER_AMOLED", "Super AMOLED"),
    ("DYNAMIC_AMOLED", "Dynamic AMOLED"),
    ("DYNAMIC_AMOLED_2X", "Dynamic AMOLED 2X"),
    ("LTPO_OLED", "LTPO OLED"),
    ("LTPO_AMOLED", "LTPO AMOLED"),

    
    ("SUPER_RETINA_XDR", "Super Retina XDR"),
    ("RETINA_XDR", "Retina XDR"),
    ("XDR_OLED", "XDR OLED"),
)

    name = models.CharField(
        max_length=200,
        unique=True
    )


    brand = models.ForeignKey(
        Brand,
        on_delete=models.PROTECT,
        related_name="smartphones"
    )


    release_date = models.DateField(
        null=True,
        blank=True
    )


    chipset = models.ForeignKey(
        Chipset,
        on_delete=models.PROTECT,
        related_name="smartphones"
    )


   

    ram_gb = models.PositiveSmallIntegerField()

    storage_gb = models.PositiveIntegerField()


    storage_type = models.CharField(
        max_length=20,
        blank=True,
        choices=[
            ("nvme","NVMe"),("ufs","UFS"),("ufs2_1","UFS 2.1"),("ufs3_0","UFS 3.0"),("ufs4_1","UFS 4.1"),
            ("emmc", "eMMC"),
            ("ufs2_2", "UFS 2.2"),
            ("ufs3_1", "UFS 3.1"),
            ("ufs4_0", "UFS 4.0"),
        ]
    )


    

    battery_mah = models.PositiveIntegerField(default=5000)

    fast_charging_w = models.PositiveIntegerField(
        null=True,blank=True,default=0
    )


    

    display_refresh_hz = models.PositiveSmallIntegerField()

    display_ppi = models.PositiveIntegerField()
    
    display_type = models.CharField(max_length=20,choices=DISPLAY_TYPE)




    main_camera_mp = models.PositiveIntegerField()



    performance_score = models.FloatField(
        default=0
    )

    battery_score = models.FloatField(
        default=0
    )

    display_score = models.FloatField(
        default=0
    )

    camera_score = models.FloatField(
        default=0
    )
    
    
    details = models.JSONField(default=dict, blank=True, editable=False)
    zoomit_slug = models.SlugField(max_length=200, unique=True, null=True, blank=True, editable=False)
    technolife_url = models.URLField(max_length=500,null=True,blank=True)
    digikala_id = models.PositiveBigIntegerField(null=True, blank=True, unique=True)
    
    
    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )
    


    class Meta:

        ordering = [
            "-release_date"
        ]

        verbose_name = "Smartphone"
        verbose_name_plural = "Smartphones"

        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["brand"]),
            models.Index(fields=["performance_score"]),
            models.Index(fields=["camera_score"]),
            models.Index(fields=["display_score"]),
            models.Index(fields=["battery_score"])
        ]


    def __str__(self):
        return f"{self.brand.name} {self.name}"


class PriceHistory(models.Model):

    smartphone = models.ForeignKey(
        Smartphone,
        on_delete=models.CASCADE,
        related_name="price_history"
    )


    price = models.PositiveBigIntegerField()
    source_url = models.URLField(blank=True, default="", editable=False)


    created_at = models.DateTimeField(
        auto_now_add=True
    )

    

    class Meta:

        ordering = [
            "-created_at"
        ]

        verbose_name = "Price History"
        verbose_name_plural = "Price Histories"


        indexes = [
            models.Index(
                fields=[
                    "smartphone",
                    "-created_at",
                    "-id",
                ],
                name="phone_latest_history",
            ),
        ]


    def __str__(self):
        return f"{self.smartphone.name} - {self.price}"

class PriceCheck(models.Model):
    """Last completed lookup for a phone, independent of price history."""

    class Status(models.TextChoices):
        AVAILABLE = "available"
        OUT_OF_STOCK = "out_of_stock"
        UNMATCHED = "unmatched"
        ERROR = "error"

    smartphone = models.OneToOneField(
        Smartphone, on_delete=models.CASCADE, related_name="price_check"
    )
    source = models.CharField(max_length=16)
    reason = models.CharField(max_length=48, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status)
    checked_at = models.DateTimeField()
    verified_price = models.ForeignKey(
        PriceHistory, null=True, on_delete=models.CASCADE, related_name="+"
    )


class PhoneVariant(models.Model):
    smartphone = models.ForeignKey(
        Smartphone, related_name="variants", on_delete=models.CASCADE
    )
    ram_gb = models.PositiveSmallIntegerField()
    storage_gb = models.PositiveIntegerField()

    class Meta:
        ordering = ["storage_gb", "ram_gb"]
        constraints = [
            models.UniqueConstraint(
                fields=["smartphone", "ram_gb", "storage_gb"],
                name="unique_memory_variant",
            ),
            models.CheckConstraint(
                condition=models.Q(ram_gb__gt=0, storage_gb__gt=0),
                name="positive_memory",
            ),
        ]


class VariantOffer(models.Model):
    """Current independent quotes. Primary Zoomit prices remain in PriceHistory."""

    variant = models.ForeignKey(
        PhoneVariant, related_name="offers", on_delete=models.CASCADE
    )
    source = models.CharField(max_length=16)
    source_url = models.URLField(max_length=2048)
    price = models.PositiveBigIntegerField()
    checked_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["variant", "source"], name="unique_variant_provider"
            ),
            models.CheckConstraint(
                condition=models.Q(price__gt=0), name="positive_offer"
            ),
        ]


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    smartphone = models.ForeignKey(Smartphone, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "smartphone"], name="favorite_once")
        ]


class PricePoint(models.Model):
    """Changes in a single provider's verified price for one configuration."""

    variant = models.ForeignKey(PhoneVariant, on_delete=models.CASCADE)
    source = models.CharField(max_length=16)
    price = models.PositiveBigIntegerField()
    observed_at = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["variant", "source", "-observed_at"])]


class PriceAlert(models.Model):
    email_enabled = models.BooleanField(default=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    variant = models.ForeignKey(PhoneVariant, on_delete=models.CASCADE)
    target_price = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "variant"], name="one_target_per_variant"
            ),
            models.CheckConstraint(
                condition=models.Q(target_price__gt=0), name="positive_target"
            ),
        ]


class PriceNotification(models.Model):
    email_status = models.CharField(max_length=16, default="off")
    email_attempts = models.PositiveSmallIntegerField(default=0)
    email_sent_at = models.DateTimeField(null=True)
    next_attempt = models.DateTimeField(null=True, db_index=True)
    alert = models.OneToOneField(
        PriceAlert, on_delete=models.CASCADE, related_name="notification"
    )
    price = models.PositiveBigIntegerField()
    source = models.CharField(max_length=16)
    source_url = models.URLField(max_length=2048)
    sent_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)


class SyncRun(models.Model):
    source = models.CharField(max_length=16)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=16, default="running")


class DiscoveryRun(models.Model):
    """Keep live catalog imports separate from per-provider price checks."""

    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=16, default="running")
    examined = models.PositiveIntegerField(default=0)
    added_names = models.JSONField(default=list, blank=True)
    priced = models.PositiveIntegerField(default=0)


class PriceRejection(models.Model):
    """Most recent suspected outlier per variant and provider, for staff review."""

    variant = models.ForeignKey(PhoneVariant, on_delete=models.CASCADE)
    source = models.CharField(max_length=16)
    price = models.BigIntegerField()
    reference = models.PositiveBigIntegerField(null=True)
    reason = models.CharField(max_length=32)
    checked_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["variant", "source"], name="unique_rejected_quote"
            )
        ]
