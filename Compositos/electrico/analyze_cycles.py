# %% 1. Carga, Sincronización y Detección de Ciclos (Rampa DC Bipolar Larga)
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter

# %matplotlib qt  # Descomentar en Spyder / Jupyter para ventanas interactivas

NPZ = Path("Archivos/271126/2026-11-27 15-03-35.npz")
CSV_EL = Path("Archivos/271126/PSS buena 2W rampa dc medicion_20261127_150244.csv")

# --- Parámetros Generales ---
SAVE_FIGS = True
FIG_DIR = NPZ.parent / f"{NPZ.stem}_figs"
if SAVE_FIGS:
    FIG_DIR.mkdir(parents=True, exist_ok=True)

t_base = 2.0            # Ventana inicial [0, t_base] (s) para referencia Δa*, Δb*
AUTO_SYNC = True        # Auto-ajusta desfase reloj eléctrico -> video usando dM_b/dt vs I(t)
t_el_offset = 0.0       # Desfase manual (s) usado si AUTO_SYNC = False
i_min_R_uA = 0.5        # Umbral |I| (µA) para evitar divergencia/R<0 al cruzar I=0
zoom_window_s = (0, 180)  # Ventana de zoom (s) para ver ciclos individuales en detalle

trapz = np.trapezoid if hasattr(np, "trapezoid") else np.trapz

# 1. Cargar kymograph óptico (.npz)
data = np.load(NPZ)
kymo_a = data["kymo_a"]
kymo_b = data["kymo_b"]
x_um = data["x_um"]
t_s = data["t_s"]
fps = float(data["fps"])

base_mask = t_s <= (t_s[0] + t_base)
if not np.any(base_mask):
    base_mask[0] = True
da = kymo_a - kymo_a[base_mask].mean(axis=0, keepdims=True)
neg_db = -(kymo_b - kymo_b[base_mask].mean(axis=0, keepdims=True))
M_a = trapz(da, x_um, axis=1)
M_b = trapz(neg_db, x_um, axis=1)

# 2. Cargar solo columnas necesarias del CSV eléctrico (eficiente para archivos >150 MB)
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

# 3. Auto-sincronización de relojes (Ley de Faraday: dM_b/dt ∝ ±I(t))
dMb_dt = np.gradient(gaussian_filter(M_b, sigma=max(1.0, 0.5 * fps)), t_s)
if AUTO_SYNC:
    offs = np.arange(-120.0, 120.0, 0.5)
    corrs = []
    for off in offs:
        I_interp = np.interp(t_s, t_el_raw + off, I_uA, left=np.nan, right=np.nan)
        m = np.isfinite(I_interp)
        corrs.append(np.corrcoef(dMb_dt[m], I_interp[m])[0, 1] if m.sum() > 20 else 0.0)
    best_i = int(np.argmax(np.abs(corrs)))
    t_el_offset = float(offs[best_i])
    sync_r = float(corrs[best_i])
    print(f"Auto-sync: t_el_offset = {t_el_offset:+.1f} s (corr dM_b/dt vs I = {sync_r:+.3f})")

t_el = t_el_raw + t_el_offset

# 4. Detección exacta de ciclos triangulares por puntos de giro (+I_max y -I_max)
dI = np.diff(I_uA)
pos_peaks = np.where((dI[:-1] > 0) & (dI[1:] < 0))[0] + 1
neg_troughs = np.where((dI[:-1] < 0) & (dI[1:] > 0))[0] + 1
# Inicios de ciclo: cruces ascendentes por I = 0
up_cross = np.where((I_uA[:-1] <= 0) & (I_uA[1:] > 0))[0] + 1
if I_uA[0] >= 0 and (len(up_cross) == 0 or up_cross[0] > 5):
    up_cross = np.insert(up_cross, 0, 0)

