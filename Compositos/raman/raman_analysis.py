#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Análisis de espectros Raman (Horiba LabSpec) focalizado en las 6 formas de la
polianilina: LB, LS, EB, ES, PB y PS.

Organizado en celdas `# %%` cortas y legibles.
Toda la matemática y graficación vive en `raman_core.py`; acá solo elegís la
serie a analizar (o pasás archivos por consola).

Uso:
  - Interactivo: corré celda por celda en VS Code / Spyder.
  - Consola:     python raman_analysis.py                     (usa SERIE por defecto)
                 python raman_analysis.py --serie rojo_633    (o marron_532)
                 python raman_analysis.py archivo1.txt ...
"""

# %% 1. CONFIGURACIÓN — Editá solo esta celda
import sys
from pathlib import Path
import pandas as pd

import raman_core as rc

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "ramans" / "txt"
REF_DIR = BASE_DIR / "referencias_literatura"

# Elegí qué serie experimental analizar: "marron_532" o "rojo_633"
SERIE = "marron_532"

# Permitir elegir serie por línea de comandos: --serie rojo_633
_args_extra = []
if __name__ == "__main__" and len(sys.argv) > 1:
    i = 1
    while i < len(sys.argv):
        if sys.argv[i] == "--serie" and i + 1 < len(sys.argv):
            SERIE = sys.argv[i + 1]
            i += 2
        else:
            _args_extra.append(Path(sys.argv[i]))
            i += 1

# Base de datos unificada de las 6 formas (LB, LS, EB, ES, PB, PS)
DB_FORMAS_JSON = REF_DIR / "bandas_formas_pani.json"

if SERIE == "rojo_633":
    LASER_NM = 633
    CARPETA_SALIDA = BASE_DIR / "resultados_raman" / "rojo_633"
    ARCHIVOS_EXP = sorted(DATA_DIR.glob("pani_rojo*633nm*.txt"))
    BANDAS_REF_JSON = REF_DIR / "bandas_referencia_633nm_mazeikiene2019.json"
    ARCHIVOS_REF = [
        REF_DIR / "ref_c_emeraldina_647nm.txt",
        REF_DIR / "ref_d_pernigranilina_647nm.txt",
        REF_DIR / "ref_fig1_K2SO4_EB_625nm.txt",
        REF_DIR / "ref_fig1_K2SO4_PB_625nm.txt",
        REF_DIR / "ref_fig4_pani_pss_hidrogel_647nm.txt",
    ]
    MUESTRAS_DESTACADAS = [
        "pani_rojo_ini",
        "pani_rojo_1",
        "pani_rojo4",
        "pani_rojo6",
        "pani_rojo_azul",
    ]
else:
    LASER_NM = 532
    CARPETA_SALIDA = BASE_DIR / "resultados_raman" / "marron_532"
    ARCHIVOS_EXP = sorted(DATA_DIR.glob("pani_marron*532nm*.txt"))
    BANDAS_REF_JSON = REF_DIR / "bandas_referencia_532nm_mazeikiene2019.json"
    ARCHIVOS_REF = [
        REF_DIR / "ref_a_leucoemeraldina_458nm.txt",
        REF_DIR / "ref_b_emeraldina_458nm.txt",
        REF_DIR / "ref_fig1_K2SO4_EB_583nm.txt",
        REF_DIR / "ref_fig1_K2SO4_PB_583nm.txt",
        REF_DIR / "ref_fig4_pani_pss_hidrogel_647nm.txt",
    ]
    MUESTRAS_DESTACADAS = [
        "pani_marron_ini_8s",
        "pani_marron_1",
        "pani_marron_4",
        "pani_marron_6",
        "pani_marron_azulfinal",
    ]

if _args_extra:
    ARCHIVOS_EXP = _args_extra
    LASER_NM = None  # se autodetecta de los archivos

# Calibración opcional de silicio (520.7 cm⁻¹); dejar None si no se usa
ARCHIVO_SILICIO = None

# --- Parámetros físicos y de procesamiento ---
CONFIG = {
    # Recorte espectral y normalización
    "rango_espectral": (400.0, 1750.0),
    "normalizar_por_exposicion": True,
    "modo_normalizacion": "maximo",         # "maximo", "area", "vector", "pico_ref", "ninguna"

    # Preprocesamiento
    "activar_despiking": True,
    "despike_umbral_z": 6.0,
    "activar_linea_base": True,
    "metodo_linea_base": "arpls",           # "arpls", "als", "modpoly"
    "als_lam": 1e5,
    "activar_suavizado": True,
    "savgol_ventana": 9,
    "savgol_orden": 3,

    # Detección dual de picos (prominencia + segunda derivada)
    "k_altura": 5.0,
    "k_prominencia": 4.0,
    "k_d2": 3.5,
    "distancia_min_cm1": 8.0,
    "tol_asignacion_cm1": 15.0,

    # Deconvolución (ajusta con σ empírico -> reporta χ² y χ²_r)
    # Semillas ancladas en las bandas diagnósticas de las 6 formas (LB, LS, EB, ES, PB, PS)
    "activar_deconvolucion": True,
    "perfil_deconvolucion": "pseudo_voigt", # "lorentziana", "gaussiana", "pseudo_voigt"
    "ventanas_deconvolucion": [(1100.0, 1700.0)],
    "delta_centro_cm1": 10.0,
    "fwhm_limites_cm1": (6.0, 85.0),
    "semillas_manuales": [1165.0, 1190.0, 1255.0, 1330.0, 1482.0, 1515.0, 1585.0, 1624.0, 1642.0],

    # Comparación entre muestras (cocientes clásicos de formas PANI)
    "muestra_referencia": None,             # None usa la primera muestra de la lista
    "pares_cocientes": [(1330.0, 1485.0), (1585.0, 1622.0), (1515.0, 1485.0)],
    "bandas_corrimiento": [1165.0, 1190.0, 1330.0, 1485.0, 1585.0, 1622.0],
    "dpi_figuras": 150,
}


# %% 2. CARGA, PREPROCESAMIENTO Y CONTROL DE CALIDAD (QC)
CARPETA_SALIDA.mkdir(parents=True, exist_ok=True)
bandas_ref = rc.cargar_bandas_json(BANDAS_REF_JSON)
db_formas = rc.cargar_db_formas(DB_FORMAS_JSON)
delta_si = rc.calibrar_silicio(ARCHIVO_SILICIO, CONFIG) if ARCHIVO_SILICIO else 0.0

espectros = []
for ruta, nombre in rc.asignar_nombres_unicos(ARCHIVOS_EXP):
    esp = rc.cargar_espectro(ruta, CONFIG, nombre_custom=nombre)
    esp["nu"] = esp["nu"] + delta_si
    rc.preprocesar(esp, CONFIG)
    espectros.append(esp)

    pd.DataFrame({
        "desplazamiento_cm1": esp["nu"],
        "intensidad_cruda": esp["intensidad_cruda"],
        "linea_base": esp["linea_base"],
        "intensidad_limpia": esp["intensidad_limpia"],
        "intensidad_norm": esp["intensidad_norm"],
    }).to_csv(CARPETA_SALIDA / f"preprocesado_{nombre}.csv", index=False)

laser_detectado = LASER_NM or rc.detectar_laser_nm(espectros)
print(f"Serie '{SERIE}' ({laser_detectado} nm): cargados {len(espectros)} espectros.")
df_qc = rc.control_calidad(espectros, CONFIG)
df_qc.to_csv(CARPETA_SALIDA / "metadatos_horiba.csv", index=False)


# %% 3. DETECCIÓN DE PICOS, DIAGNÓSTICOS Y DECONVOLUCIÓN (χ² / χ²_r)
inventarios = []
for esp in espectros:
    df_inv = rc.detectar_picos(esp, CONFIG, bandas_ref)
    rc.graficar_diagnostico(esp, CONFIG, CARPETA_SALIDA)
    if not df_inv.empty:
        df_tmp = df_inv.copy()
        df_tmp.insert(0, "muestra", esp["nombre"])
        inventarios.append(df_tmp)

    if CONFIG.get("activar_deconvolucion", True):
        rc.deconvolucionar(esp, CONFIG, CARPETA_SALIDA)

if inventarios:
    pd.concat(inventarios, ignore_index=True).to_csv(CARPETA_SALIDA / "inventario_lineas.csv", index=False)


# %% 4. ANÁLISIS DE LAS 6 FORMAS DE PANI (LB, LS, EB, ES, PB, PS)
df_formas = rc.analizar_formas_pani(
    espectros=espectros,
    db_formas=db_formas,
    cfg=CONFIG,
    carpeta_salida=CARPETA_SALIDA,
    laser_nm=laser_detectado,
)


# %% 5. COMPARACIÓN ENTRE MUESTRAS Y CONTRA REFERENCIAS DE LITERATURA
rc.comparar_cocientes_y_corrimientos(espectros, CONFIG, CARPETA_SALIDA)
rc.comparar_multi_espectros(espectros, CONFIG, CARPETA_SALIDA)

df_sim_ref = rc.comparar_con_referencias(
    espectros_exp=espectros,
    rutas_ref=ARCHIVOS_REF,
    bandas_marcadoras=bandas_ref,
    cfg=CONFIG,
    carpeta_salida=CARPETA_SALIDA,
    muestras_destacadas=MUESTRAS_DESTACADAS,
)

print(f"\nListo. Resultados de '{SERIE}' guardados en: {CARPETA_SALIDA}")
