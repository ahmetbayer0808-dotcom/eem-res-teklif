import glob
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

SANTRAL_ADI = "Balıkesir RES"
KURULU_GUC_MW = 142.5
QUANTILES = [0.1, 0.3, 0.5, 0.7, 0.9]


def yukle_uevm(desen: str = "Uzlastirma_Esas_Veris_Miktari-*.xlsx") -> pd.DataFrame:
    dosyalar = sorted(glob.glob(desen))
    if not dosyalar:
        raise FileNotFoundError("UEVM Excel dosyalari bulunamadi.")
    parcalar = [pd.read_excel(f, sheet_name=0) for f in dosyalar]
    uevm = pd.concat(parcalar, ignore_index=True)
    uevm["Tarih"] = pd.to_datetime(uevm["Tarih"], errors="coerce")
    uretim_kolonu = "Rüzgar" if "Rüzgar" in uevm.columns else uevm.columns[2]
    uevm["Uretim_MWh"] = pd.to_numeric(uevm[uretim_kolonu], errors="coerce")
    uevm = (
        uevm.dropna(subset=["Tarih"])
        .drop_duplicates(subset=["Tarih"])
        .sort_values("Tarih")
        .reset_index(drop=True)
    )
    uevm["Uretim_MWh"] = uevm["Uretim_MWh"].interpolate(limit=6).bfill().ffill().clip(lower=0.0)
    return uevm[["Tarih", "Uretim_MWh"]]


def yukle_piyasa(desen: str = "PTF_SMF_ve_SDF_Listeleme-*.xlsx") -> pd.DataFrame:
    dosyalar = sorted(glob.glob(desen))
    if not dosyalar:
        raise FileNotFoundError("PTF/SMF/SDF Excel dosyasi bulunamadi.")
    mkt = pd.read_excel(dosyalar[-1], sheet_name=0)
    mkt["Tarih"] = pd.to_datetime(mkt["Tarih"], errors="coerce")
    mkt = (
        mkt.dropna(subset=["Tarih"])
        .drop_duplicates(subset=["Tarih"])
        .sort_values("Tarih")
        .reset_index(drop=True)
    )
    for col in ["PTF", "SMF", "Pozitif Dengesizlik Fiyatı (TL/MWh)", "Negatif Dengesizlik Fiyatı (TL/MWh)"]:
        mkt[col] = pd.to_numeric(mkt[col], errors="coerce")
    mkt["P_poz"] = mkt["Pozitif Dengesizlik Fiyatı (TL/MWh)"]
    mkt["P_neg"] = mkt["Negatif Dengesizlik Fiyatı (TL/MWh)"]
    mkt["cu"] = np.maximum(mkt["PTF"] - mkt["P_poz"], 0.0)
    mkt["co"] = np.maximum(mkt["P_neg"] - mkt["PTF"], 0.0)
    return mkt


def ozellik_uret(df: pd.DataFrame) -> pd.DataFrame:
    saat = df["Tarih"].dt.hour
    gun_yili = df["Tarih"].dt.dayofyear
    df["saat_sin"] = np.sin(2 * np.pi * saat / 24.0)
    df["saat_cos"] = np.cos(2 * np.pi * saat / 24.0)
    df["gun_sin"] = np.sin(2 * np.pi * gun_yili / 365.0)
    df["gun_cos"] = np.cos(2 * np.pi * gun_yili / 365.0)
    df["haftanin_gunu"] = df["Tarih"].dt.dayofweek
    df["hafta_sonu"] = (df["haftanin_gunu"] >= 5).astype(int)

    for lag in [48, 72, 96, 168]:
        df[f"uretim_lag{lag}"] = df["Uretim_MWh"].shift(lag)
    df["uretim_roll24_lag48"] = df["Uretim_MWh"].shift(48).rolling(24, min_periods=12).mean()
    df["uretim_std24_lag48"] = df["Uretim_MWh"].shift(48).rolling(24, min_periods=12).std()
    df["uretim_roll168_lag48"] = df["Uretim_MWh"].shift(48).rolling(168, min_periods=24).mean()

    df["cu_roll7g_lag48"] = df["cu"].shift(48).rolling(168, min_periods=24).mean()
    df["co_roll7g_lag48"] = df["co"].shift(48).rolling(168, min_periods=24).mean()
    df["ptf_roll7g_lag48"] = df["PTF"].shift(48).rolling(168, min_periods=24).mean()
    df["fark_smf_ptf_lag48"] = (df["SMF"] - df["PTF"]).shift(48).rolling(168, min_periods=24).mean()
    return df


def degerlendir(isim: str, g: np.ndarray, b: np.ndarray, ptf: np.ndarray, p_poz: np.ndarray, p_neg: np.ndarray) -> dict:
    b = np.clip(b, 0.0, KURULU_GUC_MW)
    fark = g - b
    poz = np.maximum(fark, 0.0)
    neg = np.maximum(-fark, 0.0)
    net = float(np.sum(b * ptf + poz * p_poz - neg * p_neg))
    ideal = float(np.sum(g * ptf))
    return {
        "Strateji": isim,
        "Net_Gelir_M_TL": net / 1e6,
        "Kayip_M_TL": (ideal - net) / 1e6,
        "Yakalama_%": 100.0 * net / ideal if ideal else 0.0,
        "MAE_MWh": float(mean_absolute_error(g, b)),
        "RMSE_MWh": float(np.sqrt(mean_squared_error(g, b))),
    }


