import csv
import json
import mimetypes
import os
import qrcode
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    ArizaTekshirishForm,
    ArizaTopshirishForm,
    DirektorJavobForm,
    telefon_mos_keladimi,
)
from .models import Ariza, ArizaHujjat, ArizaTarix
from .surveys import MATNLAR, SOROVNOMALAR, TILLAR, barcha_savollar_uz


def direktormi(user):
    """Faqat maktab direktori (superuser yoki 'Direktor' guruhi) panelga kira oladi."""
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name="Direktor").exists()
    )


def home(request):
    """46-maktab direktoriga Taklif, E'tiroz va So'rovnoma yuborish sahifasi."""
    # QR kod parametri bilan kirish
    qr_kod = request.GET.get("qr", "")
    muassasa_ismi = None
    if qr_kod:
        # QR koddagi ma'lumotdan muassasa nomi aniqlanadi
        muassasa_ismi = f"QR kodi: {qr_kod}"
        tanlangan_til = "uz"
    else:
        tanlangan_til = request.GET.get("lang") or request.POST.get("til") or "uz"

    if tanlangan_til not in [t[0] for t in TILLAR]:
        tanlangan_til = "uz"

    # Tab holati (mobile-first tab interface)
    tanlanagan_tab = request.GET.get("tab", "taklif")
    tab_taklif_active = tanlanagan_tab == "taklif"
    tab_etiroz_active = tanlanagan_tab == "etiroz"
    tab_sorovnoma_active = tanlanagan_tab == "sorovnoma"

    if request.method == "POST":
        form = ArizaTopshirishForm(request.POST, request.FILES)
        if form.is_valid():
            ariza = form.save(commit=False)
            ariza.til = form.cleaned_data.get("til", "uz")
            ariza.sorovnoma_javoblari = form.cleaned_data.get("parsed_survey", [])
            ariza.save()

            for fayl in form.cleaned_data.get("hujjatlar", []):
                ArizaHujjat.objects.create(
                    ariza=ariza,
                    fayl=fayl,
                    asl_nomi=fayl.name,
                    hajmi=fayl.size,
                )
            ArizaTarix.objects.create(
                ariza=ariza,
                eski_holat="",
                yangi_holat=ariza.holat,
                izoh="Murojaat to'g'ridan-to'g'ri maktab direktoriga yuborildi.",
            )
            return redirect("ariza_muvaffaqiyat", raqam=ariza.raqam)
    else:
        form = ArizaTopshirishForm(
            initial={
                "ariza_turi": Ariza.Turlar.TAKLIF,
                "arizachi_turi": Ariza.ArizachiTurlari.OTA_ONA,
                "til": tanlangan_til,
            }
        )

    return render(
        request,
        "arizalar/home.html",
        {
            "form": form,
            "tillar": TILLAR,
            "tanlangan_til": tanlangan_til,
            "matnlar_json": json.dumps(MATNLAR, ensure_ascii=False),
            "sorovnomalar_json": json.dumps(SOROVNOMALAR, ensure_ascii=False),
            "qr_kod": qr_kod,
            "muassasa_ismi": muassasa_ismi,
            "post_xato": request.method == "POST",
            # Tab holati
            "tab_taklif_active": tab_taklif_active,
            "tab_etiroz_active": tab_etiroz_active,
            "tab_sorovnoma_active": tab_sorovnoma_active,
        },
    )


def ariza_muvaffaqiyat(request, raqam):
    """Murojaat direktorga yuborilganidan so'ng kuzatuv raqamini ko'rsatadi."""
    ariza = get_object_or_404(Ariza, raqam=raqam)
    return render(request, "arizalar/muvaffaqiyat.html", {"ariza": ariza})


def ariza_tekshirish(request):
    """Murojaat raqami va telefon orqali direktor javobini tekshirish."""
    ariza = None
    topilmadi = False
    initial = {}
    if request.GET.get("raqam"):
        initial["raqam"] = request.GET.get("raqam")

    if request.method == "POST":
        form = ArizaTekshirishForm(request.POST)
        if form.is_valid():
            raqam = form.cleaned_data["raqam"]
            telefon = form.cleaned_data["telefon"]
            nomzod = Ariza.objects.prefetch_related("tarix", "hujjatlar").filter(raqam=raqam).first()
            if nomzod and telefon_mos_keladimi(nomzod.telefon, telefon):
                ariza = nomzod
            else:
                topilmadi = True
    else:
        form = ArizaTekshirishForm(initial=initial)

    return render(
        request,
        "arizalar/tekshirish.html",
        {"form": form, "ariza": ariza, "topilmadi": topilmadi},
    )


class PanelLoginView(LoginView):
    """Faqat maktab direktori uchun kirish sahifasi."""

    template_name = "arizalar/panel_login.html"
    redirect_authenticated_user = True


