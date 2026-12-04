# %% 1. Load .npz & Core Fields: Δa*, ∂(Δa*)/∂t, and M(t)
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter
from scipy.optimize import curve_fit
from scipy.special import erf

#%matplotlib qt  

BASE_DIR = (
    Path(__file__).resolve().parent
    if "__file__" in globals()
    else next(
        (
            d
            for p in (Path.cwd().resolve(), *Path.cwd().resolve().parents)
            for d in (p, p / "Compositos" / "electrico")
            if (d / "analyze_front.py").is_file()
        ),
        Path.cwd().resolve(),
    )
)

NPZ = BASE_DIR / "Archivos/171126/-3uAx60s relajacion 2.npz"
SAVE_FIGS = True
FIG_DIR = NPZ.parent / f"{NPZ.stem}_figs"
if SAVE_FIGS:
    FIG_DIR.mkdir(parents=True, exist_ok=True)

# --- Core Physics Settings ---
t_on = 0.0           # Video time (s) to start at; frames before t_on are discarded (e.g., 24.0)
t_off = 59.0         # Pulse cutoff in raw video time (s) (e.g., 60.0 -> 36.0s after t_on=24.0)
t_base = 0.2         # Baseline window [0, t_base] (s) after t_on averaged for a*(x, 0)
FLIP_X = True       # True for inverted polarity (right-to-left front): mirrors x so anode is always at x=0
x_int_min = 0.0      # Spatial integration window start for M(t) (µm)
x_int_max = np.inf   # Spatial integration window end for M(t) (µm)
sigma_x_um = 5.0     # Spatial Gaussian smoothing for ∂(Δa*)/∂t (µm)
sigma_t_s = 1.0      # Temporal Gaussian smoothing for ∂(Δa*)/∂t (s)

trapz = np.trapezoid if hasattr(np, "trapezoid") else np.trapz

data = np.load(NPZ)
kymo_L = data["kymo_L"]
kymo_a = data["kymo_a"]
kymo_b = data["kymo_b"]
x_um = data["x_um"]
t_s = data["t_s"]
fps = float(data["fps"])
dx_um = float(x_um[1] - x_um[0])

# Discard frames before t_on while keeping real video timestamps
if t_on > t_s[0]:
    keep = t_s >= t_on
    kymo_L, kymo_a, kymo_b = kymo_L[keep], kymo_a[keep], kymo_b[keep]
    t_s = t_s[keep]
if FLIP_X:
    kymo_L, kymo_a, kymo_b = kymo_L[:, ::-1], kymo_a[:, ::-1], kymo_b[:, ::-1]

# Background-subtracted color changes Δa*(x, t), Δb*(x, t)
base_mask = t_s <= (t_s[0] + t_base)
if not np.any(base_mask):
    base_mask[0] = True
da = kymo_a - kymo_a[base_mask].mean(axis=0, keepdims=True)
db = kymo_b - kymo_b[base_mask].mean(axis=0, keepdims=True)

# Spatially integrated optical conversion M(t) = ∫ Δa*(x, t) dx
x_int_mask = (x_um >= x_int_min) & (x_um <= x_int_max)
M_t = trapz(da[:, x_int_mask], x_um[x_int_mask], axis=1)

# Time-derivative map ∂(Δa*)/∂t (Keene et al. current-convergence map)
da_smooth = gaussian_filter(da, sigma=(sigma_t_s * fps, sigma_x_um / dx_um))
dda_dt = np.gradient(da_smooth, t_s, axis=0)

# --- 3-Panel Overview ---
fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))

vmax_da = np.percentile(np.abs(da), 99)
im0 = axes[0].imshow(
    da, aspect="auto", origin="lower", cmap="RdBu_r",
    vmin=-vmax_da, vmax=vmax_da,
    extent=[x_um[0], x_um[-1], t_s[0], t_s[-1]],
)
axes[0].axhline(t_off, color="black", ls="--", lw=1)
axes[0].set(xlabel="x (µm)", ylabel="Tiempo (s)", title=r"$\Delta a^*(x, t)$")
if FLIP_X:
    axes[0].invert_xaxis()
fig.colorbar(im0, ax=axes[0], label=r"$\Delta a^*$")

vmax_dt = np.percentile(np.abs(dda_dt), 99.5)
im1 = axes[1].imshow(
    dda_dt, aspect="auto", origin="lower", cmap="RdBu_r",
    vmin=-vmax_dt, vmax=vmax_dt,
    extent=[x_um[0], x_um[-1], t_s[0], t_s[-1]],
)
axes[1].axhline(t_off, color="black", ls="--", lw=1)
axes[1].set(xlabel="x (µm)", ylabel="Tiempo (s)", title=r"$\partial(\Delta a^*)/\partial t$")
if FLIP_X:
    axes[1].invert_xaxis()
fig.colorbar(im1, ax=axes[1], label=r"$\partial(\Delta a^*)/\partial t$ ($\mathrm{s}^{-1}$)")

axes[2].plot(t_s, M_t, color="crimson", lw=1.6)
axes[2].axvline(t_off, color="black", ls="--", lw=1, label=f"t_off = {t_off} s")
axes[2].set(xlabel="Tiempo (s)", ylabel=r"$M(t) = \int \Delta a^*\,dx$ ($a^*\cdot\mu\mathrm{m}$)", title="Conversión óptica total M(t)")
axes[2].legend()
axes[2].grid(True, alpha=0.3)

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "01_kymo_derivative_M.png", dpi=200, bbox_inches="tight")
#plt.show()


