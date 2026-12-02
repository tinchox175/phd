# %% 1. Carga, Sincronización, Detección de Ciclos y Rupturas
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter1d

# %matplotlib qt  # Descomentar en Spyder / Jupyter para ventanas interactivas

BASE_DIR = (
    Path(__file__).resolve().parent
    if "__file__" in globals()
    else next(
        (
            d
            for p in (Path.cwd().resolve(), *Path.cwd().resolve().parents)
            for d in (p, p / "Compositos" / "electrico")
            if (d / "analyze_cycles.py").is_file()
        ),
        Path.cwd().resolve(),
    )
)

NPZ = BASE_DIR / "Archivos/271126/muchos ciclos 1.npz"
CSV_EL = BASE_DIR / "Archivos/271126/PSS buena 2W rampa dc medicion_20261127_150244.csv"

# --- Parámetros Generales ---
SAVE_FIGS = True
SHOW_FIGS = True
FIG_DIR = NPZ.parent / f"{NPZ.stem}_figs"
if SAVE_FIGS:
    FIG_DIR.mkdir(parents=True, exist_ok=True)

t_base = 2.0               # Ventana inicial [0, t_base] (s) para referencia Δa*, Δb*
AUTO_SYNC = True           # Auto-ajusta desfase reloj eléctrico -> video en ventana estrecha
sync_search_s = 15.0       # Semiancho de búsqueda (±s) para evitar aliasing por medio ciclo
t_el_offset = 0.0          # Desfase manual (s) usado si AUTO_SYNC = False
i_min_R_uA = 0.5           # Umbral mínimo |I| (µA) para validar ciclos
breakdown_dV_V = 5.0       # Salto instantáneo |dV| (V) para detectar ruptura brusca
dead_eta_frac = 0.30       # Fracción de η_opt mediana activa usada para sombrear zonas muertas
iv_compare_cycles = None   # Lista manual de ciclos para Panel 2 de Fig. 2 (None = auto)

# --- Parámetros de Mapas de Fase, Canales Redox y Contacto ---
active_contact_side = "auto"   # "auto", "left" (x=0) o "right" (x=x_max)
opposing_zone = (0.0, 80.0)    # Banda junto al contacto opuesto (µm)
phase_channel = "neg_db"       # Canal para Fig. 3: "neg_db" (-Δb*) o "da" (+Δa*)
phase_min_amp = 1.0            # Amplitud mínima pico-a-pico para normalizar/medir φ_50
win_1 = (4, 11)                # Ventana 1 de ciclos para Panel 1
win_2 = (15, 25)               # Ventana 2 de ciclos para Panel 2
win_3 = None                   # Ventana opcional 3 (ej. (60, 70)) o None
d_view_max = 180.0             # Profundidad máxima (µm) en mapas de fase
d_bin_um = 10.0                # Paso espacial (µm) para mapa φ_caída(ciclo, d)
d_bin_max = 150.0              # Profundidad máxima (µm) para mapa φ_caída(ciclo, d)
n_phase_bins = 200             # Puntos de fase φ ∈ [0, 1] para kimogramas plegados

trapz = np.trapezoid if hasattr(np, "trapezoid") else np.trapz

# 1. Cargar kymograph óptico (.npz)
data = np.load(NPZ)
kymo_L = data["kymo_L"]
kymo_a = data["kymo_a"]
kymo_b = data["kymo_b"]
x_um = data["x_um"]
t_s = data["t_s"]
fps = float(data["fps"])
has_pad = all(k in data.files for k in ("pad_L", "pad_a", "pad_b"))

base_mask = t_s <= (t_s[0] + t_base)
if not np.any(base_mask):
    base_mask[0] = True
dL = kymo_L - kymo_L[base_mask].mean(axis=0, keepdims=True)
da = kymo_a - kymo_a[base_mask].mean(axis=0, keepdims=True)
db = kymo_b - kymo_b[base_mask].mean(axis=0, keepdims=True)
neg_db = -db
Mb_full = trapz(neg_db, x_um, axis=1)
Ma_full = trapz(da, x_um, axis=1)

# Detectar lado del contacto activo y coordenadas de distancia desde el borde activo/opuesto
strip_len = float(x_um[-1] - x_um[0])
if active_contact_side == "auto":
    left_std = float(np.std(da[:, x_um <= x_um[0] + min(100.0, 0.3 * strip_len)]))
    right_std = float(np.std(da[:, x_um >= x_um[-1] - min(100.0, 0.3 * strip_len)]))
    active_side = "right" if right_std > left_std else "left"
else:
    active_side = active_contact_side
d_active = (x_um[-1] - x_um) if active_side == "right" else (x_um - x_um[0])
d_opp = (x_um - x_um[0]) if active_side == "right" else (x_um[-1] - x_um)
act_rim_mask = d_active <= 60.0
act_half_mask = d_active <= 0.5 * strip_len
opp_mask = (d_opp >= opposing_zone[0]) & (d_opp <= opposing_zone[1])

# Integrales redox rectificadas (no cancelantes): oxidación (+Δa*), azul (-Δb*), reducción (+Δb*)
da_pos = np.maximum(da, 0.0)
neg_db_pos = np.maximum(neg_db, 0.0)
pos_db_pos = np.maximum(db, 0.0)
M_ox_full = trapz(da_pos, x_um, axis=1)
M_blue_full = trapz(neg_db_pos, x_um, axis=1)
M_red_full = trapz(pos_db_pos, x_um, axis=1)
M_red_act_full = trapz(pos_db_pos[:, act_half_mask], x_um[act_half_mask], axis=1)
M_red_opp_full = trapz(pos_db_pos[:, opp_mask], x_um[opp_mask], axis=1) if np.any(opp_mask) else np.zeros_like(t_s)
dL_act_full = dL[:, act_rim_mask].mean(axis=1) if np.any(act_rim_mask) else np.zeros_like(t_s)
dL_opp_full = dL[:, opp_mask].mean(axis=1) if np.any(opp_mask) else np.zeros_like(t_s)

