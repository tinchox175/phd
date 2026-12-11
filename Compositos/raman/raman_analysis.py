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
  - Consola:     python raman_analysis.py                     (usa SERIE / ARCHIVOS_SELECCIONADOS)
                 python raman_analysis.py --serie rojo_633    (o marron_532)
                 python raman_analysis.py --pick              (abre selector gráfico de archivos)
                 python raman_analysis.py archivo1.txt ...
"""

# %% 1. CONFIGURACIÓN — Editá solo esta celda
import sys
from datetime import datetime
from pathlib import Path
import pandas as pd

import raman_core as rc

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "ramans" / "txt"
REF_DIR = BASE_DIR / "referencias_literatura"

# Elegí qué serie experimental analizar: "marron_532" o "rojo_633"
SERIE = "marron_532"

# Preprocesamiento (True = despiking + línea de base arPLS + suavizado; False = crudo normalizado)
PREPROCESAR = True

# Selección manual de archivos a analizar:
#   - None: analiza todos los archivos de la SERIE elegida arriba.
#   - Lista de nombres (en ramans/txt/) o rutas completas: analiza solo esos archivos.
#     Ej: ["Marron baseline verde.txt", "Marron 4 verde 14:16.txt", "Marron 7 verde 14:36.txt"]
#   - [] (lista vacía): abre un diálogo gráfico para elegir los archivos.
ARCHIVOS_SELECCIONADOS = []


def _resolver_ruta(ruta_str: str | Path) -> Path:
    p = Path(ruta_str)
    if p.exists():
        return p
    en_data = DATA_DIR / p
    return en_data if en_data.exists() else p


def _elegir_archivos_dialogo(carpeta_inicial: Path = DATA_DIR) -> list[Path]:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    seleccion = filedialog.askopenfilenames(
        title="Seleccionar espectros Raman (.txt)",
        initialdir=str(carpeta_inicial if carpeta_inicial.exists() else BASE_DIR),
        filetypes=[("Espectros TXT", "*.txt"), ("Todos los archivos", "*.*")],
    )
    root.destroy()
    return [Path(p) for p in seleccion]


# Permitir elegir serie, --pick, --deconv o archivos por línea de comandos
_args_extra = []
_usar_pick = False
_forzar_deconv = False
if __name__ == "__main__" and len(sys.argv) > 1:
    i = 1
    while i < len(sys.argv):
        if sys.argv[i] == "--serie" and i + 1 < len(sys.argv):
            SERIE = sys.argv[i + 1]
            i += 2
        elif sys.argv[i] == "--pick":
            _usar_pick = True
            i += 1
        elif sys.argv[i] == "--deconv":
            _forzar_deconv = True
            i += 1
        else:
            _args_extra.append(_resolver_ruta(sys.argv[i]))
            i += 1

# Base de datos unificada de las 6 formas (LB, LS, EB, ES, PB, PS)
DB_FORMAS_JSON = REF_DIR / "bandas_formas_pani.json"

if SERIE == "rojo_633":
    LASER_NM = 633
    CARPETA_SALIDA = BASE_DIR / "resultados_raman" / "rojo_633"
    ARCHIVOS_EXP = rc.ordenar_rutas_serie(
        p for p in DATA_DIR.glob("Rojo*.txt") if "verde" not in p.stem.lower()
    )
    BANDAS_REF_JSON = REF_DIR / "bandas_referencia_633nm_mazeikiene2019.json"
    ARCHIVOS_REF = [
        REF_DIR / "ref_c_emeraldina_647nm.txt",
        REF_DIR / "ref_d_pernigranilina_647nm.txt",
        REF_DIR / "ref_fig1_K2SO4_EB_625nm.txt",
        REF_DIR / "ref_fig1_K2SO4_PB_625nm.txt",
        REF_DIR / "ref_fig4_pani_pss_hidrogel_647nm.txt",
    ]
    MUESTRAS_DESTACADAS = [
        "Rojo baseline rojo",
        "Rojo 1 rojo 14:08",
        "Rojo 5 rojo 15:19",
        "Rojo 9 rojo medio 15:42",
        "Rojo en-azul post 15:42",
    ]
else:
    LASER_NM = 532
    CARPETA_SALIDA = BASE_DIR / "resultados_raman" / "marron_532"
    ARCHIVOS_EXP = rc.ordenar_rutas_serie(DATA_DIR.glob("Marron*verde*.txt"))
    BANDAS_REF_JSON = REF_DIR / "bandas_referencia_532nm_mazeikiene2019.json"
    ARCHIVOS_REF = [
        REF_DIR / "ref_a_leucoemeraldina_458nm.txt",
        REF_DIR / "ref_b_emeraldina_458nm.txt",
        REF_DIR / "ref_fig1_K2SO4_EB_583nm.txt",
        REF_DIR / "ref_fig1_K2SO4_PB_583nm.txt",
        REF_DIR / "ref_fig4_pani_pss_hidrogel_647nm.txt",
    ]
    MUESTRAS_DESTACADAS = [
        "Marron baseline verde",
        "Marron 1 verde ini",
        "Marron 4 verde 14:16",
        "Marron 7 verde 14:36",
        "Marron 10 verde lejos",
    ]

if _usar_pick:
    ARCHIVOS_EXP = _elegir_archivos_dialogo()
    LASER_NM = None
elif _args_extra:
    ARCHIVOS_EXP = _args_extra
    LASER_NM = None  # se autodetecta de los archivos
elif ARCHIVOS_SELECCIONADOS is not None:
    if len(ARCHIVOS_SELECCIONADOS) == 0:
        ARCHIVOS_EXP = _elegir_archivos_dialogo()
    else:
        ARCHIVOS_EXP = [_resolver_ruta(p) for p in ARCHIVOS_SELECCIONADOS]
    LASER_NM = None

if not ARCHIVOS_EXP:
    raise SystemExit("No se seleccionaron archivos para analizar.")

# Crear una carpeta única para esta corrida dentro de resultados_raman/<serie>/
_timestamp_run = datetime.now().strftime("%Y%m%d_%H%M%S")
_carpeta_base = CARPETA_SALIDA
CARPETA_SALIDA = _carpeta_base / f"run_{_timestamp_run}"
_idx_run = 1
while CARPETA_SALIDA.exists():
    CARPETA_SALIDA = _carpeta_base / f"run_{_timestamp_run}_{_idx_run}"
    _idx_run += 1

# Calibración opcional de silicio (520.7 cm⁻¹); dejar None si no se usa
ARCHIVO_SILICIO = None

# --- Parámetros físicos y de procesamiento ---
CONFIG = {
    # Recorte espectral y normalización (None = rango completo nativo del archivo)
    "rango_espectral": None,
    "normalizar_por_exposicion": True,
    "modo_normalizacion": "maximo",         # "maximo", "area", "vector", "pico_ref", "ninguna"
    "picos_referencia_csv": REF_DIR / "raman_peaks_pani_pss_water_532_633nm.csv",
    "generar_graficos": True,               # genera superposición, resta cruzada, cascada 3x2 y diagnósticos

    # Preprocesamiento (controlado por PREPROCESAR al inicio del archivo)
    "activar_despiking": PREPROCESAR,
    "despike_umbral_z": 6.0,
    "activar_linea_base": PREPROCESAR,
    "metodo_linea_base": "arpls",           # "arpls", "als", "modpoly"
    "als_lam": 1e5,
    "activar_suavizado": PREPROCESAR,
    "savgol_ventana": 9,
    "savgol_orden": 3,

    # Detección dual de picos (prominencia + segunda derivada)
    "k_altura": 5.0,
    "k_prominencia": 4.0,
    "k_d2": 3.5,
    "distancia_min_cm1": 8.0,
    "tol_asignacion_cm1": 15.0,

    # Deconvolución (ajusta con σ empírico -> reporta χ² y χ²_r)
    # Desactivada por defecto para que los gráficos salgan en ~1 s;
    # poné True o pasá --deconv si necesitás áreas deconvolucionadas y χ²_r.
    "activar_deconvolucion": False or _forzar_deconv,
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
(CARPETA_SALIDA / "archivos_seleccionados.txt").write_text(
    "\n".join([
        f"# Corrida: {_timestamp_run}",
        f"# Serie: {SERIE}",
        f"# Archivos ({len(ARCHIVOS_EXP)}):",
        *[str(Path(p).resolve()) for p in ARCHIVOS_EXP],
        "",
    ]),
    encoding="utf-8",
)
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
CONFIG["laser_nm_activo"] = laser_detectado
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

rc.graficar_cascada_por_forma(espectros, CONFIG, CARPETA_SALIDA, laser_detectado)

print(f"\nListo. Resultados de '{SERIE}' guardados en: {CARPETA_SALIDA}")