# %% 2. 2D Difference Frames Δa*(x, y, t) (RQ1 & RQ2 Geometry Check)
snap_t = data["snap_t_s"]
snap_a = data["snap_a"]
if t_on > 0:
    snap_keep = snap_t >= t_on
    snap_t = snap_t[snap_keep]
    snap_a = snap_a[snap_keep]
if FLIP_X and snap_a.ndim == 3:
    snap_a = snap_a[:, :, ::-1]

if len(snap_t) > 1:
    diff_2d = snap_a[1:] - snap_a[0]
    n_snaps = len(diff_2d)
    ncols = min(5, n_snaps)
    nrows = int(np.ceil(n_snaps / ncols))
    vmax_2d = np.percentile(np.abs(diff_2d), 99)

    fig, axes = plt.subplots(nrows, ncols, figsize=(3.2 * ncols, 2.4 * nrows), squeeze=False, constrained_layout=True)
    for idx, ax in enumerate(axes.flat):
        if idx < n_snaps:
            im = ax.imshow(
                diff_2d[idx], cmap="RdBu_r", vmin=-vmax_2d, vmax=vmax_2d,
                extent=[x_um[0], x_um[-1], 0, diff_2d.shape[1] * dx_um],
            )
            ax.set_title(f"t = {snap_t[idx + 1]:.1f} s", fontsize=9)
            ax.set_xlabel("x (µm)", fontsize=8)
            if FLIP_X:
                ax.invert_xaxis()
        else:
            ax.axis("off")
    fig.suptitle(r"Cuadros de diferencia 2D $\Delta a^*(x, y, t)$ vs. $t_0$")
    fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.8, label=r"$\Delta a^*$")
    if SAVE_FIGS:
        fig.savefig(FIG_DIR / "02_2d_snapshots.png", dpi=200, bbox_inches="tight")
    #plt.show()


# %% 3. RQ1 — Active-Pulse erf Front Tracking & Faradaic Efficiency
t_pulse_min = t_s[0] # Start at first kept frame (real video time >= t_on)
t_pulse_max = t_off  # End of active pulse (real video time)
n_samples = 150      # Evenly spaced frames to fit across the pulse
x_fit_min = 40.0     # Spatial crop start for +Δa* (µm)
x_fit_min_b = 10.0   # Spatial crop start for -Δb* (µm, closer to anode edge)
x_fit_max = x_um[-1] # Spatial crop end (µm)
min_amp = 0.15       # Minimum normalized step height (0..1) for +Δa*
min_amp_b = 0.08     # Lower threshold for early -Δb* onset near t=0
w_max = 60.0         # Physical upper cap on front half-width w (µm)
anode_patch = (60.0, 160.0)  # Fixed patch (µm) for decoupled s_left(t)


def erf_front(x, amp, xf, w):
    """3-parameter erf front on normalized signal (floor fixed at 0)."""
    return 0.5 * amp * (1.0 - erf((x - xf) / (np.sqrt(2.0) * w)))


x_mask = (x_um >= x_fit_min) & (x_um <= x_fit_max)
x_sub = x_um[x_mask]
pulse_idx = np.where((t_s >= t_pulse_min) & (t_s <= t_pulse_max))[0]
sample_idx = pulse_idx[np.linspace(0, len(pulse_idx) - 1, min(n_samples, len(pulse_idx)), dtype=int)]
t_fit = t_s[sample_idx]
pulse_window = (t_s >= t_s[0]) & (t_s <= t_off)
snap_slots = set(np.linspace(0, len(sample_idx) - 1, 6, dtype=int))
dof_erf = len(x_sub) - 3


def track_erf_channel(kymo_ch, x_min_ch=x_fit_min, min_amp_ch=min_amp):
    """Normalize kymo_ch by its pulse-window peak (p98) and fit 3-param zero-floor erf."""
    xm = (x_um >= x_min_ch) & (x_um <= x_fit_max)
    xs = x_um[xm]
    dof_c = len(xs) - 3
    sig_ch = float(np.std(kymo_ch[base_mask])) if base_mask.sum() > 1 else float(np.std(np.diff(kymo_ch, axis=0)) / np.sqrt(2.0))
    # Use pulse-window p98 (not t_off) so transient peaks like -Δb* (blue -> purple) normalize cleanly
    sat_p = np.percentile(kymo_ch[pulse_window], 98, axis=0) if np.any(pulse_window) else np.max(kymo_ch, axis=0)
    denom_ch = np.clip(sat_p, 5.0, None)
    norm_ch = kymo_ch / denom_ch
    sig_sub_ch = (sig_ch / denom_ch)[xm]

    xf_c = np.full(len(sample_idx), np.nan)
    w_c = np.full(len(sample_idx), np.nan)
    amp_c = np.full(len(sample_idx), np.nan)
    c2r_c = np.full(len(sample_idx), np.nan)
    snaps_c = {}
    lo = [0.0, xs[0],  2.0]
    hi = [1.5, xs[-1], w_max]
    p_curr = [0.2, xs[0] + 20.0, 15.0]

    for k, fi in enumerate(sample_idx):
        prof = norm_ch[fi, xm]
        try:
            popt, _ = curve_fit(
                erf_front, xs, prof, p0=p_curr, sigma=sig_sub_ch,
                absolute_sigma=True, bounds=(lo, hi), maxfev=4000,
            )
            pred = erf_front(xs, *popt)
            chi2r = float(np.sum(((prof - pred) / sig_sub_ch) ** 2)) / dof_c
            if popt[0] >= min_amp_ch:
                amp_c[k], xf_c[k], w_c[k] = popt
                c2r_c[k] = chi2r
                p_curr = popt
                if k in snap_slots:
                    snaps_c[k] = (t_s[fi], prof, pred, popt, chi2r)
        except RuntimeError:
            pass
    return amp_c, xf_c, w_c, c2r_c, snaps_c


