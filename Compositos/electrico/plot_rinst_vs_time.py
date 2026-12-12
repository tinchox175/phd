"""Plot Rinst and pulse current vs. Timestamp for one or more measurement CSV files."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

# Default files to analyze when no CLI paths or --pick are given.
# Leave empty ([]) to open a file selection dialog automatically.
FILES: list[str] = [
    "/home/martin/LBT/phd/Compositos/electrico/Archivos/041226/raman/PSS marron raman 2W medicion_20261204_140006.csv",
]

DEFAULT_DIR = "/home/martin/LBT/phd/Compositos/electrico/Archivos"


def pick_files_dialog(initial_dir: str = DEFAULT_DIR) -> list[Path]:
    """Open a graphical file picker to select one or more CSV files."""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    selected = filedialog.askopenfilenames(
        title="Select measurement CSV file(s)",
        initialdir=initial_dir if Path(initial_dir).exists() else ".",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )
    root.destroy()
    return [Path(p) for p in selected]


def detect_vlimit_regions(
    df: pd.DataFrame,
    vlimit_frac: float = 0.92,
    merge_gap_pts: int = 3,
) -> tuple[pd.Series, list[tuple[pd.Timestamp, pd.Timestamp, float, int]]]:
    """Detect intervals where |Vinst 1| saturates near Vcc (voltage compliance limit)."""
    if "Vinst 1 (V)" not in df.columns or "Vcc (V)" not in df.columns:
        return pd.Series(False, index=df.index), []

    v_abs = df["Vinst 1 (V)"].abs()
    vcc = df["Vcc (V)"]
    mask = (vcc > 0) & (v_abs >= vlimit_frac * vcc)
    idx = np.where(mask.to_numpy())[0]
    if len(idx) == 0:
        return mask, []

    splits = np.where(np.diff(idx) > merge_gap_pts)[0] + 1
    regions: list[tuple[pd.Timestamp, pd.Timestamp, float, int]] = []
    for seg in np.split(idx, splits):
        t0 = df["Timestamp"].iloc[seg[0]]
        t1 = df["Timestamp"].iloc[seg[-1]]
        vcc_med = float(vcc.iloc[seg].median())
        regions.append((t0, t1, vcc_med, len(seg)))
    return mask, regions


def plot_file(
    csv_path: Path,
    tick_minutes: int = 5,
    vlimit_frac: float = 0.92,
    save: bool = True,
    out_dir: Path | None = None,
) -> plt.Figure:
    """Plot Rinst (kOhm) and I pulso (mA) vs. Timestamp for a single CSV file."""
    df = pd.read_csv(csv_path)
    df["Timestamp"] = pd.to_datetime(df["Timestamp"])
    df_valid = df.dropna(subset=["Rinst 1 (Ohm)"])
    vlim_mask, vlim_regions = detect_vlimit_regions(df, vlimit_frac=vlimit_frac)

    fig, ax1 = plt.subplots(figsize=(10, 5), dpi=180)
    ax2 = ax1.twinx()

    c1, c2, c_lim = "#1f77b4", "#d62728", "#ff9800"
    for t0, t1, _, _ in vlim_regions:
        ax1.axvspan(t0, t1, color=c_lim, alpha=0.22, zorder=0)

    l1, = ax1.plot(
        df_valid["Timestamp"],
        df_valid["Rinst 1 (Ohm)"] / 1e3,
        lw=1.0,
        marker=".",
        ms=1.5,
        color=c1,
        label=r"$R_{\mathrm{inst}}$ (k$\Omega$)",
    )
    if vlim_regions:
        df_sat = df.loc[vlim_mask & df["Rinst 1 (Ohm)"].notna()]
        ax1.plot(
            df_sat["Timestamp"],
            df_sat["Rinst 1 (Ohm)"] / 1e3,
            linestyle="none",
            marker=".",
            ms=2.2,
            color="#e65100",
            alpha=0.85,
            zorder=3,
        )
    l2, = ax2.plot(
        df["Timestamp"],
        df["I pulso (mA)"],
        lw=0.8,
        alpha=0.75,
        color=c2,
        label=r"$I_{\mathrm{pulso}}$ (mA)",
    )

    date_str = df["Timestamp"].dt.strftime("%Y-%m-%d").iloc[0]
    ax1.set_xlabel(f"Timestamp ({date_str})", fontsize=11)
    ax1.set_ylabel(r"$R_{\mathrm{inst}}$ (k$\Omega$)", fontsize=11, color=c1)
    ax2.set_ylabel(r"$I_{\mathrm{pulso}}$ (mA)", fontsize=11, color=c2)
    ax1.tick_params(axis="y", colors=c1)
    ax2.tick_params(axis="y", colors=c2)

    title_name = csv_path.stem.rsplit("_202", 1)[0]
    ax1.set_title(f"{title_name} — Rinst & Current vs Timestamp", fontsize=12)

    ax1.xaxis.set_major_locator(mdates.MinuteLocator(interval=tick_minutes))
    ax1.xaxis.set_minor_locator(mdates.MinuteLocator(interval=1))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

    ax1.grid(True, which="major", linestyle="--", alpha=0.5)
    ax1.grid(True, which="minor", linestyle=":", alpha=0.25)

    t_min = df["Timestamp"].min().floor(f"{tick_minutes}min")
    t_max = df["Timestamp"].max().ceil(f"{tick_minutes}min")
    ax1.set_xlim(t_min, t_max)

    handles = [l1, l2]
    labels = [l1.get_label(), l2.get_label()]
    if vlim_regions:
        handles.append(Patch(facecolor=c_lim, edgecolor="#e65100", alpha=0.35))
        labels.append(rf"$V$ limit ($|V| \geq {int(round(vlimit_frac * 100))}\%\,V_{{cc}}$)")
        print(f"V-limit regions detected in {csv_path.name} ({len(vlim_regions)}):")
        for t0, t1, vcc_m, n_pts in vlim_regions:
            print(f"  {t0.strftime('%H:%M:%S')} -> {t1.strftime('%H:%M:%S')} ({n_pts} pts, Vcc≈{vcc_m:.0f} V)")

    ax1.legend(handles, labels, loc="upper left", frameon=True, framealpha=0.9)

    fig.tight_layout()

    if save:
        target_dir = out_dir if out_dir is not None else csv_path.parent
        target_dir.mkdir(parents=True, exist_ok=True)
        out_path = target_dir / f"{csv_path.stem}_Rinst_vs_time.png"
        fig.savefig(out_path, dpi=180)
        print(f"Saved: {out_path}")

    return fig


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plot Rinst and I pulso vs. Timestamp for selected CSV files."
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="CSV file(s) to plot. Overrides the FILES list in the script.",
    )
    parser.add_argument(
        "--pick",
        action="store_true",
        help="Open a file dialog to select CSV file(s).",
    )
    parser.add_argument(
        "--tick-minutes",
        type=int,
        default=5,
        help="Major x-axis tick interval in minutes (default: 5).",
    )
    parser.add_argument(
        "--vlimit-frac",
        type=float,
        default=0.92,
        help="Fraction of Vcc above which |Vinst 1| is flagged as V-limited (default: 0.92).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Optional directory to save PNGs (defaults to each CSV's folder).",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not save PNG files to disk.",
    )
    parser.add_argument(
        "--no-show",
        action="store_true",
        help="Do not display interactive plot windows.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.pick:
        paths = pick_files_dialog()
    elif args.files:
        paths = [Path(p) for p in args.files]
    elif FILES:
        paths = [Path(p) for p in FILES]
    else:
        paths = pick_files_dialog()

    if not paths:
        print("No files selected.")
        return

    for path in paths:
        if not path.exists():
            print(f"Skipping missing file: {path}")
            continue
        plot_file(
            path,
            tick_minutes=args.tick_minutes,
            vlimit_frac=args.vlimit_frac,
            save=not args.no_save,
            out_dir=args.out_dir,
        )

    if not args.no_show and os.environ.get("DISPLAY"):
        plt.show()


if __name__ == "__main__":
    main()
