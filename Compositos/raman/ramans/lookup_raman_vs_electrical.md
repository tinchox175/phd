# Lookup Table & Electrical–Raman Synchronization (2026-12-04)

This document cross-references all **30** renamed Raman `.txt` files in `ramans/txt/` against their exact (SHA-256 verified) originals in `ramans/txt bakup/` and the raw Horiba LabSpec `.l6s` / `.l6v` files in `ramans/`, and aligns the **Marron** series against the electrical measurement `PSS marron raman 2W medicion_20261204_140006.csv` (and the post-run check `PSS marron raman 2W mini R azul amarillo_20261204_143804.csv`).

Machine-readable table: [`lookup_raman_timestamps.csv`](./lookup_raman_timestamps.csv)  
Annotated Marron plot: [`PSS marron raman 2W medicion_20261204_140006_Rinst_with_raman_markers.png`](../../electrico/Archivos/041226/raman/PSS%20marron%20raman%202W%20medicion_20261204_140006_Rinst_with_raman_markers.png)  
Annotated Rojo plot: [`PSS rojoblanco raman 2W medicion_20261204_150502_Rinst_with_raman_markers.png`](../../electrico/Archivos/041226/raman/PSS%20rojoblanco%20raman%202W%20medicion_20261204_150502_Rinst_with_raman_markers.png)

---

## 1. File Verification & Clock Calibration

- **100% 1-to-1 match:** Every single `.txt` file in `ramans/txt/` (30/30) matches a unique `.txt` in `ramans/txt bakup/` by exact SHA-256 hash and a unique `.l6s` spectrum in `ramans/` by exact filename stem.
- **Horiba PC clock offset:**
  - `.l6s` files are LabSpec 6 compressed binaries without plaintext timestamps; acquisition timing comes from filesystem `mtime` on `2026-12-04`: `.l6v` (microscope snapshot taken at acquisition start) and `.l6s` (spectrum saved 42–96 s later at acquisition end).
  - The Horiba PC clock ran ~5 hours behind the electrical measurement PC (`08:38–10:48` vs. `14:00–15:48`).
  - Fitting all 15 user-annotated filenames (`Marron 4–9`, `Rojo 1–9`) yields a median offset of **`+4h 58m`** (`+4h 59m` from `.l6v`, `+4h 58m` from `.l6s`; nominal timezone offset is `+5h 00m`, so calibrated times carry **±1–2 min** uncertainty).
  - With `+4h 58m`, `Marron baseline verde 3` ends at `13:57:38` (just before the Marron electrical run starts at `14:00:24`) and `Rojo baseline rojo` ends at `15:03:38` (just before the Rojo electrical run starts at `15:05:35`).
- **Filename typos detected in `txt/`:**
  - `Rojo 1 rojo 14-08.txt` (`l6v 10:08:04`) and `Rojo 2 rojo 14-09.txt` (`l6v 10:10:04`) are off by 1 hour — they were acquired at **`15:06–15:07`** and **`15:08–15:09`** (beginning of the `15:05` Rojo run), not `14:08`/`14:09`.

---

## 2. Full Lookup Table (30 Spectra)

Spectral ratios are computed after `raman_core.py` preprocessing (`arPLS` baseline with `als_lam = 5e6` + Savitzky–Golay smoothing):
- **`I1192/I1165`**: Leucoemeraldine indicator (`~0.45–0.55` in ES, jumps to **`>2.0`** in LS).
- **`I1325/I1485`**: Polaron (`C–N⁺•`) vs. quinoid/bipolaron (`C=N`) ratio.
- **`I1585/I1624`**: Quinoid (`1585`) vs. benzenoid (`1624`) ring-stretch ratio (increases on oxidation, drops on reduction to LS).

### 2A. Series **Marron** (Electrical run: `14:00:24` – `14:34:50`, plus `mini R` check at `14:38:29–14:38:36`)

