# Guía Rápida de Raman para las 6 Formas de Polianilina (LB, LS, EB, ES, PB, PS)

Esta guía resume **qué picos mirar** para identificar y distinguir los 6 estados redox/protonación de la polianilina (PANI), teniendo en cuenta los dos láseres usados en este proyecto (**532 nm** y **633 nm**).

---

## 1. Dos reglas de oro antes de interpretar un espectro de PANI

1. **Efecto de resonancia del láser (532 nm vs. 633 nm):**
   - **532 nm (verde):** excita razonablemente bien tanto unidades **benzenoides (B)** como **quinoides (Q)** y **polarones (SQ)**. Es el mejor láser para detectar **Leucoemeraldina (LB/LS)** junto con estados oxidados.
   - **633 nm (rojo):** está en **fuerte resonancia** con las transiciones electrónicas de los segmentos **quinoides y polarónicos** (ES, EB, PB, PS). Por eso a 633 nm la Leucoemeraldina (LB/LS) casi no se ve si coexiste con ES/EB/PB, mientras que los picos de ES (`1165`, `1335`, `1585`) dominan el espectro.
2. **¡Trampa clásica en PANI! ($1585$ vs. $1620\ \text{cm}^{-1}$):**
   - En PANI, el estiramiento **quinoide $\nu(\text{C=C})_Q$** aparece a **menor** número de onda (**1575–1595 $\text{cm}^{-1}$**) que el estiramiento **benzenoide $\nu(\text{C–C})_B$** (**1612–1628 $\text{cm}^{-1}$**). Muchas tablas genéricas en internet los invierten; las referencias primarias de PANI (Quillard 1994, Louarn 1996, Boyer 1998, Mažeikienė 2019) confirman este orden.

---

## 2. Tabla diagnóstica de las 6 formas de PANI

| Forma | Estado redox / protonación | Picos marcadores principales ($\text{cm}^{-1}$) | Qué debe estar **ausente o muy débil** | Nota clave |
| :--- | :--- | :--- | :--- | :--- |
| **LB** (Leucoemeraldina Base) | Totalmente reducida, sin protonar (`–NH–`, 100% B) | **1181–1185** $\delta(\text{C–H})_B$<br>**1220** $\nu(\text{C–N})$ amina<br>**1612–1618** $\nu(\text{C–C})_B$<br>**830–840** respiración B | 1320–1350 (polarón)<br>1460–1490 ($\text{C=N}$)<br>1515 $\delta(\text{N–H})$<br>1585 ($\text{C=C}_Q$) | Casi invisible a 633 nm si hay ES/EB presente. |
| **LS** (Leucoemeraldina Sal) | Totalmente reducida, protonada (`–NH₂⁺–`, pH $\lesssim 2$) | **1189–1195** $\delta(\text{C–H})_B$ *(corrimiento +8 $\text{cm}^{-1}$ vs LB)*<br>**1252–1255** $\nu(\text{C–N}^+)$<br>**1623–1628** $\nu(\text{C–C})_B$ *(corrimiento +8 $\text{cm}^{-1}$ vs LB)*<br>**830** y **875–884** def. B | 1460–1490 ($\text{C=N}$)<br>1580–1595 ($\text{C=C}_Q$) | En tu serie `pani_marron_6` (532 nm) aparece un espectro de libro de LS (`831, 1193, 1628`). |
| **EB** (Emeraldina Base) | Semioxidada, sin protonar (`–NH–` + `=N–`, B + Q) | **1160–1164** $\delta(\text{C–H})_Q$<br>**1220** $\nu(\text{C–N})$<br>**1460–1480** $\nu(\text{C=N})$ imina *(muy fuerte)*<br>**1585–1595** $\nu(\text{C=C})_Q$<br>**1614–1620** $\nu(\text{C–C})_B$ | **1320–1345** (polarón)<br>**1515** $\delta(\text{N–H})$ | Coexisten B (~1616) y Q (~1590), con imina fuerte (~1470) y sin polarón (~1335). |
| **ES** (Emeraldina Sal) | Semioxidada, protonada (red polarónica conductora, SQ) | **1320–1345** $\nu(\text{C}\sim\text{N}^{+\bullet})$ *(MARCADOR REY)*<br>**1165–1172** $\delta(\text{C–H})_{SQ}$<br>**1510–1522** $\delta(\text{N–H})$<br>**1583–1595** + **1620–1626** (SQ/B)<br>**1245–1260** $\nu(\text{C–N}^+)$<br>**812–816**, **588–603**, **520** | 1460–1485 muy disminuida respecto a EB/PB (si aparece fuerte junto a 1335, hay mezcla ES + EB/PB) | Polarones localizados aparecen a **1370–1385** y pares de polarones a **1390–1420 $\text{cm}^{-1}$**. |
| **PB** (Pernigranilina Base) | Totalmente oxidada, sin protonar (`–B–N=Q=N–`) | **1475–1488** $\nu(\text{C=N})$ imina *(domina el espectro)*<br>**1578–1590** $\nu(\text{C=C})_Q$ *(mucho mayor que 1620)*<br>**1155–1162** $\delta(\text{C–H})_Q$<br>**750–757** $\delta(\text{C=N–C})$ y **778–785** $\delta(Q)$ | **1320–1345** (polarón)<br>**1515** $\delta(\text{N–H})$<br>**1190** (B reducido) | Relación $A_{1480}/A_{1620}$ y $A_{1585}/A_{1620}$ mucho más altas que en EB. |
| **PS** (Pernigranilina Sal) | Totalmente oxidada, protonada (`=NH⁺–` / bipolarones `++`) | **1480–1495** $\nu(\text{C=NH}^+)$<br>**1505–1520** $\delta(\text{N–H})$<br>**1575–1585** $\nu(\text{C=C})_Q$<br>**1622–1630** anillo Q/bipolarón<br>**1260–1273** $\nu(\text{C–N})$ oxidado<br>**750–757**, **778–789** | **1335** polarón deslocalizado débil/suprimido<br>**1190** ausente | **Importante:** PS es termodinámicamente inestable en medio acuoso/aire; tiende a reducirse a ES o degradarse a defectos benzoquinona / fenazinas (**~1640–1645** y **~1400 $\text{cm}^{-1}$**). |