print(f"Contacto activo detectado: {active_side} (longitud tira = {strip_len:.0f} µm)")

# 2. Cargar datos eléctricos (.csv)
needed = {"Tiempo (s)", "Tiempo (min)", "I pulso (mA)", "Vinst 1 (V)", "Rinst 1 (Ohm)"}
df_el = pd.read_csv(CSV_EL, usecols=lambda c: c in needed)
t_el_raw = (
    df_el["Tiempo (s)"].to_numpy(dtype=np.float64)
    if "Tiempo (s)" in df_el.columns
    else df_el["Tiempo (min)"].to_numpy(dtype=np.float64) * 60.0
)
t_el_raw = t_el_raw - t_el_raw[0]
I_uA = df_el["I pulso (mA)"].to_numpy(dtype=np.float64) * 1e3
V_V = df_el["Vinst 1 (V)"].to_numpy(dtype=np.float64)
R_MOhm = df_el["Rinst 1 (Ohm)"].to_numpy(dtype=np.float64) * 1e-6

# 3. Sincronización fina de relojes (Ley de Faraday: dM_b/dt ∝ ±I(t))
dMb_dt = np.gradient(gaussian_filter1d(Mb_full, sigma=max(1.0, 0.5 * fps)), t_s)
if AUTO_SYNC:
    offs = np.arange(-sync_search_s, sync_search_s + 0.01, 0.25)
    corrs = []
    for off in offs:
        I_i = np.interp(t_s, t_el_raw + off, I_uA, left=np.nan, right=np.nan)
        m = np.isfinite(I_i)
        corrs.append(np.corrcoef(dMb_dt[m], I_i[m])[0, 1] if m.sum() > 20 else 0.0)
    best_i = int(np.argmax(np.abs(corrs)))
    t_el_offset = float(offs[best_i])
    sync_r = float(corrs[best_i])
else:
    I_i = np.interp(t_s, t_el_raw + t_el_offset, I_uA, left=np.nan, right=np.nan)
    m = np.isfinite(I_i)
    sync_r = float(np.corrcoef(dMb_dt[m], I_i[m])[0, 1])

faraday_sign = -1.0 if sync_r < 0 else 1.0
t_el = t_el_raw + t_el_offset
print(f"Sync: t_el_offset = {t_el_offset:+.2f} s (corr dM_b/dt vs I = {sync_r:+.4f})")

# 4. Detección de ciclos bipolares completos por cruces ascendentes por I = 0
up_cross = np.where((I_uA[:-1] <= 0) & (I_uA[1:] > 0))[0] + 1
if I_uA[0] >= 0 and (len(up_cross) == 0 or up_cross[0] > 5):
    up_cross = np.insert(up_cross, 0, 0)

rows = []
for k in range(len(up_cross)):
    i0 = int(up_cross[k])
    i1 = int(up_cross[k + 1]) if k + 1 < len(up_cross) else len(t_el)
    if (i1 - i0) < 20:
        continue
    tk, Ik, Vk, Rk = t_el[i0:i1], I_uA[i0:i1], V_V[i0:i1], R_MOhm[i0:i1]
    ip = int(np.argmax(Ik))
    im = int(np.argmin(Ik))
    if Ik[ip] < i_min_R_uA or Ik[im] > -i_min_R_uA:
        continue

    near0 = np.abs(Ik) <= max(0.06, 0.02 * Ik[ip])
    v_oc = float(np.nanmax(Vk[near0]) - np.nanmin(Vk[near0])) if np.any(near0) else np.nan
    P_scale = 0.5 * (abs(Vk[ip]) + abs(Vk[im])) * 0.5 * (abs(Ik[ip]) + abs(Ik[im]))
    loop_uW = float(abs(trapz(Vk, Ik)))
    hyst_norm = loop_uW / P_scale if P_scale > 0 else np.nan
    Q_half = 0.5 * (trapz(np.maximum(Ik, 0.0), tk) + trapz(np.maximum(-Ik, 0.0), tk))

    m_opt = (t_s >= tk[0]) & (t_s <= tk[-1])
    if m_opt.sum() < 5:
        continue
    t_opt_k = t_s[m_opt]
    Mb_k = Mb_full[m_opt]
    Ma_k = Ma_full[m_opt]
    dMb_k = np.gradient(gaussian_filter1d(Mb_k, sigma=max(1.0, 0.5 * fps)), t_opt_k)
    I_opt_k = np.interp(t_opt_k, tk, Ik)
    var_I = np.var(I_opt_k)
    eta_opt = float(faraday_sign * np.cov(dMb_k, I_opt_k)[0, 1] / var_I) if var_I > 0 else np.nan

    # Canales redox rectificados por ciclo (pico y base)
    M_ox_k = M_ox_full[m_opt]
    M_blue_k = M_blue_full[m_opt]
    M_red_k = M_red_full[m_opt]

    R_pos, R_neg = float(Rk[ip]), float(Rk[im])
    R_mean = 0.5 * (R_pos + R_neg)

    # Salto máximo de voltaje dentro del ciclo
    dVk = np.diff(Vk)
    j_max = int(np.argmax(np.abs(dVk)))

    rows.append({
        "cyc": len(rows) + 1, "i0": i0, "i1": i1,
        "t0_s": float(tk[0]), "t1_s": float(tk[-1]),
        "t_mid_s": 0.5 * (tk[0] + tk[-1]),
        "t_min": 0.5 * (tk[0] + tk[-1]) / 60.0,
        "dur_s": float(tk[-1] - tk[0]),
        "Q_half": float(Q_half),
        "R_pos": R_pos, "R_neg": R_neg, "R_mean": R_mean,
        "G_mean_uS": 1.0 / R_mean if R_mean > 0 else np.nan,
        "V_pos": float(Vk[ip]), "V_neg": float(Vk[im]),
        "v_oc": v_oc, "loop_uW": loop_uW, "hyst_norm": hyst_norm,
        "Mb_ptp": float(np.ptp(Mb_k)), "Mb_ptp_per_Q": float(np.ptp(Mb_k) / Q_half),
        "Ma_ptp": float(np.ptp(Ma_k)), "eta_opt": eta_opt,
        "M_ox_peak": float(np.max(M_ox_k)), "M_ox_base": float(np.min(M_ox_k)),
        "M_blue_peak": float(np.max(M_blue_k)), "M_blue_base": float(np.min(M_blue_k)),
        "M_red_peak": float(np.max(M_red_k)), "M_red_base": float(np.min(M_red_k)),
        "M_red_act_peak": float(np.max(M_red_act_full[m_opt])),
        "M_red_opp_peak": float(np.max(M_red_opp_full[m_opt])),
        "dL_act_peak": float(np.max(dL_act_full[m_opt])),
        "dL_opp_peak": float(np.max(dL_opp_full[m_opt])),
        "max_dV_step": float(dVk[j_max]),
        "max_dV_t_s": float(tk[j_max]),
        "max_dV_I_uA": float(Ik[j_max + 1]),
        "max_dV_V0": float(Vk[j_max]),
        "max_dV_V1": float(Vk[j_max + 1]),
    })

