# Spec: Bipolar Cycling Optical–Electrical Analysis (`extract_cycles_kymo.py` & `analyze_cycles.py`)

## 1. Purpose & Physical Gaps to Address

The current cycling pipeline tracks 1D strip integrals ($M_a$, $M_b$) and per-cycle resistance, but misses three visual behaviors observed directly in the raw 1-hour video (`muchos ciclos 1.mkv`):

1. **Inside-out vs. outside-in detransformation across the breakdown event:**

   * *Before breakdown (e.g., C1–C11):* Active contact switches green $\to$ purple $\to$ green via normal frontier growth and outside-in retreat.

   * *After breakdown (e.g., C13+):* Detransformation initiates **from the inside** (right at the gold pad rim), leaving a detached purple ring outside a newly green inner halo.

2. **Reduction behavior (late cycles):**

   * Integrating signed $-\Delta b^*$ across the whole strip cancels or hides **reduction** (green $\to$ yellow leucoemeraldine, which shifts $+\Delta b^*$ and/or $+\Delta L^*$).

3. **On-pad contact evolution:**

   * Cropping strictly between pad edges (`x1, x2`) omits the active gold pad itself, where a distinct circular inner core forms under the probe tip.

## 2. Updates to `extract_cycles_kymo.py`

Keep the existing full-FPS `ffmpeg` pipeline (`target_fps = None`, no 2 Hz downsampling) and `.npz` keys (`kymo_L`, `kymo_a`, `kymo_b`, `x_um`, `t_s`, `fps`, `roi`, `snap_t_s`, `snap_a`) **fully backward-compatible**, targeting `muchos ciclos 1.mkv` (and its corresponding `.npz`), and add:

1. **Optional Pad ROI (`PICK_PAD_ROI = True` or manual tuple `pad_roi = (px1, px2, py1, py2)`):**

   * Allow selecting a second bounding box covering the **active contact pad** (including the probe-tip inner core and pad rim).

   * Extract per-frame mean & std of CIELAB inside the pad ROI (`pad_L`, `pad_a`, `pad_b`, plus `pad_L_std`) at the native full-FPS timestamps.

   * *Alternative (simpler single-pipe option):* Extend `x1, x2` to span from the left pad center to the right pad center, and store `gap_x_bounds = (gx1, gx2)` in the `.npz` so `analyze_cycles.py` can slice the inter-electrode gap and the on-pad regions from the same kymograph without running `ffmpeg` twice.

2. **Save `snap_b` alongside `snap_a`:**

   * Store 2D `b*` snapshots at `snap_every_s` (and optionally at user-specified timestamps, e.g., right before/after breakdown) so 2D spatial structure can be inspected without re-opening the `.mkv`.

## 3. Updates to `analyze_cycles.py`

Keep Cell 1's clock auto-sync (`±15 s` window), cycle segmentation, breakdown detection (`bd_row`), and $\eta_{\text{opt}}$ vs. $G$ master plot. Add three targeted diagnostics:

### A. Inside-Out vs. Outside-In Detransformation Tracker

Quantify the reversal of detransformation direction before vs. after the breakdown snap:

* **Spatial zone split (relative to active contact edge):**

  * `near_rim`: $0\text{--}60\,\mu\text{m}$ from the active contact edge.

  * `outer_ring`: $80\text{--}180\,\mu\text{m}$ from the active contact edge.

* **Per-cycle detransformation lag (**$\Delta t_{\text{detrans}}$**):**

  * On each cycle's recovery (detransformation) half, compute the time when `near_rim` and `outer_ring` cross 50% of their cycle peak in $\Delta a^*$ (or $-\Delta b^*$).

  * Define $\Delta t_{\text{detrans}} = t_{50,\text{outer}} - t_{50,\text{rim}}$:

    * $\Delta t_{\text{detrans}} < 0$: **Outside-in retreat** (outer ring clears first).

    * $\Delta t_{\text{detrans}} > 0$: **Inside-out detransformation** (inner rim clears first, leaving a detached outer purple ring).

