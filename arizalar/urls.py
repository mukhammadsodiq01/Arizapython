from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("muvaffaqiyat/<str:raqam>/", views.ariza_muvaffaqiyat, name="ariza_muvaffaqiyat"),
    path("tekshirish/", views.ariza_tekshirish, name="ariza_tekshirish"),
    path("panel/login/", views.PanelLoginView.as_view(), name="panel_login"),
    path("panel/logout/", LogoutView.as_view(), name="panel_logout"),
    path("panel/", views.panel_dashboard, name="panel_dashboard"),
    path("panel/sorovnoma-tahlili/", views.panel_sorovnoma_tahlili, name="panel_sorovnoma_tahlili"),
    path("panel/eksport/", views.panel_csv_eksport, name="panel_csv_eksport"),
    path("panel/ariza/<int:pk>/", views.panel_ariza_detail, name="panel_ariza_detail"),
    path("panel/hujjat/<int:pk>/", views.panel_hujjat_yuklab_olish, name="panel_hujjat_yuklab_olish"),
    path("panel/qr-generate/", views.generate_qr_code, name="panel_qr_generate"),
]