def main() -> None:
    uevm = yukle_uevm()
    mkt = yukle_piyasa()
    df = pd.merge(mkt, uevm, on="Tarih", how="inner").sort_values("Tarih").reset_index(drop=True)
    df = ozellik_uret(df)
    df["ay"] = df["Tarih"].dt.month

    uretim_oz = [
        "saat_sin", "saat_cos", "gun_sin", "gun_cos", "haftanin_gunu", "hafta_sonu",
        "uretim_lag48", "uretim_lag72", "uretim_lag96", "uretim_lag168",
        "uretim_roll24_lag48", "uretim_std24_lag48", "uretim_roll168_lag48",
    ]
    fiyat_oz = [
        "saat_sin", "saat_cos", "gun_sin", "gun_cos", "haftanin_gunu", "hafta_sonu",
        "cu_roll7g_lag48", "co_roll7g_lag48", "ptf_roll7g_lag48", "fark_smf_ptf_lag48",
    ]

    df["teklif_naif"] = df["uretim_lag48"].fillna(df["Uretim_MWh"].iloc[0]).clip(0.0, KURULU_GUC_MW)
    df["teklif_ortalama"] = df["teklif_naif"]
    df["teklif_sabit_q"] = df["teklif_naif"]
    df["teklif_dinamik_q"] = df["teklif_naif"]

    for ay in range(1, 13):
        mask = df["ay"] == ay
        if not mask.any():
            continue
        ilk_tarih = df.loc[mask, "Tarih"].min()
        train_df = df[df["Tarih"] < ilk_tarih].dropna(subset=uretim_oz + fiyat_oz + ["Uretim_MWh", "cu", "co"])
        if len(train_df) < 24 * 14:
            continue
        test_df = df.loc[mask]
        X_train = train_df[uretim_oz]
        y_train = train_df["Uretim_MWh"]
        X_test_u = test_df[uretim_oz].fillna(X_train.median())
        X_test_f = test_df[fiyat_oz].fillna(train_df[fiyat_oz].median())

        gbr_mean = GradientBoostingRegressor(loss="squared_error", n_estimators=60, max_depth=4, learning_rate=0.07, subsample=0.8, random_state=42)
        gbr_mean.fit(X_train, y_train)
        df.loc[mask, "teklif_ortalama"] = np.clip(gbr_mean.predict(X_test_u), 0.0, KURULU_GUC_MW)

        q_preds = np.column_stack([
            np.clip(
                GradientBoostingRegressor(loss="quantile", alpha=q, n_estimators=50, max_depth=3, learning_rate=0.07, subsample=0.8, random_state=42)
                .fit(X_train, y_train)
                .predict(X_test_u),
                0.0,
                KURULU_GUC_MW,
            )
            for q in QUANTILES
        ])
        q_preds = np.sort(q_preds, axis=1)

        cu_ort, co_ort = train_df["cu"].mean(), train_df["co"].mean()
        q_sabit = float(np.clip(cu_ort / (cu_ort + co_ort + 1e-6), 0.1, 0.9))
        df.loc[mask, "teklif_sabit_q"] = [np.interp(q_sabit, QUANTILES, row) for row in q_preds]

        gbr_cu = GradientBoostingRegressor(loss="squared_error", n_estimators=40, max_depth=3, learning_rate=0.07, subsample=0.8, random_state=42).fit(train_df[fiyat_oz], train_df["cu"])
        gbr_co = GradientBoostingRegressor(loss="squared_error", n_estimators=40, max_depth=3, learning_rate=0.07, subsample=0.8, random_state=42).fit(train_df[fiyat_oz], train_df["co"])
        cu_hat = np.maximum(gbr_cu.predict(X_test_f), 0.0)
        co_hat = np.maximum(gbr_co.predict(X_test_f), 0.0)
        q_dyn = np.clip(np.where(cu_hat + co_hat > 1e-6, cu_hat / np.maximum(cu_hat + co_hat, 1e-6), 0.5), 0.1, 0.9)
        df.loc[mask, "teklif_dinamik_q"] = [np.interp(qd, QUANTILES, row) for qd, row in zip(q_dyn, q_preds)]

    g = df["Uretim_MWh"].values
    ptf = df["PTF"].values
    pp = df["P_poz"].values
    pn = df["P_neg"].values

    sonuc = pd.DataFrame([
        degerlendir("Naif (Lag-48)", g, df["teklif_naif"].values, ptf, pp, pn),
        degerlendir("ML Ortalama (RMSE)", g, df["teklif_ortalama"].values, ptf, pp, pn),
        degerlendir("Sabit Optimal Kuantil", g, df["teklif_sabit_q"].values, ptf, pp, pn),
        degerlendir("Dinamik Kuantil", g, df["teklif_dinamik_q"].values, ptf, pp, pn),
        degerlendir("Oracle", g, g, ptf, pp, pn),
    ])
    sonuc.to_csv("2025_sonuc_tablosu.csv", index=False, encoding="utf-8-sig")
    print(f"{SANTRAL_ADI} - {len(df)} saatlik analiz tamamlandi.")
    print(sonuc.to_string(index=False))


if __name__ == "__main__":
    main()
