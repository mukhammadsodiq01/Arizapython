import json
import os
import re

from django import forms
from django.core.exceptions import ValidationError

from .models import Ariza
from .surveys import SOROVNOMALAR

RUXSAT_ETILGAN_KENGAYTMALAR = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".mp3",
    ".m4a",
    ".ogg",
    ".wav",
    ".mp4",
    ".webm",
    ".pdf",
    ".doc",
    ".docx",
    ".txt",
}
MAKSIMAL_FAYL_HAJMI = 10 * 1024 * 1024  # 10 MB
MAKSIMAL_FAYLLAR_SONI = 5


def telefon_raqamlarni_ajratish(qiymat: str) -> str:
    """Telefon raqamidan faqat raqamlarni ajratib oladi."""
    return re.sub(r"\D", "", qiymat or "")


def telefon_mos_keladimi(saqlangan: str, kiritilgan: str) -> bool:
    """Ikki telefon raqami oxirgi 9 ta raqami bo'yicha mos kelishini tekshiradi."""
    a = telefon_raqamlarni_ajratish(saqlangan)
    b = telefon_raqamlarni_ajratish(kiritilgan)
    if len(a) < 9 or len(b) < 9:
        return False
    return a[-9:] == b[-9:]


class MultiFileInput(forms.ClearableFileInput):
    """Bir nechta fayl yuklashga ruxsat beruvchi widget."""

    allow_multiple_selected = True


