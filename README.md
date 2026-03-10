# OSINT Profiler Demo

AI destekli OSINT tabanli psikolojik profil cikarma deneme projesi.

Bu repo su an **demo / deneme** amacli toparlanmis bir surumdur. Uretim (production) icin degildir.

## GitHub Onerisi

- Repo adi: `osint-profiler-demo`
- Description: `Demo OSINT psychological profiling app with Streamlit, web scraping, visual analysis, and LLM-based reporting.`

## Ne Yapar?

- Isim / kullanici adi uzerinden acik kaynak verisi toplar
- Web icerigi, email izi ve sosyal profil linkleri cikarir
- Gorseller uzerinden AI analizi yapar
- LLM ile psikolojik profil metni uretir
- Sonuclari rapor ve kayit dosyalariyla saklar

## Proje Yapisi

- `app.py`: Ana Streamlit uygulamasi
- `src/`: Moduler ajanlar, scraperlar, analiz ve UI bilesenleri
- `data/`: Uretilen/veri klasorleri (lokal calisma ciktilari)
- `legacy/`: Eski/deneme scriptleri (`aps.py`, `testo.py`, `zaza.py`, eski flask girisi)
- `requirements.txt`: `uv pip freeze` ile uretilmis bagimlilik listesi

## Hizli Baslangic

Detayli kurulum icin: [quickstart.md](quickstart.md)

Kisa akis:

1. `cp .env.example .env`
2. API key degerlerini `.env` icine gir
3. `streamlit run app.py`

## Docker

1. `docker compose up --build`
2. Tarayici: `http://localhost:8501`

## Notlar

- Bu surum, deneme asamasindaki farkli dosyalari tek bir ana akis etrafinda sadelestirir.
- Sonraki asamada hedef: testleri duzgunlestirmek, bagimliliklari minimal hale indirmek ve production-hardening.
