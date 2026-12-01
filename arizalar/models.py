import os
import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


def ariza_fayl_yoli(instance, filename):
    """Yuklangan hujjatlar uchun xavfsiz va tartibli saqlash yo'li."""
    ext = os.path.splitext(filename)[1].lower()
    hozir = timezone.localdate()
    return f"arizalar/{hozir.year}/{hozir.month:02d}/{uuid.uuid4().hex}{ext}"


class Ariza(models.Model):
    """46-maktab direktoriga yuboriladigan taklif, e'tiroz va so'rovnomalar modeli."""

    class Turlar(models.TextChoices):
        TAKLIF = "taklif", "Taklif"
        ETIROZ = "etiroz", "E'tiroz"
        SOROVNOMA = "sorovnoma", "So'rovnoma"

    class Holatlar(models.TextChoices):
        YANGI = "yangi", "Yangi"
        KORILMOQDA = "korilmoqda", "Ko'rib chiqilmoqda"
        TASDIQLANDI = "tasdiqlandi", "Hal qilindi"
        RAD_ETILDI = "rad_etildi", "Rad etildi"

    class ArizachiTurlari(models.TextChoices):
        XODIM = "staff", "Xodimlar va o'qituvchilar"
        OQUVCHI = "student", "O'quvchi"
        OTA_ONA = "parent", "Ota-ona"

    raqam = models.CharField(
        max_length=24,
        unique=True,
        blank=True,
        editable=False,
        verbose_name="Murojaat raqami",
    )
    ariza_turi = models.CharField(
        max_length=30,
        choices=Turlar.choices,
        default=Turlar.TAKLIF,
        verbose_name="Murojaat turi",
    )
    arizachi_turi = models.CharField(
        max_length=20,
        choices=ArizachiTurlari.choices,
        default=ArizachiTurlari.OTA_ONA,
        verbose_name="Kim tomonidan",
    )
    arizachi_fish = models.CharField(
        max_length=150,
        verbose_name="F.I.Sh.",
    )
    telefon = models.CharField(
        max_length=30,
        verbose_name="Telefon raqam",
    )
    oquvchi_fish = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="O'quvchi F.I.Sh.",
    )
    sinf = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Sinfi",
    )
    mavzu = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Mavzu",
    )
    matn = models.TextField(
        blank=True,
        verbose_name="Taklif yoki e'tiroz matni",
    )
    sorovnoma_javoblari = models.JSONField(
        default=list,
        blank=True,
        verbose_name="So'rovnoma javoblari",
    )
    til = models.CharField(
        max_length=10,
        default="uz",
        verbose_name="Murojaat tili",
    )
    holat = models.CharField(
        max_length=20,
        choices=Holatlar.choices,
        default=Holatlar.YANGI,
        db_index=True,
        verbose_name="Holati",
    )
    direktor_javobi = models.TextField(
        blank=True,
        verbose_name="Direktor javobi",
    )
    masul_xodim = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="korilgan_arizalar",
        verbose_name="Ko'rib chiqqan direktor",
    )
    yaratilgan_vaqt = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="Yuborilgan vaqt",
    )
    yangilangan_vaqt = models.DateTimeField(
        auto_now=True,
        verbose_name="Yangilangan vaqt",
    )
    javob_vaqti = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Javob berilgan vaqt",
    )

    class Meta:
        ordering = ["-yaratilgan_vaqt"]
        verbose_name = "Murojaat"
        verbose_name_plural = "Murojaatlar"

    def __str__(self):
        return f"{self.raqam} — {self.arizachi_fish}"

    @property
    def qisqa_sarlavha(self):
        if self.mavzu:
            return self.mavzu
        if self.matn:
            return self.matn[:75] + ("..." if len(self.matn) > 75 else "")
        if self.ariza_turi == self.Turlar.SOROVNOMA:
            return f"{self.get_arizachi_turi_display()} so'rovnomasi ({len(self.sorovnoma_javoblari)}/5)"
        return self.get_ariza_turi_display()

    def save(self, *args, **kwargs):
        if not self.raqam:
            with transaction.atomic():
                self.raqam = f"TMP-{uuid.uuid4().hex[:12]}"
                super().save(*args, **kwargs)
                yil = timezone.localdate().year
                self.raqam = f"ARZ-{yil}-{self.pk:04d}"
                Ariza.objects.filter(pk=self.pk).update(raqam=self.raqam)
            return
        super().save(*args, **kwargs)


class ArizaHujjat(models.Model):
    """Murojaatga ilova qilingan rasm, audio, video yoki hujjat fayllari."""

    ariza = models.ForeignKey(
        Ariza,
        on_delete=models.CASCADE,
        related_name="hujjatlar",
        verbose_name="Murojaat",
    )
    fayl = models.FileField(
        upload_to=ariza_fayl_yoli,
        verbose_name="Fayl",
    )
    asl_nomi = models.CharField(
        max_length=255,
        verbose_name="Asl fayl nomi",
    )
    hajmi = models.PositiveIntegerField(
        default=0,
        verbose_name="Hajmi (bayt)",
    )
    yuklangan_vaqt = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Yuklangan vaqt",
    )

    class Meta:
        ordering = ["yuklangan_vaqt"]
        verbose_name = "Biriktirilgan fayl"
        verbose_name_plural = "Biriktirilgan fayllar"

    def __str__(self):
        return f"{self.ariza.raqam} — {self.asl_nomi}"

    @property
    def hajmi_matn(self):
        if self.hajmi < 1024:
            return f"{self.hajmi} B"
        if self.hajmi < 1024 * 1024:
            return f"{self.hajmi / 1024:.1f} KB"
        return f"{self.hajmi / (1024 * 1024):.1f} MB"

    @property
    def rasmmi(self):
        return os.path.splitext(self.asl_nomi)[1].lower() in {".jpg", ".jpeg", ".png", ".webp"}

    @property
    def audiomi(self):
        return os.path.splitext(self.asl_nomi)[1].lower() in {".mp3", ".m4a", ".ogg", ".wav"}

    @property
    def videomi(self):
        return os.path.splitext(self.asl_nomi)[1].lower() in {".mp4", ".webm"}


class ArizaTarix(models.Model):
    """Murojaat holati va direktor javobi o'zgarishlari tarixi."""

    ariza = models.ForeignKey(
        Ariza,
        on_delete=models.CASCADE,
        related_name="tarix",
        verbose_name="Murojaat",
    )
    eski_holat = models.CharField(
        max_length=20,
        choices=Ariza.Holatlar.choices,
        blank=True,
        verbose_name="Avvalgi holat",
    )
    yangi_holat = models.CharField(
        max_length=20,
        choices=Ariza.Holatlar.choices,
        verbose_name="Yangi holat",
    )
    izoh = models.TextField(
        blank=True,
        verbose_name="Izoh",
    )
    xodim = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Direktor",
    )
    vaqt = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Vaqt",
    )

    class Meta:
        ordering = ["-vaqt"]
        verbose_name = "Murojaat tarixi"
        verbose_name_plural = "Murojaat tarixlari"

    def __str__(self):
        return f"{self.ariza.raqam}: {self.yangi_holat}"