cdf = pd.DataFrame(rows)
cdf["dR_pos"] = cdf["R_pos"].diff()
cdf["dR_neg"] = cdf["R_neg"].diff()

# 5. Identificar evento principal de ruptura (salto de V acompañado de caída persistente en R)
hard_bd = cdf[(cdf["max_dV_step"].abs() >= breakdown_dV_V) & (cdf["dR_pos"].shift(-1).abs() > 1.0)]
if len(hard_bd) == 0:
    hard_bd = cdf[cdf["max_dV_step"].abs() >= breakdown_dV_V]
bd_row = hard_bd.loc[hard_bd["max_dV_step"].abs().idxmax()] if len(hard_bd) > 0 else None

post_start_cyc = int(bd_row["cyc"]) + 3 if bd_row is not None else 1
post = cdf[cdf["cyc"] >= post_start_cyc].copy()

# Detectar intervalos de zona muerta (η_opt baja respecto al percentil 85 post-ruptura)
eta_ref = np.nanpercentile(post["eta_opt"], 85) if len(post) > 0 else np.nanpercentile(cdf["eta_opt"], 85)
is_dead = (cdf["cyc"] >= post_start_cyc) & (cdf["eta_opt"] < dead_eta_frac * eta_ref)
dead_spans = []
in_span = False
for idx, flag in zip(cdf.index, is_dead):
    if flag and not in_span:
        t_start = cdf.loc[idx, "t_min"]
        in_span = True
    elif not flag and in_span:
        t_end = cdf.loc[idx - 1, "t_min"]
        if (t_end - t_start) > 1.0:
            dead_spans.append((t_start, t_end))
        in_span = False
if in_span:
    t_end = cdf.iloc[-1]["t_min"]
    if (t_end - t_start) > 1.0:
        dead_spans.append((t_start, t_end))

r_R_eta = np.corrcoef(post["R_mean"], post["eta_opt"])[0, 1]
r_R_Mb = np.corrcoef(post["R_mean"], post["Mb_ptp"])[0, 1]
print(
    f"Ciclos: {len(cdf)} | Post-ruptura desde C{post_start_cyc}: "
    f"corr(R_mean, η_opt) = {r_R_eta:+.3f}, corr(R_mean, M_b ptp) = {r_R_Mb:+.3f}"
)
if bd_row is not None:
    print(
        f"Ruptura principal: C{int(bd_row['cyc'])} en t={bd_row['max_dV_t_s']:.2f} s "
        f"({bd_row['max_dV_t_s']/60:.2f} min), V: {bd_row['max_dV_V0']:+.2f}->{bd_row['max_dV_V1']:+.2f} V"
    )


# %% 2. Figura 1 — Mapa de Regímenes: Resistencia, η_opt, Polarización, Periodo y Kimograma
fig = plt.figure(figsize=(13, 9.5))
gs = fig.add_gridspec(3, 2, width_ratios=[40, 1], hspace=0.28, wspace=0.04)

ax0 = fig.add_subplot(gs[0, 0])
ax1 = fig.add_subplot(gs[1, 0], sharex=ax0)
ax2 = fig.add_subplot(gs[2, 0], sharex=ax0)
cax = fig.add_subplot(gs[2, 1])

# Panel 1: Resistencia en picos vs. Ganancia Faradaica Óptica η_opt
ax0_r = ax0.twinx()
l1 = ax0.plot(cdf["t_min"], cdf["R_pos"], "o-", ms=3, lw=1.6, color="crimson",
              label=rf"$R(+{I_uA.max():.0f}\,\mu\mathrm{{A}})$")
l2 = ax0.plot(cdf["t_min"], cdf["R_neg"], "s-", ms=3, lw=1.6, color="royalblue",
              label=rf"$R({I_uA.min():.0f}\,\mu\mathrm{{A}})$")
sign_txt = "-" if faraday_sign < 0 else ""
l3 = ax0_r.plot(cdf["t_min"], cdf["eta_opt"], "^-", ms=3.5, lw=1.8, color="forestgreen", alpha=0.85,
                label=rf"$\eta_{{\mathrm{{opt}}}} = {sign_txt}(dM_b/dt)/I$")

