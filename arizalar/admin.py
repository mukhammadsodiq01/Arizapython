from django.contrib import admin

from .models import Ariza, ArizaHujjat, ArizaTarix


class ArizaHujjatInline(admin.TabularInline):
    model = ArizaHujjat
    extra = 0
    readonly_fields = ("asl_nomi", "hajmi", "yuklangan_vaqt")


class ArizaTarixInline(admin.TabularInline):
    model = ArizaTarix
    extra = 0
    readonly_fields = ("eski_holat", "yangi_holat", "izoh", "xodim", "vaqt")


@admin.register(Ariza)
class ArizaAdmin(admin.ModelAdmin):
    list_display = (
        "raqam",
        "arizachi_fish",
        "telefon",
        "ariza_turi",
        "holat",
        "yaratilgan_vaqt",
    )
    list_filter = ("holat", "ariza_turi", "arizachi_turi", "yaratilgan_vaqt")
    search_fields = ("raqam", "arizachi_fish", "oquvchi_fish", "telefon", "mavzu")
    readonly_fields = ("raqam", "yaratilgan_vaqt", "yangilangan_vaqt")
    inlines = [ArizaHujjatInline, ArizaTarixInline]