# Resumen limpio: 1 punto representativo por ciclo completo (sin divergencias en I=0)
cyc_rows = []
for k in range(len(up_cross)):
    i0 = up_cross[k]
    i1 = up_cross[k + 1] if k + 1 < len(up_cross) else len(t_el)
    if (i1 - i0) < 10:
        continue
    Ik, Vk, Rk, tk = I_uA[i0:i1], V_V[i0:i1], R_MOhm[i0:i1], t_el[i0:i1]
    ip = int(np.argmax(Ik))
    im = int(np.argmin(Ik))
    if Ik[ip] < i_min_R_uA or Ik[im] > -i_min_R_uA:
        continue

    # Voltaje de polarización en I ≈ 0 (rama bajando vs subiendo) y área de histéresis ∮V dI
    near0 = np.abs(Ik) <= max(0.06, 0.03 * Ik[ip])
    v_oc_span = float(np.nanmax(Vk[near0]) - np.nanmin(Vk[near0])) if np.any(near0) else np.nan
    loop_area_uW = float(abs(trapz(Vk, Ik)))  # V * µA = µW

    # Métricas ópticas dentro del ciclo [tk[0], tk[-1]]
    m_opt = (t_s >= tk[0]) & (t_s <= tk[-1])
    if np.any(m_opt):
        ma_min, ma_mean, ma_max = float(M_a[m_opt].min()), float(M_a[m_opt].mean()), float(M_a[m_opt].max())
        mb_min, mb_mean, mb_max = float(M_b[m_opt].min()), float(M_b[m_opt].mean()), float(M_b[m_opt].max())
    else:
        ma_min = ma_mean = ma_max = mb_min = mb_mean = mb_max = np.nan

    cyc_rows.append({
        "ciclo": len(cyc_rows) + 1, "i0": i0, "i1": i1,
        "t_mid_s": 0.5 * (tk[0] + tk[-1]), "dur_s": tk[-1] - tk[0],
        "R_pos": float(Rk[ip]), "R_neg": float(Rk[im]),
        "V_pos": float(Vk[ip]), "V_neg": float(Vk[im]),
        "V_oc_span": v_oc_span, "area_uW": loop_area_uW,
        "Ma_min": ma_min, "Ma_mean": ma_mean, "Ma_max": ma_max,
        "Mb_min": mb_min, "Mb_mean": mb_mean, "Mb_max": mb_max,
    })

cyc = pd.DataFrame(cyc_rows)
print(
    f"Ciclos completos detectados: {len(cyc)} | duración mediana = {cyc['dur_s'].median():.1f} s "
    f"(rango {cyc['dur_s'].min():.1f}–{cyc['dur_s'].max():.1f} s) | "
    f"R(+I_max) = [{cyc['R_pos'].min():.2f}, {cyc['R_pos'].max():.2f}] MΩ, "
    f"R(-I_max) = [{cyc['R_neg'].min():.2f}, {cyc['R_neg'].max():.2f}] MΩ"
)


# %% 2. Figura 1 — Evolución Macroscópica (1 punto/ciclo: Resistencia, Histéresis y Óptica)
t_min_c = cyc["t_mid_s"] / 60.0

fig, axes = plt.subplots(3, 1, figsize=(13, 9.5), sharex=True)

# 1. Resistencia en los picos de corriente (+I_max y -I_max) — sin artefactos de I=0
axes[0].plot(t_min_c, cyc["R_pos"], "o-", ms=3.5, lw=1.6, color="crimson",
             label=rf"$R(+I_{{\max}})$ (+{I_uA.max():.1f} µA)")
axes[0].plot(t_min_c, cyc["R_neg"], "s-", ms=3.5, lw=1.6, color="royalblue",
             label=rf"$R(-I_{{\max}})$ ({I_uA.min():.1f} µA)")
ax_rat = axes[0].twinx()
ax_rat.plot(t_min_c, cyc["R_pos"] / cyc["R_neg"], ":", lw=1.3, color="gray", alpha=0.8,
            label=r"Asimetría $R_+ / R_-$")