# Track +Δa* (blue -> purple oxidation) and -Δb* (green -> blue deprotonation)
amp_f, xf, w_f, chi2r_f, snapshots = track_erf_channel(da, x_fit_min, min_amp)
neg_db = -db
amp_b, xf_b, w_b, chi2r_b, snapshots_b = track_erf_channel(neg_db, x_fit_min_b, min_amp_b)

# Decoupled oxidation depth on a fixed anode-side patch (raw Δa* units)
ref_mask = (x_um >= anode_patch[0]) & (x_um <= anode_patch[1])
s_left_fixed = np.median(da[:, ref_mask], axis=1)
right_edge = da[sample_idx][:, x_mask][:, -15:].mean(axis=1)

print(f"Normalized erf (+Δa*, w<={w_max:.0f} µm, dof={dof_erf}): median χ²_r = {np.nanmedian(chi2r_f):.2f}")
if np.any(np.isfinite(xf)):
    print(f"  xf(+Δa*): [{np.nanmin(xf):.1f} -> {np.nanmax(xf):.1f}] µm | first t={t_fit[np.isfinite(xf)][0]:.2f} s | w: [{np.nanmin(w_f):.1f}, {np.nanmax(w_f):.1f}] µm")
print(f"Normalized erf (-Δb*, w<={w_max:.0f} µm, dof={dof_erf}): median χ²_r = {np.nanmedian(chi2r_b):.2f}")
if np.any(np.isfinite(xf_b)):
    print(f"  xf(-Δb*): [{np.nanmin(xf_b):.1f} -> {np.nanmax(xf_b):.1f}] µm | first t={t_fit[np.isfinite(xf_b)][0]:.2f} s | w: [{np.nanmin(w_b):.1f}, {np.nanmax(w_b):.1f}] µm")
dx_lead = xf_b - xf
if np.any(np.isfinite(dx_lead)):
    print(f"  Lead distance Δx = xf(-Δb*) - xf(+Δa*): median = {np.nanmedian(dx_lead):.1f} µm, range = [{np.nanmin(dx_lead):.1f}, {np.nanmax(dx_lead):.1f}] µm")
for _, (ts_v, _, _, popt_s, c2r_s) in snapshots.items():
    print(f"  t={ts_v:5.1f}s (+Δa*): amp={popt_s[0]:.3f}, xf={popt_s[1]:5.1f} µm, w={popt_s[2]:4.1f} µm, χ²_r={c2r_s:6.1f}")

# --- 4-Panel RQ1 Diagnostic ---
fig, axes = plt.subplots(2, 2, figsize=(12, 8))

colors = plt.cm.viridis(np.linspace(0.1, 0.95, max(len(snapshots), 1)))
for c, (_, (ts_v, prof, pred, _, c2r)) in zip(colors, snapshots.items()):
    axes[0, 0].plot(x_sub, prof, ".", ms=2, alpha=0.35, color=c)
    axes[0, 0].plot(x_sub, pred, "-", lw=1.8, color=c, label=rf"t={ts_v:.1f}s ($\chi^2_r$={c2r:.1f})")
axes[0, 0].set(xlabel="x (µm)", ylabel=r"$\Delta a^* / \Delta a^*_{\mathrm{sat}}$ normalizado", title="1. Perfiles espaciales normalizados y ajustes erf")
if FLIP_X:
    axes[0, 0].invert_xaxis()
axes[0, 0].legend(fontsize=8)
axes[0, 0].grid(True, alpha=0.3)

ax_x = axes[0, 1]
ax_w2 = ax_x.twinx()
l1 = ax_x.plot(t_fit, xf, "o-", ms=3, color="black", label=r"$x_f(+\Delta a^*)$ (µm)")
l1b = ax_x.plot(t_fit, xf_b, "^-", ms=2.5, color="royalblue", alpha=0.85, label=r"$x_f(-\Delta b^*)$ (µm)")
l2 = ax_w2.plot(t_fit, w_f**2, "s--", ms=2.5, color="darkorange", alpha=0.75, label=r"$w_a^2(t)$ (µm²)")
ax_x.set(xlabel="Tiempo (s)", ylabel=r"Centro del frente $x_f$ (µm)", title=r"2. Posición de frentes ($+\Delta a^*$ vs $-\Delta b^*$) y $w^2$")
ax_w2.set_ylabel(r"$w^2$ (µm²)", color="darkorange")
ax_x.legend(l1 + l1b + l2, [l.get_label() for l in l1 + l1b + l2], loc="upper left", fontsize=8)
ax_x.grid(True, alpha=0.3)

ax_p = axes[1, 0]
ax_amp = ax_p.twinx()
l1 = ax_p.plot(t_s[pulse_idx], s_left_fixed[pulse_idx], color="purple", lw=1.8, label=rf"Zona fija {anode_patch[0]:.0f}–{anode_patch[1]:.0f} µm ($\Delta a^*$)")
l2 = ax_p.plot(t_fit, right_edge, "--", lw=1.2, color="green", alpha=0.8, label=r"Borde derecho ($\Delta a^*$)")
l3 = ax_amp.plot(t_fit, amp_f, "o", ms=2.5, color="teal", alpha=0.75, label=r"Amplitud erf normalizada ($\theta$)")
ax_p.set(xlabel="Tiempo (s)", ylabel=r"$\Delta a^*$", title="3. Evolución de mesetas (desacoplada)")
ax_amp.set_ylabel(r"Fracción convertida $\theta$", color="teal")
ax_p.legend(l1 + l2 + l3, [l.get_label() for l in l1 + l2 + l3], loc="lower right", fontsize=8)
ax_p.grid(True, alpha=0.3)