---

## 3. Cocientes diagnósticos recomendados (usando áreas deconvolucionadas)

En lugar de mirar un solo pico aislado, la forma más robusta de seguir cambios entre muestras es usar **4 cocientes de áreas** (con sus incertidumbres propagadas del ajuste con $\chi^2_r$):

1. **Índice de Protonación / Polarones (ES vs. EB/PB):**
   $$R_{\text{pol/im}} = \frac{A(1315\text{–}1355)}{A(1455\text{–}1495)}$$
   - **Alto ($> 1$):** domina **ES** (polarones conductores).
   - **Intermedio ($0.3\text{–}1$):** mezcla **ES + EB/PB** (protonación parcial).
   - **Bajo ($< 0.2$):** domina **EB** o **PB** (o **PS** si además hay $1515\ \text{cm}^{-1}$ fuerte).
2. **Índice de Oxidación Quinoide (PB/PS/EB vs. LB/LS):**
   $$R_{\text{Q/B}} = \frac{A(1572\text{–}1600)}{A(1610\text{–}1632)}$$
   - **$\approx 0$:** **LB** o **LS** (solo anillos benzenoides).
   - **Moderado ($\sim 0.5\text{–}1.5$):** **EB** o **ES**.
   - **Alto ($> 1.5\text{–}2$):** alto contenido quinoide (**PB** / **PS**).
3. **Fracción Leucoemeraldina en la región C–H (LB/LS vs. formas oxidadas):**
   $$f_{\text{L}} = \frac{A(1182\text{–}1198)}{A(1155\text{–}1176) + A(1182\text{–}1198)}$$
   - **$f_{\text{L}} \to 1$:** **LS** (si el pico está en 1189–1195 y 1624) o **LB** (si está en 1181–1185 y 1615).
   - **$f_{\text{L}} \approx 0$:** dominan formas con anillos Q/SQ (EB, ES, PB, PS).
4. **Índice de Protonación N–H (ES/PS vs. EB/PB):**
   $$R_{\text{NH/im}} = \frac{A(1505\text{–}1525)}{A(1455\text{–}1495)}$$
   - Permite separar **bases** (EB, PB: bajo) de **sales** (ES, PS: alto), incluso cuando la banda de $1480\ \text{cm}^{-1}$ sigue presente.

---

## 4. Referencias bibliográficas clave

1. **Quillard, S., Louarn, G., Lefrant, S., & MacDiarmid, A. G.** (1994). *Vibrational analysis of polyaniline: A comparative study of leucoemeraldine, emeraldine, and pernigraniline bases.* Physical Review B, 50(17), 12496–12508. *(Asignación fundamental de LB, EB y PB).*
2. **Louarn, G., Lapkowski, M., Quillard, S., Pron, A., Buisson, J. P., & Lefrant, S.** (1996). *Vibrational properties of polyaniline — isotope effects.* J. Phys. Chem., 100(30), 12532–12539. *(Asignación rigurosa de ES y sales protonadas).*
3. **Boyer, M.-I., Quillard, S., Rebourt, E., Louarn, G., Buisson, J. P., Monkman, A., & Lefrant, S.** (1998). *Vibrational analysis of polyaniline: A model compound approach.* J. Phys. Chem. B, 102(38), 7382–7392. *(Base de datos de oligómeros modelo).*
4. **Bernard, M.-C., & Hugot-Le Goff, A.** (2006). *Quantitative characterization of polyaniline films using Raman spectroscopy I: Polaron lattice and bipolaron.* Electrochimica Acta, 52(2), 595–603. *(Cuantificación de ES, polarones, bipolarones y PS).*
5. **Trchová, M., Morávková, Z., Bláha, M., & Stejskal, J.** (2014). *Raman spectroscopy of polyaniline and oligoaniline thin films.* Electrochimica Acta, 122, 28–38. *(Bandas de fenazina ~575, 1400, 1640 y efectos de sustrato/láser).*
6. **Morávková, Z., et al.** (2017). *(Ya incluida en `tabla1_moravkova2017_bandas_pani.csv`: polarones $D^{+\bullet}$, $L^{+\bullet}$, pares $2(^{+\bullet})$, BQ y P a 633/785 nm).*
7. **Mažeikienė, R., Niaura, G., & Malinauskas, A.** (2019). *(Ya incluida en `tabla1_mazeikiene2019_multiwavelength_pani.csv`: comparación multi-láser 325–785 nm a pH 2 vs pH 8 en estado reducido y oxidado).*
