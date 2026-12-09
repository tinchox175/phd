#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Análisis de espectros Raman (Horiba LabSpec) y comparación con literatura.

Este script está organizado en celdas `# %%` cortas y legibles.
Toda la matemática pesada vive en `raman_core.py`; acá solo configurás qué
archivos experimentales y qué referencias querés comparar.

Uso:
  - Interactivo: corré celda por celda en VS Code / Spyder.
  - Consola:     python3 raman_analysis.py [opcional: archivos.txt ...]
"""

# %% 1. CONFIGURACIÓN — Editá solo esta celda
import sys
from pathlib import Path
import pandas as pd

import raman_core as rc

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "ramans" / "txt"
REF_DIR = BASE_DIR / "referencias_literatura"
CARPETA_SALIDA = BASE_DIR / "resultados_raman"

# --- A) Tus espectros experimentales (filtrados por mismo láser) ---
ARCHIVOS_EXP = sorted(DATA_DIR.glob("pani_marron*532nm*.txt"))
# Ejemplo para la serie roja (633 nm):
# ARCHIVOS_EXP = sorted(DATA_DIR.glob("pani_rojo*633nm*.txt"))

# --- B) Espectros de referencia de literatura para comparar ---
# Agregá o comentá líneas para elegir contra qué papers comparar:
ARCHIVOS_REF = [
    REF_DIR / "ref_b_emeraldina_458nm.txt",        # EB polvo (458 nm, cercano a 532 nm)
    REF_DIR / "ref_fig1_K2SO4_EB_583nm.txt",       # EB en K2SO4 (583 nm)
    REF_DIR / "ref_fig1_K2SO4_PB_583nm.txt",       # PB en K2SO4 (583 nm)
    REF_DIR / "ref_fig4_pani_pss_hidrogel_647nm.txt",  # PANI-PSS hidrogel (647 nm)
    # --- Otras referencias disponibles en referencias_literatura/ ---
    # REF_DIR / "ref_a_leucoemeraldina_458nm.txt",
    # REF_DIR / "ref_c_emeraldina_647nm.txt",
    # REF_DIR / "ref_d_pernigranilina_647nm.txt",
    # REF_DIR / "ref_fig1_K2SO4_EB_488nm.txt",
    # REF_DIR / "ref_fig1_K2SO4_PB_488nm.txt",
    # REF_DIR / "ref_fig1_K2SO4_EB_625nm.txt",
    # REF_DIR / "ref_fig1_K2SO4_PB_625nm.txt",
    # REF_DIR / "ref_fig1_K2SO4_EB_753nm.txt",
    # REF_DIR / "ref_fig1_K2SO4_PB_753nm.txt",
    # REF_DIR / "ref_fig1_1064nm_A_PANI_ES.txt",
    # REF_DIR / "ref_fig1_1064nm_E_PANI_EB.txt",
    # REF_DIR / "ref_fig1_1064nm_F_PANI_PB.txt",
]

# Muestras experimentales que se dibujan apiladas en `comparacion_vs_referencias.png`
# (poné None para elegir 4 muestras espaciadas automáticamente)
MUESTRAS_DESTACADAS = [
    "pani_marron_ini_8s",
    "pani_marron_1",
    "pani_marron_4",
    "pani_marron_medio",
    "pani_marron_azulfinal",
]

# --- C) Tabla de bandas marcadoras (asignación automática + líneas verticales) ---
BANDAS_REF_JSON = REF_DIR / "bandas_referencia_532nm_mazeikiene2019.json"
# Otras tablas disponibles:
# BANDAS_REF_JSON = REF_DIR / "bandas_referencia_633nm_mazeikiene2019.json"
# BANDAS_REF_JSON = REF_DIR / "bandas_referencia_moravkova2017.json"

# Calibración opcional de silicio (520.7 cm⁻¹); dejar None si no se usa
ARCHIVO_SILICIO = None

# --- D) Parámetros físicos y de procesamiento ---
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
    "activar_deconvolucion": True,
    "perfil_deconvolucion": "pseudo_voigt", # "lorentziana", "gaussiana", "pseudo_voigt"
    "ventanas_deconvolucion": [(1100.0, 1700.0)],
    "semillas_manuales": [],                # ej. [1165, 1220, 1335, 1485, 1590]

    # Comparación entre tus muestras
    "muestra_referencia": None,             # None usa la primera muestra de la lista
    "pares_cocientes": [(1485.0, 1165.0), (1335.0, 1590.0)],
    "bandas_corrimiento": [1165.0, 1335.0, 1485.0, 1590.0],
    "dpi_figuras": 150,
}

# Permitir pasar archivos por línea de comandos sin tocar el script
if __name__ == "__main__" and len(sys.argv) > 1:
    ARCHIVOS_EXP = [Path(a) for a in sys.argv[1:]]


# %% 2. CARGA, PREPROCESAMIENTO Y CONTROL DE CALIDAD (QC)
CARPETA_SALIDA.mkdir(parents=True, exist_ok=True)
bandas_ref = rc.cargar_bandas_json(BANDAS_REF_JSON)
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

print(f"Cargados {len(espectros)} espectros experimentales (bandas: {BANDAS_REF_JSON.name}).")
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


# %% 4. COMPARACIÓN ENTRE TUS MUESTRAS (COCIENTES, CORRIMIENTOS Y SIMILITUD)
rc.comparar_cocientes_y_corrimientos(espectros, CONFIG, CARPETA_SALIDA)
rc.comparar_multi_espectros(espectros, CONFIG, CARPETA_SALIDA)


# %% 5. COMPARACIÓN CONTRA REFERENCIAS DE LITERATURA
df_sim_ref = rc.comparar_con_referencias(
    espectros_exp=espectros,
    rutas_ref=ARCHIVOS_REF,
    bandas_marcadoras=bandas_ref,
    cfg=CONFIG,
    carpeta_salida=CARPETA_SALIDA,
    muestras_destacadas=MUESTRAS_DESTACADAS,
)

print(f"\nListo. Todos los gráficos y CSV quedaron en: {CARPETA_SALIDA}")