for a, b in dead_spans:
    ax0.axvspan(a, b, color="gray", alpha=0.14)
if bd_row is not None:
    t_bd_min = bd_row["max_dV_t_s"] / 60.0
    ax0.axvline(t_bd_min, color="black", ls="--", lw=1.2, alpha=0.7)
    ax0.text(
        t_bd_min + 0.6, ax0.get_ylim()[0] + 0.08 * (ax0.get_ylim()[1] - ax0.get_ylim()[0]),
        f"Ruptura C{int(bd_row['cyc'])}\n({bd_row['max_dV_V0']:+.1f}→{bd_row['max_dV_V1']:+.1f} V)",
        fontsize=8.5, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.8),
    )

ax0.set(
    ylabel="Resistencia pico R (MΩ)",
    title=rf"1. Resistencia vs. Eficiencia Óptica de Conmutación (Post-C{post_start_cyc}: $r = {r_R_eta:+.2f}$)",
)
ax0_r.set_ylabel(r"$\eta_{\mathrm{opt}}$ ($b^*\cdot\mu\mathrm{m}/(\mathrm{s}\cdot\mu\mathrm{A})$)", color="forestgreen")
lines = l1 + l2 + l3
ax0.legend(lines, [l.get_label() for l in lines], loc="upper right", fontsize=8.5)
ax0.grid(True, alpha=0.3)

# Panel 2: Polarización interna ΔV(I=0) y deriva del periodo de ciclo T
ax1_r = ax1.twinx()
l1 = ax1.plot(cdf["t_min"], cdf["v_oc"], "o-", ms=3, lw=1.5, color="darkorange",
              label=r"Polarización interna $\Delta V(I=0)$ (V)")
l2 = ax1_r.plot(cdf["t_min"], cdf["dur_s"], "d--", ms=2.8, lw=1.3, color="purple", alpha=0.8,
                label=r"Período de ciclo $T$ (s)")
for a, b in dead_spans:
    ax1.axvspan(a, b, color="gray", alpha=0.14)
if bd_row is not None:
    ax1.axvline(t_bd_min, color="black", ls="--", lw=1.2, alpha=0.7)
ax1.set(
    ylabel=r"$\Delta V(I=0)$ (V)",
    title=r"2. Polarización Interna $\Delta V(I=0)$ y Período de Ciclo $T$",
)
ax1_r.set_ylabel("Período de ciclo T (s)", color="purple")
lines = l1 + l2
ax1.legend(lines, [l.get_label() for l in lines], loc="upper left", fontsize=8.5)
ax1.grid(True, alpha=0.3)

# Panel 3: Kimograma -Δb*(x, t) en el mismo eje temporal
vmax_b = np.percentile(np.abs(neg_db), 99)
im = ax2.imshow(
    neg_db.T, aspect="auto", origin="lower", cmap="RdBu_r", vmin=-vmax_b, vmax=vmax_b,
    extent=[t_s[0] / 60.0, t_s[-1] / 60.0, x_um[0], x_um[-1]],
)
if bd_row is not None:
    ax2.axvline(t_bd_min, color="black", ls="--", lw=1.2, alpha=0.8)
ax2.set(xlabel="Tiempo (min)", ylabel="Posición x (µm)", title=r"3. Kimograma Óptico $-\Delta b^*(x, t)$")
fig.colorbar(im, cax=cax, label=r"$-\Delta b^*$")

plt.setp(ax0.get_xticklabels(), visible=False)
plt.setp(ax1.get_xticklabels(), visible=False)
ax0.set_xlim(t_s[0] / 60.0, t_s[-1] / 60.0)

if SAVE_FIGS:
    fig.savefig(FIG_DIR / "01_regimes_R_eta_kymo.png", dpi=200, bbox_inches="tight")
if SHOW_FIGS:
    plt.show()


# %% 3. Figura 2 — Ruptura I–V, Lazos Activo vs. Zona Muerta y Colapso Maestro η_opt vs. G
slope_G, intercept_G = np.polyfit(post["G_mean_uS"], post["eta_opt"], 1)
r_G = float(np.corrcoef(post["G_mean_uS"], post["eta_opt"])[0, 1])
G_zero = -intercept_G / slope_G if slope_G != 0 else np.nan
R_el_est = 1.0 / G_zero if G_zero > 0 else np.nan

fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))

# Panel 1: Evento de ruptura en I-V (ciclo previo, ruptura y posterior)
if bd_row is not None:
    c_bd = int(bd_row["cyc"])
    bd_triplets = [
        (c_bd - 1, "gray", "--"),
        (c_bd, "crimson", "-"),
        (c_bd + 1, "royalblue", "-"),
    ]
    for c_num, col, ls in bd_triplets:
        sub = cdf[cdf["cyc"] == c_num]
        if len(sub) == 0:
            continue
        r = sub.iloc[0]
        i0, i1 = int(r["i0"]), int(r["i1"])
        axes[0].plot(I_uA[i0:i1], V_V[i0:i1], color=col, ls=ls, lw=1.8,
                     label=f"Ciclo {c_num} ({r['t_min']:.1f} min)")
    axes[0].annotate(
        f"Salto: {bd_row['max_dV_V0']:+.1f}→{bd_row['max_dV_V1']:+.1f} V",
        xy=(bd_row["max_dV_I_uA"], bd_row["max_dV_V1"]),
        xytext=(-0.92 * I_uA.max(), 0.60 * bd_row["max_dV_V0"]),
        arrowprops=dict(arrowstyle="->", color="black", lw=1.2),
        fontsize=8.5, fontweight="bold",
    )
    axes[0].set_title(f"1. Evento de Ruptura Brusca (Ciclo {c_bd} → {c_bd + 1})")