t_p = t_s[pulse_idx]
M_p = M_t[pulse_idx]
dM_dt = np.gradient(gaussian_filter(M_p, sigma=sigma_t_s * fps), t_p)
ax_m = axes[1, 1]
ax_dm = ax_m.twinx()
l1 = ax_m.plot(t_p, M_p, color="crimson", lw=1.8, label=r"$M(t) = \int \Delta a^*\,dx$")
l2 = ax_dm.plot(t_p, dM_dt, color="navy", ls="--", lw=1.3, alpha=0.8, label=r"$dM/dt$ (tasa faradaica)")
ax_m.set(xlabel="Tiempo (s)", ylabel=r"$M(t)$ ($a^*\cdot\mu\mathrm{m}$)", title="4. Integral faradaica y tasa de conversión")
ax_dm.set_ylabel(r"$dM/dt$ ($a^*\cdot\mu\mathrm{m/s}$)", color="navy")
ax_m.legend(l1 + l2, [l.get_label() for l in l1 + l2], loc="upper left", fontsize=8)
ax_m.grid(True, alpha=0.3)

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "03_rq1_erf_faradaic.png", dpi=200, bbox_inches="tight")
#plt.show()


# %% 4. RQ2 — Relaxation Mode Audit (t >= t_off)
probe_x_um = [100.0, 250.0, 400.0]  # Fixed spatial positions to compare (µm)
probe_half_w = 10.0                 # Spatial averaging half-width (±µm)

rel_mask = t_s >= t_off
t_rel = t_s[rel_mask] - t_off
da_rel = da[rel_mask]
M_rel = M_t[rel_mask]
M_norm = M_rel / M_rel[0] if M_rel[0] != 0 else M_rel


def exp_decay(t, tau):
    return np.exp(-t / tau)


def stretched_exp(t, tau, beta):
    return np.exp(-(t / tau) ** beta)


sigma_M = float(np.std(np.diff(M_norm)) / np.sqrt(2.0))
sigma_M_arr = np.full_like(M_norm, sigma_M)

p_exp, cov_exp = curve_fit(
    exp_decay, t_rel, M_norm, p0=[100.0], sigma=sigma_M_arr,
    absolute_sigma=True, bounds=(0.1, 1e5),
)
p_str, cov_str = curve_fit(
    stretched_exp, t_rel, M_norm, p0=[p_exp[0], 0.7], sigma=sigma_M_arr,
    absolute_sigma=True, bounds=([0.1, 0.05], [1e5, 2.0]),
)

pred_exp = exp_decay(t_rel, *p_exp)
pred_str = stretched_exp(t_rel, *p_str)
chi2_exp = float(np.sum(((M_norm - pred_exp) / sigma_M) ** 2))
chi2r_exp = chi2_exp / (len(M_norm) - len(p_exp))
chi2_str = float(np.sum(((M_norm - pred_str) / sigma_M) ** 2))
chi2r_str = chi2_str / (len(M_norm) - len(p_str))

print(f"Relaxation noise σ_M = {sigma_M:.2e} (N = {len(M_norm)})")
print(f"Single exp:    tau = {p_exp[0]:.2f} ± {np.sqrt(cov_exp[0, 0]):.2f} s | χ² = {chi2_exp:.1f}, χ²_r = {chi2r_exp:.2f}")
print(f"Stretched exp: tau = {p_str[0]:.2f} ± {np.sqrt(cov_str[0, 0]):.2f} s, beta = {p_str[1]:.4f} ± {np.sqrt(cov_str[1, 1]):.4f} | χ² = {chi2_str:.1f}, χ²_r = {chi2r_str:.2f}")

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))

for xk in probe_x_um:
    band = np.abs(x_um - xk) <= probe_half_w
    if not np.any(band):
        continue
    trace = da_rel[:, band].mean(axis=1)
    if abs(trace[0]) > 1e-3:
        ax1.plot(t_rel, trace / trace[0], lw=1.6, label=f"x = {xk:.0f} µm (Δa₀={trace[0]:.1f})")
ax1.set(xlabel=r"$t - t_{\mathrm{off}}$ (s)", ylabel=r"$\Delta a^*(x_k, t) / \Delta a^*(x_k, t_{\mathrm{off}})$",
        title="1. Decaimiento en posición fija (Solap.=Bulk | Escalonado=Difusión)")
ax1.legend(fontsize=8)
ax1.grid(True, alpha=0.3)

ax2.plot(t_rel, M_norm, ".", ms=2, color="gray", alpha=0.5, label=r"Datos $M(t)/M(t_{\mathrm{off}})$")
ax2.plot(t_rel, pred_exp, "--", color="navy", lw=1.6, label=rf"Exp ($\tau$={p_exp[0]:.1f}s, $\chi^2_r$={chi2r_exp:.1f})")
ax2.plot(t_rel, pred_str, "-", color="crimson", lw=1.8, label=rf"Estirada ($\tau$={p_str[0]:.1f}s, $\beta$={p_str[1]:.2f}, $\chi^2_r$={chi2r_str:.1f})")
ax2.set(xlabel=r"$t - t_{\mathrm{off}}$ (s)", ylabel=r"$M(t) / M(t_{\mathrm{off}})$",
        title="2. Ajustes de relajación del estado integrado")
ax2.legend(fontsize=8)
ax2.grid(True, alpha=0.3)

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "04_rq2_relaxation.png", dpi=200, bbox_inches="tight")
#plt.show()