ax_rat.axhline(1.0, color="gray", ls="--", lw=0.7, alpha=0.5)
ax_rat.set_ylabel(r"Razón $R_+ / R_-$", color="gray")
axes[0].set(ylabel="Resistencia R (MΩ)", title="1. Evolución de resistencia por ciclo (en picos de corriente, sin divergencias en I=0)")
l1, lb1 = axes[0].get_legend_handles_labels()
l2, lb2 = ax_rat.get_legend_handles_labels()
axes[0].legend(l1 + l2, lb1 + lb2, loc="upper right", fontsize=8.5)
axes[0].grid(True, alpha=0.3)

# 2. Histéresis eléctrica por ciclo (apertura en I=0 y área del lazo I-V)
ax_h = axes[1]
ax_ar = ax_h.twinx()
l1 = ax_h.plot(t_min_c, cyc["V_oc_span"], "o-", ms=3, lw=1.5, color="darkorange", label=r"Apertura $\Delta V(I=0)$ (V)")
l2 = ax_ar.plot(t_min_c, cyc["area_uW"], "s--", ms=2.8, lw=1.4, color="teal", alpha=0.85, label=r"Área lazo $\oint V\,dI$ (µW)")
ax_h.set(ylabel=r"$\Delta V(I=0)$ (V)", title="2. Histéresis eléctrica y polarización interna por ciclo")
ax_ar.set_ylabel(r"Área I-V (µW)", color="teal")
ax_h.legend(l1 + l2, [l.get_label() for l in l1 + l2], loc="upper right", fontsize=8.5)
ax_h.grid(True, alpha=0.3)

# 3. Envolvente óptica por ciclo (media + banda mín/máx sin ruido de alta frecuencia)
ax_o = axes[2]
ax_ob = ax_o.twinx()
ax_o.fill_between(t_min_c, cyc["Ma_min"], cyc["Ma_max"], color="purple", alpha=0.18)
l1 = ax_o.plot(t_min_c, cyc["Ma_mean"], "o-", ms=3, lw=1.6, color="purple", label=r"$M_a$ medio ± rango ($\Delta a^*$)")
ax_ob.fill_between(t_min_c, cyc["Mb_min"], cyc["Mb_max"], color="royalblue", alpha=0.15)
l2 = ax_ob.plot(t_min_c, cyc["Mb_mean"], "s-", ms=3, lw=1.5, color="royalblue", label=r"$M_b$ medio ± rango ($-\Delta b^*$)")
ax_o.set(xlabel="Tiempo transcurrido (min)", ylabel=r"$M_a$ ($a^*\cdot\mu\mathrm{m}$)",
         title="3. Envolvente óptica por ciclo (línea = media, banda = amplitud de oscilación)")
ax_ob.set_ylabel(r"$M_b$ ($b^*\cdot\mu\mathrm{m}$)", color="royalblue")
ax_o.legend(l1 + l2, [l.get_label() for l in l1 + l2], loc="upper right", fontsize=8.5)
ax_o.grid(True, alpha=0.3)

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "01_evolucion_resistencia_y_optica.png", dpi=200, bbox_inches="tight")
# plt.show()


# %% 3. Figura 2 — Kimogramas Completos (1 hora) + Zoom de Ciclos Individuales
fig, axes = plt.subplots(2, 2, figsize=(15, 7.5), gridspec_kw={"width_ratios": [2.2, 1.0]})

z0, z1 = zoom_window_s
zm = (t_s >= z0) & (t_s <= z1)
vmax_a = np.percentile(np.abs(da), 99)
vmax_b = np.percentile(np.abs(neg_db), 99)

im0 = axes[0, 0].imshow(da.T, aspect="auto", origin="lower", cmap="RdBu_r", vmin=-vmax_a, vmax=vmax_a,
                        extent=[t_s[0] / 60.0, t_s[-1] / 60.0, x_um[0], x_um[-1]])
