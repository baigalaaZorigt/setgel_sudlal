# Сэтгэл — сэтгэл зүйн веб апп

Python (Flask) + Supabase (Postgres) + Claude AI. Бүх контентыг админ панелаас удирдана.

## Хэсгүүд
- **1. Сэтгэл санааны хөтөч** — өдрийн моод, түвшин тодорхойлох, түвшинд тохирсон дасгал, тэмдэглэл, AI шинжилгээ
- **2. Сэтгэл судлал** — асуулга (PHQ-9, GAD-7, PSS-10, WHO-5, AIS-8, залуучууд, оюунтан), нойр ба стрессийн менежмент
- **Тоглоомчлол** — XP, 🔥 streak, өдрийн зорилт, лиг
- **Админ (`/admin`)** — дасгал, асуулга, моодын түвшин, нойр/стрессийн зөвлөмж, хямралын утас, мэдрэмжийн сонголт, XP тохиргоо, хэрэглэгчийн өгөгдөл

## Ажиллуулах
```bash
cd setgel_sudlal
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # дараа нь .env-ээ бөглөнө
FLASK_DEBUG=1 .venv/bin/python app.py   # локал хөгжүүлэлт: http://127.0.0.1:5050 · админ: /admin
```

### Сервер дээр (production)
```bash
gunicorn app:app --preload --workers 2 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT
```
(`Procfile`-д бэлэн.) Серверийн орчны хувьсагчид `DATABASE_URL`, `ADMIN_PASSWORD`, `SECRET_KEY` (заавал),
`ANTHROPIC_API_KEY`-г тохируулна. **`FLASK_DEBUG`-ийг сервер дээр хэзээ ч бүү тавь** — debug горимд
алдааны хуудаснаас дурын код ажиллуулах боломжтой.

## Supabase холбох
1. [supabase.com](https://supabase.com)-д төсөл үүсгэнэ.
2. Төслийн хуудасны дээд хэсгийн **Connect** товч → **Session pooler** холболтын мөрийг (URI) хуулна.
   `[YOUR-PASSWORD]`-ийн оронд өгөгдлийн сангийн нууц үгээ `[ ]` хаалтгүйгээр бичнэ.
3. `.env` файлд:
   ```
   DATABASE_URL=postgresql://<ХЭРЭГЛЭГЧ>:<НУУЦ_ҮГ>@<ХОСТ>:5432/postgres
   ```
4. Апп-аа дахин асаахад хүснэгтүүд автоматаар үүсч, анхны контент хуулагдана.
   (Хүсвэл [supabase/schema.sql](supabase/schema.sql)-ийг Supabase → SQL Editor дээр гараар ажиллуулж болно.)

`DATABASE_URL` хоосон бол локал `setgel.db` (SQLite) ашиглана.

**Аюулгүй байдал:** бүх хүснэгтэд Row Level Security идэвхжүүлсэн тул Supabase-ийн нийтийн REST API (anon key)-аар өгөгдөлд хандах боломжгүй. Апп өөрөө серверээс шууд холбогддог. `DATABASE_URL`, `ADMIN_PASSWORD`-оо хэнд ч бүү өг, `.env`-ийг git-д бүү оруул (`.gitignore`-д орсон).

## Тохиргоо (.env)
| Хувьсагч | Утга |
|---|---|
| `DATABASE_URL` | Supabase Postgres холболт (хоосон бол SQLite) |
| `ADMIN_PASSWORD` | Админ панелийн нууц үг (хоосон бол админ хаалттай) |
| `SECRET_KEY` | Flask session түлхүүр |
| `ANTHROPIC_API_KEY` | Claude API (эсвэл `ant auth login`) |

## Файлын бүтэц
| Файл | Агуулга |
|---|---|
| `app.py` | Нийтийн хуудсууд |
| `admin.py` | Админ панел (`/admin`) |
| `store.py` | Контентыг DB-ээс унших, анхны seed |
| `content.py` | Анхны (seed) контент, оноо тооцох функц |
| `db.py` | Postgres / SQLite давхарга, schema |
| `game.py` | XP, streak, лиг |
| `ai.py` | Claude API (`claude-opus-5-5`) |

> Энэ апп эмчийн онош, эмчилгээг орлохгүй. Хямралын утасны дугааруудыг админ → Тохиргоо хэсэгт шалгаж шинэчилнэ үү.