else:
    for c_num, col, ls in zip(np.linspace(1, len(cdf), 3, dtype=int), ["gray", "crimson", "royalblue"], ["--", "-", "-"]):
        r = cdf[cdf["cyc"] == c_num].iloc[0]
        i0, i1 = int(r["i0"]), int(r["i1"])
        axes[0].plot(I_uA[i0:i1], V_V[i0:i1], color=col, ls=ls, lw=1.8,
                     label=f"Ciclo {c_num} ({r['t_min']:.1f} min)")
    axes[0].set_title("1. Lazos I–V Representativos (Inicial / Medio / Final)")

axes[0].set(xlabel="Corriente I (µA)", ylabel="Voltaje V (V)")
axes[0].legend(fontsize=8.5)
axes[0].grid(True, alpha=0.3)

# Panel 2: Comparación de lazos I–V (zonas activas vs. zonas muertas)
if iv_compare_cycles is not None:
    sel_iv = [(c, f"C{c}", col, "-") for c, col in zip(iv_compare_cycles, ["forestgreen", "crimson", "teal", "darkorange"])]
else:
    sel_iv = []
    if len(dead_spans) >= 2:
        # Auto-selecciona punto medio de cada zona activa y zona muerta
        t_targets = [
            (0.5 * (post["t_min"].iloc[0] + dead_spans[0][0]), "Activa 1", "forestgreen", "-"),
            (0.5 * (dead_spans[0][0] + dead_spans[0][1]),      "Muerta 1", "crimson",     "--"),
            (0.5 * (dead_spans[0][1] + dead_spans[1][0]),      "Activa 2", "teal",        "-"),
            (0.5 * (dead_spans[1][0] + dead_spans[1][1]),      "Muerta 2", "darkorange",  "--"),
        ]
        for t_tgt, tag, col, ls in t_targets:
            c_idx = int(post.loc[(post["t_min"] - t_tgt).abs().idxmin(), "cyc"])
            sel_iv.append((c_idx, tag, col, ls))
    else:
        for c_idx, col in zip(np.linspace(post["cyc"].iloc[0], post["cyc"].iloc[-1], 4, dtype=int),
                              ["forestgreen", "crimson", "teal", "darkorange"]):
            sel_iv.append((int(c_idx), f"C{c_idx}", col, "-"))

for c_num, tag, col, ls in sel_iv:
    r = cdf[cdf["cyc"] == c_num].iloc[0]
    i0, i1 = int(r["i0"]), int(r["i1"])
    axes[1].plot(I_uA[i0:i1], V_V[i0:i1], color=col, ls=ls, lw=1.8,
                 label=f"C{c_num} {tag} ({r['t_min']:.0f} min)")
axes[1].set(xlabel="Corriente I (µA)", ylabel="Voltaje V (V)", title="2. Lazos I–V: Conmutación Activa vs. Zonas Muertas")
axes[1].legend(fontsize=8)
axes[1].grid(True, alpha=0.3)

# Panel 3: Colapso maestro η_opt vs. Conductancia media G = 1 / R_mean
sc = axes[2].scatter(post["G_mean_uS"], post["eta_opt"], c=post["t_min"], cmap="viridis",
                     s=32, edgecolor="k", lw=0.3, zorder=3)
g_line = np.linspace(post["G_mean_uS"].min(), post["G_mean_uS"].max(), 100)
fit_lbl = rf"Ajuste lineal ($r = {r_G:.3f}$)"
if np.isfinite(R_el_est):
    fit_lbl += "\n" + rf"$G_{{\mathrm{{el}}}} \approx {G_zero:.2f}\,\mu\mathrm{{S}}$ ($R_{{\mathrm{{el}}}} \approx {R_el_est:.1f}\,\mathrm{{M}}\Omega$)"
axes[2].plot(g_line, slope_G * g_line + intercept_G, "r--", lw=1.6, label=fit_lbl)
axes[2].axhline(0, color="gray", ls=":", lw=0.9)
axes[2].set(
    xlabel=r"Conductancia media $G = 1/R_{\mathrm{mean}}$ ($\mu\mathrm{S}$)",
    ylabel=r"Ganancia faradaica óptica $\eta_{\mathrm{opt}}$",
    title=rf"3. Colapso Maestro: $\eta_{{\mathrm{{opt}}}}$ vs. $G$ (C{post_start_cyc}–{int(cdf['cyc'].iloc[-1])})",
)
axes[2].legend(fontsize=8, loc="upper left")
axes[2].grid(True, alpha=0.3)
fig.colorbar(sc, ax=axes[2], label="Tiempo (min)")

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "02_breakdown_IV_master_G.png", dpi=200, bbox_inches="tight")
if SHOW_FIGS:
    plt.show()


# %% 4. Figura 3 — Mapas de Fase por Ciclo (Centrados, Sin Deriva Lineal, −Δb* o Δa*)
c_bd = int(bd_row["cyc"]) if bd_row is not None else None
phase_map_full = neg_db if phase_channel == "neg_db" else da
phase_lbl = r"$-\Delta b^*$" if phase_channel == "neg_db" else r"$\Delta a^*$"

order_d = np.argsort(d_active)
d_sorted = d_active[order_d]
field_by_d = phase_map_full[:, order_d]
phi_grid = np.linspace(0.0, 1.0, n_phase_bins)

# 1. Elegir origen de plegado (cruce ascendente o descendente por I=0) que centre el lóbulo óptico en φ ≈ 0.5
down_cross = np.where((I_uA[:-1] >= 0) & (I_uA[1:] < 0))[0] + 1
if I_uA[0] <= 0 and (len(down_cross) == 0 or down_cross[0] > 5):
    down_cross = np.insert(down_cross, 0, 0)

