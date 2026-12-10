# De-Redundanted Raman Guide for PANI Phase Identification & Phase Mixing (532 nm & 633 nm)

Accompanies [raman_peaks_pani_pss_water_532_633nm.csv](file:///home/martin/LBT/phd/Compositos/raman/referencias_literatura/raman_peaks_pani_pss_water_532_633nm.csv) (51 audited entries across `LB`, `LS`, `EB`, `ES`, `PB`, `PS`, `Phenazine`, `PSS`, and `Water`, tagged by `diagnostic_tier`: `Primary_Unique`, `Group_Coordinate`, or `Secondary_Shared`).

---

## 1. Critical Audit: Why Naive Peak Lists Fail (and What Was Fixed)

1. **`1485 + 1515 cm⁻¹` is NOT "PS-only"—it is the Bipolaron Doublet inside `ES` (especially PANI:PSS):**
   - In **Bernard & Hugot-Le Goff (2006)** and **Louarn et al. (1996)**, doped **Emeraldine Salt (`ES`, $y = 0.5$)** exists as an equilibrium between a **delocalized polaron lattice** (`–B⁺•–NH–`, radical cations $\to$ **`1320–1340 cm⁻¹`**) and **localized spinless bipolaron domains** (`=NH⁺–Q=NH⁺–`, dications $\to$ **`1480–1489 cm⁻¹`** $\nu(\text{C=NH}^+)$ + **`1510–1518 cm⁻¹`** $\delta(\text{N–H})$).
   - In **PANI:PSS**, immobile polymeric $-\text{SO}_3^-$ counterions pin charges locally, stabilizing a significant bipolaron fraction **even in baseline `ES`**. Thus `1485 + 1515 cm⁻¹` coexisting with a dominant `1320–1335 cm⁻¹` polaron peak (and zero `750/783 cm⁻¹` quinoid-imine ring deformations) is **normal PANI:PSS `ES`**, *not* Pernigraniline Salt (`PS`).
2. **`EB` $\nu(\text{C=N})$ has strong laser-wavelength dispersion (`1482 cm⁻¹` at 532 nm $\to$ `1464 cm⁻¹` at 633 nm):**
   - **Quillard et al. (1994)** and multi-laser data show that neutral `EB` resonates at `~1480–1490 cm⁻¹` under blue/green light (`458–532 nm`) and shifts down to `~1461–1470 cm⁻¹` under red light (`633–647 nm`), whereas `PB` stays high (`~1480–1484 cm⁻¹`) at both wavelengths. Listing `EB` at `1461 cm⁻¹` for 532 nm was an error.
3. **`1642 cm⁻¹` (+ `1398–1405` + `578 cm⁻¹`) is `Phenazine / Cross-linking` (or `Water 1640`), NOT `PS`:**
   - **Trchová et al. (2014)** proved that `~1642`, `~1400`, and `~578 cm⁻¹` belong to **ortho-coupled / phenazine-like cross-linked units** (strongly resonance-enhanced at **633 nm**), while liquid water has its $\nu_2$ $\delta(\text{H–O–H})$ bend at **`~1640 cm⁻¹`**. Assigning `1642 cm⁻¹` to `PS` caused wet or cross-linked `ES` spectra at 633 nm to be misread as `PS`. It is now isolated under `Phenazine`.
4. **`815 cm⁻¹` (`ES`) vs. `831 cm⁻¹` (`LS`) was previously blurred:**
   - Including `830 cm⁻¹` inside `ES` masked the clean `+16 cm⁻¹` reduction shift from **`811–816 cm⁻¹` (`ES`)** to **`831 cm⁻¹` (`LS`)** observed at 532 nm.
5. **Pruned non-diagnostic backbone clutter:**
   - Removed ubiquitous/weak modes (`~520` mode 16b, `~650` mode 6b, `~978` mode 1+12, PSS `640` & `1182`, and water's two split O–H sub-peaks outside the `220–1900 cm⁻¹` grating window) that added identical vertical bars across 4–5 panels without separating any phases.

---

## 2. Orthogonal 2-Axis Matrix: Locking Down Pure States & Mixtures

Instead of matching total peak counts (which always favors whichever form has the most shared bands), read **two independent chemical axes**:

| Oxidation State ($1 - y$) | **Unprotonated Base**Gatekeepers: **`1220`** present, **`1616`** neutral B; **`1515`** & **`1255`** *absent* | **Protonated Salt (e.g., PANI:PSS)**Gatekeepers: **`1255`**, **`1515`**, **`1624–1628`**, **`876–884`** present; **`1220`** *absent* |
| :--- | :--- | :--- |
| **Reduced ($y = 1$)**100% Benzenoid | **`LB` (Leucoemeraldina Base)**Unique: **`1182`** + **`1616`** + **`838`** + **`1221`** *(No 1325, 1480, 1585; dark at 633 nm)* | **`LS` (Leucoemeraldina Sal)**Unique: **`1192`** + **`1626`** + **`831`** + **`884`** *(No 1325, 1485, 1585; dark at 633 nm)* |
| **Half-Oxidized ($y = 0.5$)**50:50 B:Q or 100% SQ | **`EB` (Emeraldina Base)**Unique: **`1220`** + **`1482` (532) / `1464` (633)** + **both `1586` & `1616`** + `748/778` *(No 1325, no 1515)* | **`ES` (Emeraldina Sal)**Unique: **`1324` (532) / `1335` (633)** + **`815`** + `1166` + `1585` + `1624` *(+ pinned bipolarons `1485/1515`)* |
| **Fully Oxidized ($y = 0$)**Quinoid / Bipolaron | **`PB` (Pernigranilina Base)**Unique: **`1482`** (both lasers) + **`1584 >> 1616`** (`1616` vanishes) + **`750/783`** + `1218` *(No 1325, no 1515)* | **`PS` (Pernigranilina Sal)**Unique: **`1485` + `1515`** + **`1583 > 1623`** + **`751/785`** **WITH `1325` polaron collapsed** |

---

## 3. Master Quick-Reference Table (De-Redundanted, Sorted by Wavenumber)

**Legend for Forms Column:** **Bold** = primary diagnostic / strong marker; *(italic)* = secondary shared or tautomeric domain.

| $\tilde{\nu}$ 532 / 633 nm ($\text{cm}^{-1}$) | Vibrational Mode | Diagnostic Role | Encompassed Species | Unambiguous Interpretation / Phase-Mixing Rule |
| :--- | :--- | :--- | :--- | :--- |
| **~450** (300–700) | $\text{H}_2\text{O}$ libration | Background | *(Water)* | Broad low-frequency baseline hump in wet hydrogels. |
| **578 / 578** | $\gamma(\text{ring})$ phenazine (6b) | Defect marker | **Phenazine** | Cross-linked / ortho-coupled defect triad (`578 + 1400 + 1642`). |
| **588 / 595** | $\gamma(\text{ring})$ SQ lattice (6b) | Secondary | *(ES)* | Normal semiquinoid ring mode in conductive `ES`. |
| **748–751 / 749–754** | $\delta(\text{C=N–C})$ imine | **Quinoid-Imine** | **PB, PS**, *(EB)* | True alternating imine chains. **Absent (`~0`) in `ES` (even with bipolarons!) and `LB/LS`.** |
| **778–789 / 778–785** | $\delta(\text{Q})$ quinoid ring | **Quinoid Ring** | **PB, PS**, *(EB)* | Abundant quinoid rings. Absence rules out bulk `PB`/`PS`. |
| **815 / 811** | $\delta(\text{C–N–C})$ SQ bridge (1) | **Primary `ES`** | **ES** | Conductive `ES` marker; shifts up to **`831`** when reduced to `LS`. |
| **831–838 / 831–839** | $\delta(\text{ring})$ B breathing (1) | **Reduced B** | **LS** (`831`), **LB** (`838`) | Reduced benzenoid breathing (`815 + 831` doublet = `ES + LS` mix). |
| **876–884 / 873** | $\delta(\text{ring})$ protonated B/SQ | **Salt Axis** | **LS, ES** | Proves acid protonation (`–NH₂⁺–` / `–NH⁺•–`); absent in `LB/EB/PB`. |
| **1004 / 1004** | Phenyl breathing (12) | **Primary `PSS`** | **PSS** | Sharpest non-resonant `PSS` styrene ring marker (zero PANI overlap). |
| **1036 / 1036** | $\nu_s(\text{SO}_3^-)$ sulfonate | **Primary `PSS`** | **PSS** | Sulfonate dopant stretch (zero PANI overlap). |
| **1128 / 1128** | Phenyl + $\nu(\text{C–S})$ (13) | **Primary `PSS`** | **PSS** | Clean `PSS` band on the low-wavenumber foot of `1165`. |
| **1161–1166 / 1162–1168** | $\delta(\text{C–H})$ Q / SQ (9a) | Shared Oxid./SQ | *(EB, ES, PB, PS)* | Proves Q or SQ rings are present, **not** which one (`~1161` Q vs. `~1166` SQ). |
| **1182 / 1182** | $\delta(\text{C–H})$ neutral B (9a) | **Primary `LB`** | **LB** | Neutral reduced benzenoid C–H bend (requires `1221` + `1618`). |
| **1192 / 1190** | $\delta(\text{C–H})$ protonated B (9a) | **Primary `LS`** | **LS** | **Razor-sharp `LS` marker:** `1166 + 1192` doublet directly measures `ES + LS` mixing at 532 nm. |
| **1218–1221 / 1218–1222** | $\nu(\text{C–N})$ neutral amine | **Base Axis** | **EB, LB**, *(PB)* | **Crucial Base gatekeeper:** `0.4–0.6` in `EB/PB/LB`, **`~0` in pure `ES/LS/PS` salts**. |
| **1255–1262 / 1252–1260** | $\nu(\text{C–N}^+)$ protonated | **Salt Axis** | **LS, ES**, *(PS)* | **Salt gatekeeper:** replaces `1220` when amine/SQ nitrogens are protonated. |
| **1324 / 1335** | $\nu(\text{C}\sim\text{N}^{+\bullet})$ deloc. polaron | **Exclusive `ES`** | **ES** | **Unambiguous `ES` signature.** Absent in `LB, LS, EB, PB`; collapses in pure `PS`. |
| **1378 / 1375** | $\nu(\text{C}\sim\text{N}^{+\bullet})$ loc. polaron | Disorder / Dedop. | *(ES)* | Short-conjugation polarons ($L^{+\bullet}$); grows during partial dedoping. |
| **1405 / 1398** | $\nu(\text{ring/C=N})$ phenazine | **Primary Defect** | **Phenazine** | Companion to `1642 cm⁻¹` (strong at 633 nm); separates phenazine from `Water 1640`. |
| **1482 / 1464** | $\nu(\text{C=N})$ neutral imine (19a) | **Primary `EB`** | **EB** | Dispersive! At **633 nm**, `~1464` cleanly separates **`EB`** from **`PB`** (`~1482`). |
| **1482–1485 / 1482–1485** | $\nu(\text{C=N})$ / $\nu(\text{C=NH}^+)$ (19a) | **Quinoid / Bipol.** | **PB, PS**, *(ES bipol.)* | `PB` (no `1515`/`1325`), `PS` (with `1515`, no `1325`), or pinned bipolarons in `ES` (with strong `1325`). |
| **1515 / 1510** | $\delta(\text{N–H})$ protonated | **Salt Axis** | **ES, PS** | Protonated `–NH⁺•–` / `=NH⁺–`; strictly **absent** in `LB, EB, PB`. |
| **1583–1588 / 1578–1586** | $\nu(\text{C=C})$ Q / SQ (8a) | Shared Q / SQ | **PB, PS**, *(EB, ES)* | Lower $\text{cm}^{-1}$ than B! Ratio $I_{1585}/I_{1624}$ tracks oxidation (`~0` in `LS` $\to$ `~1` in `ES` $\to$ `>1.5` in `PS/PB`). |
| **1600 / 1600** | $\nu(\text{C=C})$ styrene phenyl (8a) | **`PSS` Overlap** | **PSS** | Fills the `1585–1624` valley or peaks at `1600` when PANI bleaches (e.g., `LS` formation). |
| **1616–1618 / 1614–1615** | $\nu(\text{C–C})$ neutral B (8a) | **Base Axis** | **LB, EB** | Strong in `LB` (alone) and `EB` (with `1586`); **vanishes in `PB`**; upshifts to `1624` in salts. |
| **1623–1626 / 1622–1625** | $\nu(\text{C–C})$ protonated B/SQ (8a) | **Salt Axis** | **LS, ES**, *(PS)* | Dominates `LS` (`1626–1628`); co-equal with `1585` in `ES`; weaker than `1583` in `PS`. |
| **1640–1642 / 1640–1642** | $\delta(\text{H–O–H})$ / phenazine | **Defect vs. $\text{H}_2\text{O}$** | **Phenazine, Water** | **Phenazine** if `1398–1405` (& `578`) co-vary; **Water** if broad and `1400` is absent. |

---

## 4. Phase-Mixing Decision Protocol (Resolving Real Mixtures Without Ambiguity)

### Step 1 — Check Base vs. Salt Mixing (`1220` vs. `1255` + `1515` + `8a` position)
- **`1220 cm⁻¹` absent (`< 0.05`) AND `1255` + `1515` + `1624` present:** 100% **Protonated Salt** regime (`LS`, `ES`, `PS` only). You can immediately **rule out `LB`, `EB`, and `PB`**! *(All your `Marron` and `Rojo` PANI:PSS spectra satisfy this: `1220` is `0.00–0.02`).*
- **Both `1220` AND `1325 / 1515` present (with `8a` broadened across `1615–1624`):** **`ES + EB` partial deprotonation mixture**.

### Step 2 — Inside the Salt Regime: Separate `LS`, `ES`, and `PS`
1. **`ES` vs. `ES + PS` (Overoxidation) vs. Pure `PS`:**
   - **Baseline PANI:PSS `ES` (Polaron + Pinned Bipolaron Equilibrium):** Strong `1320–1335` (`I_1325 / I_1485 > 1.2`), `I_1585 / I_1624 ≈ 0.8–1.15`, `815` present, and `750/783` absent.
   - **`ES + PS` Mixture (Partial Oxidation / Bipolaron Enrichment):** `1320–1335` is still present (`ES` domains remain), **but** `I_1585 / I_1624` rises above `1.2–1.5` and `I_1485 / I_1325` + `I_1515 / I_1325` grow progressively relative to baseline *(e.g., `Marron 4 (Perni)` and `Marron 5`)*.
   - **Pure `PS`:** `1320–1335` delocalized polaron collapses (`I_1325 / I_1485 << 0.3`), `1583` strongly dominates `1623`, and `751/785` quinoid-imine deformations appear. *(Rare in aqueous media because `PS` rapidly self-reduces or hydrolyzes).*
2. **`ES + LS` Mixture (Electro-Reduction in Acid / PANI:PSS) — Best Measured at 532 nm:**
   - Watch the **C–H bending doublet (`1166` SQ vs. `1192` protonated B)** and the **ring-breathing shift (`815` $\to$ `831`)**:
     - Pure `ES`: single peak at `1165–1168` (`1192` absent) + `815` + `1585 ≈ 1624`.
     - **`ES + LS` Mixture** *(e.g., `Marron baseline verde`, `Marron 8`)*: clear **`1192–1194` peak/shoulder alongside `1164`**, `815/831` broadening, and `1626` growing above `1585`.
     - **`LS`-Dominated** *(e.g., `Marron 6 (Leuco)`)*: `1193` overtakes `1165` (`I_1165` drops to `0.22`), `815` shifts cleanly to `831 + 885`, `1485` & `1515` vanish (`< 0.10`), `1330` drops sharply, and **`1628` dominates** (with non-resonant **PSS `1600`** becoming visible as resonant `ES` bleaches!).
   - *Warning at 633 nm:* `LS` is off-resonance at 633 nm—even a 80% `LS` + 20% `ES` mixture will still look mostly like weaker `ES` under the red laser!

### Step 3 — Inside the Base Regime: Separate `LB`, `EB`, and `PB`
- **`LB`:** Only `1182`, `1221`, `1618`, `838` (zero `1464/1482` and zero `1585`).
- **`EB` vs. `PB`:** Both lack `1325` and `1515` and show `749/780`, `1162`, `1220`. Separate them via:
  1. **`1616` Neutral Benzenoid Band:** Prominent alongside `1586` in **`EB`** ($y = 0.5$); **collapses/vanishes in `PB`** ($y = 0$).
  2. **633 nm Imine Position:** **`~1464 cm⁻¹` in `EB`** vs. **`~1482 cm⁻¹` in `PB`** (an `EB + PB` mixture splits or broadens `1464–1482 cm⁻¹` while shrinking `1616`).

### Step 4 — Check Non-Redox Overlaps (`Phenazine`, `PSS`, `Water`)
- **`1640–1644 cm⁻¹` Peak (Prominent in `Rojo` 633 nm Series):**
  - Check **`1398–1405 cm⁻¹`**: if `~1400` rises and falls together with `~1642` *(as in `Rojo 1–8`, especially `Rojo 7` where `1400` reaches `0.37` and `1642` reaches `0.79`)*, it is **phenazine-like / cross-linked structural defects** (resonantly enhanced at 633 nm), **not** `PS` and not pure water.
  - If `~1640` is broad and `1398–1405` is absent, assign to **liquid water $\delta(\text{H–O–H})$**.
- **`1600 cm⁻¹` Peak / Valley Filling:**
  - When `1004` / `1036` are visible (`~0.05–0.10`) and PANI oxidizes/reduces away from peak resonance, **PSS phenyl $\nu(\text{C=C})$ at `1600 cm⁻¹`** fills the trough between `1583` (Q) and `1624` (B) *(seen clearly in `Marron 5–8`)*. Do not mistake `1600 cm⁻¹` for a new PANI phase.

---

## 5. Minimal Per-Species Diagnostic Cards

- **`LB`:** Must have `1182`, `1618`, `1221`, `838` | Must lack `1325`, `1464–1485`, `1515`, `1585`, `1255`.
- **`LS`:** Must have `1192`, `1626`, `831`, `884`, `1255` | Must lack `1220`, `1464–1485`, `1585`, `1325`.
- **`EB`:** Must have `1220`, `1482 (532) / 1464 (633)`, `1586 + 1616` (both!), `748/778`, `1162` | Must lack `1325`, `1515`, `1255`.
- **`ES`:** Must have **`1324 (532) / 1335 (633)`**, `815`, `1166`, `1256`, `1585 + 1624` (+ tautomeric bipolaron `1485 + 1515` in PANI:PSS) | Must lack `1220`, `750/783`, `1192`.
- **`PB`:** Must have `1482` (both lasers), `1584` (**with `1616` vanished/tiny**), `750/783`, `1161`, `1218` | Must lack `1325`, `1515`, `1192`.
- **`PS`:** Must have `1485`, `1515`, `1583 > 1623`, `751/785`, `1162–1168` | Must show **collapse of `1325` polaron** and lack `1220`, `1192`.
- **`Phenazine` (Defects):** `1642` + `1398–1405` + `578` triad (especially strong at 633 nm).
- **`PSS`:** `1004` + `1036` + `1128` + `1600` (wavelength-independent, non-resonant).
- **`Water`:** `~450` (broad libration), `1640` ($\nu_2$ bend, no `1400` companion), `3200–3450` (outside `220–1900 cm⁻¹` scan).

---

## 6. Verified Primary Literature Sources

1. **Quillard, S., Louarn, G., Lefrant, S., & MacDiarmid, A. G.** (1994). *Vibrational analysis of polyaniline: A comparative study of leucoemeraldine, emeraldine, and pernigraniline bases.* Phys. Rev. B, **50**(17), 12496–12508. DOI: `10.1103/PhysRevB.50.12496`. *(Definitive assignments and wavelength dispersion of LB, EB, PB).*
2. **Louarn, G., Łapkowski, M., Quillard, S., Pron, A., Buisson, J.-P., & Lefrant, S.** (1996). *Vibrational properties of polyaniline—Isotope effects.* J. Phys. Chem., **100**(17), 6998–7006. DOI: `10.1021/jp953387e`. *(Corrected citation: $^{15}\text{N}/^{13}\text{C}/\text{D}$ isotope normal-coordinate proof of ES, LS, and radical-cation/bipolaron modes).*
3. **Boyer, M.-I., Quillard, S., Rebourt, E., Louarn, G., Buisson, J.-P., Monkman, A., & Lefrant, S.** (1998). *Vibrational analysis of polyaniline: A model compound approach.* J. Phys. Chem. B, **102**(38), 7382–7392. DOI: `10.1021/jp972652o`.
4. **Bernard, M.-C., & Hugot-Le Goff, A.** (2006). *Quantitative characterization of polyaniline films using Raman spectroscopy I: Polaron lattice and bipolaron.* Electrochim. Acta, **52**(2), 595–603. DOI: `10.1016/j.electacta.2006.05.039`. *(Coexistence and quantitative ratioing of polaron lattice `1335` vs. bipolaron `1480/1510` domains in doped PANI).*
5. **Trchová, M., Morávková, Z., Bláha, M., & Stejskal, J.** (2014). *Raman spectroscopy of polyaniline and oligoaniline thin films.* Electrochim. Acta, **122**, 28–38. DOI: `10.1016/j.electacta.2013.10.133`. *(Assignment of `~1642`, `~1400`, `~578 cm⁻¹` to phenazine-like / cross-linked constitutional units).*
6. **Morávková, Z., Trchová, M., Exnerová, M., & Stejskal, J.** (2017). *(Local table `tabla1_moravkova2017_bandas_pani.csv`: delocalized $D^{+\bullet}$ `1340` vs. localized $L^{+\bullet}$ `1370–1380`, bipolarons, and BQ defects).*
7. **Mažeikienė, R., Niaura, G., & Malinauskas, A.** (2019). *(Local table `tabla1_mazeikiene2019_multiwavelength_pani.csv`: multi-wavelength `325–785 nm` comparison of reduced vs. oxidized PANI at pH 2 and pH 8).*
8. **Garreau, S., Louarn, G., Buisson, J.-P., Froyer, G., & Lefrant, S.** (1999). *In situ spectroelectrochemical Raman studies of poly(3,4-ethylenedioxythiophene) (PEDOT).* Macromolecules, **32**(20), 6807–6812. DOI: `10.1021/ma9905674`. *(PSS Raman markers at `1004`, `1036`, `1128`, `1600 cm⁻¹`).*
9. **Walrafen, G. E.** (1967), *J. Chem. Phys.* **47**, 114; **Carey, D. M., & Korenowski, G. M.** (1998), *J. Chem. Phys.* **108**(7), 2669–2675. *(Liquid water libration `<800`, $\nu_2$ bending `~1640`, and $\nu(\text{O–H})$ `3100–3650 cm⁻¹`).*