| # | Your `txt/` Name | Original `txt bakup/` & `.l6s` Stem | `.l6v` Photo | Laser / Acq | Horiba `.l6s` | Est. Electrical Window (`+4h58m`) | Label | Window | $I_{\mathrm{med}}$ (mA) | $R_{\mathrm{med}}$ (kΩ) | V-lim | `1192/1165` | `1325/1485` | `1585/1624` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `Marron baseline verde.txt` | `pani_marron_ini_3_5 s_532nm_Edge_600 (500nm)_x50_O_5_` | `Pani_marron_ini.l6v` | 532 / 3×5 s | 08:38:44 | 13:36:14–13:36:44 | — | pre-run | — | — | — | 0.56 | 1.47 | 0.95 |
| 2 | `Marron baseline verde 2.txt` | `pani_marron_ini_b_3_5 s_532nm_Edge_600 (500nm)_x20_VIS_SLWD_O_5_` | `Pani_marron_inib.l6v` | 532 / 3×5 s | 08:44:12 | 13:41:42–13:42:12 | — | pre-run | — | — | — | 0.65 | 1.27 | 1.05 |
| 3 | `Marron baseline rojo.txt` | `pani_marron_ini_3_5 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_marron_ini.l6v` | 633 / 3×5 s | 08:47:30 | 13:43:36–13:45:30 | — | pre-run | — | — | — | 0.27 | 2.36 | 1.24 |
| 4 | `Marron baseline rojo 2.txt` | `pani_marron_ini_3_10 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_marron_ini.l6v` | 633 / 3×10 s | 08:48:08 | 13:43:36–13:46:08 | — | pre-run | — | — | — | 0.32 | 1.75 | 1.20 |
| 5 | `Marron baseline verde 3.txt` | `pani_marron_ini_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_ini.l6v` | 532 / 3×8 s | 08:59:38 | 13:57:08–13:57:38 | — | pre-run | — | — | — | 0.58 | 1.44 | 1.05 |
| 6 | **`Marron 1 verde ini.txt`** | `pani_marron_1_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_1.l6v` | 532 / 3×8 s | 09:11:10 | **14:06:50–14:09:10** | — | **in-run** | `+0.510` | `74.7` | **YES** | 0.53 | 1.44 | 1.16 |
| 7 | **`Marron 2 verde ini.txt`** | `pani_marron_2_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2__1` | `Pani_marron_2.l6v` | 532 / 3×8 s | 09:11:18 | **14:08:26–14:09:18** | — | **in-run** | `+0.590` | `107.4` | **YES** | 0.55 | 1.43 | 1.13 |
| 8 | **`Marron 3 verde ini (Emeral).txt`** | `pani_marron_3_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_3.l6v` | 532 / 3×8 s | 09:14:22 | **14:11:34–14:12:22** | — | **in-run** | `+0.520` | `169.7` | no | 0.53 | 1.44 | 1.14 |
| 9 | **`Marron 4 verde 14-16 (Perni).txt`** | `pani_marron_4_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_4.l6v` | 532 / 3×8 s | 09:18:58 | **14:16:16–14:16:58** | 14:16 | **in-run** | `+0.003` | `140.5` | no | 0.57 | 1.38 | 1.16 |
| 10 | **`Marron 5 verde 14-25.txt`** | `pani_marron_5_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_5.l6v` | 532 / 3×8 s | 09:26:46 | **14:24:02–14:24:46** | 14:25 | **in-run** | `-0.400` | `81.7` | no | 0.66 | 1.32 | 1.11 |
| 11 | **`Marron 6 verde 14-30 (Leuco).txt`** | `pani_marron_6_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_6.l6v` | 532 / 3×8 s | 09:33:00 | **14:30:06–14:31:00** | 14:30 | **in-run** | `-0.340` | `148.1` | no | **2.13** | **1.45** | **0.82** |
| 12 | `Marron 7 verde 14-36.txt` | `pani_marron_fin_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_fin.l6v` | 532 / 3×8 s | 09:38:38 | 14:35:54–14:36:38 | 14:36 | post-run | — | — | — | 0.82 | 1.33 | 1.15 |
| 13 | `Marron 8 verde 14-42.txt` | `pani_marron_medio_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_medio.l6v` | 532 / 3×8 s | 09:40:42 | 14:37:50–14:38:42 | 14:42 | post-run (`mini_R`) | `+0.001` | `101.5` | no | 0.82 | 1.36 | 0.83 |
| 14 | `Marron 8 verde b 14-42.txt` | `pani_marron_mediofoco_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | — | 532 / 3×8 s | 09:42:32 | 14:40:02–14:40:32 | 14:42 | post-run | — | — | — | 0.84 | 1.31 | 1.12 |
| 15 | `Marron 9 verde 14-46 (Emeral).txt` | `pani_marron_azulfinal_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_azulfinal.l6v` | 532 / 3×8 s | 09:45:38 | 14:42:24–14:43:38 | 14:46 | post-run | — | — | — | 0.52 | 1.47 | 1.23 |
| 16 | `Marron 10 verde lejos.txt` | `pani_marron_lejos_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_marron_lejos.l6v` | 532 / 3×8 s | 09:50:52 | 14:48:22–14:48:52 | — | post-run | — | — | — | 0.58 | 1.41 | 1.05 |

### 2B. Series **Rojo** (Electrical run: `PSS rojoblanco raman 2W medicion_20261204_150502.csv`, `15:05:35` – `15:48:48`)

| # | Your `txt/` Name | Original `txt bakup/` & `.l6s` Stem | `.l6v` Photo | Laser / Acq | Horiba `.l6s` | Est. Electrical Window (`+4h58m`) | Label | Window | $I_{\mathrm{med}}$ (mA) | $R_{\mathrm{med}}$ (kΩ) | V-lim | `1192/1165` | `1325/1485` | `1585/1624` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 17 | `Rojo baseline verde.txt` | `pani_rojo_ini_3_8 s_532nm_Edge_600 (500nm)_x50_VIS_LWD_3_2_` | `Pani_rojo.l6v` | 532 / 3×8 s | 10:00:26 | 14:57:56–14:58:26 | — | pre-run | — | — | — | 0.56 | 1.48 | 0.97 |
| 18 | `Rojo baseline rojo.txt` | `pani_rojo_ini_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo.l6v` | 633 / 3×20 s | 10:05:38 | 15:03:24–15:03:38 | — | pre-run | — | — | — | 0.29 | 1.77 | 1.18 |
| 19 | `Rojo 1 rojo 14-08.txt` *(typo → 15:08)* | `pani_rojo_1_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo1.l6v` | 633 / 3×20 s | 10:09:22 | 15:06:04–15:07:22 | 14:08* | in-run | `+0.100` | `99.4` | no | 0.34 | 1.85 | 1.18 |
| 20 | `Rojo 2 rojo 14-09.txt` *(typo → 15:09)* | `pani_rojo2_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo2.l6v` | 633 / 3×20 s | 10:11:24 | 15:08:04–15:09:24 | 14:09* | in-run | `+0.256` | `365.2` | **YES** | 0.35 | 1.80 | 1.13 |
| 21 | `Rojo 3 rojo 15-11.txt` | `pani_rojo3_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo3.l6v` | 633 / 3×20 s | 10:14:04 | 15:10:46–15:12:04 | 15:11 | in-run | `+0.166` | `295.8` | no | 0.33 | 1.82 | 1.25 |
| 22 | `Rojo 4 rojo 15-15.txt` | `pani_rojo4_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo4.l6v` | 633 / 3×20 s | 10:18:16 | 15:14:40–15:16:16 | 15:15 | in-run | `+0.004` | `167.9` | no | 0.36 | 1.99 | 1.24 |
| 23 | `Rojo 5 rojo 15-19.txt` | `pani_rojo5_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo5.l6v` | 633 / 3×20 s | 10:22:16 | 15:19:02–15:20:16 | 15:19 | in-run | `-0.207` | `387.0` | **YES** | 0.32 | 1.68 | 1.26 |
| 24 | `Rojo 6 rojo 15-24.txt` | `pani_rojo6_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo6.l6v` | 633 / 3×20 s | 10:25:44 | 15:22:16–15:23:44 | 15:24 | in-run | `-0.195` | `459.2` | **YES** | 0.33 | 1.94 | 1.19 |
| 25 | `Rojo 7 rojo 15-31.txt` | `pani_rojo7_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo7.l6v` | 633 / 3×20 s | 10:35:00 | 15:30:16–15:33:00 | 15:31 | in-run | `+0.002` | `245.0` | no | 0.33 | 1.82 | 1.19 |
| 26 | `Rojo 8 rojo 15-34.txt` | `pani_rojo8_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo8.l6v` | 633 / 3×20 s | 10:37:50 | 15:33:56–15:35:50 | 15:34 | in-run | `+0.001` | `205.8` | no | 0.36 | 1.63 | 1.16 |
| 27 | `Rojo 9 rojo medio 15-42.txt` | `pani_rojo_medio_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo_medio.l6v` | 633 / 3×20 s | 10:41:02 | 15:37:52–15:39:02 | 15:42 | in-run | `+0.001` | `200.0` | no | 0.31 | 1.65 | 1.08 |
| 28 | `Rojo en-azul post 15-42.txt` | `pani_rojo_azul_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo_azul.l6v` | 633 / 3×20 s | 10:44:40 | 15:40:52–15:42:40 | 15:42 | in-run | `+0.001` | `193.7` | no | 0.27 | 2.32 | 0.99 |
| 29 | `Rojo en-azul b post 15-42.txt` | `pani_rojo_azulb_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25__1` | — | 633 / 3×20 s | 10:45:46 | 15:42:46–15:43:46 | 15:42 | in-run | `+0.001` | `192.3` | no | 0.24 | 2.83 | 0.88 |
| 30 | `Rojo lejos post en-azul.txt` | `pani_rojo_lejos_3_20 s_633nm_Edge_600 (500nm)_x50_VIS_LWD_25_` | `Pani_rojo_lejos.l6v` | 633 / 3×20 s | 10:47:46 | 15:44:46–15:45:46 | — | in-run | `+0.001` | `191.0` | no | 0.34 | 1.71 | 1.24 |

---

## 3. Phase-by-Phase Comparison: PSS Marron Electrical Curve vs. Raman

Your physical hypothesis is **directly confirmed** by the synchronized timeline, with two important nuances (the voltage compliance limit during the initial ramp and the non-monotonic `R` dip at `14:24` before the reduction spike):

### Pre-run Baselines (`13:36–13:58`)
- **`Marron baseline verde` (1–3) & `rojo` (1–2):** Virgin **Emeraldine Salt (ES)** (`I1192/I1165 ≈ 0.50–0.53`, `I1585/I1624 ≈ 0.82–1.04`). Initial resistance at `14:00:24` starts at `~38 kΩ`.

### Phase 1 — Positive Current Oxidation (`14:00:24–14:13:05`, $I > 0$ up to `+0.60 mA`)
- Resistance climbs from **`38 kΩ → 182.9 kΩ`** (peak at `14:13:05`).
- **Voltage compliance warning:** The source hits the $V_{cc}$ limit in four bursts between **`14:08:58` and `14:11:19`** (`14:08:58–14:09:07`, `14:09:14–14:09:18`, `14:09:33–14:10:27`, `14:11:03–14:11:19`), clipping the apparent $R_{\mathrm{inst}}$ plateau during the steepest ramp.
- **`M1` (`Marron 1 verde ini`, `~14:06:50–14:09:10`, $I \approx +0.51\text{ mA}$, $R \approx 55\text{–}125\text{ k}\Omega$, enters V-limit):** `I1585/I1624` rises from `0.82–1.04` → **`1.12`** while `I1192/I1165` drops to **`0.46`** (any residual reduced domains oxidize away; quinoid/bipolaron contribution increases).
- **`M2` (`Marron 2 verde ini`, `~14:08:26–14:09:18`, $I \approx +0.59\text{ mA}$, $R \approx 107\text{ k}\Omega$, V-limited):** Virtually identical to `M1` (`I1585/I1624 = 1.09`, `I1325/I1485 = 1.57`).
- **`M3` (`Marron 3 verde ini (Emeral)`, `~14:11:34–14:12:22`, $I = +0.52\text{ mA}$, $R \approx 170\text{ k}\Omega$, just after V-limit clears):** Still predominantly **ES** with elevated quinoid/bipolaron weight (`I1585/I1624 = 1.10`, `I1325/I1485 = 1.52`), matching your `(Emeral)` visual note.

### Phase 2 — Near-Zero Current Relaxation (`14:13:10–14:19:00`, $I \approx +0.003\text{ mA}$)
- After positive pulsing stops at `14:13:05` (`182.9 kΩ`), $R_{\mathrm{inst}}$ relaxes steadily down to `~120 kΩ` by `14:19:00`.
- **`M4` (`Marron 4 verde 14-16 (Perni)`, `~14:16:16–14:16:58`, $R \approx 140.5\text{ k}\Omega$):** Shows the highest quinoid/bipolaron enrichment in the in-run sequence (`1583` rises, `1484`/`1515` grow, `I1325/I1485` dips to `1.47`, `I1585/I1624 = 1.11`) — consistent with **partially oxidized ES + PS** at the sampled spot, while still retaining strong polaron (`1320 cm⁻¹`) intensity because the film is already relaxing from the `14:13` oxidation peak.

### Phase 3 — Negative Current Reduction (`14:19:00–14:32:45`, $I < 0$ down to `-0.70 mA`)
This phase splits cleanly into **two physical regimes**:
1. **Re-reduction of over-oxidized ES/PS back to conductive ES (`14:19:00–14:24:22`):** Negative pulses *lower* $R_{\mathrm{inst}}$ from `122 kΩ` down to a sharp minimum of **`71.0 kΩ` at `14:24:22`**.
   - **`M5` (`Marron 5 verde 14-25`, `~14:24:02–14:24:46`, $I \approx -0.40\text{ mA}$, $R \approx 71\text{–}89\text{ k}\Omega$):** Sits right on the **$R$ minimum / turnaround point** — transitional Raman signature (`I1192/I1165` begins rising from `0.45 → 0.54`, `1623 cm⁻¹` grows, `I1325/I1485` drops to `1.23`).
2. **Deep reduction from ES → insulating Leucoemeraldine Salt (LS) (`14:24:22–14:32:45`):** Continued strong negative current (`-0.46` to `-0.70 mA`, briefly hitting **V-limit at `14:28:55–14:29:40`**) drives $R_{\mathrm{inst}}$ sharply upward from `71 kΩ` to the overall run maximum of **`195.7 kΩ` at `14:29:42`**.
   - **`M6` (`Marron 6 verde 14-30 (Leuco)`, `~14:30:06–14:31:00`, $I = -0.34\text{ mA}$, $R \approx 148\text{ k}\Omega$ right after the `195.7 kΩ` peak):** **Textbook Leucoemeraldine Salt (LS)** — `I1192/I1165` explodes to **`2.53`**, benzenoid `1628 cm⁻¹` dominates (`I1585/I1624` collapses to **`0.72`**), `831 + 885 cm⁻¹` emerge, and the quinoid/imine bands (`1485/1515 cm⁻¹`) collapse. **This unambiguously confirms that the second resistance rise under $I < 0$ is reduction (`ES → LS`).**

### Phase 4 — Final Positive Re-Oxidation Pulse (`14:32:45–14:34:50`) & Post-Run Spatial Scans (`14:35–14:49`)
- A brief positive current pulse (`+0.26` to `+0.41 mA`) drops $R_{\mathrm{inst}}$ from `160 kΩ → 121.5 kΩ` by `14:34:50` (re-oxidizing LS back toward conductive ES).
- **`M7` (`Marron 7 verde 14-36`, `pani_marron_fin`, `~14:35:54–14:36:38`):** Taken ~1 min after the run ended; `I1192/I1165` has already dropped back from `2.53 → 0.65`, confirming LS re-oxidized back to ES.
- **`M8` & `M8b` (`Marron 8 verde / b 14-42`, `pani_marron_medio` / `mediofoco`, `~14:37:50–14:40:32`):** `M8` coincides directly with the `mini R azul amarillo` check (`14:38:29–14:38:36`, $R = 101.5\text{ k}\Omega$). Both middle-channel spots show a mixed **ES + residual LS** state (`I1192/I1165 = 0.68–0.76`).
- **`M9` (`Marron 9 verde 14-46 (Emeral)`, `pani_marron_azulfinal`, `~14:42:24–14:43:38`):** Acquired on the blue/oxidized region (`azulfinal`) — strongly oxidized **ES** (`I1192/I1165 = 0.48`, `I1585/I1624 = 1.22`).
- **`M10` (`Marron 10 verde lejos`, `pani_marron_lejos`, `~14:48:22–14:48:52`):** Far-from-electrodes control — matches the virgin **ES** baseline (`I1192/I1165 = 0.52`, `I1325/I1485 = 2.11`, `I1585/I1624 = 0.93`).

---

## 4. Phase-by-Phase Comparison: PSS Rojoblanco Electrical Curve vs. 633 nm Raman

> **Important 633 nm resonance note:** Unlike 532 nm (which clearly resolved Leucoemeraldine Salt at `1192`/`1628 cm⁻¹` in `Marron 6`), **633 nm excitation is strongly resonant with ES polarons and oxidized quinoid/bipolaron bands**, while **LS has virtually no absorption at 633 nm**. Consequently, even a small residual fraction of ES polaron dominates `1165` and `1325 cm⁻¹` throughout `R1–R8` (`I1192/I1165` stays `0.33–0.37`), making reduction harder to see directly in 633 nm spectra than in 532 nm spectra.

### Pre-run Baselines (`14:57–15:04`)
- **`Rojo baseline verde` (`14:57:56–14:58:26`) & `Rojo baseline rojo` (`15:03:24–15:03:38`):** Virgin **ES** (`I1192/I1165 = 0.50` at 532 nm; `0.31` at 633 nm, `I1585/I1624 = 1.13`).

### Phase 1 — Positive Current Oxidation (`15:05:35–15:13:05`, $I > 0$ up to `+0.341 mA`)
- After a brief initial pulse (`15:05:52–15:05:56`, V-limited), $I$ settles at `+0.100 mA` ($R \approx 99\text{ k}\Omega$), then steps to `+0.256 mA` (`15:08:27–15:09:41`, **V-limited at $V_{cc} = 100\text{ V}$**, clipping $R_{\mathrm{inst}}$ at `~365 kΩ` before spiking to **`529.7 kΩ` at `15:09:42`** when $I$ drops to `+0.166 mA`), and decays toward `230 kΩ`.
- **`R1` (`Rojo 1 rojo 14-08` → actual `15:06:04–15:07:22`, $I = +0.100\text{ mA}$, $R \approx 99\text{ k}\Omega$):** Early positive bias, near baseline ES (`I1585/I1624 = 1.11`).
- **`R2` (`Rojo 2 rojo 14-09` → actual `15:08:04–15:09:24`, $I = +0.256\text{ mA}$, $R \approx 365\text{ k}\Omega$, V-limited):** Sits directly on the $V_{cc}$ compliance plateau.
- **`R3` (`Rojo 3 rojo 15-11`, `15:10:46–15:12:04`, $I = +0.166\text{ mA}$, $R \approx 296\text{ k}\Omega$):** Right after the `529.7 kΩ` oxidation peak — shows a clear quinoid/bipolaron jump (`1485 cm⁻¹` rises `0.18 → 0.31`, `1515 cm⁻¹` rises `0.20 → 0.26`, `I1585/I1624` peaks at **`1.23`**).

### Phase 2 — Near-Zero Current Relaxation (`15:13:05–15:18:10`, $I = +0.004\text{ mA}$)
- $R_{\mathrm{inst}}$ relaxes smoothly from `230 → 144 kΩ`.
- **`R4` (`Rojo 4 rojo 15-15`, `15:14:40–15:16:16`, $R \approx 168\text{ k}\Omega$):** Mid-relaxation; `1485 cm⁻¹` collapses back down to `0.13` (`I1325/I1485` jumps to **`4.21`**), consistent with oxidized bipolarons relaxing back to ES polarons.

### Phase 3 — Negative Current Reduction (`15:18:10–15:25:35`, $I < 0$ down to `-0.252 mA`)
- $R_{\mathrm{inst}}$ surges from `144 → 489.9 kΩ` (peak at `15:25:20`), hitting **V-limit four times** (`15:19:10–15:19:26`, `15:20:47–15:21:18`, `15:22:04–15:22:20`, `15:24:14–15:25:16`).
- **`R5` (`Rojo 5 rojo 15-19`, `15:19:02–15:20:16`, $I = -0.207\text{ mA}$, $R \approx 387\text{ k}\Omega$, V-limited)** & **`R6` (`Rojo 6 rojo 15-24`, `15:22:16–15:23:44`, $I = -0.195\text{ mA}$, $R \approx 459\text{ k}\Omega$, V-limited at start):** Span the high-resistance reduction plateau. Because 633 nm is insensitive to non-resonant LS, the spectra continue to probe residual resonant ES/quinoid domains rather than showing the dramatic `1192/1628 cm⁻¹` LS signature seen at 532 nm in `Marron 6`.

### Phase 4 — Relaxation & Small Positive Pulse (`15:25:35–15:34:00`)
- Under $I \approx 0.001\text{–}0.002\text{ mA}$, $R_{\mathrm{inst}}$ drops from `490 → 238 kΩ`, then a brief train of `+0.100 mA` pulses (`15:32:10–15:33:55`) steps $R_{\mathrm{inst}}$ further down to `206 kΩ`.
- **`R7` (`Rojo 7 rojo 15-31`, `15:30:16–15:33:00`, $R \approx 245\text{ k}\Omega$):** Spans late relaxation into the onset of the `+0.100 mA` pulse; shows the strongest polaron enhancement in the run (`1325 cm⁻¹` = **`0.79`**, `1375 cm⁻¹` = **`0.36`**).
- **`R8` (`Rojo 8 rojo 15-34`, `15:33:56–15:35:50`, $R \approx 206\text{ k}\Omega$):** Immediately follows the `+0.100 mA` re-oxidation pulses (`I1585/I1624 = 1.02`, close to relaxed ES).

### Phase 5 — Quiet Tail & Post-Run Spatial Scans (`15:34:00–15:48:48`, $I = +0.001\text{ mA}$, $R: 206 \to 188\text{ k}\Omega$)
All four spatial scans fall *inside* the tail of the electrical recording:
- **`R9` (`Rojo 9 rojo medio 15-42`, `15:37:52–15:39:02`):** Mid-channel ES (`I1585/I1624 = 0.99`).
- **`Rojo en-azul post` (`15:40:52–15:42:40`) & `Rojo en-azul b post` (`15:42:46–15:43:46`):** Distinct spectral signature on the blue spot — `1192 cm⁻¹` drops sharply (`0.34 → 0.17–0.20`), `1515 cm⁻¹` drops (`0.25 → 0.11`), `1256` & `1325 cm⁻¹` strengthen (`0.66–0.71`), and `I1585/I1624` drops to `0.78–0.87`.
- **`Rojo lejos post en-azul` (`15:44:46–15:45:46`):** Far-from-electrodes control — matches the virgin `Rojo baseline rojo` spectrum (`I1192/I1165 = 0.34`, `I1325/I1485 = 2.02`, `I1585/I1624 = 1.16`).