sig_lobe = gaussian_filter1d(
    phase_map_full[:, d_active <= min(80.0, strip_len)].mean(axis=1),
    sigma=max(1.0, 0.25 * fps),
)


def _build_centered_cycles(cross_idx):
    wins = []
    pks = []
    for k in range(len(cross_idx) - 1):
        j0, j1 = int(cross_idx[k]), int(cross_idx[k + 1])
        if (j1 - j0) < 20:
            continue
        t0, t1 = float(t_el[j0]), float(t_el[j1])
        m = (t_s >= t0) & (t_s <= t1)
        if m.sum() < 10:
            continue
        phi_t = (t_s[m] - t0) / max(t1 - t0, 1e-6)
        s_i = np.interp(phi_grid, phi_t, sig_lobe[m])
        s_det = s_i - (s_i[0] + phi_grid * (s_i[-1] - s_i[0]))
        pks.append(float(phi_grid[int(np.argmax(s_det))]))
        t_mid = 0.5 * (t0 + t1)
        cyc_num = int(cdf.iloc[int(np.argmin(np.abs(cdf["t_mid_s"].to_numpy() - t_mid)))]["cyc"])
        wins.append((cyc_num, t0, t1))
    med_pk = float(np.median(pks)) if pks else 0.0
    return wins, med_pk


wins_up, med_up = _build_centered_cycles(up_cross)
wins_dn, med_dn = _build_centered_cycles(down_cross)
if abs(med_dn - 0.5) <= abs(med_up - 0.5):
    fold_origin = "down"
    fold_wins = wins_dn
    phi_I_labels = [(0.25, r"$-I_{\max}$"), (0.50, r"$I=0$"), (0.75, r"$+I_{\max}$")]
else:
    fold_origin = "up"
    fold_wins = wins_up
    phi_I_labels = [(0.25, r"$+I_{\max}$"), (0.50, r"$I=0$"), (0.75, r"$-I_{\max}$")]

print(
    f"Plegado de ciclo ({phase_channel}): origen='{fold_origin}' "
    f"(pico mediano φ_up={med_up:.2f}, φ_down={med_dn:.2f})"
)


def _detrend_interp_cycle(field_2d, t0, t1):
    m = (t_s >= t0) & (t_s <= t1)
    if m.sum() < 10:
        return None
    phi = (t_s[m] - t0) / max(t1 - t0, 1e-6)
    idx_f = np.interp(phi_grid, phi, np.arange(m.sum()))
    i_lo = np.floor(idx_f).astype(int)
    i_hi = np.minimum(i_lo + 1, m.sum() - 1)
    w_hi = (idx_f - i_lo)[:, None]
    seg = field_2d[m]
    seg_i = (1.0 - w_hi) * seg[i_lo] + w_hi * seg[i_hi]
    return seg_i - (seg_i[0:1] + phi_grid[:, None] * (seg_i[-1:] - seg_i[0:1]))


def _phase_fold_window(field_2d, cyc_range):
    sub = [w for w in fold_wins if cyc_range[0] <= w[0] <= cyc_range[1]]
    if not sub:
        return None
    acc = np.zeros((n_phase_bins, field_2d.shape[1]), dtype=np.float64)
    n_used = 0
    for _, t0, t1 in sub:
        seg_det = _detrend_interp_cycle(field_2d, t0, t1)
        if seg_det is not None:
            acc += seg_det
            n_used += 1
    return (acc / n_used) if n_used > 0 else None


def _normalize_and_crossings(fold_arr, min_amp):
    lo = np.nanmin(fold_arr, axis=0, keepdims=True)
    hi = np.nanmax(fold_arr, axis=0, keepdims=True)
    amp = (hi - lo)[0]
    norm = (fold_arr - lo) / np.where(amp > 1e-6, amp, 1.0)
    norm[:, amp < min_amp] = np.nan

    pk_mask = (phi_grid >= 0.15) & (phi_grid <= 0.85)
    pk_indices = np.where(pk_mask)[0]
    phi_rise = np.full(fold_arr.shape[1], np.nan)
    phi_fall = np.full(fold_arr.shape[1], np.nan)

    for j in range(fold_arr.shape[1]):
        if amp[j] < min_amp:
            continue
        col = norm[:, j]
        j_pk = int(pk_indices[int(np.argmax(col[pk_indices]))])

        # Último cruce por 0.5 antes del pico global (subida)
        if j_pk >= 1:
            below_r = np.where(col[: j_pk + 1] <= 0.5)[0]
            if len(below_r) > 0:
                kr = int(below_r[-1])
                if kr < j_pk:
                    y0, y1 = float(col[kr]), float(col[kr + 1])
                    frac = (0.5 - y0) / (y1 - y0) if y1 != y0 else 0.0
                    phi_rise[j] = phi_grid[kr] + frac * (phi_grid[kr + 1] - phi_grid[kr])

        # Primer cruce por 0.5 después del pico global (caída)
        if j_pk < len(col) - 1:
            below_f = np.where(col[j_pk:] <= 0.5)[0]
            if len(below_f) > 0:
                kf = int(below_f[0])
                if kf > 0:
                    y0, y1 = float(col[j_pk + kf - 1]), float(col[j_pk + kf])
                    frac = (0.5 - y0) / (y1 - y0) if y1 != y0 else 0.0
                    phi_fall[j] = phi_grid[j_pk + kf - 1] + frac * (phi_grid[j_pk + kf] - phi_grid[j_pk + kf - 1])

    return norm, phi_rise, phi_fall


d_view_mask = d_sorted <= min(float(d_sorted[-1]), d_view_max)
win_list = [win_1, win_2] + ([win_3] if win_3 is not None else [])
n_map_panels = len(win_list)

