import json
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Ariza, ArizaHujjat, ArizaTarix
from .surveys import SOROVNOMALAR, TILLAR

User = get_user_model()

# Barcha qabul qilinadigan tillar (kengaytirilgan ro'yxat)
ALL_LANGS = [t[0] for t in TILLAR]  # ['uz', 'uz_cyrl', 'ru', 'kaa']


class BasePanelTests(TestCase):
    """Direktor panel testlarining umumiy qurilishi."""

    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        # Testlar uchun manifestga (collectstatic) talab qilmaydigan static storage.
        # Ishchi mühitda saqlanadigan CompressedManifestStaticFilesStorage o'zgarmaydi.
        self.override = override_settings(
            MEDIA_ROOT=self.media_dir,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
                },
            },
        )
        self.override.enable()

        self.direktor = User.objects.create_superuser(
            username="direktor",
            email="direktor@maktab46.uz",
            password="StrongPassword123!",
            first_name="Maktab",
            last_name="Direktori",
        )
        self.direktor_guruh = Group.objects.create(name="Direktor")
        self.direktor_orinbosar = User.objects.create_user(
            username="direktor2",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.direktor_orinbosar.groups.add(self.direktor_guruh)

        # Oddiy staff xodim (Direktor guruhida emas) kira olmasligi kerak
        self.oddiy_xodim = User.objects.create_user(
            username="oqituvchi",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.oddiy_user = User.objects.create_user(
            username="oddiy",
            password="StrongPassword123!",
            is_staff=False,
        )

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_dir, ignore_errors=True)


class HomePageRenderingTests(BasePanelTests):
    """Asosiy sahifa (/) va QR parametr (/?qr=TEST123) Rendering barcha tillarda."""

    def test_home_get_all_languages(self):
        """Barcha qabul qilinadigan tillar bilan GET so'rovi 200 qaytarishi kerak."""
        for til in ALL_LANGS:
            with self.subTest(til=til):
                response = self.client.get(reverse("home"), {"lang": til})
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "arizalar/home.html")
                self.assertEqual(response.context["tanlangan_til"], til)

    def test_home_qr_parameter(self):
        """/?qr=TEST123 parametri bilan sahifa 200 qaytishi va til uz bo'lishi kerak."""
        response = self.client.get(reverse("home"), {"qr": "TEST123"})
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "arizalar/home.html")
        self.assertEqual(response.context["qr_kod"], "TEST123")
        self.assertEqual(response.context["muassasa_ismi"], "QR kodi: TEST123")
        self.assertEqual(response.context["tanlangan_til"], "uz")

    def test_home_invalid_lang_falls_back_to_uz(self):
        """Noma'lum til parametri uz ga qaytarilishi kerak."""
        response = self.client.get(reverse("home"), {"lang": "xx"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["tanlangan_til"], "uz")


class ArizaSubmissionTests(BasePanelTests):
    """Taklif, E'tiroz va So'rovnoma formalarini yuborish (to'g'ri va xato ma'lumotlar, fayl tekshiruv)."""

    def _post(self, til="uz", **kwargs):
        data = {
            "ariza_turi": Ariza.Turlar.TAKLIF,
            "arizachi_turi": Ariza.ArizachiTurlari.OTA_ONA,
            "arizachi_fish": "Toshmatova Dilnoza",
            "telefon": "+998 90 123 45 67",
            "matn": "Maktab kutubxonasiga yangi badiiy kitoblar qo'shishni taklif qilaman.",
            "til": til,
            "sorovnoma_json": "[]",
        }
        data.update(kwargs)
        return self.client.post(reverse("home"), data)

    def test_taklif_valid_with_file_upload(self):
        """To'g'ri Taklif + 2 ta ruxsat berilgan fayl yuklash."""
        pdf = SimpleUploadedFile("taklif.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        jpg = SimpleUploadedFile("rasm.jpg", b"\xff\xd8\xff\xe0", content_type="image/jpeg")
        response = self._post(til="uz", hujjatlar=[pdf, jpg])
        self.assertEqual(Ariza.objects.count(), 1)
        ariza = Ariza.objects.first()
        self.assertTrue(ariza.raqam.startswith("ARZ-"))
        self.assertEqual(ariza.til, "uz")
        self.assertRedirects(response, reverse("ariza_muvaffaqiyat", args=[ariza.raqam]))
        self.assertEqual(ArizaHujjat.objects.filter(ariza=ariza).count(), 2)
        self.assertEqual(ArizaTarix.objects.filter(ariza=ariza).count(), 1)

    def test_taklif_valid_all_languages(self):
        """Taklif formasi barcha form tilida (uz, uz_cyrl, ru) qabul qilinishi kerak."""
        for til in ["uz", "uz_cyrl", "ru"]:
            with self.subTest(til=til):
                Ariza.objects.all().delete()
                response = self._post(til=til)
                self.assertEqual(response.status_code, 302, msg=f"til={til}")
                self.assertEqual(Ariza.objects.count(), 1)
                self.assertEqual(Ariza.objects.first().til, til)

    def test_etiroz_valid(self):
        """E'tiroz formasi to'g'ri yuborilishi kerak."""
        Ariza.objects.all().delete()
        response = self._post(
            ariza_turi=Ariza.Turlar.ETIROZ,
            matn="Sinfxonada isitish tizimi yaxshi ishlamayapti.",
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Ariza.objects.count(), 1)
        self.assertEqual(Ariza.objects.first().ariza_turi, Ariza.Turlar.ETIROZ)

    def test_taklif_empty_matn_rejected(self):
        """Taklif/E'tiroz uchun matn bo'sh bo'lsa rad qilinishi kerak."""
        response = self._post(matn="")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertFormError(response.context["form"], "matn", "Iltimos, taklifingizni yozing.")

    def test_etiroz_empty_matn_rejected(self):
        """E'tiroz matni bo'sh bo'lsa rad qilinishi kerak."""
        response = self._post(
            ariza_turi=Ariza.Turlar.ETIROZ,
            matn="",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertTrue(response.context["form"].errors.get("matn"))

    def test_sorovnoma_valid_full(self):
        """To'liq 5 ta savolli so'rovnoma saqlanishi kerak."""
        savollar = SOROVNOMALAR["parent"]["uz"]
        javob_dict = {}
        for s in savollar:
            javob_dict[s["id"]] = {
                "javoblar": [s["variantlar"][-1]],
                "boshqa": "Mening qo'shimcha fikrim",
            }
        Ariza.objects.all().delete()
        response = self.client.post(
            reverse("home"),
            {
                "ariza_turi": Ariza.Turlar.SOROVNOMA,
                "arizachi_turi": Ariza.ArizachiTurlari.OTA_ONA,
                "arizachi_fish": "Karimov Aziz",
                "telefon": "+998 91 222 33 44",
                "til": "uz",
                "sorovnoma_json": json.dumps(javob_dict),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Ariza.objects.count(), 1)
        ariza = Ariza.objects.first()
        self.assertEqual(len(ariza.sorovnoma_javoblari), 5)

    def test_sorovnoma_incomplete_rejected(self):
        """To'liq bo'lmagan so'rovnoma rad etilishi kerak."""
        savollar = SOROVNOMALAR["parent"]["uz"]
        javob_dict = {s["id"]: {"javoblar": [s["variantlar"][0]]} for s in savollar[:2]}
        Ariza.objects.all().delete()
        response = self.client.post(
            reverse("home"),
            {
                "ariza_turi": Ariza.Turlar.SOROVNOMA,
                "arizachi_turi": Ariza.ArizachiTurlari.OTA_ONA,
                "arizachi_fish": "Karimov Aziz",
                "telefon": "+998 91 222 33 44",
                "til": "uz",
                "sorovnoma_json": json.dumps(javob_dict),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)

    def test_sorovnoma_invalid_json_rejected(self):
        """Noto'g'ri JSON formatdagi so'rovnoma rad etilishi kerak."""
        Ariza.objects.all().delete()
        response = self.client.post(
            reverse("home"),
            {
                "ariza_turi": Ariza.Turlar.SOROVNOMA,
                "arizachi_turi": Ariza.ArizachiTurlari.OTA_ONA,
                "arizachi_fish": "Karimov Aziz",
                "telefon": "+998 91 222 33 44",
                "til": "uz",
                "sorovnoma_json": "{not valid json",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertTrue(response.context["form"].non_field_errors())

    def test_short_fish_rejected(self):
        """3 belgidan kam F.I.Sh. rad etilishi kerak."""
        response = self._post(arizachi_fish="Ab")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertTrue(response.context["form"].errors.get("arizachi_fish"))

    def test_invalid_phone_rejected(self):
        """Noto'g'ri telefon raqami rad etilishi kerak."""
        response = self._post(telefon="123")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertTrue(response.context["form"].errors.get("telefon"))

    def test_invalid_file_extension_rejected(self):
        """Qo'llab-quvvatlanmaydigan kengaytmali fayl (.exe) rad etilishi kerak."""
        exe = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")
        response = self._post(hujjatlar=[exe])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertTrue(response.context["form"].errors)

    def test_oversized_file_rejected(self):
        """10 MB dan katta fayl rad etilishi kerak."""
        big = SimpleUploadedFile("big.pdf", b"0" * (11 * 1024 * 1024), content_type="application/pdf")
        response = self._post(hujjatlar=[big])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertTrue(response.context["form"].errors)

    def test_too_many_files_rejected(self):
        """5 tadan ko'p fayl yuklash urinishi rad etilishi kerak."""
        files = [
            SimpleUploadedFile(f"f{i}.txt", b"content", content_type="text/plain")
            for i in range(6)
        ]
        response = self._post(hujjatlar=files)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ariza.objects.count(), 0)
        self.assertTrue(response.context["form"].errors)

    def test_valid_mixed_files_accepted(self):
        """Ruxsat berilgan turdagi bir nechta fayl yuklash."""
        files = [
            SimpleUploadedFile("a.pdf", b"%PDF-1.4", content_type="application/pdf"),
            SimpleUploadedFile("b.png", b"\x89PNG\r\n", content_type="image/png"),
            SimpleUploadedFile("c.mp3", b"ID3", content_type="audio/mpeg"),
        ]
        response = self._post(hujjatlar=files)
        self.assertEqual(response.status_code, 302)
        ariza = Ariza.objects.first()
        self.assertEqual(ArizaHujjat.objects.filter(ariza=ariza).count(), 3)


class StatusCheckTests(BasePanelTests):
    """/tekshirish/ sahifasi testi."""

    def test_tekshirish_get(self):
        response = self.client.get(reverse("ariza_tekshirish"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "arizalar/tekshirish.html")

    def test_tekshirish_wrong_phone(self):
        ariza = Ariza.objects.create(
            ariza_turi=Ariza.Turlar.ETIROZ,
            arizachi_turi=Ariza.ArizachiTurlari.OQUVCHI,
            arizachi_fish="Qodirov Jasur",
            telefon="+998 91 555 44 33",
            matn="Sinfxonada isitish tizimi yaxshi ishlamayapti.",
        )
        response = self.client.post(
            reverse("ariza_tekshirish"),
            {"raqam": ariza.raqam, "telefon": "+998 91 000 00 00"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["topilmadi"])
        self.assertIsNone(response.context["ariza"])

    def test_tekshirish_correct_phone(self):
        ariza = Ariza.objects.create(
            ariza_turi=Ariza.Turlar.ETIROZ,
            arizachi_turi=Ariza.ArizachiTurlari.OQUVCHI,
            arizachi_fish="Qodirov Jasur",
            telefon="+998 91 555 44 33",
            matn="Sinfxonada isitish tizimi yaxshi ishlamayapti.",
        )
        response = self.client.post(
            reverse("ariza_tekshirish"),
            {"raqam": ariza.raqam.lower(), "telefon": "915554433"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["topilmadi"])
        self.assertEqual(response.context["ariza"], ariza)

    def test_tekshirish_nonexistent_raqam(self):
        response = self.client.post(
            reverse("ariza_tekshirish"),
            {"raqam": "ARZ-2026-9999", "telefon": "+998 91 555 44 33"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["topilmadi"])
        self.assertIsNone(response.context["ariza"])


class PanelAccessTests(BasePanelTests):
    """Panel kirish, ruxsatsiz kirish bloklanishi, dashboard filtrlari va QR kod generatsiya."""

    def test_panel_login_get(self):
        response = self.client.get(reverse("panel_login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "arizalar/panel_login.html")

    def test_panel_login_success(self):
        response = self.client.post(
            reverse("panel_login"),
            {"username": "direktor", "password": "StrongPassword123!"},
        )
        self.assertRedirects(response, reverse("panel_dashboard"))

    def test_panel_login_invalid_credentials(self):
        response = self.client.post(
            reverse("panel_login"),
            {"username": "direktor", "password": "wrongpassword"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_unauthenticated_blocked_from_panel(self):
        """Anonim foydalanuvchi panel sahifalariga kira olmasligi kerak."""
        urls = [
            reverse("panel_dashboard"),
            reverse("panel_sorovnoma_tahlili"),
            reverse("panel_csv_eksport"),
            reverse("panel_qr_generate"),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)

    def test_oddiy_user_blocked_from_panel(self):
        """Direktor guruhiga a'zo bo'lmagan foydalanuvchi panelga kira olmasligi kerak."""
        self.client.force_login(self.oddiy_user)
        for url in [reverse("panel_dashboard"), reverse("panel_qr_generate")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_direktor_can_access_panel(self):
        self.client.force_login(self.direktor)
        for url in [reverse("panel_dashboard"), reverse("panel_qr_generate")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_dashboard_filters(self):
        """Dashboard qidiruv va holat/turi/kim bo'yicha filtrlash."""
        self.client.force_login(self.direktor)
        Ariza.objects.create(
            ariza_turi=Ariza.Turlar.TAKLIF,
            arizachi_turi=Ariza.ArizachiTurlari.OTA_ONA,
            arizachi_fish="Ali Valiyev",
            telefon="+998 90 111 22 33",
            matn="Kitoblar kerak",
            holat=Ariza.Holatlar.YANGI,
        )
        Ariza.objects.create(
            ariza_turi=Ariza.Turlar.ETIROZ,
            arizachi_turi=Ariza.ArizachiTurlari.XODIM,
            arizachi_fish="G'ulomova Sitora",
            telefon="+998 91 222 33 44",
            matn="Isitish xechilish",
            holat=Ariza.Holatlar.RAD_ETILDI,
        )

        response = self.client.get(reverse("panel_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["arizalar"]), 2)

        response = self.client.get(reverse("panel_dashboard"), {"holat": Ariza.Holatlar.YANGI})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["arizalar"]), 1)
        self.assertEqual(response.context["arizalar"][0].arizachi_fish, "Ali Valiyev")

        response = self.client.get(reverse("panel_dashboard"), {"turi": Ariza.Turlar.ETIROZ})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["arizalar"]), 1)
        self.assertEqual(response.context["arizalar"][0].arizachi_fish, "G'ulomova Sitora")

        response = self.client.get(reverse("panel_dashboard"), {"kim": Ariza.ArizachiTurlari.OTA_ONA})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["arizalar"]), 1)
        self.assertEqual(response.context["arizalar"][0].arizachi_fish, "Ali Valiyev")

        response = self.client.get(reverse("panel_dashboard"), {"q": "Isitish"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["arizalar"]), 1)

    def test_qr_generate_png(self):
        self.client.force_login(self.direktor)
        response = self.client.post(
            reverse("panel_qr_generate"),
            {"organization": "Andijon-46", "format": "png"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("attachment; filename=", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"\x89PNG"))

    def test_qr_generate_pdf(self):
        self.client.force_login(self.direktor)
        response = self.client.post(
            reverse("panel_qr_generate"),
            {"organization": "Andijon-46", "format": "pdf"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment; filename=", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_qr_generate_blocked_for_unauthenticated(self):
        response = self.client.post(
            reverse("panel_qr_generate"),
            {"organization": "Andijon-46", "format": "png"},
        )
        self.assertEqual(response.status_code, 302)

    def test_panel_ariza_detail_and_tarix(self):
        """Direktor arizani ko'rib chiqishi va holat o'zgarishi tarixi yozilishi."""
        self.client.force_login(self.direktor)
        ariza = Ariza.objects.create(
            ariza_turi=Ariza.Turlar.TAKLIF,
            arizachi_turi=Ariza.ArizachiTurlari.OTA_ONA,
            arizachi_fish="Saidova Malika",
            telefon="+998 93 777 88 99",
            matn="Laboratoriya jihozlarini yangilash kerak.",
        )
        response = self.client.get(reverse("panel_ariza_detail", args=[ariza.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, ariza.raqam)

        rad_resp = self.client.post(
            reverse("panel_ariza_detail", args=[ariza.pk]),
            {"holat": Ariza.Holatlar.RAD_ETILDI, "direktor_javobi": ""},
        )
        self.assertEqual(rad_resp.status_code, 200)
        ariza.refresh_from_db()
        self.assertEqual(ariza.holat, Ariza.Holatlar.YANGI)
        self.assertEqual(ArizaTarix.objects.filter(ariza=ariza).count(), 0)

        rad_resp = self.client.post(
            reverse("panel_ariza_detail", args=[ariza.pk]),
            {
                "holat": Ariza.Holatlar.RAD_ETILDI,
                "direktor_javobi": "Bunaqa imkoniyat yo'q.",
            },
        )
        self.assertRedirects(rad_resp, reverse("panel_ariza_detail", args=[ariza.pk]))
        ariza.refresh_from_db()
        self.assertEqual(ariza.holat, Ariza.Holatlar.RAD_ETILDI)
        self.assertEqual(ArizaTarix.objects.filter(ariza=ariza).count(), 1)