axes[0, 0].set(ylabel="Posición x (µm)", title=r"$\Delta a^*(x, t)$ — Corrida completa")
fig.colorbar(im0, ax=axes[0, 0], label=r"$\Delta a^*$")

im0z = axes[0, 1].imshow(da[zm].T, aspect="auto", origin="lower", cmap="RdBu_r", vmin=-vmax_a, vmax=vmax_a,
                         extent=[t_s[zm][0], t_s[zm][-1], x_um[0], x_um[-1]])
axes[0, 1].set(title=rf"Zoom $\Delta a^*$ ({z0}–{z1} s)")

im1 = axes[1, 0].imshow(neg_db.T, aspect="auto", origin="lower", cmap="RdBu_r", vmin=-vmax_b, vmax=vmax_b,
                        extent=[t_s[0] / 60.0, t_s[-1] / 60.0, x_um[0], x_um[-1]])
axes[1, 0].set(xlabel="Tiempo (min)", ylabel="Posición x (µm)", title=r"$-\Delta b^*(x, t)$ — Corrida completa")
fig.colorbar(im1, ax=axes[1, 0], label=r"$-\Delta b^*$")

im1z = axes[1, 1].imshow(neg_db[zm].T, aspect="auto", origin="lower", cmap="RdBu_r", vmin=-vmax_b, vmax=vmax_b,
                         extent=[t_s[zm][0], t_s[zm][-1], x_um[0], x_um[-1]])
axes[1, 1].set(xlabel="Tiempo (s)", title=rf"Zoom $-\Delta b^*$ ({z0}–{z1} s)")

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "02_kimogramas_completos.png", dpi=200, bbox_inches="tight")
# plt.show()


# %% 4. Figura 3 — Lazos I-V y R(I) Seleccionados + Acople Instantáneo dM_b/dt vs I(t)
n_show = 7
sel_rows = np.linspace(0, len(cyc) - 1, min(n_show, len(cyc)), dtype=int)
cols_sel = plt.cm.viridis(np.linspace(0.05, 0.95, len(sel_rows)))

fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))

for idx_r, col in zip(sel_rows, cols_sel):
    row = cyc.iloc[idx_r]
    i0, i1 = int(row["i0"]), int(row["i1"])
    Ik, Vk, Rk = I_uA[i0:i1], V_V[i0:i1], R_MOhm[i0:i1]
    lbl = f"C{int(row['ciclo'])} ({row['t_mid_s']/60:.0f} min)"
    axes[0].plot(Ik, Vk, color=col, lw=1.6, label=lbl)

    # En R(I), ocultar |I| < i_min_R_uA para evitar divergencia/R<0 cerca de I=0
    R_clean = np.where(np.abs(Ik) >= i_min_R_uA, Rk, np.nan)
    axes[1].plot(Ik, R_clean, color=col, lw=1.5, label=lbl)

axes[0].set(xlabel="Corriente I (µA)", ylabel="Voltaje V (V)", title="1. Evolución de lazos I-V")
axes[0].legend(fontsize=7.5, loc="upper left")
axes[0].grid(True, alpha=0.3)

axes[1].set(xlabel="Corriente I (µA)", ylabel="Resistencia R (MΩ)",
            title=rf"2. $R(I)$ por ciclo ($|I| \geq {i_min_R_uA}$ µA)")
axes[1].set_ylim(bottom=0)
axes[1].grid(True, alpha=0.3)