fig, axes = plt.subplots(1, n_map_panels + 1, figsize=(5.4 * (n_map_panels + 1), 4.8))
cmap_norm = plt.get_cmap("RdBu_r").copy()
cmap_norm.set_bad("lightgray")

for idx_w, w_range in enumerate(win_list):
    ax = axes[idx_w]
    fold_arr = _phase_fold_window(field_by_d[:, d_view_mask], w_range)
    if fold_arr is not None:
        norm_arr, phi_rise, phi_fall = _normalize_and_crossings(fold_arr, phase_min_amp)
        im_f = ax.imshow(
            norm_arr.T,
            aspect="auto", origin="lower", cmap=cmap_norm,
            vmin=0.0, vmax=1.0,
            extent=[0.0, 1.0, d_sorted[d_view_mask][0], d_sorted[d_view_mask][-1]],
        )
        d_sub = d_sorted[d_view_mask]
        mr, mf = np.isfinite(phi_rise), np.isfinite(phi_fall)
        ax.plot(phi_rise[mr], d_sub[mr], "w--", lw=1.8, label=r"$\phi_{50,\mathrm{subida}}(d)$")
        ax.plot(phi_fall[mf], d_sub[mf], "k-", lw=2.0, label=r"$\phi_{50,\mathrm{caída}}(d)$")
        fig.colorbar(im_f, ax=ax, label=f"{phase_lbl} normalizado")

    for phi_ref, i_lbl in phi_I_labels:
        ax.axvline(phi_ref, color="black", ls="--", lw=0.9, alpha=0.6)
        ax.text(
            phi_ref, 0.98, i_lbl, transform=ax.get_xaxis_transform(),
            ha="center", va="top", fontsize=7.5,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75),
        )

    ax.legend(loc="lower right", fontsize=8)
    ax.set(
        xlabel=r"Fase normalizada del ciclo $\phi$",
        ylabel="Distancia desde borde activo (µm)",
        title=f"{idx_w + 1}. Ciclos C{w_range[0]}–C{w_range[1]} ({phase_lbl} normalizado)",
    )

# Panel final: Mapa espaciotemporal φ_caída(ciclo, d) en bins de d_bin_um
d_edges = np.arange(0.0, min(float(d_sorted[-1]), d_bin_max) + 1e-6, d_bin_um)
n_bins = len(d_edges) - 1
bin_cols = [
    field_by_d[:, (d_sorted >= d_edges[b]) & (d_sorted < d_edges[b + 1])].mean(axis=1)
    for b in range(n_bins)
]
binned_2d = np.column_stack(bin_cols)  # (n_t, n_bins)

cyc_axis = np.array([w[0] for w in fold_wins], dtype=float)
phi_fall_mat = np.full((len(fold_wins), n_bins), np.nan)
for idx_c, (_, t0, t1) in enumerate(fold_wins):
    seg_det = _detrend_interp_cycle(binned_2d, t0, t1)
    if seg_det is not None:
        _, _, phi_f_c = _normalize_and_crossings(seg_det, phase_min_amp)
        phi_fall_mat[idx_c] = phi_f_c

ax_p3 = axes[-1]
cmap_fall = plt.get_cmap("viridis").copy()
cmap_fall.set_bad("lightgray")
im_p3 = ax_p3.imshow(
    phi_fall_mat.T,
    aspect="auto", origin="lower", cmap=cmap_fall,
    vmin=0.5, vmax=1.0,
    extent=[cyc_axis[0] - 0.5, cyc_axis[-1] + 0.5, d_edges[0], d_edges[-1]],
)
if c_bd is not None:
    ax_p3.axvline(c_bd, color="black", ls="--", lw=1.4, label=f"Ruptura (C{c_bd})")
    ax_p3.legend(loc="upper right", fontsize=8)
fig.colorbar(im_p3, ax=ax_p3, label=r"$\phi_{50}$ caída")
ax_p3.set(
    xlabel="Número de ciclo",
    ylabel="Distancia desde borde activo (µm)",
    title=f"{n_map_panels + 1}. Fase de caída $\\phi_{{50}}$(ciclo, d) ({phase_lbl})",
)

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "03_cycle_phase_maps.png", dpi=200, bbox_inches="tight")
if SHOW_FIGS:
    plt.show()


# %% 5. Figura 4 — Canales Redox Rectificados (Ox/Azul/Reducción) y Evolución del Pad
if not has_pad:
    print(
        "Aviso: el .npz no contiene claves pad_* (re-extraer con USE_PAD_ROI=True en "
        "extract_cycles_kymo.py); se omite el Panel 3 de Fig. 4."
    )

n_panels_f4 = 3 if has_pad else 2
fig = plt.figure(figsize=(13, 9.5 if has_pad else 6.8))
gs = fig.add_gridspec(n_panels_f4, 2, width_ratios=[40, 1], hspace=0.30, wspace=0.04)

ax_r0 = fig.add_subplot(gs[0, 0])
ax_r1 = fig.add_subplot(gs[1, 0], sharex=ax_r0)
cax_r1 = fig.add_subplot(gs[1, 1])

# Panel 1: Integrales redox rectificadas por ciclo (picos + base de reducción)
ax_r0.plot(cdf["t_min"], cdf["M_ox_peak"], "o-", ms=2.8, lw=1.5, color="purple",
           label=r"$M_{\mathrm{ox}}$ pico ($\int \max(+\Delta a^*, 0)\,dx$)")
ax_r0.plot(cdf["t_min"], cdf["M_blue_peak"], "s-", ms=2.8, lw=1.5, color="royalblue",
           label=r"$M_{\mathrm{azul}}$ pico ($\int \max(-\Delta b^*, 0)\,dx$)")
ax_r0.plot(cdf["t_min"], cdf["M_red_peak"], "^-", ms=3.0, lw=1.7, color="goldenrod",
           label=r"$M_{\mathrm{red}}$ pico ($\int \max(+\Delta b^*, 0)\,dx$, amarillo)")