* **Phase-folded kymograph comparison:**

  * Fold $\Delta a^*(x, \phi)$ and $-\Delta b^*(x, \phi)$ onto normalized cycle phase $\phi \in [0, 1]$ and average over two windows: **Pre-breakdown** (e.g., C4–C11) vs. **Post-breakdown Active** (e.g., C15–C25).

  * Visually shows the chevron/tilted-stripe flip from outside-in to inside-out.

### B. Separate Oxidation, Deprotonation, and Reduction Channels

Replace single-signed integrals with rectified (non-canceling) phase integrals so reduction is explicitly tracked:

* **Oxidation (purple,** $+\Delta a^*$**):** $M_{\text{ox}}(t) = \int \max(+\Delta a^*, 0)\,dx$

* **Deprotonation (blue/cyan,** $-\Delta b^*$**):** $M_{\text{blue}}(t) = \int \max(-\Delta b^*, 0)\,dx$

* **Reduction (yellow/leuco,** $+\Delta b^*$**):** $M_{\text{red}}(t) = \int \max(+\Delta b^*, 0)\,dx$ (and optionally track $\Delta L^*(x, t)$ near both contacts).

* Compute per-cycle peak and baseline values for all three channels, and check both the **active contact** and the **opposing contact** separately (so reduction at either pad is not diluted by the rest of the strip).

### C. On-Pad Contact Evolution

If on-pad data (`pad_L`, `pad_a`, `pad_b` or extended kymograph) is present in the `.npz`:

* Plot `pad_L(t)` and `pad_a(t), pad_b(t)` synchronized with $R(+I_{\max})$, $R(-I_{\max})$, and the breakdown timestamp `t_bd_min`.

* Test whether the inner pad core changes **stepwise at the Cycle 12 breakdown** or evolves **gradually** across active/dead zones.

## 4. Target Output Figures (Keep Concise)

1. **`01_regimes_R_eta_kymo.png`** *(existing, keep)* — Peak $R$, $\eta_{\text{opt}}$, $\Delta V(I=0)$, cycle period $T$, and $-\Delta b^*$ kymograph.

2. **`02_breakdown_IV_master_G.png`** *(existing, keep)* — Breakdown $I$–$V$ snap, Active vs. Dead $I$–$V$ loops, and $\eta_{\text{opt}}$ vs. $G$ master collapse.

3. **`03_detransformation_direction.png`** *(new)* —

   * Panel 1: Phase-folded $\Delta a^*(x, \phi)$ Pre-breakdown (outside-in).

   * Panel 2: Phase-folded $\Delta a^*(x, \phi)$ Post-breakdown (inside-out).

   * Panel 3: $\Delta t_{\text{detrans}}$ vs. cycle number (with vertical line at breakdown) showing the sign flip.

4. **`04_redox_channels_and_contact.png`** *(new)* —

   * Panel 1: Rectified $M_{\text{ox}}$, $M_{\text{blue}}$, and $M_{\text{red}}$ (yellow reduction) per cycle.

   * Panel 2: $+\Delta b^*(x, t)$ kymograph clipped to positive values (isolating reduction waves).

   * Panel 3: On-pad optical trace (`pad_L`, `pad_a`, `pad_b`) aligned with breakdown and dead zones.

## 5. Implementation Constraints for `agy`

* Keep `extract_cycles_kymo.py` and `analyze_cycles.py` strictly separated (no video decoding inside `analyze_cycles.py`).

* Preserve existing `.npz` compatibility: if an older `.npz` lacks `pad_*` keys, skip Panel 3 of Figure 4 gracefully with a console notice instead of crashing.

* Keep all tuning thresholds (`near_rim`, `outer_ring`, `pre_cycles`, `post_cycles`) as top-level variables in Cell 1.