# %% 5. RQ4 — Redox Pathway Symmetry in (a*, b*) Space
zones = {
    "Cerca del ánodo":  (x_um >= 80)  & (x_um <= 140),
    "Centro":           (x_um >= 260) & (x_um <= 340),
    "Cerca del cátodo": (x_um >= 460) & (x_um <= 540),
}
pulse_m = t_s <= t_off
relax_m = t_s >= t_off
ab_stride = max(1, int(fps // 2))  # ~2 puntos/s para colorear por tiempo sin saturar

fig, axes = plt.subplots(1, len(zones), figsize=(4.8 * len(zones), 4.2), constrained_layout=True)
sc_ab = None
for ax, (name, zmask) in zip(np.atleast_1d(axes), zones.items()):
    if not np.any(zmask):
        continue
    a_z = gaussian_filter(kymo_a[:, zmask].mean(axis=1), sigma=sigma_t_s * fps)
    b_z = gaussian_filter(kymo_b[:, zmask].mean(axis=1), sigma=sigma_t_s * fps)
    ax.plot(a_z[pulse_m], b_z[pulse_m], color="gray", lw=1.6, label="Pulso")
    ax.plot(a_z[relax_m], b_z[relax_m], color="black", lw=1.1, ls="--", alpha=0.65, label="Relajación")
    sc_ab = ax.scatter(
        a_z[::ab_stride], b_z[::ab_stride], c=t_s[::ab_stride],
        cmap="viridis", vmin=t_s[0], vmax=t_s[-1], s=10, zorder=4,
    )
    ax.scatter([a_z[0], a_z[pulse_m][-1], a_z[-1]], [b_z[0], b_z[pulse_m][-1], b_z[-1]],
               c=["green", "black", "blue"], edgecolor="white", linewidth=0.6, zorder=5, s=40)
    ax.set(xlabel="a* (verde ↔ magenta)", ylabel="b* (azul ↔ amarillo)", title=name)
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

if sc_ab is not None:
    fig.colorbar(sc_ab, ax=np.atleast_1d(axes).ravel().tolist(), shrink=0.85, label="Tiempo (s)")
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "05_rq4_ab_hysteresis.png", dpi=200, bbox_inches="tight")
#plt.show()


# %% 6. RQ3 — Opto-Electrical Coupling: V(t), R(t) vs. xf(t), s_left(t), and M(t)
import pandas as pd

CSV_EL = BASE_DIR / "Archivos/171126/PSS buena 2W inversa 60s 2_bias_0p0mA_pulso_-0p003mA.csv"
t_el_shift = 0.0  # Fine-tune shift (s) of electrical pulse start relative to t_on
r0_pad_um = 250.0 # Circular pad radius (µm) for fixed-r0 fit (set None to fit free r0 only)

df_el = pd.read_csv(CSV_EL)
pulse_el = df_el["I bias (mA)"].isna() & df_el["Rinst 1 (Ohm)"].notna()
t_el_p = df_el.loc[pulse_el, "Tiempo (s)"].to_numpy() if "Tiempo (s)" in df_el.columns else df_el.loc[pulse_el, "Tiempo (min)"].to_numpy() * 60.0
t_el_p = (t_el_p - t_el_p[0]) + t_s[0] + t_el_shift  # Align electrical pulse onto real video clock
V_p = df_el.loc[pulse_el, "Vinst 1 (V)"].to_numpy()
R_p_MOhm = df_el.loc[pulse_el, "Rinst 1 (Ohm)"].to_numpy() * 1e-6  # MΩ

# Keep optical and electrical timestamps in real video time [t_start, t_end]
t_opt = t_s
t_fit_opt = t_fit
t_start = max(t_s[0], t_el_p[0])
t_end = min(t_el_p[-1], t_off)
sigma_R = float(np.std(np.diff(R_p_MOhm)) / np.sqrt(2.0))


def norm01(arr):
    lo_v, hi_v = np.nanmin(arr), np.nanmax(arr)
    return (arr - lo_v) / (hi_v - lo_v) if hi_v > lo_v else np.zeros_like(arr)


def lin_model(u, a, b):
    return a + b * u


def radial_R(xf_val, R0, A, r0):
    return R0 + A * np.log(1.0 + xf_val / r0)


def fit_R_vs(u, R_vals, name):
    m = np.isfinite(u) & np.isfinite(R_vals)
    u_m, R_m = u[m], R_vals[m]
    popt, pcov = curve_fit(lin_model, u_m, R_m, sigma=np.full_like(R_m, sigma_R), absolute_sigma=True)
    pred = lin_model(u_m, *popt)
    chi2 = float(np.sum(((R_m - pred) / sigma_R) ** 2))
    chi2r = chi2 / (len(R_m) - 2)
    print(f"R vs {name:10s}: R0 = {popt[0]:.3f} ± {np.sqrt(pcov[0,0]):.3f} MΩ, "
          f"slope = {popt[1]:.3e} ± {np.sqrt(pcov[1,1]):.3e} | χ² = {chi2:.1f}, χ²_r = {chi2r:.2f}")
    return u_m, R_m, pred, popt, chi2r


# Sample R(t) on the optical timestamps within the shared pulse window [t_start, t_end]
ov_fit = (t_fit_opt >= t_start) & (t_fit_opt <= t_end)
t_ov = t_fit_opt[ov_fit]
R_at_fit = np.interp(t_ov, t_el_p, R_p_MOhm)
xf_ov = xf[ov_fit]
sL_ov = np.interp(t_ov, t_opt, s_left_fixed)
M_ov = np.interp(t_ov, t_opt, M_t)

print(f"Pulse alignment: window = [{t_start:.2f}, {t_end:.2f}] s (t_el_shift={t_el_shift:+.2f} s) | σ_R = {sigma_R:.4f} MΩ")

# 2D radial model for H3a: R(xf) = R0 + A * ln(1 + xf / r0), with ΔR_sq = 2πA
m_xf = np.isfinite(xf_ov) & np.isfinite(R_at_fit)
u_xf, R_xf = xf_ov[m_xf], R_at_fit[m_xf]
sig_xf = np.full_like(R_xf, sigma_R)
p_rad, cov_rad = curve_fit(
    radial_R, u_xf, R_xf, p0=[R_xf[0], 1.0, 100.0],
    sigma=sig_xf, absolute_sigma=True, bounds=([-np.inf, -np.inf, 1.0], [np.inf, np.inf, 1e4]),
)
pred_rad = radial_R(u_xf, *p_rad)
chi2_rad = float(np.sum(((R_xf - pred_rad) / sigma_R) ** 2))
chi2r_rad = chi2_rad / (len(R_xf) - 3)
dR_sq = 2.0 * np.pi * p_rad[1]
dR_sq_err = 2.0 * np.pi * np.sqrt(cov_rad[1, 1])
print(f"R vs x_f (2D free r0): R0 = {p_rad[0]:.3f} ± {np.sqrt(cov_rad[0,0]):.3f} MΩ, "
      f"A = {p_rad[1]:.3f} ± {np.sqrt(cov_rad[1,1]):.3f} MΩ, "
      f"r0 = {p_rad[2]:.1f} ± {np.sqrt(cov_rad[2,2]):.1f} µm, "
      f"ΔR_□ = {dR_sq:.2f} ± {dR_sq_err:.2f} MΩ/□ | χ² = {chi2_rad:.1f}, χ²_r = {chi2r_rad:.2f}")

pred_rad_fix, chi2r_rad_fix = None, None
if r0_pad_um is not None:
    p_fix, cov_fix = curve_fit(
        lambda x_v, R0, A: radial_R(x_v, R0, A, r0_pad_um), u_xf, R_xf,
        p0=[R_xf[0], 1.0], sigma=sig_xf, absolute_sigma=True,
    )
    pred_rad_fix = radial_R(u_xf, p_fix[0], p_fix[1], r0_pad_um)
    chi2_fix = float(np.sum(((R_xf - pred_rad_fix) / sigma_R) ** 2))
    chi2r_rad_fix = chi2_fix / (len(R_xf) - 2)
    print(f"R vs x_f (2D r0={r0_pad_um:.0f}): R0 = {p_fix[0]:.3f} ± {np.sqrt(cov_fix[0,0]):.3f} MΩ, "
          f"A = {p_fix[1]:.3f} ± {np.sqrt(cov_fix[1,1]):.3f} MΩ, "
          f"ΔR_□ = {2*np.pi*p_fix[1]:.2f} ± {2*np.pi*np.sqrt(cov_fix[1,1]):.2f} MΩ/□ | χ² = {chi2_fix:.1f}, χ²_r = {chi2r_rad_fix:.2f}")

# θ(t)-modulated 2D radial model: R(t) = R0 + A * θ(t) * ln(1 + xf(t) / r0)
r0_mod = r0_pad_um if r0_pad_um is not None else p_rad[2]
theta_ov = np.clip(amp_f[ov_fit][m_xf], 0.0, 1.5)
x_theta_log = theta_ov * np.log(1.0 + u_xf / r0_mod)
p_mod, cov_mod = curve_fit(
    lin_model, x_theta_log, R_xf, p0=[R_xf[0], 1.0], sigma=sig_xf, absolute_sigma=True,
)
pred_rad_mod = lin_model(x_theta_log, *p_mod)
chi2_mod = float(np.sum(((R_xf - pred_rad_mod) / sigma_R) ** 2))
chi2r_rad_mod = chi2_mod / (len(R_xf) - 2)
print(f"R vs θ·ln(1+xf/{r0_mod:.0f}): R0 = {p_mod[0]:.3f} ± {np.sqrt(cov_mod[0,0]):.3f} MΩ, "
      f"A = {p_mod[1]:.3f} ± {np.sqrt(cov_mod[1,1]):.3f} MΩ, "
      f"ΔR_□ = {2*np.pi*p_mod[1]:.2f} ± {2*np.pi*np.sqrt(cov_mod[1,1]):.2f} MΩ/□ | χ² = {chi2_mod:.1f}, χ²_r = {chi2r_rad_mod:.2f}")

u_sL, R_sL, pred_sL, _, c2r_sL = fit_R_vs(sL_ov, R_at_fit, "s_left")
u_M,  R_M,  pred_M,  _, c2r_M  = fit_R_vs(M_ov,  R_at_fit, "M(t)")

fig, axes = plt.subplots(2, 2, figsize=(12, 8))

# 1. Shared real-time axis: V(t) & R(t) directly alongside xf(t), s_left(t), M(t)
ax_t = axes[0, 0]
el_win = (t_el_p >= t_start) & (t_el_p <= t_end)
opt_win = (t_opt >= t_start) & (t_opt <= t_end)
xf_valid = np.isfinite(xf_ov)
xf_max = np.nanmax(xf_ov)
ax_t.plot(t_el_p[el_win], norm01(R_p_MOhm[el_win]), color="crimson", lw=2.0,
          label=f"R(t) / V(t) [{R_p_MOhm[el_win].min():.2f}→{R_p_MOhm[el_win].max():.2f} MΩ]")
if np.any(xf_valid):
    first_i = np.where(xf_valid)[0][0]
    ax_t.plot([t_start, t_ov[first_i]], [0.0, xf_ov[first_i] / xf_max], ":", color="black", lw=1.2)
    ax_t.plot(t_ov[xf_valid], xf_ov[xf_valid] / xf_max, "o-", ms=2.2, color="black", lw=1.2, label=r"$x_f(t) / x_{f,\max}$")
ax_t.plot(t_opt[opt_win], norm01(s_left_fixed[opt_win]), color="purple", lw=1.5, ls="--", label=r"$s_{\mathrm{left}}(t)$ (norm)")
ax_t.plot(t_opt[opt_win], norm01(M_t[opt_win]), color="teal", lw=1.5, ls="-.", label=r"$M(t)$ (norm)")
ax_v = ax_t.twinx()
V_abs = np.abs(V_p[el_win])
ax_v.set_ylim(V_abs.min(), V_abs.max())
ax_v.set_ylabel("|V(t)| (V)" if np.nanmedian(V_p[el_win]) < 0 else "V(t) (V)", color="crimson")
ax_t.set(xlabel="Tiempo (s)", ylabel="Señal normalizada (0–1)",
         xlim=(t_start - 0.5, t_end + 0.5), title=f"1. Eje compartido [{t_start:.1f}–{t_end:.1f} s]")
ax_t.legend(loc="lower right", fontsize=8)
ax_t.grid(True, alpha=0.3)

# 2. H3a: R vs x_f (2D radial moving-boundary model)
axes[0, 1].scatter(u_xf, R_xf, c=t_ov[m_xf], cmap="viridis", s=14)
axes[0, 1].plot(u_xf, pred_rad, "k-", lw=1.8,
                label=rf"Radial 2D ($r_0$={p_rad[2]:.0f} µm, ΔR□={dR_sq:.1f} MΩ/□, $\chi^2_r$={chi2r_rad:.1f})")
if pred_rad_fix is not None:
    axes[0, 1].plot(u_xf, pred_rad_fix, "r--", lw=1.4,
                    label=rf"$r_0$ fijo={r0_pad_um:.0f} µm ($\chi^2_r$={chi2r_rad_fix:.1f})")
axes[0, 1].plot(u_xf, pred_rad_mod, "b-.", lw=1.6,
                label=rf"Ponderado $\theta(t)$ (ΔR□={2*np.pi*p_mod[1]:.1f}, $\chi^2_r$={chi2r_rad_mod:.1f})")
axes[0, 1].set(xlabel=r"$x_f$ (µm)", ylabel="R (MΩ)", title=r"2. H3a (Radial 2D): $R(t)$ vs. $x_f(t)$")
axes[0, 1].legend(fontsize=8)
axes[0, 1].grid(True, alpha=0.3)

# 3. H3b: R vs fixed-patch s_left (local oxidation depth)
axes[1, 0].scatter(u_sL, R_sL, c=t_ov, cmap="viridis", s=14)
axes[1, 0].plot(u_sL, pred_sL, "k--", lw=1.6, label=rf"Lineal ($\chi^2_r$={c2r_sL:.1f})")
axes[1, 0].set(xlabel=r"$s_{\mathrm{left}}$ en zona fija ($\Delta a^*$)", ylabel="R (MΩ)", title=r"3. H3b: $R(t)$ vs. $s_{\mathrm{left}}(t)$")
axes[1, 0].legend(fontsize=8)
axes[1, 0].grid(True, alpha=0.3)

# 4. Integrated optical conversion: R vs M(t)
sc = axes[1, 1].scatter(u_M, R_M, c=t_ov, cmap="viridis", s=14)
axes[1, 1].plot(u_M, pred_M, "k--", lw=1.6, label=rf"Lineal ($\chi^2_r$={c2r_M:.1f})")
axes[1, 1].set(xlabel=r"$M(t) = \int \Delta a^*\,dx$ ($a^*\cdot\mu\mathrm{m}$)", ylabel="R (MΩ)", title=r"4. Integrado: $R(t)$ vs. $M(t)$")
axes[1, 1].legend(fontsize=8)
axes[1, 1].grid(True, alpha=0.3)
fig.colorbar(sc, ax=axes[1, 1], label="Tiempo de pulso (s)")

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "06_rq3_opto_electrical.png", dpi=200, bbox_inches="tight")
#plt.show()