ax_r0.plot(cdf["t_min"], cdf["M_red_opp_peak"], "--", lw=1.2, color="darkorange", alpha=0.85,
           label=r"$M_{\mathrm{red}}$ contacto opuesto")
ax_r0.plot(cdf["t_min"], cdf["M_red_base"], ":", lw=1.1, color="olive", alpha=0.85,
           label=r"$M_{\mathrm{red}}$ línea base")

for a, b in dead_spans:
    ax_r0.axvspan(a, b, color="gray", alpha=0.14)
if bd_row is not None:
    ax_r0.axvline(t_bd_min, color="black", ls="--", lw=1.2, alpha=0.75)

ax_r0.set(
    ylabel=r"Integral rectificada ($a^*, b^*\cdot\mu\mathrm{m}$)",
    title="1. Canales Rectificados de Oxidación, Desprotonación y Reducción Amarilla por Ciclo",
)
ax_r0.legend(loc="upper right", fontsize=8, ncol=2)
ax_r0.grid(True, alpha=0.3)

# Panel 2: Kimograma +Δb*(x, t) recortado a valores positivos (ondas de reducción amarillas)
vmax_red = max(float(np.percentile(pos_db_pos, 99.5)), 1.0)
im_red = ax_r1.imshow(
    pos_db_pos.T, aspect="auto", origin="lower", cmap="YlOrBr",
    vmin=0.0, vmax=vmax_red,
    extent=[t_s[0] / 60.0, t_s[-1] / 60.0, x_um[0], x_um[-1]],
)
if bd_row is not None:
    ax_r1.axvline(t_bd_min, color="black", ls="--", lw=1.2, alpha=0.8)
ax_r1.set(
    ylabel="Posición x (µm)",
    title=r"2. Kimograma $+\Delta b^*(x, t)$ Positivo (Ondas de Reducción Amarilla / Leuco)",
)
fig.colorbar(im_red, cax=cax_r1, label=r"$\max(+\Delta b^*, 0)$")

# Panel 3 (opcional): Evolución óptica sobre el pad activo (pad_L, pad_a, pad_b)
if has_pad:
    ax_r2 = fig.add_subplot(gs[2, 0], sharex=ax_r0)
    pad_L = data["pad_L"]
    pad_a = data["pad_a"]
    pad_b = data["pad_b"]
    dpad_L = pad_L - pad_L[base_mask].mean()
    dpad_a = pad_a - pad_a[base_mask].mean()
    dpad_b = pad_b - pad_b[base_mask].mean()

    step_p = max(1, int(round(0.5 * fps)))
    t_pad_min = t_s[::step_p] / 60.0
    ax_r2.plot(t_pad_min, dpad_L[::step_p], lw=1.2, color="black", label=r"$\Delta L^*_{\mathrm{pad}}$")
    ax_r2.plot(t_pad_min, dpad_a[::step_p], lw=1.2, color="crimson", alpha=0.85, label=r"$\Delta a^*_{\mathrm{pad}}$")
    ax_r2.plot(t_pad_min, dpad_b[::step_p], lw=1.2, color="goldenrod", alpha=0.85, label=r"$\Delta b^*_{\mathrm{pad}}$")

    ax_r2_r = ax_r2.twinx()
    ax_r2_r.plot(cdf["t_min"], cdf["R_pos"], "o-", ms=2.2, lw=1.0, color="steelblue", alpha=0.55, label=r"$R(+I_{\max})$")
    ax_r2_r.set_ylabel("R (MΩ)", color="steelblue")

    for a, b in dead_spans:
        ax_r2.axvspan(a, b, color="gray", alpha=0.14)
    if bd_row is not None:
        ax_r2.axvline(t_bd_min, color="black", ls="--", lw=1.2, alpha=0.75)
        m_pre_p = (t_s / 60.0 >= t_bd_min - 2.0) & (t_s / 60.0 < t_bd_min - 0.1)
        m_post_p = (t_s / 60.0 > t_bd_min + 0.1) & (t_s / 60.0 <= t_bd_min + 2.0)
        if np.any(m_pre_p) and np.any(m_post_p):
            jump_L = float(dpad_L[m_post_p].mean() - dpad_L[m_pre_p].mean())
            print(f"Pad ΔL* salto en ruptura (±2 min): {jump_L:+.2f}")

    ax_r2.set(
        xlabel="Tiempo (min)",
        ylabel=r"Sobre pad $\Delta L^*, \Delta a^*, \Delta b^*$",
        title="3. Evolución Óptica sobre el Pad Activo vs. Ruptura y Zonas Muertas",
    )
    ax_r2.legend(loc="upper left", fontsize=8, ncol=3)
    ax_r2.grid(True, alpha=0.3)
    plt.setp(ax_r1.get_xticklabels(), visible=False)
else:
    ax_r1.set_xlabel("Tiempo (min)")

plt.setp(ax_r0.get_xticklabels(), visible=False)
ax_r0.set_xlim(t_s[0] / 60.0, t_s[-1] / 60.0)

print(
    f"Reducción (+Δb*) pico máx: total={cdf['M_red_peak'].max():.0f}, "
    f"mitad activa={cdf['M_red_act_peak'].max():.0f}, contacto opuesto={cdf['M_red_opp_peak'].max():.0f} "
    f"(ΔL* pico activo={cdf['dL_act_peak'].max():+.1f}, opuesto={cdf['dL_opp_peak'].max():+.1f})"
)

if SAVE_FIGS:
    fig.savefig(FIG_DIR / "04_redox_channels_and_contact.png", dpi=200, bbox_inches="tight")
if SHOW_FIGS:
    plt.show()
