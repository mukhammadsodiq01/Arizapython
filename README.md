# 46-maktab direktori elektron qabulxonasi (`ariza46`)

Andijon shahar 46-umumiy o'rta ta'lim maktabi direktori uchun `tm.edu.uz` uslubida yaratilgan, lekin barcha murojaatlar **to'g'ridan-to'g'ri maktab direktoriga** boradigan va **faqat direktor** ko'rib boshqaradigan Python/Django veb-tizimi.

## Imkoniyatlar

- **Ko'p tilli interfeys (`O'zbekcha`, `Ўзбекча`, `Русский`)**: Bosh sahifada til tanlash oynasi va yuqori qismda tezkor til almashtirgich.
- **3 ta murojaat rejimi**:
  - **Taklif** (matn + rasm/audio/video/PDF/DOC fayl biriktirish)
  - **E'tiroz** (matn + rasm/audio/video/PDF/DOC fayl biriktirish)
  - **So'rovnoma** (har bir rol — *Xodimlar va o'qituvchilar*, *O'quvchi*, *Ota-ona* uchun alohida 5 tadan savol va "Boshqa" izoh maydoni)
- **Murojaat holatini tekshirish (`/tekshirish/`)**: Ariza raqami (`ARZ-2026-0001`) va telefon raqami orqali direktor javobini ko'rish.
- **Faqat Direktor uchun yopiq boshqaruv paneli (`/panel/`)**:
  - Faqat `superuser` yoki `Direktor` guruhiga kiritilgan foydalanuvchilar kira oladi
  - Taklif, E'tiroz va So'rovnomalar statistikasi, qidiruv va filtrlash
  - So'rovnomalar natijalari tahlili (`/panel/sorovnoma-tahlili/`)
  - Biriktirilgan rasm, audio, video va hujjatlarni xavfsiz ko'rish/yuklash
  - CSV (Excel) eksport (`/panel/eksport/`)

## Ishga tushirish

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver
```

- Asosiy sahifa: `http://127.0.0.1:8000/` (yoki `http://127.0.0.1:8000/?qr=54NUKYTB`)
- Direktor paneli: `http://127.0.0.1:8000/panel/`

## Testlar

```bash
.venv/bin/python manage.py test -v 2
```
