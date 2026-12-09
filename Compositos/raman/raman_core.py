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
               lam: float = 1e5, p: float = 0.01, orden: int = 4) -> np.ndarray:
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
            cfg.get("als_lam", 1e5), cfg.get("als_p", 0.01), cfg.get("modpoly_orden", 4),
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
    df_inv = esp["inventario"]
    for met, (col, mk) in {"Ambos": ("crimson", "o"), "Solo_Prominencia": ("teal", "^"),
                           "Solo_2daDerivada (posible hombro)": ("darkorange", "s")}.items():
        sub = df_inv[df_inv["metodo_deteccion"] == met]
        if sub.empty:
            continue
        axes[1].scatter(sub["posicion_cm1"], sub["intensidad"], color=col, marker=mk, s=34, zorder=5, label=met)
        for _, r in sub.iterrows():
            axes[1].annotate(f"{r['posicion_cm1']:.0f}", (r["posicion_cm1"], r["intensidad"]),
                             textcoords="offset points", xytext=(0, 6), ha="center", fontsize=7, color=col)
    axes[1].set(ylabel=f"Intensidad ({esp['unidad_y']})", title="2. Espectro limpio y detección dual")
    axes[1].margins(y=0.14); axes[1].legend(fontsize=8); axes[1].grid(True, alpha=0.3)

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

    if len(espectros) >= 1 and (pares or bandas):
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
    if len(espectros) < 2:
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

    # Líneas verticales de bandas marcadoras del JSON (evitando superposición de etiquetas)
    y_top = len(todos) * paso + 0.1
    ultima_etq = -1e9
    for _, pos_b in sorted(bandas_marcadoras.items(), key=lambda kv: kv[1]):
        if nu_lo <= pos_b <= nu_hi:
            ax.axvline(pos_b, color="gray", ls=":", lw=0.75, alpha=0.6)
            if pos_b - ultima_etq >= 24.0:
                ax.text(pos_b, y_top, f"{pos_b:.0f}", rotation=90, ha="center", va="bottom", fontsize=7, color="#444444")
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
