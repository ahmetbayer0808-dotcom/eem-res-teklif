# EEM3146 Elektrik Piyasası – Balıkesir RES GÖP Teklif ve Tahmin Sistemi (2025)

Bu depo, Bandırma Onyedi Eylül Üniversitesi **EEM3146 Elektrik Piyasası Dersi** 2026–2027 Güz Dönemi ara sınav ödevi kapsamında **Balıkesir RES** için geliştirilen Gün Öncesi Piyasası (GÖP) tahmin ve teklif optimizasyon sistemini ve 2025 yılı EPİAŞ veri setini içerir.

- **Öğrenci:** Ahmet Sami Bayer
- **Öğrenci No:** 2111506056
- **Santral:** Balıkesir RES
- **Analiz Dönemi:** 01.01.2025 – 30.12.2025 (8.736 saat)

## Depo İçeriği
- `PTF_SMF_ve_SDF_Listeleme-01012025-30122025.xlsx`: 2025 yılı saatlik PTF, SMF ve dengesizlik fiyatları.
- `Uzlastirma_Esas_Veris_Miktari-*.xlsx`: 2025 yılı 4 parçalı UEVM üretim verisi.
- `res_teklif_sistemi.py`: Veri işleme, walk-forward makine öğrenmesi eğitimi ve dinamik kuantil teklif optimizasyon kodu.
- `requirements.txt`: Gerekli Python kütüphaneleri.

## Kurulum ve Çalıştırma
```bash
pip install -r requirements.txt
python res_teklif_sistemi.py