def _arizalarni_filtrlash(request):
    """Direktor paneli va CSV eksport uchun qidiruv va filtrlash."""
    qs = Ariza.objects.prefetch_related("hujjatlar").select_related("masul_xodim")
    holat = request.GET.get("holat", "").strip()
    ariza_turi = request.GET.get("turi", "").strip()
    kim = request.GET.get("kim", "").strip()
    q = request.GET.get("q", "").strip()

    if holat:
        qs = qs.filter(holat=holat)
    if ariza_turi:
        qs = qs.filter(ariza_turi=ariza_turi)
    if kim:
        qs = qs.filter(arizachi_turi=kim)
    if q:
        qs = qs.filter(
            Q(raqam__icontains=q)
            | Q(arizachi_fish__icontains=q)
            | Q(telefon__icontains=q)
            | Q(matn__icontains=q)
            | Q(mavzu__icontains=q)
        )
    return qs, {"holat": holat, "turi": ariza_turi, "kim": kim, "q": q}


@login_required
@user_passes_test(direktormi)
def panel_dashboard(request):
    """Maktab direktorining shaxsiy boshqaruv paneli."""
    qs, filtrlar = _arizalarni_filtrlash(request)

    holat_sonlari = {
        row["holat"]: row["soni"]
        for row in Ariza.objects.values("holat").annotate(soni=Count("id"))
    }
    tur_sonlari = {
        row["ariza_turi"]: row["soni"]
        for row in Ariza.objects.values("ariza_turi").annotate(soni=Count("id"))
    }
    bugun = timezone.localdate()
    statistika = {
        "jami": sum(holat_sonlari.values()),
        "yangi": holat_sonlari.get(Ariza.Holatlar.YANGI, 0),
        "taklif": tur_sonlari.get(Ariza.Turlar.TAKLIF, 0),
        "etiroz": tur_sonlari.get(Ariza.Turlar.ETIROZ, 0),
        "sorovnoma": tur_sonlari.get(Ariza.Turlar.SOROVNOMA, 0),
        "bugun": Ariza.objects.filter(yaratilgan_vaqt__date=bugun).count(),
    }

    paginator = Paginator(qs, 15)
    sahifa = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "arizalar/panel_dashboard.html",
        {
            "arizalar": sahifa,
            "statistika": statistika,
            "filtrlar": filtrlar,
            "holatlar": Ariza.Holatlar.choices,
            "turlar": Ariza.Turlar.choices,
            "kimlar": Ariza.ArizachiTurlari.choices,
        },
    )


@login_required
@user_passes_test(direktormi)
def panel_sorovnoma_tahlili(request):
    """Direktor uchun rollar kesimidagi so'rovnoma natijalari tahlili."""
    rol = request.GET.get("rol", "parent")
    if rol not in {"staff", "student", "parent"}:
        rol = "parent"

    sorovnomalar = Ariza.objects.filter(
        ariza_turi=Ariza.Turlar.SOROVNOMA,
        arizachi_turi=rol,
    )
    jami_soni = sorovnomalar.count()
    savollar = barcha_savollar_uz()[rol]

    # Barcha tillardagi variantlarni o'zbekcha (uz) variant nomiga xaritalash
    til_variant_xarita = {}
    for lang_kod, lang_savollar in SOROVNOMALAR[rol].items():
        for q_idx, q_data in enumerate(lang_savollar):
            uz_variantlar = savollar[q_idx]["variantlar"]
            for opt_idx, opt_matn in enumerate(q_data["variantlar"]):
                if opt_idx < len(uz_variantlar):
                    til_variant_xarita[(q_data["id"], opt_matn)] = uz_variantlar[opt_idx]

    # Har bir savol bo'yicha javoblar sonini hisoblash
    tahlil = []
    for idx, savol in enumerate(savollar, start=1):
        sid = savol["id"]
        variant_soni = {v: 0 for v in savol["variantlar"]}
        boshqa_izohlar = []

        for ariza in sorovnomalar:
            for j in ariza.sorovnoma_javoblari or []:
                if j.get("savol_id") == sid:
                    for tanlov in j.get("javoblar") or []:
                        uz_tanlov = til_variant_xarita.get((sid, tanlov), tanlov)
                        if uz_tanlov in variant_soni:
                            variant_soni[uz_tanlov] += 1
                    if j.get("boshqa"):
                        boshqa_izohlar.append(
                            {"fish": ariza.arizachi_fish, "raqam": ariza.raqam, "matn": j["boshqa"]}
                        )

        variantlar_royxat = []
        for v_nomi, soni in variant_soni.items():
            foiz = round((soni / jami_soni) * 100) if jami_soni else 0
            variantlar_royxat.append({"nomi": v_nomi, "soni": soni, "foiz": foiz})

        tahlil.append(
            {
                "raqam": idx,
                "savol": savol["savol"],
                "variantlar": variantlar_royxat,
                "boshqa_izohlar": boshqa_izohlar,
            }
        )

    return render(
        request,
        "arizalar/panel_sorovnoma_tahlili.html",
        {
            "rol": rol,
            "kimlar": Ariza.ArizachiTurlari.choices,
            "jami_soni": jami_soni,
            "tahlil": tahlil,
        },
    )