# Panel 3: Zoom de acople instantáneo Faraday dM_b/dt vs I(t)
ax_f = axes[2]
ax_fi = ax_f.twinx()
el_z = (t_el >= z0) & (t_el <= z1)
l1 = ax_f.plot(t_s[zm], dMb_dt[zm], color="royalblue", lw=1.5, label=r"$dM_b/dt$ ($b^*\cdot\mu\mathrm{m/s}$)")
l2 = ax_fi.plot(t_el[el_z], I_uA[el_z], color="crimson", lw=1.3, ls="--", alpha=0.85, label="I(t) (µA)")
ax_f.axhline(0, color="gray", ls=":", lw=0.8)
ax_f.set(xlabel="Tiempo (s)", ylabel=r"$dM_b/dt$ ($b^*\cdot\mu\mathrm{m/s}$)",
         title=f"3. Acople instantáneo (offset={t_el_offset:+.1f} s)")
ax_fi.set_ylabel("Corriente I (µA)", color="crimson")
ax_f.legend(l1 + l2, [l.get_label() for l in l1 + l2], loc="upper right", fontsize=8)
ax_f.grid(True, alpha=0.3)

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "03_ciclos_IV_y_acople.png", dpi=200, bbox_inches="tight")
# plt.show()


# %% 5. Figura 4 — Plano de Color (a*, b*) y Correlación Resistencia vs. Estado Óptico
# Auto-detecta el contacto más activo (izquierdo vs derecho)
L_strip = x_um[-1] - x_um[0]
z_left = x_um <= (x_um[0] + 0.25 * L_strip)
z_mid = (x_um >= x_um[0] + 0.375 * L_strip) & (x_um <= x_um[0] + 0.625 * L_strip)
z_right = x_um >= (x_um[0] + 0.75 * L_strip)
active_mask, active_name = (
    (z_right, "Contacto activo (derecho)")
    if da[:, z_right].std() >= da[:, z_left].std()
    else (z_left, "Contacto activo (izquierdo)")
)

ab_step = max(1, len(t_s) // 1800)
fig, axes = plt.subplots(1, 3, figsize=(16, 4.6), constrained_layout=True)

for ax, zmask, title in [
    (axes[0], active_mask, f"1. Plano (a*, b*) — {active_name}"),
    (axes[1], z_mid, "2. Plano (a*, b*) — Centro"),
]:
    a_z = gaussian_filter(kymo_a[:, zmask].mean(axis=1), sigma=max(1.0, 2.0 * fps))
    b_z = gaussian_filter(kymo_b[:, zmask].mean(axis=1), sigma=max(1.0, 2.0 * fps))
    ax.plot(a_z[::ab_step], b_z[::ab_step], color="gray", lw=0.6, alpha=0.35)
    sc = ax.scatter(a_z[::ab_step], b_z[::ab_step], c=t_s[::ab_step] / 60.0, cmap="viridis", s=10, zorder=3)
    ax.scatter([a_z[0], a_z[-1]], [b_z[0], b_z[-1]], c=["green", "red"], edgecolor="white", s=45, zorder=5)
    ax.set(xlabel="a* (verde ↔ magenta)", ylabel="b* (azul ↔ amarillo)", title=title)
    ax.grid(True, alpha=0.3)

sc3 = axes[2].scatter(cyc["Mb_mean"], cyc["R_pos"], c=t_min_c, cmap="viridis", s=26, marker="o", label=r"$R(+I_{\max})$")
axes[2].scatter(cyc["Mb_mean"], cyc["R_neg"], c=t_min_c, cmap="viridis", s=26, marker="^", alpha=0.7, label=r"$R(-I_{\max})$")
axes[2].set(xlabel=r"$M_b$ medio del ciclo ($b^*\cdot\mu\mathrm{m}$)", ylabel="Resistencia R (MΩ)",
            title="3. Resistencia pico vs. estado óptico por ciclo")
axes[2].legend(fontsize=8)
axes[2].grid(True, alpha=0.3)
fig.colorbar(sc3, ax=axes.ravel().tolist(), shrink=0.85, label="Tiempo (min)")

if SAVE_FIGS:
    fig.savefig(FIG_DIR / "04_plano_ab_y_correlacion_R.png", dpi=200, bbox_inches="tight")
# plt.show()
