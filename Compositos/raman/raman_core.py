"""
Módulo interno con las funciones de carga, preprocesamiento, detección de picos,
deconvolución (con χ² y χ²_r) y graficación para espectros Raman (Horiba LabSpec).

No hace falta editar este archivo en el uso diario: configurá y ejecutá `raman_analysis.py`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib
if "qtagg" not in matplotlib.get_backend().lower() and "tkagg" not in matplotlib.get_backend().lower():
    matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import curve_fit
from scipy.signal import find_peaks, peak_widths, savgol_filter
from scipy.sparse.linalg import spsolve

_TRAPZ = np.trapezoid if hasattr(np, "trapezoid") else np.trapz
_SQRT_2LN2 = np.sqrt(2.0 * np.log(2.0))


# ==============================================================================
# 1. CARGA HORIBA LABSPEC, NOMBRES CORTOS Y CALIBRACIÓN DE SILICIO
# ==============================================================================
def nombre_corto_muestra(ruta: Path) -> str:
    """Acorta nombres largos de Horiba (ej. 'pani_marron_1_3_8 s_532nm_...' -> 'pani_marron_1')."""
    s = Path(ruta).stem
    # Cortar antes de los metadatos de adquisición que agrega LabSpec (_3_8 s_532nm...)
    s = re.sub(r"_\d+_\d+\s*s_\d+nm.*$", "", s)
    s = re.sub(r"_\d+nm_Edge.*$", "", s)
    return s.strip("_ ") or Path(ruta).stem


def ordenar_rutas_serie(rutas: Sequence[Path]) -> List[Path]:
    """Ordena archivos experimentales cronológicamente: baseline -> 1..N -> en-azul -> lejos."""
    def _clave(p: Path):
        s = p.stem.lower()
        if "baseline" in s:
            m_b = re.search(r"baseline\s+\w+\s*(\d+)?", s)
            sub = int(m_b.group(1)) if (m_b and m_b.group(1)) else 1
            return (0, sub, s)
        m_n = re.search(r"^(?:marron|rojo)\s+(\d+)\b", s)
        if m_n:
            return (1, int(m_n.group(1)), s)
        if "en-azul" in s or "azul" in s:
            return (2, 0, s)
        if "lejos" in s:
            return (3, 0, s)
        return (4, 0, s)

    return sorted([Path(p) for p in rutas], key=_clave)


def asignar_nombres_unicos(rutas: Sequence[Path]) -> List[Tuple[Path, str]]:
    """Asigna nombres cortos únicos; si hay colisiones agrega tiempo de adquisición o sufijo."""
    bases = [nombre_corto_muestra(p) for p in rutas]
    conteo: Dict[str, int] = {}
    for b in bases:
        conteo[b] = conteo.get(b, 0) + 1

    usados: Dict[str, int] = {}
    resultado: List[Tuple[Path, str]] = []
    for p, base in zip(rutas, bases):
        if conteo[base] == 1:
            nombre = base
        else:
            m = re.search(r"_(\d+)\s*s_(\d+nm)", Path(p).stem)
            cand = f"{base}_{m.group(1)}s" if m else base
            usados[cand] = usados.get(cand, 0) + 1
            nombre = cand if usados[cand] == 1 else f"{cand}_{usados[cand]}"
        resultado.append((Path(p), nombre))
    return resultado


def _leer_lineas_seguro(ruta: Path) -> List[str]:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(ruta, "r", encoding=enc) as f:
                return f.readlines()
        except UnicodeDecodeError:
            continue
    with open(ruta, "r", encoding="latin-1", errors="replace") as f:
        return f.readlines()


def _a_float(tok: str) -> float:
    s = tok.strip()
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    return float(s)


def _primer_numero(texto: str) -> Optional[float]:
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?", str(texto))
    return _a_float(m.group(0)) if m else None


_COLOR_ESPECIE_PICO = {
    "LB": "#7f7f7f",
    "LS": "#17becf",
    "EB": "#1f77b4",
    "ES": "#2ca02c",
    "PB": "#9467bd",
    "PS": "#d62728",
    "Phenazine": "#8c564b",
    "PSS": "#ff7f0e",
    "Water": "#008080",
}


def cargar_picos_csv(ruta_csv: Path, laser_nm: Optional[int] = None) -> List[Tuple[float, str, str, str]]:
    """Carga picos de referencia (cm^-1, especie, nombre, diagnostic_tier) desde el CSV compilado."""
    if not Path(ruta_csv).exists():
        return []
    df = pd.read_csv(ruta_csv)
    col = "peak_633nm_cm1" if laser_nm == 633 else "peak_532nm_cm1"
    if col not in df.columns:
        return []
    picos: List[Tuple[float, str, str, str]] = []
    for _, row in df.iterrows():
        val = pd.to_numeric(row[col], errors="coerce")
        if pd.notna(val):
            picos.append((
                float(val),
                str(row.get("species", "")),
                str(row.get("peak_name", "")),
                str(row.get("diagnostic_tier", "Group_Coordinate")),
            ))
    picos.sort(key=lambda t: t[0])
    return picos


def _dibujar_barras_picos(
    ax: plt.Axes,
    nu_lo: float,
    nu_hi: float,
    cfg: Dict,
    y_top: Optional[float] = None,
    mostrar_etiquetas: bool = True,
) -> None:
    """Dibuja barras verticales en todos los picos de referencia del CSV dentro de [nu_lo, nu_hi]."""
    fuente = cfg.get("picos_referencia_csv")
    if not fuente:
        return
    picos = fuente if isinstance(fuente, list) else cargar_picos_csv(Path(fuente), cfg.get("laser_nm_activo"))
    if not picos:
        return

    ultima_etq = -1e9
    y0_cur, y1_cur = ax.get_ylim()
    if y_top is not None:
        # La línea termina justo debajo de las etiquetas en y_top
        y_line_lo = min(y0_cur, -0.15)
        y_line_hi = y_top - 0.08
    else:
        # Reservar franja superior (~14% de altura) para las etiquetas sin que las cruce la línea
        ymax_frac = 0.84 if mostrar_etiquetas else 1.0
        if mostrar_etiquetas and y1_cur > y0_cur:
            ax.set_ylim(y0_cur, y0_cur + (y1_cur - y0_cur) / 0.82)

    for item in picos:
        pos, esp = item[0], item[1]
        if nu_lo <= pos <= nu_hi:
            col = _COLOR_ESPECIE_PICO.get(esp, "gray")
            if y_top is not None:
                ax.vlines(pos, y_line_lo, y_line_hi, color=col, ls="--", lw=0.75, alpha=0.45, zorder=1)
            else:
                ax.axvline(pos, ymin=0.0, ymax=ymax_frac, color=col, ls="--", lw=0.75, alpha=0.45, zorder=1)
            if mostrar_etiquetas and pos - ultima_etq >= 22.0:
                if y_top is not None:
                    ax.text(
                        pos, y_top, f"{pos:.0f}", rotation=90, ha="center", va="bottom",
                        fontsize=6.8, color="#333333", zorder=6,
                        bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.4),
                    )
                else:
                    ax.text(
                        pos, ymax_frac + 0.015, f"{pos:.0f}", transform=ax.get_xaxis_transform(),
                        rotation=90, ha="center", va="bottom", fontsize=6.5, color="#333333", zorder=6,
                        bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.4),
                    )
                ultima_etq = pos


def cargar_espectro(ruta: Path, cfg: Dict, nombre_custom: Optional[str] = None) -> Dict:
    """Carga un archivo Horiba LabSpec o tabular (.txt/.csv/.dat) con metadatos '#'."""
    ruta = Path(ruta)
    nombre = nombre_custom or nombre_corto_muestra(ruta)
    metadatos: Dict[str, str] = {"archivo": ruta.name, "muestra": nombre}
    xs, ys = [], []

    for linea in _leer_lineas_seguro(ruta):
        s = linea.strip()
        if not s:
            continue
        if s.startswith("#"):
            txt = s.lstrip("#").strip()
            for sep in ("=", ":"):
                if sep in txt:
                    k, v = txt.split(sep, 1)
                    metadatos[k.strip()] = v.strip()
                    break
            continue

        if "\t" in s:
            partes = [p for p in s.split("\t") if p.strip()]
        elif ";" in s:
            partes = [p for p in s.split(";") if p.strip()]
        elif re.search(r"\s+", s):
            partes = s.split()
        elif "," in s:
            partes = [p.strip() for p in s.split(",") if p.strip()]
        else:
            continue

        if len(partes) >= 2:
            try:
                vx, vy = _a_float(partes[0]), _a_float(partes[1])
                if np.isfinite(vx) and np.isfinite(vy):
                    xs.append(vx)
                    ys.append(vy)
            except ValueError:
                continue

    if len(xs) < 5:
        raise ValueError(f"'{ruta.name}' no tiene suficientes datos numéricos válidos.")

    nu = np.asarray(xs, dtype=np.float64)
    intens = np.asarray(ys, dtype=np.float64)
    orden = np.argsort(nu)
    nu, intens = nu[orden], intens[orden]
    nu_u = np.unique(nu)
    if len(nu_u) < len(nu):
        intens = np.array([intens[nu == u].mean() for u in nu_u], dtype=np.float64)
        nu = nu_u

    rango = cfg.get("rango_espectral")
    if rango is not None:
        m = (nu >= rango[0]) & (nu <= rango[1])
        if np.sum(m) >= 5:
            nu, intens = nu[m], intens[m]

    unidad_y = "u.a."
    if cfg.get("normalizar_por_exposicion", False):
        t_acq, n_acc = None, None
        for k, v in metadatos.items():
            kl = k.lower()
            if "acq" in kl and "time" in kl:
                t_acq = _primer_numero(v)
            elif "accum" in kl:
                n_acc = _primer_numero(v)
        if t_acq and t_acq > 0:
            intens = intens / (t_acq * (n_acc if (n_acc and n_acc > 0) else 1.0))
            unidad_y = "cps"

    return {
        "nombre": nombre,
        "ruta": ruta,
        "nu": nu,
        "intensidad_cruda": intens,
        "unidad_y": unidad_y,
        "metadatos": metadatos,
    }


def calibrar_silicio(ruta_si: Path, cfg: Dict, nu_objetivo: float = 520.7) -> float:
    """Calcula corrimiento Δν̃_cal = 520.7 - ν̃_Si desde un espectro de referencia de Si."""
    esp = cargar_espectro(ruta_si, {**cfg, "rango_espectral": (450.0, 600.0)})
    nu_s, y_s = esp["nu"], esp["intensidad_cruda"]
    m = (nu_s >= nu_objetivo - 25.0) & (nu_s <= nu_objetivo + 25.0)
    if np.sum(m) < 5:
        return 0.0
    xw, yw = nu_s[m], y_s[m] - np.min(y_s[m])
    nu_max = float(xw[np.argmax(yw)])
    try:
        sig = max(estimar_ruido(yw), 1e-6)
        popt, _ = curve_fit(
            lambda x, a, x0, g, c: c + (a / np.pi) * (g / ((x - x0) ** 2 + g ** 2)),
            xw, yw, p0=[float(yw.max()) * 10.0, nu_max, 3.0, 0.0],
            sigma=np.full_like(yw, sig), absolute_sigma=True,
            bounds=([0.0, nu_max - 10.0, 0.3, -np.inf], [np.inf, nu_max + 10.0, 30.0, np.inf]),
            maxfev=3000,
        )
        nu_si = float(popt[1])
    except Exception:
        nu_si = nu_max
    delta = nu_objetivo - nu_si
    print(f"[Calibración Si] Pico en {nu_si:.2f} cm⁻¹ -> corrimiento aplicado: {delta:+.2f} cm⁻¹")
    return delta


def cargar_bandas_json(ruta_json: Optional[Path]) -> Dict[str, float]:
    """Carga diccionario {nombre_banda: posicion_cm1} desde JSON."""
    if not ruta_json or not Path(ruta_json).is_file():
        return {}
    with open(ruta_json, "r", encoding="utf-8") as f:
        return {str(k): float(v) for k, v in json.load(f).items()}


# ==============================================================================
# 2. PREPROCESAMIENTO (DESPIKING, LÍNEA DE BASE, SUAVIZADO, NORMALIZACIÓN)
# ==============================================================================
def estimar_ruido(y: np.ndarray, nu: Optional[np.ndarray] = None,
                  region_ruido: Optional[Tuple[float, float]] = None) -> float:
    if region_ruido is not None and nu is not None:
        m = (nu >= region_ruido[0]) & (nu <= region_ruido[1])
        if np.sum(m) >= 10:
            res = y[m] - np.polyval(np.polyfit(nu[m], y[m], 1), nu[m])
            sig = float(np.std(res, ddof=2))
            if sig > 0:
                return sig
    dy = np.diff(y)
    mad = float(np.median(np.abs(dy - np.median(dy))))
    return max(mad / (0.67448975 * np.sqrt(2.0)), 1e-9)


def despike_whitaker_hayes(y: np.ndarray, umbral_z: float = 6.0,
                           ventana: int = 7, max_ancho: int = 3) -> Tuple[np.ndarray, np.ndarray]:
    y_out = y.copy().astype(np.float64)
    n = len(y_out)
    if n < 10:
        return y_out, np.zeros(n, dtype=bool)
    dy = np.diff(y_out)
    med = np.median(dy)
    mad = np.median(np.abs(dy - med))
    if mad <= 1e-12:
        return y_out, np.zeros(n, dtype=bool)
    z = 0.67448975 * (dy - med) / mad
    sosp = np.zeros(n, dtype=bool)
    for idx in np.where(np.abs(z) > umbral_z)[0]:
        sosp[idx] = True
        if idx + 1 < n:
            sosp[idx + 1] = True

    mask = np.zeros(n, dtype=bool)
    i, semi = 0, max(2, ventana // 2)
    while i < n:
        if not sosp[i]:
            i += 1
            continue
        j = i
        while j < n and sosp[j]:
            j += 1
        if (j - i) <= (max_ancho + 2):
            izq, der = max(0, i - 1), min(n - 1, j)
            base_loc = 0.5 * (y_out[izq] + y_out[der])
            vec = y_out[max(0, i - semi):min(n, j + semi)]
            esc = max(np.median(np.abs(np.diff(vec))) / 0.6745, mad / 0.6745, 1e-9)
            if np.max(np.abs(y_out[i:j] - base_loc)) > umbral_z * esc:
                mask[i:j] = True
                y_out[i:j] = np.interp(np.arange(i, j), [izq, der], [y_out[izq], y_out[der]])
        i = j
    return y_out, mask


def _dtd(n: int) -> sparse.csc_matrix:
    d = sparse.diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(n - 2, n), format="csc")
    return (d.T @ d).tocsc()


def linea_base(nu: np.ndarray, y: np.ndarray, metodo: str = "arpls",
               lam: float = 5e6, p: float = 0.01, orden: int = 4) -> np.ndarray:
    n = len(y)
    m = metodo.lower()
    if m == "modpoly":
        xn = (nu - nu[0]) / max(nu[-1] - nu[0], 1e-9)
        yw, bl = y.copy(), y.copy()
        for _ in range(50):
            bl_n = np.polyval(np.polyfit(xn, yw, orden), xn)
            if np.max(np.abs(bl_n - bl)) < 1e-4 * max(np.ptp(y), 1e-9):
                return bl_n
            bl, yw = bl_n, np.minimum(yw, bl_n)
        return bl

    dtd = _dtd(n)
    w = np.ones(n, dtype=np.float64)
    z = y.copy()
    if m == "als":
        for _ in range(15):
            z = spsolve(sparse.spdiags(w, 0, n, n, format="csc") + lam * dtd, w * y)
            w = p * (y > z) + (1.0 - p) * (y <= z)
        return z

    # ArPLS por defecto
    for _ in range(30):
        z = spsolve(sparse.spdiags(w, 0, n, n, format="csc") + lam * dtd, w * y)
        d = y - z
        dn = d[d < 0]
        if len(dn) < 3:
            break
        s_dn = max(float(np.std(dn)), 1e-9)
        arg = np.clip(2.0 * (d - (2.0 * s_dn - float(np.mean(dn)))) / s_dn, -50.0, 50.0)
        w_n = 1.0 / (1.0 + np.exp(arg))
        if np.linalg.norm(w - w_n) / max(np.linalg.norm(w), 1e-12) < 1e-4:
            break
        w = w_n
    return z


def normalizar(nu: np.ndarray, y: np.ndarray, cfg: Dict) -> Tuple[np.ndarray, str]:
    modo = cfg.get("modo_normalizacion", "maximo").lower()
    if modo == "ninguna":
        return y.copy(), "Intensidad"
    if modo == "maximo":
        mx = float(np.max(y))
        return (y / mx if mx > 0 else y.copy()), "Intensidad norm. (máx = 1)"
    if modo == "area":
        ar = float(_TRAPZ(np.maximum(y, 0.0), nu))
        return (y / ar if ar > 0 else y.copy()), "Intensidad norm. (área = 1)"
    if modo == "vector":
        nm = float(np.linalg.norm(y))
        return (y / nm if nm > 0 else y.copy()), "Intensidad norm. (L2)"
    if modo == "pico_ref":
        c, dl = float(cfg.get("pico_ref_cm1", 1580.0)), float(cfg.get("pico_ref_delta", 25.0))
        m = (nu >= c - dl) & (nu <= c + dl)
        ref = float(np.max(y[m])) if np.any(m) else 0.0
        return (y / ref if ref > 0 else y.copy()), f"Intensidad norm. ({c:.0f} cm⁻¹)"
    return y.copy(), "Intensidad"


def preprocesar(esp: Dict, cfg: Dict) -> Dict:
    """Ejecuta despiking, línea de base, suavizado Savitzky-Golay y normalización."""
    nu, y_cruda = esp["nu"], esp["intensidad_cruda"]

    if cfg.get("activar_despiking", True):
        y_dsp, mask_r = despike_whitaker_hayes(
            y_cruda, cfg.get("despike_umbral_z", 6.0),
            cfg.get("despike_ventana", 7), cfg.get("despike_max_ancho", 3),
        )
    else:
        y_dsp, mask_r = y_cruda.copy(), np.zeros(len(nu), dtype=bool)

    if cfg.get("activar_linea_base", True):
        bl = linea_base(
            nu, y_dsp, cfg.get("metodo_linea_base", "arpls"),
            cfg.get("als_lam", 5e6), cfg.get("als_p", 0.01), cfg.get("modpoly_orden", 4),
        )
        y_sbl = y_dsp - bl
    else:
        bl, y_sbl = np.zeros_like(y_dsp), y_dsp.copy()

    sigma = estimar_ruido(y_sbl, nu, cfg.get("region_ruido"))

    if cfg.get("activar_suavizado", True):
        win = min(int(cfg.get("savgol_ventana", 9)) | 1, (len(nu) - 1) | 1)
        ord_sg = int(cfg.get("savgol_orden", 3))
        y_limp = savgol_filter(y_sbl, win, ord_sg) if (win > ord_sg and win >= 3) else y_sbl.copy()
    else:
        y_limp = y_sbl.copy()

    y_norm, etq_norm = normalizar(nu, y_limp, cfg)
    esp.update({
        "intensidad_despike": y_dsp, "mascara_rayos": mask_r, "linea_base": bl,
        "intensidad_sin_bl": y_sbl, "intensidad_limpia": y_limp,
        "intensidad_norm": y_norm, "etiqueta_norm": etq_norm, "sigma_ruido": sigma,
    })
    return esp


# ==============================================================================
# 3. DETECCIÓN DUAL DE PICOS E INVENTARIO
# ==============================================================================
def detectar_picos(esp: Dict, cfg: Dict, bandas_ref: Dict[str, float]) -> pd.DataFrame:
    nu, y, sigma = esp["nu"], esp["intensidad_limpia"], esp["sigma_ruido"]
    dnu = float(np.median(np.diff(nu)))
    dist_pts = max(1, int(round(cfg.get("distancia_min_cm1", 8.0) / max(dnu, 1e-6))))

    picos_a, _ = find_peaks(
        y, height=cfg.get("k_altura", 5.0) * sigma,
        prominence=cfg.get("k_prominencia", 4.0) * sigma, distance=dist_pts,
    )

    d2_w = min(int(cfg.get("d2_ventana", 11)) | 1, (len(nu) - 1) | 1)
    d2_o = int(cfg.get("d2_orden", 3))
    neg_d2 = -savgol_filter(y, d2_w, d2_o, deriv=2, delta=dnu) if (d2_w > d2_o and d2_w >= 5) else -np.gradient(np.gradient(y, nu), nu)
    sig_d2 = max(float(np.median(np.abs(neg_d2 - np.median(neg_d2)))) / 0.67448975, 1e-12)
    picos_b, _ = find_peaks(neg_d2, height=cfg.get("k_d2", 3.5) * sig_d2,
                            prominence=0.5 * cfg.get("k_d2", 3.5) * sig_d2, distance=dist_pts)
    picos_b = picos_b[y[picos_b] >= 2.0 * sigma]

    tol = float(cfg.get("tol_conciliacion_cm1", 4.0))
    usados_b, conc = set(), []
    for ia in picos_a:
        cand = [int(ib) for ib in picos_b if int(ib) not in usados_b and abs(nu[ib] - nu[ia]) <= tol]
        if cand:
            ib_m = min(cand, key=lambda ib: abs(nu[ib] - nu[ia]))
            usados_b.add(ib_m)
            conc.append((int(ia), "Ambos"))
        else:
            conc.append((int(ia), "Solo_Prominencia"))
    for ib in picos_b:
        if int(ib) not in usados_b:
            conc.append((int(ib), "Solo_2daDerivada (posible hombro)"))
    conc.sort(key=lambda t: nu[t[0]])

    cols = ["id_pico", "posicion_cm1", "intensidad", "intensidad_rel", "fwhm_cm1",
            "area_estimada", "snr", "metodo_deteccion", "asignacion_tentativa"]
    if not conc:
        esp["inventario"], esp["neg_d2"] = pd.DataFrame(columns=cols), neg_d2
        return esp["inventario"]

    idxs = np.array([c[0] for c in conc], dtype=int)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        anchos_pts, _, _, _ = peak_widths(np.maximum(y, 0.0), idxs, rel_height=0.5)
    fwhms = anchos_pts * dnu
    mx = max(float(np.max(y[idxs])), 1e-12)
    tol_a = float(cfg.get("tol_asignacion_cm1", 12.0))

    filas = []
    for k, ((idx, met), fw) in enumerate(zip(conc, fwhms), start=1):
        pos, val = float(nu[idx]), float(y[idx])
        semi = max(2, int(round(1.5 * max(fw, 6.0) / max(dnu, 1e-6))))
        a0, a1 = max(0, idx - semi), min(len(nu), idx + semi + 1)
        # Asignación más cercana en diccionario de bandas
        asig = ""
        if bandas_ref:
            mejor = min(bandas_ref.items(), key=lambda kv: abs(kv[1] - pos))
            if abs(mejor[1] - pos) <= tol_a:
                asig = f"{mejor[0]} ({mejor[1]:.0f})"
        filas.append({
            "id_pico": f"P{k:02d}", "posicion_cm1": round(pos, 2),
            "intensidad": round(val, 4), "intensidad_rel": round(100.0 * val / mx, 2),
            "fwhm_cm1": round(float(fw), 2),
            "area_estimada": round(float(_TRAPZ(np.maximum(y[a0:a1], 0.0), nu[a0:a1])), 4),
            "snr": round(val / sigma, 2), "metodo_deteccion": met, "asignacion_tentativa": asig,
        })
    esp["inventario"], esp["neg_d2"] = pd.DataFrame(filas), neg_d2
    return esp["inventario"]


# ==============================================================================
# 4. DECONVOLUCIÓN MULTI-PICO (χ² y χ²_r con σ empírico, sin R²)
# ==============================================================================
def _comp_perfil(x: np.ndarray, p: Sequence[float], perfil: str) -> np.ndarray:
    a, x0, fw = p[0], p[1], p[2]
    if perfil == "lorentziana":
        g = 0.5 * fw
        return (a / np.pi) * (g / ((x - x0) ** 2 + g ** 2))
    if perfil == "gaussiana":
        s = fw / (2.0 * _SQRT_2LN2)
        return (a / (s * np.sqrt(2.0 * np.pi))) * np.exp(-0.5 * ((x - x0) / s) ** 2)
    g, s, eta = 0.5 * fw, fw / (2.0 * _SQRT_2LN2), p[3]
    lor = (a / np.pi) * (g / ((x - x0) ** 2 + g ** 2))
    gau = (a / (s * np.sqrt(2.0 * np.pi))) * np.exp(-0.5 * ((x - x0) / s) ** 2)
    return eta * lor + (1.0 - eta) * gau


def deconvolucionar(esp: Dict, cfg: Dict, carpeta_salida: Path) -> pd.DataFrame:
    nu, y, sigma = esp["nu"], esp["intensidad_sin_bl"], esp["sigma_ruido"]
    df_inv = esp["inventario"]
    perfil = cfg.get("perfil_deconvolucion", "pseudo_voigt").lower()
    n_par = 4 if perfil == "pseudo_voigt" else 3
    ventanas = cfg.get("ventanas_deconvolucion") or [(1100.0, 1700.0)]
    dc = float(cfg.get("delta_centro_cm1", 15.0))
    fw_min, fw_max = cfg.get("fwhm_limites_cm1", (3.0, 150.0))

    filas = []
    for iv, (v0, v1) in enumerate(ventanas, start=1):
        m = (nu >= v0) & (nu <= v1)
        if np.sum(m) < 10:
            continue
        xw, yw = nu[m], y[m]
        semillas = []
        if not df_inv.empty:
            en_v = df_inv[(df_inv["posicion_cm1"] >= v0) & (df_inv["posicion_cm1"] <= v1)]
            semillas = [(float(r["posicion_cm1"]), float(r["fwhm_cm1"])) for _, r in en_v.iterrows()]
        for sm in cfg.get("semillas_manuales", []):
            if v0 <= sm <= v1 and all(abs(sm - s[0]) > 3.0 for s in semillas):
                iloc_sm = float(yw[np.argmin(np.abs(xw - sm))])
                if iloc_sm >= 2.5 * sigma:
                    semillas.append((float(sm), 20.0))
        semillas.sort(key=lambda t: t[0])
        if not semillas:
            continue

        n_p = len(semillas)
        p0, lo, hi = [], [], []
        ymx = max(float(np.max(yw)), 1.0)
        for pos, fw in semillas:
            f0 = float(np.clip(fw if fw > 0 else 20.0, fw_min + 1.0, fw_max - 1.0))
            iloc = max(float(yw[np.argmin(np.abs(xw - pos))]), sigma)
            p0.extend([max(iloc * f0 * 1.2, 1e-3), pos, f0])
            lo.extend([0.0, max(v0, pos - dc), fw_min])
            hi.extend([ymx * (v1 - v0) * 5.0, min(v1, pos + dc), fw_max])
            if perfil == "pseudo_voigt":
                p0.append(0.5); lo.append(0.0); hi.append(1.0)

        def _suma(x_a, *pars):
            tot = np.zeros_like(x_a, dtype=np.float64)
            for k in range(n_p):
                tot += _comp_perfil(x_a, pars[k * n_par:(k + 1) * n_par], perfil)
            return tot

        dof = len(xw) - len(p0)
        if dof <= 0:
            continue
        try:
            popt, pcov = curve_fit(_suma, xw, yw, p0=p0, sigma=np.full_like(yw, sigma),
                                   absolute_sigma=True, bounds=(lo, hi), maxfev=12000)
            perr = np.sqrt(np.maximum(np.diag(pcov), 0.0))
        except Exception as exc:
            print(f"  [Advertencia] '{esp['nombre']}': deconvolución no convergió en [{v0:.0f},{v1:.0f}] ({exc}).")
            continue

        y_fit = _suma(xw, *popt)
        res = yw - y_fit
        chi2 = float(np.sum((res / sigma) ** 2))
        chi2r = chi2 / dof
        print(f"  [Deconv] {esp['nombre']} [{v0:.0f}–{v1:.0f}] ({n_p} picos): χ² = {chi2:.1f}, χ²_r = {chi2r:.2f} (dof={dof})")

        comps = []
        for k in range(n_p):
            pk = popt[k * n_par:(k + 1) * n_par]
            ek = perr[k * n_par:(k + 1) * n_par]
            cy = _comp_perfil(xw, pk, perfil)
            comps.append((pk, cy))
            filas.append({
                "muestra": esp["nombre"], "ventana_cm1": f"{v0:.0f}-{v1:.0f}", "perfil": perfil,
                "id_comp": f"C{k+1:02d}", "posicion_cm1": round(float(pk[1]), 3),
                "err_posicion_cm1": round(float(ek[1]), 3), "fwhm_cm1": round(float(pk[2]), 3),
                "err_fwhm_cm1": round(float(ek[2]), 3), "area": round(float(pk[0]), 4),
                "err_area": round(float(ek[0]), 4), "altura_pico": round(float(np.max(cy)), 4),
                "eta": round(float(pk[3]), 4) if perfil == "pseudo_voigt" else np.nan,
                "chi2": round(chi2, 2), "chi2_red": round(chi2r, 3), "dof": dof,
            })

        if cfg.get("generar_graficos", True):
            fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.5, 6.0), sharex=True, gridspec_kw={"height_ratios": [3.2, 1.0]})
            ax1.plot(xw, yw, ".", ms=2.5, color="black", alpha=0.5, label="Experimental")
            ax1.plot(xw, y_fit, "-", color="crimson", lw=1.8, label=rf"Ajuste ($\chi^2_r$={chi2r:.2f})")
            for k, ((pk, cy), col) in enumerate(zip(comps, plt.cm.tab10(np.linspace(0, 1, max(n_p, 1)))), start=1):
                ax1.fill_between(xw, 0.0, cy, color=col, alpha=0.22)
                ax1.plot(xw, cy, "--", lw=1.0, color=col, label=f"C{k:02d}: {pk[1]:.1f} cm⁻¹")
            ax1.set(ylabel=f"Intensidad ({esp['unidad_y']})", title=f"Deconvolución — {esp['nombre']} [{v0:.0f}–{v1:.0f} cm⁻¹]")
            ax1.legend(fontsize=7.5, ncol=2); ax1.grid(True, alpha=0.3)
            ax2.axhline(0.0, color="black", ls="--", lw=0.8)
            ax2.fill_between(xw, -sigma, sigma, color="gray", alpha=0.2)
            ax2.plot(xw, res, "-", color="navy", lw=1.0)
            ax2.set(xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", ylabel="Residuos")
            ax2.grid(True, alpha=0.3)
            plt.tight_layout()
            suf = f"_v{iv}" if len(ventanas) > 1 else ""
            fig.savefig(carpeta_salida / f"deconvolucion_{esp['nombre']}{suf}.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
            plt.close(fig)

    df_dec = pd.DataFrame(filas)
    if not df_dec.empty:
        df_dec.to_csv(carpeta_salida / f"deconvolucion_{esp['nombre']}.csv", index=False)
    esp["deconvolucion"] = df_dec
    return df_dec


# ==============================================================================
# 5. QC, DIAGNÓSTICO Y COMPARACIONES (ENTRE MUESTRAS Y VS. LITERATURA)
# ==============================================================================
def control_calidad(espectros: List[Dict], cfg: Dict) -> pd.DataFrame:
    print("\n--- Control de Calidad (QC) ---")
    filas, lasers, gratings = [], set(), set()
    for esp in espectros:
        nu, yc, bl, yl, sig = esp["nu"], esp["intensidad_cruda"], esp["linea_base"], esp["intensidad_limpia"], esp["sigma_ruido"]
        snr = float(np.max(yl) / sig) if sig > 0 else np.nan
        fluor = float(_TRAPZ(np.maximum(bl, 0.0), nu)) / max(float(_TRAPZ(np.maximum(yl, 0.0), nu)), 1e-9)
        en_max = yc >= cfg.get("umbral_saturacion_frac", 0.999) * float(np.max(yc))
        racha_m, r = 0, 0
        for f in en_max:
            r = r + 1 if f else 0
            racha_m = max(racha_m, r)
        sat = racha_m >= int(cfg.get("min_puntos_meseta", 4))
        nr = int(np.sum(esp["mascara_rayos"]))
        print(f"  • {esp['nombre']:20s}: SNR={snr:5.1f} | Fluor={fluor:5.2f} | Rayos={nr} | Sat={'SÍ' if sat else 'No'}")
        meta = {**esp["metadatos"], "snr_global": round(snr, 2), "razon_fluorescencia": round(fluor, 3),
                "puntos_rayo_cosmico": nr, "saturacion_detectada": sat}
        filas.append(meta)
        for k, v in esp["metadatos"].items():
            if "laser" in k.lower(): lasers.add(v)
            if "grating" in k.lower(): gratings.add(v)
    if len(lasers) > 1:
        print(f"  [ALERTA QC] Distintos láseres detectados: {sorted(lasers)}")
    if len(gratings) > 1:
        print(f"  [ALERTA QC] Distintas grillas detectadas: {sorted(gratings)}")
    return pd.DataFrame(filas)


def graficar_diagnostico(esp: Dict, cfg: Dict, carpeta_salida: Path) -> None:
    if not cfg.get("generar_graficos", True):
        return
    nu = esp["nu"]
    fig, axes = plt.subplots(3, 1, figsize=(10.5, 8.6), sharex=True)
    axes[0].plot(nu, esp["intensidad_cruda"], color="steelblue", lw=1.1, label="Crudo")
    axes[0].plot(nu, esp["linea_base"], "--", color="darkorange", lw=1.4, label=f"Base ({cfg.get('metodo_linea_base', 'arpls')})")
    if np.any(esp["mascara_rayos"]):
        m = esp["mascara_rayos"]
        axes[0].scatter(nu[m], esp["intensidad_cruda"][m], color="red", s=24, zorder=5, label="Rayos cósmicos")
    axes[0].set(ylabel=f"Intensidad ({esp['unidad_y']})", title=f"Diagnóstico — {esp['nombre']} | 1. Crudo y línea de base")
    axes[0].legend(fontsize=8); axes[0].grid(True, alpha=0.3)

    axes[1].plot(nu, esp["intensidad_limpia"], color="black", lw=1.3, label="Preprocesado")
    _dibujar_barras_picos(axes[1], float(nu[0]), float(nu[-1]), cfg, mostrar_etiquetas=True)
    axes[1].set(ylabel=f"Intensidad ({esp['unidad_y']})", title="2. Espectro limpio y picos de referencia")
    axes[1].margins(y=0.16); axes[1].legend(fontsize=8); axes[1].grid(True, alpha=0.3)

    axes[2].plot(nu, esp["neg_d2"], color="purple", lw=1.0, label=r"$-d^2I / d\tilde{\nu}^2$")
    axes[2].axhline(0.0, color="gray", ls=":", lw=0.8)
    axes[2].set(xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", ylabel=r"$-d^2I / d\tilde{\nu}^2$",
                title="3. Segunda derivada invertida (hombros)")
    axes[2].legend(fontsize=8); axes[2].grid(True, alpha=0.3)
    plt.tight_layout()
    fig.savefig(carpeta_salida / f"diagnostico_{esp['nombre']}.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
    plt.close(fig)


def comparar_cocientes_y_corrimientos(espectros: List[Dict], cfg: Dict, carpeta_salida: Path) -> pd.DataFrame:
    tol = float(cfg.get("tol_busqueda_pico_cm1", 20.0))
    pares = cfg.get("pares_cocientes", [])
    bandas = cfg.get("bandas_corrimiento", [])
    ref_name = cfg.get("muestra_referencia") or espectros[0]["nombre"]
    esp_ref = next((e for e in espectros if e["nombre"] == ref_name), espectros[0])

    def _buscar(esp, nu_obj):
        df_d = esp.get("deconvolucion", pd.DataFrame())
        if not df_d.empty:
            d = np.abs(df_d["posicion_cm1"] - nu_obj)
            if d.min() <= tol:
                r = df_d.loc[d.idxmin()]
                return float(r["posicion_cm1"]), float(r["altura_pico"]), float(r["area"]), float(r["err_area"])
        df_i = esp.get("inventario", pd.DataFrame())
        if not df_i.empty:
            d = np.abs(df_i["posicion_cm1"] - nu_obj)
            if d.min() <= tol:
                r = df_i.loc[d.idxmin()]
                return float(r["posicion_cm1"]), float(r["intensidad"]), float(r["area_estimada"]), np.nan
        return None

    ref_pos = {b: res[0] for b in bandas if (res := _buscar(esp_ref, float(b))) is not None}
    filas = []
    for esp in espectros:
        fila: Dict = {"muestra": esp["nombre"]}
        for a, b in pares:
            etq = f"{a:.0f}/{b:.0f}"
            ra, rb = _buscar(esp, float(a)), _buscar(esp, float(b))
            if ra and rb and rb[1] > 0 and rb[2] > 0:
                ci, ca = ra[1] / rb[1], ra[2] / rb[2]
                ea = ca * np.hypot(ra[3] / ra[2], rb[3] / rb[2]) if (np.isfinite(ra[3]) and np.isfinite(rb[3]) and ra[2] > 0) else np.nan
                fila[f"I_{etq}"], fila[f"A_{etq}"], fila[f"err_A_{etq}"] = round(ci, 4), round(ca, 4), (round(ea, 4) if np.isfinite(ea) else np.nan)
            else:
                fila[f"I_{etq}"], fila[f"A_{etq}"], fila[f"err_A_{etq}"] = np.nan, np.nan, np.nan
        for b in bandas:
            rb = _buscar(esp, float(b))
            fila[f"pos_{b:.0f}_cm1"] = round(rb[0], 2) if rb else np.nan
            fila[f"delta_{b:.0f}_cm1"] = round(rb[0] - ref_pos[b], 2) if (rb and b in ref_pos) else np.nan
        filas.append(fila)

    df_rel = pd.DataFrame(filas)
    df_rel.to_csv(carpeta_salida / "comparacion_picos.csv", index=False)

    if cfg.get("generar_graficos", True) and len(espectros) >= 1 and (pares or bandas):
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.8))
        xi = np.arange(len(espectros))
        noms = [e["nombre"] for e in espectros]
        aw = 0.8 / max(len(pares), 1)
        for j, (a, b) in enumerate(pares):
            etq = f"{a:.0f}/{b:.0f}"
            v = df_rel[f"A_{etq}"].to_numpy(dtype=float)
            er = np.nan_to_num(df_rel[f"err_A_{etq}"].to_numpy(dtype=float))
            ax1.bar(xi + (j - 0.5 * (len(pares) - 1)) * aw, np.nan_to_num(v), width=aw * 0.9, yerr=er, capsize=3, label=f"Área {etq}")
        ax1.set_xticks(xi); ax1.set_xticklabels(noms, rotation=35, ha="right", fontsize=8)
        ax1.set(ylabel=r"Cociente de áreas ($A_A / A_B$)", title="1. Cocientes relativos de bandas")
        ax1.legend(fontsize=8); ax1.grid(True, axis="y", alpha=0.3)

        for b in bandas:
            c = f"delta_{b:.0f}_cm1"
            if c in df_rel and df_rel[c].notna().any():
                ax2.plot(xi, df_rel[c], "o-", lw=1.5, label=f"{b:.0f} cm⁻¹")
        ax2.axhline(0.0, color="gray", ls="--", lw=0.8)
        ax2.set_xticks(xi); ax2.set_xticklabels(noms, rotation=35, ha="right", fontsize=8)
        ax2.set(ylabel=r"Corrimiento $\Delta\tilde{\nu}$ ($\mathrm{cm}^{-1}$)", title=f"2. Corrimiento vs. '{esp_ref['nombre']}'")
        ax2.legend(fontsize=8); ax2.grid(True, alpha=0.3)
        plt.tight_layout()
        fig.savefig(carpeta_salida / "comparacion_picos.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
        plt.close(fig)
    return df_rel


def comparar_multi_espectros(espectros: List[Dict], cfg: Dict, carpeta_salida: Path) -> None:
    if not cfg.get("generar_graficos", True) or len(espectros) < 2:
        return
    nu_min = max(float(e["nu"][0]) for e in espectros)
    nu_max = min(float(e["nu"][-1]) for e in espectros)
    if nu_max <= nu_min:
        return
    dnu = min(float(np.median(np.diff(e["nu"]))) for e in espectros)
    nu_c = np.linspace(nu_min, nu_max, max(50, int(round((nu_max - nu_min) / max(dnu, 1e-4))) + 1))
    noms = [e["nombre"] for e in espectros]
    mat_y = np.vstack([np.interp(nu_c, e["nu"], e["intensidad_norm"]) for e in espectros])
    etq = espectros[0]["etiqueta_norm"]
    cols = plt.cm.viridis(np.linspace(0.06, 0.94, len(espectros)))

    # 1. Superposición + Waterfall
    h_wf = max(5.2, 0.55 * len(espectros) + 2.5)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, h_wf))
    paso = float(cfg.get("desplazamiento_waterfall", 1.05)) * max(float(np.ptp(mat_y)), 1e-6)
    for i, (nm, yi, c) in enumerate(zip(noms, mat_y, cols)):
        ax1.plot(nu_c, yi, lw=1.3, color=c, label=nm)
        ax2.plot(nu_c, yi + i * paso, lw=1.3, color=c)
        ax2.text(nu_c[-1], yi[-1] + i * paso, f"  {nm}", va="center", fontsize=8, color=c)
    _dibujar_barras_picos(ax1, nu_min, nu_max, cfg, mostrar_etiquetas=True)
    _dibujar_barras_picos(ax2, nu_min, nu_max, cfg, mostrar_etiquetas=True)
    ax1.set(xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", ylabel=etq, title="1. Superposición normalizada")
    ax1.legend(fontsize=7.5, ncol=2 if len(noms) > 8 else 1); ax1.grid(True, alpha=0.3)
    ax2.set(xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", ylabel=f"{etq} (apilado)", title="2. Espectros apilados (waterfall)")
    ax2.set_xlim(nu_min, nu_max + 0.28 * (nu_max - nu_min)); ax2.grid(True, alpha=0.3)
    plt.tight_layout()
    fig.savefig(carpeta_salida / "comparacion_espectros.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
    plt.close(fig)

    # 2. Diferencias respecto a referencia
    ref_nm = cfg.get("muestra_referencia") or noms[0]
    iref = noms.index(ref_nm) if ref_nm in noms else 0
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.axhline(0.0, color="black", ls="--", lw=0.9)
    for i, (nm, yi, c) in enumerate(zip(noms, mat_y, cols)):
        if i == iref:
            continue
        ax.plot(nu_c, yi - mat_y[iref], lw=1.2, color=c, label=f"{nm} − {noms[iref]}")
    ax.set(xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", ylabel=r"$I_{\mathrm{muestra}} - I_{\mathrm{ref}}$",
           title=f"Espectros diferencia respecto a '{noms[iref]}'")
    ax.legend(fontsize=7.5, ncol=2 if len(noms) > 7 else 1); ax.grid(True, alpha=0.3)
    plt.tight_layout()
    fig.savefig(carpeta_salida / "espectros_diferencia.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
    plt.close(fig)

    # 2b. Resta cruzada todos-contra-todos (matriz N x N: I_fila - I_columna)
    max_cruz = int(cfg.get("max_espectros_resta_cruzada", 8))
    if len(espectros) > max_cruz:
        idxs_c = np.linspace(0, len(espectros) - 1, max_cruz, dtype=int)
    else:
        idxs_c = np.arange(len(espectros), dtype=int)
    nc = len(idxs_c)
    noms_c = [noms[k] for k in idxs_c]
    mat_c = mat_y[idxs_c]
    dmax = max(float(np.max(np.abs(mat_c[:, None, :] - mat_c[None, :, :]))), 1e-6)

    fig, axes = plt.subplots(nc, nc, figsize=(max(7.5, 2.35 * nc), max(6.0, 1.75 * nc)), sharex=True)
    if nc == 1:
        axes = np.array([[axes]])
    for r in range(nc):
        for c in range(nc):
            ax_rc = axes[r, c]
            if r == c:
                ax_rc.plot(nu_c, mat_c[r], lw=1.1, color=cols[idxs_c[r]])
                ax_rc.set_facecolor("#f7f7f7")
                ax_rc.set_ylim(-0.05, 1.08)
                ax_rc.text(0.04, 0.86, "espectro", transform=ax_rc.transAxes, fontsize=6.5, color="#555555")
            else:
                diff = mat_c[r] - mat_c[c]
                ax_rc.axhline(0.0, color="#666666", ls=":", lw=0.7)
                ax_rc.fill_between(nu_c, 0.0, diff, where=(diff >= 0), color="#1f77b4", alpha=0.25, lw=0)
                ax_rc.fill_between(nu_c, 0.0, diff, where=(diff < 0), color="#d62728", alpha=0.25, lw=0)
                ax_rc.plot(nu_c, diff, lw=0.9, color="#222222")
                ax_rc.set_ylim(-1.05 * dmax, 1.05 * dmax)
            ax_rc.grid(True, alpha=0.2)
            ax_rc.set_yticks([])
            if r == 0:
                ax_rc.set_title(f"− {noms_c[c]}", fontsize=7.8, pad=4)
            if c == 0:
                ax_rc.set_ylabel(noms_c[r], fontsize=7.5, rotation=0, ha="right", va="center", labelpad=6)
            if r == nc - 1:
                ax_rc.tick_params(axis="x", labelsize=7)
    fig.suptitle(r"Resta cruzada ($I_{\mathrm{fila}} - I_{\mathrm{columna}}$): azul = mayor en fila, rojo = mayor en columna",
                 fontsize=10.5, y=1.002)
    plt.tight_layout()
    fig.savefig(carpeta_salida / "espectros_resta_cruzada.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
    plt.close(fig)

    # 3. Matrices de similitud (tamaño adaptativo para que nunca colapse)
    n = len(espectros)
    m_p = np.corrcoef(mat_y)
    nrm = np.where(np.linalg.norm(mat_y, axis=1, keepdims=True) > 0, np.linalg.norm(mat_y, axis=1, keepdims=True), 1.0)
    m_c = (mat_y @ mat_y.T) / (nrm @ nrm.T)
    m_r = np.sqrt(np.mean((mat_y[:, None, :] - mat_y[None, :, :]) ** 2, axis=2))

    pd.DataFrame(m_p, index=noms, columns=noms).to_csv(carpeta_salida / "similitud_pearson.csv")
    pd.DataFrame(m_c, index=noms, columns=noms).to_csv(carpeta_salida / "similitud_coseno.csv")
    pd.DataFrame(m_r, index=noms, columns=noms).to_csv(carpeta_salida / "similitud_rmse.csv")

    lado = max(4.8, 0.48 * n + 2.2)
    fig, axes = plt.subplots(1, 3, figsize=(3.1 * lado, lado))
    for ax, mat, tit, cm, vmin, vmax in [
        (axes[0], m_p, "Pearson (r)", "viridis", None, 1.0),
        (axes[1], m_c, "Similitud coseno", "viridis", None, 1.0),
        (axes[2], m_r, "RMSE (u.a.)", "magma_r", 0.0, None),
    ]:
        im = ax.imshow(mat, cmap=cm, vmin=vmin, vmax=vmax)
        ax.set_xticks(range(n)); ax.set_yticks(range(n))
        ax.set_xticklabels(noms, rotation=45, ha="right", fontsize=7.5)
        ax.set_yticklabels(noms, fontsize=7.5)
        ax.set_title(tit, fontsize=10)
        if n <= 12:
            for r in range(n):
                for c in range(n):
                    ax.text(c, r, f"{mat[r, c]:.2f}", ha="center", va="center", fontsize=6.5,
                            color="white" if mat[r, c] < 0.65 * np.max(mat) else "black")
        fig.colorbar(im, ax=ax, shrink=0.78)
    plt.tight_layout()
    fig.savefig(carpeta_salida / "matriz_similitud.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
    plt.close(fig)


def comparar_con_referencias(
    espectros_exp: List[Dict],
    rutas_ref: Sequence[Path],
    bandas_marcadoras: Dict[str, float],
    cfg: Dict,
    carpeta_salida: Path,
    muestras_destacadas: Optional[Sequence[str]] = None,
) -> pd.DataFrame:
    """
    Compara tus espectros experimentales contra espectros digitalizados de literatura
    y dibuja líneas verticales de bandas marcadoras (ej. Mažeikienė 2019 o Morávková 2017).
    """
    refs = []
    cfg_ref = {**cfg, "activar_despiking": False, "activar_linea_base": False, "activar_suavizado": False, "normalizar_por_exposicion": False}
    for r in rutas_ref:
        p = Path(r)
        if not p.is_file():
            print(f"  [Advertencia] Referencia no encontrada: {p}")
            continue
        er = cargar_espectro(p, cfg_ref, nombre_custom=p.stem)
        er["intensidad_norm"], _ = normalizar(er["nu"], er["intensidad_cruda"], {"modo_normalizacion": "maximo"})
        refs.append(er)

    # Seleccionar muestras experimentales a graficar (todas si <=5, o muestras_destacadas, o 4 espaciadas)
    if muestras_destacadas:
        exps_plot = [
            e for e in espectros_exp
            if e["nombre"] in muestras_destacadas
            or any(e["nombre"].startswith(m + "_") for m in muestras_destacadas)
        ]
        if not exps_plot:
            idxs = np.linspace(0, len(espectros_exp) - 1, min(4, len(espectros_exp)), dtype=int)
            exps_plot = [espectros_exp[i] for i in idxs]
    elif len(espectros_exp) <= 5:
        exps_plot = list(espectros_exp)
    else:
        idxs = np.linspace(0, len(espectros_exp) - 1, 4, dtype=int)
        exps_plot = [espectros_exp[i] for i in idxs]

    # --- Figura A: Waterfall Experimentales (sólidas) + Referencias (punteadas) + Bandas marcadoras ---
    if cfg.get("generar_graficos", True):
        todos = [(e["nombre"], e["nu"], e["intensidad_norm"], False) for e in exps_plot] + [
            (f"REF: {r['nombre']}", r["nu"], r["intensidad_norm"], True) for r in refs
        ]
        nu_lo = min(float(t[1][0]) for t in todos)
        nu_hi = max(float(t[1][-1]) for t in todos)
        rango = cfg.get("rango_espectral")
        if rango:
            nu_lo, nu_hi = max(nu_lo, rango[0]), min(nu_hi, rango[1])

        fig, ax = plt.subplots(figsize=(12.5, max(6.0, 0.85 * len(todos) + 2.2)))
        paso = 1.15
        cols_exp = plt.cm.viridis(np.linspace(0.1, 0.82, max(len(exps_plot), 1)))
        paleta_ref = ["#d62728", "#1f77b4", "#d95f02", "#984ea3", "#2ca02c", "#8c564b", "#e7298a", "#666666"]
        cols_ref = [paleta_ref[i % len(paleta_ref)] for i in range(max(len(refs), 1))]
        ie, ir = 0, 0
        for idx, (nm, nu_i, y_i, es_ref) in enumerate(todos):
            m = (nu_i >= nu_lo) & (nu_i <= nu_hi)
            yn = y_i[m] / max(float(np.max(y_i[m])), 1e-9) if np.any(m) else y_i
            nu_m = nu_i[m] if np.any(m) else nu_i
            off = idx * paso
            if es_ref:
                col = cols_ref[ir]; ir += 1
                ax.plot(nu_m, yn + off, "--", lw=1.5, color=col)
                ax.text(nu_hi + 14, off + 0.35, nm, fontsize=8, color=col, fontweight="bold", va="center")
            else:
                col = cols_exp[ie]; ie += 1
                ax.plot(nu_m, yn + off, "-", lw=1.6, color=col)
                ax.text(nu_hi + 14, off + 0.35, nm, fontsize=8.5, color=col, va="center")

        # Líneas verticales de todos los picos de referencia (CSV compilado o JSON)
        y_top = len(todos) * paso + 0.1
        if cfg.get("picos_referencia_csv"):
            _dibujar_barras_picos(ax, nu_lo, nu_hi, cfg, y_top=y_top, mostrar_etiquetas=True)
        else:
            ultima_etq = -1e9
            for _, pos_b in sorted(bandas_marcadoras.items(), key=lambda kv: kv[1]):
                if nu_lo <= pos_b <= nu_hi:
                    ax.vlines(pos_b, -0.15, y_top - 0.08, color="gray", ls=":", lw=0.75, alpha=0.6, zorder=1)
                    if pos_b - ultima_etq >= 24.0:
                        ax.text(
                            pos_b, y_top, f"{pos_b:.0f}", rotation=90, ha="center", va="bottom",
                            fontsize=7, color="#333333", zorder=6,
                            bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.4),
                        )
                        ultima_etq = pos_b

        ax.set(
            xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)",
            ylabel="Intensidad normalizada (apilada)",
            xlim=(nu_lo, nu_hi + 0.32 * (nu_hi - nu_lo)),
            ylim=(-0.15, y_top + 0.75),
            title="Comparación: Espectros Experimentales (sólida) vs. Referencias de Literatura (punteada)",
        )
        ax.set_yticks([])
        ax.grid(True, axis="x", alpha=0.2)
        plt.tight_layout()
        fig.savefig(carpeta_salida / "comparacion_vs_referencias.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
        plt.close(fig)

    # --- Tabla de similitud coseno: cada muestra experimental vs. cada espectro de referencia ---
    if not refs:
        return pd.DataFrame()
    filas_sim = []
    for e in espectros_exp:
        fila: Dict = {"muestra": e["nombre"]}
        for r in refs:
            a0 = max(float(e["nu"][0]), float(r["nu"][0]), 1000.0)  # Región diagnóstica >= 1000 cm⁻¹
            a1 = min(float(e["nu"][-1]), float(r["nu"][-1]))
            if a1 - a0 < 100.0:
                fila[r["nombre"]] = np.nan
                continue
            grid = np.linspace(a0, a1, 400)
            ye = np.interp(grid, e["nu"], e["intensidad_norm"])
            yr = np.interp(grid, r["nu"], r["intensidad_norm"])
            ye, yr = np.maximum(ye, 0.0), np.maximum(yr, 0.0)
            den = float(np.linalg.norm(ye) * np.linalg.norm(yr))
            fila[r["nombre"]] = round(float(np.dot(ye, yr) / den), 3) if den > 0 else np.nan
        filas_sim.append(fila)

    df_sim = pd.DataFrame(filas_sim)
    df_sim.to_csv(carpeta_salida / "similitud_vs_referencias.csv", index=False)
    print("\n--- Similitud coseno (1000–1700 cm⁻¹) vs. Referencias de Literatura ---")
    print(df_sim.to_string(index=False))
    return df_sim


# ==============================================================================
# 6. ANÁLISIS FOCALIZADO EN LAS 6 FORMAS DE PANI (LB, LS, EB, ES, PB, PS)
# ==============================================================================
def cargar_db_formas(ruta_json: Path) -> Dict:
    """Carga la base de datos diagnóstica de las 6 formas de PANI (bandas_formas_pani.json)."""
    with open(ruta_json, "r", encoding="utf-8") as f:
        return json.load(f)


def detectar_laser_nm(espectros: List[Dict], default_nm: int = 532) -> int:
    """Infiere el láser dominante (532 o 633 nm) desde metadatos, nombre o rango espectral."""
    conteo: Dict[int, int] = {}
    for esp in espectros:
        txt = " ".join(
            [str(esp.get("ruta", ""))] + [str(v) for k, v in esp.get("metadatos", {}).items() if "laser" in k.lower()]
        )
        m = re.search(r"(325|442|458|488|514|532|633|647|785|1064)", txt)
        if m:
            wl = int(m.group(1))
        else:
            stem = Path(esp.get("ruta", "")).stem.lower()
            if "verde" in stem:
                wl = 532
            elif re.search(r"\brojo\b", stem.split(None, 1)[-1] if " " in stem else stem):
                wl = 633
            elif len(esp.get("nu", [])) > 0:
                wl = 532 if float(esp["nu"][0]) < 500.0 else 633
            else:
                continue
        conteo[wl] = conteo.get(wl, 0) + 1
    if not conteo:
        return default_nm
    return max(conteo.items(), key=lambda kv: kv[1])[0]


def asignar_formas_a_picos(df_picos: pd.DataFrame, db_formas: Dict, laser_nm: int = 532) -> pd.DataFrame:
    """Asigna cada pico a su banda diagnóstica y formas de PANI asociadas (LB, LS, EB, ES, PB, PS)."""
    if df_picos.empty:
        return df_picos.copy()
    clave_centro = "centro_633" if abs(laser_nm - 633) < abs(laser_nm - 532) else "centro_532"
    bandas = db_formas.get("bandas", [])

    ids, nombres, modos, formas_str = [], [], [], []
    for pos in df_picos["posicion_cm1"].astype(float):
        candidatas = [b for b in bandas if b["rango_cm1"][0] <= pos <= b["rango_cm1"][1]]
        if candidatas:
            mejor = min(candidatas, key=lambda b: abs(b.get(clave_centro, 0.5 * sum(b["rango_cm1"])) - pos))
            ids.append(mejor["id"])
            nombres.append(mejor["nombre"])
            modos.append(mejor["modo"])
            formas_str.append("/".join(mejor["formas"]))
        else:
            ids.append("sin_asignar")
            nombres.append("")
            modos.append("")
            formas_str.append("")

    out = df_picos.copy()
    out["banda_id"] = ids
    out["banda_nombre"] = nombres
    out["modo_vibracional"] = modos
    out["formas_asociadas"] = formas_str
    return out


def _suma_area_ventana(df_src: pd.DataFrame, lo: float, hi: float, usar_deconv: bool) -> Tuple[float, float, float]:
    """Suma áreas (y errores en cuadratura) y calcula centro ponderado por área en [lo, hi]."""
    if df_src.empty:
        return 0.0, np.nan, np.nan
    sub = df_src[(df_src["posicion_cm1"] >= lo) & (df_src["posicion_cm1"] <= hi)]
    if sub.empty:
        return 0.0, np.nan, np.nan
    col_a = "area" if usar_deconv else "area_estimada"
    areas = sub[col_a].to_numpy(dtype=float)
    pos = sub["posicion_cm1"].to_numpy(dtype=float)
    a_tot = float(np.sum(np.maximum(areas, 0.0)))
    pos_w = float(np.sum(pos * np.maximum(areas, 0.0)) / a_tot) if a_tot > 0 else float(np.mean(pos))
    if usar_deconv and "err_area" in sub.columns:
        errs = sub["err_area"].to_numpy(dtype=float)
        err_tot = float(np.sqrt(np.sum(np.where(np.isfinite(errs), errs ** 2, 0.0))))
    else:
        err_tot = np.nan
    return a_tot, err_tot, pos_w


def _cociente_con_error(a: float, ea: float, b: float, eb: float) -> Tuple[float, float]:
    if not (np.isfinite(a) and np.isfinite(b) and b > 0):
        return np.nan, np.nan
    r = a / b
    if np.isfinite(ea) and np.isfinite(eb) and a > 0:
        er = r * float(np.hypot(ea / a, eb / b))
    else:
        er = np.nan
    return r, er


def _clasificar_forma_muestra(m: Dict, laser_nm: int) -> Tuple[str, str, str]:
    """Clasifica forma dominante y secundarias a partir de áreas y cocientes diagnósticos."""
    a_pol = m["A_polaron_ES"]
    a_im = m["A_imina_EB_PB_PS"]
    a_nh = m["A_NH_ES_PS"]
    a_q = m["A_Q_1585"]
    a_b = m["A_B_1620"]
    a_ch_q = m["A_CH_Q_SQ_1165"]
    a_ch_l = m["A_CH_B_L_1190"]
    a_phen = m["A_fenazina_1642"]
    pos_b = m["pos_8a_B_cm1"]
    pos_l = m["pos_CH_L_cm1"]
    f_l = m["f_L_CH"]
    r_pol_im = m["R_pol_im"]
    r_q_b = m["R_Q_B"]
    r_nh_im = m["R_NH_im"]

    a_ref = max(a_ch_q + a_ch_l + a_pol + a_im + a_q + a_b, 1e-9)
    frac_im = a_im / a_ref
    frac_pol = a_pol / a_ref
    frac_q = a_q / a_ref
    frac_nh = a_nh / a_ref
    frac_phen = a_phen / a_ref

    presentes: List[str] = []
    notas: List[str] = []

    # 1) Caso Leucoemeraldina dominante (sin bandas quinoides ni imina)
    if (np.isfinite(f_l) and f_l >= 0.65) and frac_im < 0.03 and frac_q < 0.08:
        es_sal = (np.isfinite(pos_b) and pos_b >= 1621.0) or (np.isfinite(pos_l) and pos_l >= 1187.0) or m["A_CN_prot_1255"] > 0
        dom = "LS (Leucoemeraldina Sal)" if es_sal else "LB (Leucoemeraldina Base)"
        presentes.append("LS" if es_sal else "LB")
        if frac_pol > 0.05:
            presentes.append("ES (traza)")
        notas.append("Sin C=N (~1480) ni C=C Q (~1585); dominan C-H B (~1190) y C-C B (~1624).")
        return dom, " + ".join(presentes), " ".join(notas)

    # 2) Formas oxidadas / semioxidadas (ES, EB, PB, PS)
    tiene_pol = frac_pol >= 0.08
    tiene_im = frac_im >= 0.03
    tiene_nh = frac_nh >= 0.03

    if tiene_pol:
        presentes.append("ES")
        if tiene_im and np.isfinite(r_pol_im):
            if r_pol_im >= 2.0:
                dom = "ES (Emeraldina Sal)"
                if tiene_nh:
                    presentes.append("PS/EB (menor)")
                else:
                    presentes.append("EB/PB (menor)")
                notas.append(f"Polarón 1330 domina sobre imina 1480 (R_pol/im={r_pol_im:.2f}).")
            elif r_pol_im >= 0.6:
                dom = "Mezcla ES + EB/PB" if not tiene_nh else "Mezcla ES + PS/EB"
                presentes.append("PS/PB" if (np.isfinite(r_q_b) and r_q_b > 1.5) else "EB")
                notas.append(f"Coexisten polarón ES (1330) e imina Q (1480) (R_pol/im={r_pol_im:.2f}).")
            else:
                dom = "EB/PB dominante + ES" if not tiene_nh else "PS/PB dominante + ES"
                presentes.insert(0, "PB/PS" if (np.isfinite(r_q_b) and r_q_b > 1.5) else "EB")
                notas.append(f"Imina 1480 supera al polarón 1330 (R_pol/im={r_pol_im:.2f}).")
        else:
            dom = "ES (Emeraldina Sal)"
            notas.append("Polarón 1330 fuerte con imina 1480 ausente o despreciable.")
    elif tiene_im or frac_q >= 0.12:
        if tiene_nh or (np.isfinite(r_nh_im) and r_nh_im >= 0.4) or (np.isfinite(pos_b) and pos_b >= 1621.0 and m["A_CN_prot_1255"] > 0):
            dom = "PS (Pernigranilina Sal / bipolarón)"
            presentes.append("PS")
            notas.append("Imina/Q fuertes + marcadores de protonación (1515/1255/1624) sin polarón 1335.")
        elif (np.isfinite(r_q_b) and r_q_b >= 1.6) or m["tiene_750_785_Q_imina"]:
            dom = "PB (Pernigranilina Base)"
            presentes.append("PB")
            notas.append("Dominan modos quinoides (1480, 1585) sobre benzenoides sin polarón.")
        else:
            dom = "EB (Emeraldina Base)"
            presentes.append("EB")
            notas.append("Coexisten anillos B y Q con imina 1475-1485, sin polarón 1335.")
    else:
        dom = "Indeterminado / baja señal"
        notas.append("Revisar SNR o deconvolución.")

    if np.isfinite(f_l) and 0.15 <= f_l < 0.65:
        presentes.append("LS/LB (parcial)")
        notas.append(f"Hombro benzenoide ~1190 presente (f_L={f_l:.2f}).")
    if frac_phen >= 0.08:
        presentes.append("fenazina/sobreox (~1642)")
        notas.append("Banda ~1642 cm⁻¹ sugiere segmentos tipo fenazina o sobreoxidación.")
    if laser_nm == 633:
        notas.append("Nota 633 nm: resonancia favorece ES/EB/PB/PS; LB/LS puede quedar oculta.")

    return dom, " + ".join(dict.fromkeys(presentes)), " ".join(notas)


def _graficar_espectros_formas(
    espectros: List[Dict],
    df_resumen: pd.DataFrame,
    cfg: Dict,
    carpeta_salida: Path,
    laser_nm: int,
) -> None:
    """Waterfall de espectros con bandas sombreadas por forma de PANI (LB, LS, EB, ES, PB, PS)."""
    if not cfg.get("generar_graficos", True):
        return
    n = len(espectros)
    if n == 0:
        return
    h = max(6.5, 0.72 * n + 2.8)
    fig, (ax_lo, ax_hi) = plt.subplots(
        1, 2, figsize=(15.5, h), gridspec_kw={"width_ratios": [1.0, 2.15]}, sharey=True
    )

    # Franjas diagnósticas clave (color-coded por forma principal)
    franjas_lo = [
        (510, 535, "#7f7f7f", "520\namina"),
        (572, 604, "#2ca02c", "588\nES/fenaz."),
        (745, 790, "#9467bd", "750–785\nPB/PS (Q)"),
        (805, 822, "#2ca02c", "814\nES"),
        (825, 842, "#17becf", "830\nLB/LS"),
        (870, 888, "#17becf", "880\nLS/ES"),
    ]
    franjas_hi = [
        (1154, 1176, "#1f77b4", "1165\nQ/SQ\n(ES/EB/PB)"),
        (1182, 1200, "#17becf", "1190\nB\n(LS/LB)"),
        (1245, 1272, "#2ca02c", "1255\nC-N+\n(ES/LS/PS)"),
        (1314, 1354, "#2ca02c", "1330\nPolarón\n(ES)"),
        (1375, 1418, "#ff7f0e", "1390\nPol.loc/\nfenaz."),
        (1458, 1494, "#9467bd", "1480\nImina C=N\n(EB/PB/PS)"),
        (1505, 1525, "#d62728", "1515\nδ(N-H)\n(ES/PS)"),
        (1572, 1600, "#9467bd", "1585\nC=C Q\n(PB/EB/ES)"),
        (1612, 1632, "#17becf", "1622\nC-C B\n(LS/ES/LB)"),
        (1636, 1654, "#8c564b", "1642\nFenaz./\nsobreox."),
    ]

    paso = 1.15
    y_top = n * paso + 0.15
    y_lim_lo, y_lim_hi = -0.15, y_top + 1.65
    ymax_span = (y_top - 0.06 - y_lim_lo) / (y_lim_hi - y_lim_lo)
    for ax, franjas in [(ax_lo, franjas_lo), (ax_hi, franjas_hi)]:
        for j, (x0, x1, col, lab) in enumerate(franjas):
            ax.axvspan(x0, x1, ymin=0.0, ymax=ymax_span, color=col, alpha=0.11, lw=0)
            y_lab = y_top + (0.72 if (j % 2 == 1) else 0.02)
            ax.text(0.5 * (x0 + x1), y_lab, lab, ha="center", va="bottom", fontsize=6.6, color=col, fontweight="bold", zorder=6)

    cols = plt.cm.viridis(np.linspace(0.06, 0.88, max(n, 1)))
    dom_map = dict(zip(df_resumen["muestra"], df_resumen["forma_dominante"]))
    for i, (esp, col) in enumerate(zip(espectros, cols)):
        nu, yn = esp["nu"], esp["intensidad_norm"]
        off = i * paso
        m_lo = (nu >= 450.0) & (nu <= 950.0)
        m_hi = (nu >= 1080.0) & (nu <= 1700.0)
        if np.any(m_lo):
            ax_lo.plot(nu[m_lo], yn[m_lo] + off, "-", lw=1.35, color=col)
        if np.any(m_hi):
            ax_hi.plot(nu[m_hi], yn[m_hi] + off, "-", lw=1.45, color=col)
            etq = f"  {esp['nombre']}  [{dom_map.get(esp['nombre'], '')}]"
            ax_hi.text(1706.0, off + 0.35, etq, va="center", fontsize=7.8, color=col, fontweight="bold")

    ax_lo.set(
        xlim=(450.0, 950.0), ylim=(-0.15, y_top + 1.65),
        xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)",
        ylabel="Intensidad normalizada (apilada)",
        title=f"Región baja (450–950 cm⁻¹) — {laser_nm} nm",
    )
    ax_hi.set(
        xlim=(1080.0, 1960.0),
        xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)",
        title=f"Región diagnóstica de formas PANI (1080–1700 cm⁻¹) — {laser_nm} nm",
    )
    ax_lo.set_yticks([])
    ax_lo.grid(True, axis="x", alpha=0.2)
    ax_hi.grid(True, axis="x", alpha=0.2)
    plt.tight_layout()
    fig.savefig(carpeta_salida / "formas_espectros_marcados.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
    plt.close(fig)


def _graficar_evolucion_formas(df_resumen: pd.DataFrame, cfg: Dict, carpeta_salida: Path, laser_nm: int) -> None:
    """Dashboard 2x2 con cocientes diagnósticos (± error) y composición relativa de marcadores."""
    if not cfg.get("generar_graficos", True):
        return
    n = len(df_resumen)
    if n == 0:
        return
    xi = np.arange(n)
    noms = df_resumen["muestra"].tolist()

    fig, axes = plt.subplots(2, 2, figsize=(max(12.5, 0.55 * n + 8.0), 9.2))
    ax1, ax2, ax3, ax4 = axes.ravel()

    # 1) R_pol_im (ES vs EB/PB) y R_NH_im (ES/PS vs EB/PB)
    v1 = df_resumen["R_pol_im"].to_numpy(dtype=float)
    e1 = np.nan_to_num(df_resumen["err_R_pol_im"].to_numpy(dtype=float))
    e1 = np.where((np.isfinite(v1)) & (e1 <= 2.0 * np.maximum(v1, 1.0)), e1, 0.0)
    v2 = df_resumen["R_NH_im"].to_numpy(dtype=float)
    e2 = np.nan_to_num(df_resumen["err_R_NH_im"].to_numpy(dtype=float))
    e2 = np.where((np.isfinite(v2)) & (e2 <= 2.0 * np.maximum(v2, 1.0)), e2, 0.0)
    w = 0.38
    ax1.bar(xi - w / 2, np.nan_to_num(v1), width=w, yerr=e1, capsize=3, color="#2ca02c", alpha=0.85, label=r"$A_{\mathrm{pol}(1330)} / A_{\mathrm{im}(1480)}$ (ES vs EB/PB)")
    ax1.bar(xi + w / 2, np.nan_to_num(v2), width=w, yerr=e2, capsize=3, color="#d62728", alpha=0.80, label=r"$A_{\mathrm{NH}(1515)} / A_{\mathrm{im}(1480)}$ (Sal vs Base)")
    ax1.axhline(1.0, color="gray", ls="--", lw=0.8)
    ax1.set_xticks(xi); ax1.set_xticklabels(noms, rotation=38, ha="right", fontsize=7.5)
    ax1.set(ylabel="Cociente de áreas", title="1. Protonación / Polarones (ES y PS vs. EB y PB)")
    ax1.legend(fontsize=7.8); ax1.grid(True, axis="y", alpha=0.3)

    # 2) R_Q_B (Quinoide vs Benzenoide)
    vq = df_resumen["R_Q_B"].to_numpy(dtype=float)
    eq = np.nan_to_num(df_resumen["err_R_Q_B"].to_numpy(dtype=float))
    eq = np.where((np.isfinite(vq)) & (eq <= 2.0 * np.maximum(vq, 1.0)), eq, 0.0)
    ax2.bar(xi, np.nan_to_num(vq), width=0.58, yerr=eq, capsize=3, color="#9467bd", alpha=0.85, label=r"$A_{Q(1585)} / A_{B(1622)}$")
    ax2.axhline(1.0, color="gray", ls="--", lw=0.8)
    ax2.set_xticks(xi); ax2.set_xticklabels(noms, rotation=38, ha="right", fontsize=7.5)
    ax2.set(ylabel=r"Cociente $A_Q / A_B$", title="2. Oxidación Quinoide (PB/PS/EB vs. LB/LS)")
    ax2.legend(fontsize=8); ax2.grid(True, axis="y", alpha=0.3)

    # 3) Fracción Leucoemeraldina f_L_CH + corrimiento del pico 8a benzenoide (1616 base vs 1624 sal)
    fl = df_resumen["f_L_CH"].to_numpy(dtype=float)
    ax3.bar(xi, np.nan_to_num(fl), width=0.55, color="#17becf", alpha=0.8, label=r"$f_L = A_{1190} / (A_{1165} + A_{1190})$")
    ax3.set_ylim(0.0, 1.12)
    ax3.set_xticks(xi); ax3.set_xticklabels(noms, rotation=38, ha="right", fontsize=7.5)
    ax3.set(ylabel="Fracción benzenoide (1190 cm⁻¹)", title="3. Marcador Leucoemeraldina (f_L) y corrimiento 8a (Base vs Sal)")
    ax3.grid(True, axis="y", alpha=0.3)
    ax3b = ax3.twinx()
    pb = df_resumen["pos_8a_B_cm1"].to_numpy(dtype=float)
    ax3b.plot(xi, pb, "o-", color="#333333", lw=1.4, ms=4.5, label=r"Posición 8a B ($\mathrm{cm}^{-1}$)")
    ax3b.axhline(1620.0, color="#d62728", ls=":", lw=0.9, label="Umbral Base (~1616) / Sal (~1624)")
    ax3b.set_ylabel(r"Posición pico 8a B ($\mathrm{cm}^{-1}$)", color="#333333")
    h1, l1 = ax3.get_legend_handles_labels()
    h2, l2 = ax3b.get_legend_handles_labels()
    ax3.legend(h1 + h2, l1 + l2, fontsize=7.2, loc="upper left")

    # 4) Composición relativa apilada de las 7 bandas marcadoras clave
    cols_comp = [
        ("A_CH_B_L_1190", "#17becf", "1190 C-H B (LS/LB)"),
        ("A_polaron_ES", "#2ca02c", "1330 Polarón (ES)"),
        ("A_pol_loc_1385", "#ff7f0e", "1390 Pol.loc/fenaz."),
        ("A_imina_EB_PB_PS", "#9467bd", "1480 Imina C=N (EB/PB/PS)"),
        ("A_NH_ES_PS", "#d62728", "1515 δ(N-H) (ES/PS)"),
        ("A_Q_1585", "#1f77b4", "1585 C=C Q (PB/EB/ES)"),
        ("A_B_1620", "#7f7f7f", "1622 C-C B (LS/ES/LB)"),
        ("A_fenazina_1642", "#8c564b", "1642 Fenazina/sobreox."),
    ]
    mat = np.column_stack([np.nan_to_num(df_resumen[c].to_numpy(dtype=float)) for c, _, _ in cols_comp])
    tot = np.maximum(mat.sum(axis=1, keepdims=True), 1e-9)
    frac = 100.0 * mat / tot
    bottom = np.zeros(n)
    for j, (_, col, lab) in enumerate(cols_comp):
        if np.any(frac[:, j] > 0.5):
            ax4.bar(xi, frac[:, j], bottom=bottom, width=0.68, color=col, alpha=0.88, label=lab)
            bottom += frac[:, j]
    ax4.set_xticks(xi); ax4.set_xticklabels(noms, rotation=38, ha="right", fontsize=7.5)
    ax4.set(ylabel="% del área de marcadores", ylim=(0, 105), title=f"4. Peso relativo de bandas marcadoras ({laser_nm} nm)")
    ax4.legend(fontsize=7.0, ncol=2, loc="upper right"); ax4.grid(True, axis="y", alpha=0.3)

    plt.suptitle(f"Evolución de Formas de Polianilina (LB, LS, EB, ES, PB, PS) — Láser {laser_nm} nm", fontsize=12, fontweight="bold")
    plt.tight_layout()
    fig.savefig(carpeta_salida / "formas_evolucion_indices.png", dpi=cfg["dpi_figuras"], bbox_inches="tight")
    plt.close(fig)


def analizar_formas_pani(
    espectros: List[Dict],
    db_formas: Dict,
    cfg: Dict,
    carpeta_salida: Path,
    laser_nm: Optional[int] = None,
) -> pd.DataFrame:
    """
    Extrae las áreas deconvolucionadas (y sus errores) de las bandas diagnósticas de
    LB, LS, EB, ES, PB y PS, calcula cocientes con propagación de errores, clasifica
    cada muestra y genera tablas + figuras focalizadas en formas.
    """
    if not espectros:
        print("\n[Advertencia] No hay espectros cargados para analizar formas PANI.")
        return pd.DataFrame()
    wl = laser_nm or detectar_laser_nm(espectros, default_nm=532)
    filas_resumen = []
    picos_asignados = []

    for esp in espectros:
        df_dec = esp.get("deconvolucion", pd.DataFrame())
        df_inv = esp.get("inventario", pd.DataFrame())
        usar_dec = not df_dec.empty
        df_hi = df_dec if usar_dec else df_inv

        # Guardar tabla completa de picos asignados a formas (deconvolución en 1100-1700 + inventario < 1100)
        partes = []
        if not df_inv.empty:
            inv_lo = df_inv[df_inv["posicion_cm1"] < 1100.0].copy()
            if not inv_lo.empty:
                inv_lo.insert(0, "muestra", esp["nombre"])
                inv_lo["origen"] = "deteccion_baja_freq"
                partes.append(asignar_formas_a_picos(inv_lo, db_formas, laser_nm=wl))
        if usar_dec:
            dec_asig = asignar_formas_a_picos(df_dec, db_formas, laser_nm=wl)
            dec_asig["origen"] = "deconvolucion_1100_1700"
            partes.append(dec_asig)
        elif not df_inv.empty:
            inv_hi = df_inv[df_inv["posicion_cm1"] >= 1100.0].copy()
            if not inv_hi.empty:
                inv_hi.insert(0, "muestra", esp["nombre"])
                inv_hi["origen"] = "deteccion_1100_1700"
                partes.append(asignar_formas_a_picos(inv_hi, db_formas, laser_nm=wl))
        if partes:
            picos_asignados.append(pd.concat(partes, ignore_index=True))

        # Extraer áreas en cada ventana diagnóstica de formas PANI
        a_ch_q, e_ch_q, p_ch_q = _suma_area_ventana(df_hi, 1150.0, 1178.0, usar_dec)
        a_ch_l, e_ch_l, p_ch_l = _suma_area_ventana(df_hi, 1180.0, 1202.0, usar_dec)
        a_cn_am, e_cn_am, _ = _suma_area_ventana(df_hi, 1210.0, 1236.0, usar_dec)
        a_cn_pr, e_cn_pr, _ = _suma_area_ventana(df_hi, 1240.0, 1276.0, usar_dec)
        a_pol, e_pol, p_pol = _suma_area_ventana(df_hi, 1310.0, 1360.0, usar_dec)
        a_ploc, e_ploc, _ = _suma_area_ventana(df_hi, 1365.0, 1425.0, usar_dec)
        a_im, e_im, p_im = _suma_area_ventana(df_hi, 1450.0, 1496.0, usar_dec)
        a_nh, e_nh, _ = _suma_area_ventana(df_hi, 1500.0, 1530.0, usar_dec)
        a_q, e_q, p_q = _suma_area_ventana(df_hi, 1570.0, 1604.0, usar_dec)
        a_b, e_b, p_b = _suma_area_ventana(df_hi, 1606.0, 1633.0, usar_dec)
        a_phen, e_phen, _ = _suma_area_ventana(df_hi, 1635.0, 1658.0, usar_dec)

        # Marcadores de baja frecuencia (desde inventario)
        inv_pos = df_inv["posicion_cm1"].to_numpy(dtype=float) if not df_inv.empty else np.array([])
        tiene_750_785 = bool(np.any((inv_pos >= 742.0) & (inv_pos <= 792.0)))
        tiene_814 = bool(np.any((inv_pos >= 804.0) & (inv_pos <= 823.0)))
        tiene_830_880 = bool(np.any(((inv_pos >= 825.0) & (inv_pos <= 845.0)) | ((inv_pos >= 868.0) & (inv_pos <= 890.0))))

        # Cocientes diagnósticos con propagación de errores
        r_pol_im, er_pol_im = _cociente_con_error(a_pol, e_pol, a_im, e_im)
        r_q_b, er_q_b = _cociente_con_error(a_q, e_q, a_b, e_b)
        r_nh_im, er_nh_im = _cociente_con_error(a_nh, e_nh, a_im, e_im)
        f_l_ch = a_ch_l / (a_ch_q + a_ch_l) if (a_ch_q + a_ch_l) > 0 else np.nan

        chi2r = float(df_dec["chi2_red"].iloc[0]) if (usar_dec and "chi2_red" in df_dec.columns) else np.nan

        fila = {
            "muestra": esp["nombre"],
            "laser_nm": wl,
            "chi2_red": round(chi2r, 3) if np.isfinite(chi2r) else np.nan,
            "pos_CH_Q_cm1": round(p_ch_q, 1) if np.isfinite(p_ch_q) else np.nan,
            "pos_CH_L_cm1": round(p_ch_l, 1) if np.isfinite(p_ch_l) else np.nan,
            "pos_polaron_cm1": round(p_pol, 1) if np.isfinite(p_pol) else np.nan,
            "pos_imina_cm1": round(p_im, 1) if np.isfinite(p_im) else np.nan,
            "pos_8a_Q_cm1": round(p_q, 1) if np.isfinite(p_q) else np.nan,
            "pos_8a_B_cm1": round(p_b, 1) if np.isfinite(p_b) else np.nan,
            "A_CH_Q_SQ_1165": round(a_ch_q, 2),
            "A_CH_B_L_1190": round(a_ch_l, 2),
            "A_CN_amina_1220": round(a_cn_am, 2),
            "A_CN_prot_1255": round(a_cn_pr, 2),
            "A_polaron_ES": round(a_pol, 2),
            "A_pol_loc_1385": round(a_ploc, 2),
            "A_imina_EB_PB_PS": round(a_im, 2),
            "A_NH_ES_PS": round(a_nh, 2),
            "A_Q_1585": round(a_q, 2),
            "A_B_1620": round(a_b, 2),
            "A_fenazina_1642": round(a_phen, 2),
            "R_pol_im": round(r_pol_im, 3) if np.isfinite(r_pol_im) else np.nan,
            "err_R_pol_im": round(er_pol_im, 3) if np.isfinite(er_pol_im) else np.nan,
            "R_Q_B": round(r_q_b, 3) if np.isfinite(r_q_b) else np.nan,
            "err_R_Q_B": round(er_q_b, 3) if np.isfinite(er_q_b) else np.nan,
            "R_NH_im": round(r_nh_im, 3) if np.isfinite(r_nh_im) else np.nan,
            "err_R_NH_im": round(er_nh_im, 3) if np.isfinite(er_nh_im) else np.nan,
            "f_L_CH": round(f_l_ch, 3) if np.isfinite(f_l_ch) else np.nan,
            "tiene_750_785_Q_imina": tiene_750_785,
            "tiene_814_ES": tiene_814,
            "tiene_830_880_B_L": tiene_830_880,
        }
        dom, pres, nota = _clasificar_forma_muestra(fila, wl)
        fila["forma_dominante"] = dom
        fila["formas_presentes"] = pres
        fila["notas_diagnostico"] = nota
        filas_resumen.append(fila)

    df_res = pd.DataFrame(filas_resumen)
    df_res.to_csv(carpeta_salida / "formas_resumen.csv", index=False)
    if picos_asignados:
        pd.concat(picos_asignados, ignore_index=True).to_csv(
            carpeta_salida / "formas_picos_asignados.csv", index=False
        )

    _graficar_espectros_formas(espectros, df_res, cfg, carpeta_salida, wl)
    _graficar_evolucion_formas(df_res, cfg, carpeta_salida, wl)

    cols_print = ["muestra", "chi2_red", "R_pol_im", "R_Q_B", "f_L_CH", "pos_8a_B_cm1", "forma_dominante"]
    print(f"\n--- Resumen de Formas PANI (LB, LS, EB, ES, PB, PS) — Láser {wl} nm ---")
    print(df_res[cols_print].to_string(index=False))
    return df_res


def graficar_cascada_por_forma(
    espectros: List[Dict],
    cfg: Dict,
    carpeta_salida: Path,
    laser_nm: Optional[int] = None,
) -> None:
    """Grilla 3x2 (PB/PS, EB/ES, LB/LS) con la misma cascada y barras verticales de cada forma."""
    if not espectros:
        return
    fuente_csv = cfg.get("picos_referencia_csv")
    if not fuente_csv:
        return
    wl = laser_nm or cfg.get("laser_nm_activo") or detectar_laser_nm(espectros)
    picos_todos = cargar_picos_csv(Path(fuente_csv), wl)

    disposicion = [
        ("PB", "Pernigranilina Base (PB)"),
        ("PS", "Pernigranilina Sal (PS)"),
        ("EB", "Emeraldina Base (EB)"),
        ("ES", "Emeraldina Sal (ES)"),
        ("LB", "Leucoemeraldina Base (LB)"),
        ("LS", "Leucoemeraldina Sal (LS)"),
    ]

    nu_lo = min(float(e["nu"][0]) for e in espectros)
    nu_hi = max(float(e["nu"][-1]) for e in espectros)
    paso = float(cfg.get("desplazamiento_waterfall", 1.15))
    n = len(espectros)
    y_top = n * paso + 0.15

    h_fig = max(10.5, 1.35 * n + 6.5)
    fig, axes = plt.subplots(3, 2, figsize=(16.0, h_fig), sharex=True, sharey=True)
    cols = plt.cm.viridis(np.linspace(0.08, 0.88, max(n, 1)))

    for ax, (forma_cod, forma_tit) in zip(axes.flat, disposicion):
        col_forma = _COLOR_ESPECIE_PICO.get(forma_cod, "#444444")
        for i, (esp, col) in enumerate(zip(espectros, cols)):
            nu_i = esp["nu"]
            yn = esp["intensidad_norm"] / max(float(np.max(esp["intensidad_norm"])), 1e-9)
            off = i * paso
            ax.plot(nu_i, yn + off, "-", lw=1.25, color=col)
            ax.text(nu_hi + 12.0, off + 0.35, esp["nombre"], va="center", fontsize=7.2, color=col)

        picos_forma = [
            (pos, nom, tier)
            for pos, esp_c, nom, tier in picos_todos
            if esp_c == forma_cod and nu_lo <= pos <= nu_hi
        ]
        # Dibujar barras diferenciando jerarquía diagnóstica
        etiquetados: List[float] = []
        # Primero líneas (terminan justo debajo de las etiquetas en y_top), luego etiquetas priorizando Primary_Unique
        y_line_hi = y_top - 0.08
        for pos, _, tier in picos_forma:
            if tier == "Primary_Unique":
                ax.vlines(pos, -0.15, y_line_hi, color=col_forma, ls="--", lw=1.35, alpha=0.90, zorder=2)
            elif tier == "Group_Coordinate":
                ax.vlines(pos, -0.15, y_line_hi, color=col_forma, ls="--", lw=0.95, alpha=0.60, zorder=1)
            else:
                ax.vlines(pos, -0.15, y_line_hi, color=col_forma, ls=":", lw=0.80, alpha=0.35, zorder=1)

        orden_prioridad = {"Primary_Unique": 0, "Group_Coordinate": 1, "Secondary_Shared": 2}
        for pos, _, tier in sorted(picos_forma, key=lambda t: (orden_prioridad.get(t[2], 2), t[0])):
            if all(abs(pos - prev) >= 22.0 for prev in etiquetados):
                es_prim = tier == "Primary_Unique"
                es_sec = tier == "Secondary_Shared"
                txt = f"{pos:.0f}*" if es_prim else f"{pos:.0f}"
                ax.text(
                    pos,
                    y_top,
                    txt,
                    rotation=90,
                    ha="center",
                    va="bottom",
                    fontsize=7.3 if es_prim else (6.5 if es_sec else 6.9),
                    color=col_forma,
                    alpha=1.0 if es_prim else (0.55 if es_sec else 0.85),
                    fontweight="bold" if es_prim else "normal",
                    zorder=6,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.3),
                )
                etiquetados.append(pos)

        ax.set_title(f"{forma_tit} ({wl} nm)", fontsize=10.5, fontweight="bold", color=col_forma)
        ax.set_xlim(nu_lo, nu_hi + 0.30 * (nu_hi - nu_lo))
        ax.set_ylim(-0.15, y_top + 0.92)
        ax.set_yticks([])
        ax.grid(True, axis="x", alpha=0.2)

    for ax in axes[2, :]:
        ax.set_xlabel(r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", fontsize=10)
    for ax in axes[:, 0]:
        ax.set_ylabel("Intensidad normalizada (apilada)", fontsize=9.5)

    fig.suptitle(
        "Barras gruesas (*): marcador primario diagnóstico  |  Guion medio: eje Sal/Base o bipolarón  |  Punteada tenue: banda compartida",
        fontsize=9.5,
        color="#333333",
        y=0.995,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.985])
    out_path = carpeta_salida / "cascada_formas_3x2.png"
    fig.savefig(out_path, dpi=cfg.get("dpi_figuras", 150), bbox_inches="tight")
    plt.close(fig)
    print(f"Gráfico 3x2 guardado en: {out_path}")