class MultiFileField(forms.FileField):
    """Bir nechta yuklangan faylni qayta ishlovchi form maydoni."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultiFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if not data:
            return []
        if isinstance(data, (list, tuple)):
            return [single_file_clean(d, initial) for d in data]
        return [single_file_clean(data, initial)]


class ArizaTopshirishForm(forms.ModelForm):
    """tm.edu.uz uslubidagi Taklif / E'tiroz / So'rovnoma murojaat formasi."""

    hujjatlar = MultiFileField(
        required=False,
        widget=MultiFileInput(
            attrs={
                "multiple": True,
                "accept": ".jpg,.jpeg,.png,.webp,.mp3,.m4a,.ogg,.wav,.mp4,.webm,.pdf,.doc,.docx,.txt",
                "class": "sr-only",
                "id": "file-upload",
            }
        ),
        label="Rasm yoki hujjat biriktirish",
    )
    sorovnoma_json = forms.CharField(required=False, widget=forms.HiddenInput())
    til = forms.ChoiceField(
        choices=[("uz", "uz"), ("uz_cyrl", "uz_cyrl"), ("ru", "ru")],
        initial="uz",
        required=False,
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = Ariza
        fields = [
            "ariza_turi",
            "arizachi_turi",
            "arizachi_fish",
            "telefon",
            "matn",
        ]
        widgets = {
            "ariza_turi": forms.HiddenInput(),
            "arizachi_turi": forms.HiddenInput(),
            "arizachi_fish": forms.TextInput(
                attrs={
                    "id": "fio",
                    "class": "tm-input",
                    "placeholder": "Familiya Ism Sharif",
                    "minlength": "3",
                    "maxlength": "150",
                    "autocomplete": "name",
                }
            ),
            "telefon": forms.TextInput(
                attrs={
                    "id": "phone",
                    "type": "tel",
                    "inputmode": "tel",
                    "class": "tm-input",
                    "placeholder": "+998 90 123 45 67",
                    "maxlength": "20",
                    "autocomplete": "tel",
                }
            ),
            "matn": forms.Textarea(
                attrs={
                    "id": "comment",
                    "class": "tm-textarea",
                    "rows": 7,
                    "maxlength": "5000",
                    "placeholder": "Maktab faoliyatini yaxshilash bo'yicha direktorga taklifingizni yozing",
                }
            ),
        }

    def clean_arizachi_fish(self):
        fish = (self.cleaned_data.get("arizachi_fish") or "").strip()
        if len(fish) < 3:
            raise ValidationError("F.I.Sh. kamida 3 ta belgidan iborat bo'lishi kerak.")
        return fish

    def clean_telefon(self):
        telefon = (self.cleaned_data.get("telefon") or "").strip()
        if len(telefon_raqamlarni_ajratish(telefon)) < 9:
            raise ValidationError("Iltimos, to'g'ri telefon raqamini kiriting (+998 90 123 45 67).")
        return telefon

    def clean_hujjatlar(self):
        fayllar = self.cleaned_data.get("hujjatlar") or []
        if len(fayllar) > MAKSIMAL_FAYLLAR_SONI:
            raise ValidationError(f"Ko'pi bilan {MAKSIMAL_FAYLLAR_SONI} ta fayl biriktirish mumkin.")
        for fayl in fayllar:
            ext = os.path.splitext(fayl.name)[1].lower()
            if ext not in RUXSAT_ETILGAN_KENGAYTMALAR:
                raise ValidationError(f"'{fayl.name}' fayl turi qo'llab-quvvatlanmaydi.")
            if fayl.size > MAKSIMAL_FAYL_HAJMI:
                raise ValidationError(f"'{fayl.name}' hajmi 10 MB dan oshmasligi kerak.")
        return fayllar

    def clean(self):
        cleaned = super().clean()
        turi = cleaned.get("ariza_turi")
        rol = cleaned.get("arizachi_turi")
        til = cleaned.get("til") or "uz"
        if til not in {"uz", "uz_cyrl", "ru"}:
            til = "uz"
        cleaned["til"] = til
        matn = (cleaned.get("matn") or "").strip()
        cleaned["matn"] = matn

        if turi in {Ariza.Turlar.TAKLIF, Ariza.Turlar.ETIROZ}:
            if not matn:
                label = "taklifingizni" if turi == Ariza.Turlar.TAKLIF else "e'tirozingizni"
                self.add_error("matn", f"Iltimos, {label} yozing.")
            cleaned["parsed_survey"] = []
        elif turi == Ariza.Turlar.SOROVNOMA:
            savollar = SOROVNOMALAR.get(rol, {}).get(til) or SOROVNOMALAR["parent"]["uz"]
            raw_json = (cleaned.get("sorovnoma_json") or "").strip()
            javob_xarita = {}
            if raw_json:
                try:
                    data = json.loads(raw_json)
                    if isinstance(data, dict):
                        javob_xarita = data
                except json.JSONDecodeError:
                    self.add_error(None, "So'rovnoma ma'lumotlari noto'g'ri formatda.")
                    return cleaned

            tuzilgan_javoblar = []
            javobsiz = 0
            for s in savollar:
                sid = s["id"]
                item = javob_xarita.get(sid) or {}
                tanlangan = item.get("javoblar") or []
                if isinstance(tanlangan, str):
                    tanlangan = [tanlangan]
                tanlangan = [v for v in tanlangan if v in s["variantlar"]]
                boshqa_matn = (item.get("boshqa") or "").strip()[:1000]
                if not tanlangan:
                    javobsiz += 1
                tuzilgan_javoblar.append(
                    {
                        "savol_id": sid,
                        "savol": s["savol"],
                        "javoblar": tanlangan,
                        "boshqa": boshqa_matn,
                    }
                )

            if javobsiz > 0:
                self.add_error(None, "Iltimos, so'rovnomadagi barcha 5 ta savolga javob bering.")
            cleaned["parsed_survey"] = tuzilgan_javoblar

        return cleaned


class ArizaTekshirishForm(forms.Form):
    """Murojaat raqami va telefon orqali holatni tekshirish formasi."""

    raqam = forms.CharField(
        max_length=24,
        label="Murojaat raqami",
        widget=forms.TextInput(
            attrs={"class": "tm-input", "placeholder": "Masalan: ARZ-2026-0001"}
        ),
    )
    telefon = forms.CharField(
        max_length=30,
        label="Telefon raqami",
        widget=forms.TextInput(
            attrs={"class": "tm-input", "placeholder": "+998 90 123 45 67"}
        ),
    )

    def clean_raqam(self):
        return self.cleaned_data["raqam"].strip().upper()


class DirektorJavobForm(forms.ModelForm):
    """Maktab direktori tomonidan murojaat holatini yangilash va javob yozish formasi."""

    class Meta:
        model = Ariza
        fields = ["holat", "direktor_javobi"]
        widgets = {
            "holat": forms.Select(attrs={"class": "tm-input"}),
            "direktor_javobi": forms.Textarea(
                attrs={
                    "class": "tm-textarea",
                    "rows": 4,
                    "placeholder": "Murojaatchiga direktor javobi yoki ko'rilgan chora haqida yozing...",
                }
            ),
        }

    def clean(self):
        cleaned = super().clean()
        holat = cleaned.get("holat")
        javob = (cleaned.get("direktor_javobi") or "").strip()
        if holat == Ariza.Holatlar.RAD_ETILDI and not javob:
            self.add_error(
                "direktor_javobi",
                "Murojaat rad etilganda sababini yozish majburiy.",
            )
        return cleaned