# %% 7. Blue-Phase Audit: -Δb* (Deprotonation) vs. +Δa* (Oxidation) & R(t) vs. xf(-Δb*)
xf_b_ov = xf_b[ov_fit]
m_xfb = np.isfinite(xf_b_ov) & np.isfinite(R_at_fit)
u_xfb, R_xfb = xf_b_ov[m_xfb], R_at_fit[m_xfb]
sig_xfb = np.full_like(R_xfb, sigma_R)

r0_b_fix = r0_pad_um if r0_pad_um is not None else 250.0
p_b_fix, cov_b_fix = curve_fit(
    lambda x_v, R0, A: radial_R(x_v, R0, A, r0_b_fix), u_xfb, R_xfb,
    p0=[R_xfb[0], 1.0], sigma=sig_xfb, absolute_sigma=True,
)
pred_b_fix = radial_R(u_xfb, p_b_fix[0], p_b_fix[1], r0_b_fix)
chi2_b_fix = float(np.sum(((R_xfb - pred_b_fix) / sigma_R) ** 2))
chi2r_b_fix = chi2_b_fix / (len(R_xfb) - 2)
dR_sq_b_fix = 2.0 * np.pi * p_b_fix[1]

p_b_free, cov_b_free = curve_fit(
    radial_R, u_xfb, R_xfb, p0=[R_xfb[0], 1.0, r0_b_fix],
    sigma=sig_xfb, absolute_sigma=True, bounds=([-np.inf, -np.inf, 1.0], [np.inf, np.inf, 1e4]),
)
pred_b_free = radial_R(u_xfb, *p_b_free)
chi2_b_free = float(np.sum(((R_xfb - pred_b_free) / sigma_R) ** 2))
chi2r_b_free = chi2_b_free / (len(R_xfb) - 3)
dR_sq_b_free = 2.0 * np.pi * p_b_free[1]