@login_required
@user_passes_test(direktormi)
def panel_ariza_detail(request, pk):
    """Maktab direktori tomonidan bitta murojaatni ko'rish va javob berish."""
    ariza = get_object_or_404(
        Ariza.objects.prefetch_related("hujjatlar", "tarix__xodim"),
        pk=pk,
    )

    if request.method == "POST":
        eski_holat = ariza.holat
        eski_javob = ariza.direktor_javobi
        form = DirektorJavobForm(request.POST, instance=ariza)
        if form.is_valid():
            yangilangan = form.save(commit=False)
            yangilangan.masul_xodim = request.user
            if yangilangan.direktor_javobi.strip():
                yangilangan.javob_vaqti = timezone.now()
            yangilangan.save()

            if eski_holat != yangilangan.holat or eski_javob != yangilangan.direktor_javobi:
                izoh = yangilangan.direktor_javobi.strip() or "Holat direktor tomonidan yangilandi."
                ArizaTarix.objects.create(
                    ariza=yangilangan,
                    eski_holat=eski_holat,
                    yangi_holat=yangilangan.holat,
                    izoh=izoh,
                    xodim=request.user,
                )
            messages.success(request, "Murojaat holati va direktor javobi saqlandi.")
            return redirect("panel_ariza_detail", pk=ariza.pk)
    else:
        form = DirektorJavobForm(instance=ariza)

    return render(
        request,
        "arizalar/panel_ariza_detail.html",
        {"ariza": ariza, "form": form},
    )


@login_required
@user_passes_test(direktormi)
def panel_hujjat_yuklab_olish(request, pk):
    """Biriktirilgan faylni faqat maktab direktoriga xavfsiz taqdim etadi."""
    hujjat = get_object_or_404(ArizaHujjat, pk=pk)
    if not hujjat.fayl or not hujjat.fayl.storage.exists(hujjat.fayl.name):
        raise Http404("Fayl topilmadi.")
    content_type, _ = mimetypes.guess_type(hujjat.asl_nomi)
    as_attachment = request.GET.get("yuklash") == "1"
    return FileResponse(
        hujjat.fayl.open("rb"),
        as_attachment=as_attachment,
        filename=hujjat.asl_nomi,
        content_type=content_type or "application/octet-stream",
    )


@login_required
@user_passes_test(direktormi)
def panel_csv_eksport(request):
    """Filtrlangan murojaatlar ro'yxatini Excelga mos UTF-8 CSV formatda eksport qiladi."""
    qs, _ = _arizalarni_filtrlash(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="ariza46_direktor_hisobot.csv"'
    response.write("\ufeff")

    writer = csv.writer(response)
    writer.writerow(
        [
            "Raqam",
            "Yuborilgan sana",
            "Murojaat turi",
            "Kim tomonidan",
            "F.I.Sh.",
            "Telefon",
            "Matn / So'rovnoma",
            "Holati",
            "Direktor javobi",
        ]
    )
    for a in qs:
        matn_yoki_savol = a.matn
        if not matn_yoki_savol and a.sorovnoma_javoblari:
            matn_yoki_savol = " | ".join(
                f"{j.get('savol', '')}: {', '.join(j.get('javoblar') or [])}"
                + (f" ({j.get('boshqa')})" if j.get("boshqa") else "")
                for j in a.sorovnoma_javoblari
            )
        writer.writerow(
            [
                a.raqam,
                timezone.localtime(a.yaratilgan_vaqt).strftime("%Y-%m-%d %H:%M"),
                a.get_ariza_turi_display(),
                a.get_arizachi_turi_display(),
                a.arizachi_fish,
                a.telefon,
                matn_yoki_savol,
                a.get_holat_display(),
                a.direktor_javobi,
            ]
        )
    return response


@login_required
@user_passes_test(direktormi)
def generate_qr_code(request):
    """Admin panel: QR kod generatsiya va Yuklab olish (faqat direktorga ruxsat beriladi)."""
    if request.method == "POST":
        organization = request.POST.get("organization", "default")
        format_type = request.POST.get("format", "png")
        
        # QR kod matrisini generatsiya qilish
        qr_data = f"ARIZA-{organization}"
        img = qrcode.make(qr_data)
        
        if format_type == "pdf":
            # PDF formatda chiqarish reportlab yordamida
            from reportlab.pdfgen import canvas
            from reportlab.lib.pagesizes import A4

            buffer = BytesIO()
            c = canvas.Canvas(buffer, pagesize=A4)
            c.setFont("Helvetica", 12)
            c.drawCentredString(A4[0] / 2, A4[1] / 2, f"QR Kod: {qr_data}")
            c.showPage()
            c.save()
            buffer.seek(0)
            response = HttpResponse(buffer, content_type="application/pdf")
            response["Content-Disposition"] = f'attachment; filename="qrcode_{organization}.pdf"'
            return response
        else:
            # PNG formatda qaytarish
            buffer = BytesIO()
            img.save(buffer, format="PNG")
            buffer.seek(0)
            response = HttpResponse(buffer, content_type="image/png")
            response["Content-Disposition"] = f'attachment; filename="qrcode_{organization}.png"'
            return response
    else:
        # GET so'rovda generatsiya sahifasi ko'rinadi
        return render(request, "arizalar/qr_generate.html")
