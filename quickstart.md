# Quickstart

Bu dokuman, projeyi sifirdan calistirmak icin en kisa yoldur.

## 1) Gereksinimler

- Python 3.12+
- `uv` (onerilen) veya `pip`
- Chrome/Chromium (Selenium tabanli bilesenler icin)

## 2) Projeyi Hazirla

```bash
cp .env.example .env
```

`.env` icine en az su degerleri gir:

- `GROQ_API_KEY`
- `GEMINI_API_KEY`

## 3) Sanal Ortam ve Paketler

`requirements.txt` dosyasi `uv pip freeze` ile olusturuldugu icin genis bir bagimlilik seti icerir.

```bash
uv venv .venv
source .venv/bin/activate
uv pip install -r requirements.txt
```

## 4) Uygulamayi Calistir

```bash
streamlit run app.py
```

Ac: `http://localhost:8501`

## 5) Docker ile Calistir

```bash
docker compose up --build
```

## 6) Temel Klasorler

- `app.py`: Ana giris
- `src/`: Is mantigi
- `data/`: Lokal veri ciktilari
- `legacy/`: Eski/deneysel dosyalar

## Demo Uyarisi

Bu proje su an demo/deneme niteligindedir. Sonraki asamalarda daha guvenli, daha minimal ve production-ready hale getirilecektir.