print(f"R vs xf(-Δb*) (2D r0={r0_b_fix:.0f}): R0 = {p_b_fix[0]:.3f} ± {np.sqrt(cov_b_fix[0,0]):.3f} MΩ, "
      f"A = {p_b_fix[1]:.3f} ± {np.sqrt(cov_b_fix[1,1]):.3f} MΩ, "
      f"ΔR_□ = {dR_sq_b_fix:.2f} ± {2*np.pi*np.sqrt(cov_b_fix[1,1]):.2f} MΩ/□ | χ² = {chi2_b_fix:.1f}, χ²_r = {chi2r_b_fix:.2f}")
print(f"R vs xf(-Δb*) (2D free r0): R0 = {p_b_free[0]:.3f} ± {np.sqrt(cov_b_free[0,0]):.3f} MΩ, "
      f"A = {p_b_free[1]:.3f} ± {np.sqrt(cov_b_free[1,1]):.3f} MΩ, "
      f"r0 = {p_b_free[2]:.1f} ± {np.sqrt(cov_b_free[2,2]):.1f} µm, "
      f"ΔR_□ = {dR_sq_b_free:.2f} ± {2*np.pi*np.sqrt(cov_b_free[1,1]):.2f} MΩ/□ | χ² = {chi2_b_free:.1f}, χ²_r = {chi2r_b_free:.2f}")

fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.6))

# 1. -Δb* kymograph (active pulse) with xf(-Δb*) and xf(+Δa*) overlaid
p_kymo = (t_s >= t_s[0]) & (t_s <= t_off)
vmax_db = np.percentile(np.abs(neg_db[p_kymo]), 99)
im_b = axes[0].imshow(
    neg_db[p_kymo], aspect="auto", origin="lower", cmap="RdBu_r",
    vmin=-vmax_db, vmax=vmax_db,
    extent=[x_um[0], x_um[-1], t_s[p_kymo][0], t_s[p_kymo][-1]],
)
axes[0].plot(xf_b, t_fit, color="navy", lw=1.8, label=r"$x_f(-\Delta b^*)$ (azul)")
axes[0].plot(xf, t_fit, color="black", ls="--", lw=1.6, label=r"$x_f(+\Delta a^*)$ (púrpura)")
axes[0].set(xlabel="x (µm)", ylabel="Tiempo (s)", title=r"1. Kimograma $-\Delta b^*(x, t)$ y frentes")
if FLIP_X:
    axes[0].invert_xaxis()
axes[0].legend(loc="lower left" if FLIP_X else "lower right", fontsize=8)
fig.colorbar(im_b, ax=axes[0], label=r"$-\Delta b^*$")

# 2. Lead distance Δx(t) = xf(-Δb*) - xf(+Δa*) & onset vs V(t)
ax_l = axes[1]
ax_dx = ax_l.twinx()
l1 = ax_l.plot(t_ov, xf_b_ov, "^-", ms=2.5, color="royalblue", label=r"$x_f(-\Delta b^*)$ (µm)")
l2 = ax_l.plot(t_ov, xf_ov, "o-", ms=2.5, color="black", label=r"$x_f(+\Delta a^*)$ (µm)")
l3 = ax_dx.plot(t_ov, xf_b_ov - xf_ov, "s--", ms=2.2, color="darkorange", alpha=0.85, label=r"$\Delta x = x_{f,b} - x_{f,a}$")
ax_dx.axhline(0, color="gray", ls=":", lw=0.9)
ax_l.set(xlabel="Tiempo de pulso transcurrido (s)", ylabel=r"Posición del frente $x_f$ (µm)", title=r"2. Adelanto fase azul $\Delta x(t)$")
ax_dx.set_ylabel(r"Adelanto $\Delta x$ (µm)", color="darkorange")
ax_l.legend(l1 + l2 + l3, [l.get_label() for l in l1 + l2 + l3], loc="upper left", fontsize=8)
ax_l.grid(True, alpha=0.3)

# 3. R(t) vs xf(-Δb*) with fixed r0 = 250 µm and free r0
sc_b = axes[2].scatter(u_xfb, R_xfb, c=t_ov[m_xfb], cmap="viridis", s=15)
axes[2].plot(u_xfb, pred_b_fix, "r--", lw=1.8,
             label=rf"$r_0$ fijo={r0_b_fix:.0f} µm (ΔR□={dR_sq_b_fix:.1f}, $\chi^2_r$={chi2r_b_fix:.1f})")
axes[2].plot(u_xfb, pred_b_free, "k-", lw=1.5,
             label=rf"$r_0$ libre={p_b_free[2]:.0f} µm (ΔR□={dR_sq_b_free:.1f}, $\chi^2_r$={chi2r_b_free:.1f})")
axes[2].set(xlabel=r"$x_f(-\Delta b^*)$ (µm)", ylabel="R (MΩ)", title=r"3. $R(t)$ vs. $x_f(-\Delta b^*)$ (Radial 2D)")
axes[2].legend(fontsize=8)
axes[2].grid(True, alpha=0.3)
fig.colorbar(sc_b, ax=axes[2], label="Tiempo de pulso (s)")

plt.tight_layout()
if SAVE_FIGS:
    fig.savefig(FIG_DIR / "07_blue_phase_db_vs_da.png", dpi=200, bbox_inches="tight")
#plt.show()

# %%
