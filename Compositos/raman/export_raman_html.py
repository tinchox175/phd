#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera una aplicación web interactiva 100% autocontenida (`web/index.html`)
lista para compartir por GitHub Pages o abrir localmente con doble clic.

Embebe todos los espectros experimentales (crudo + línea de base arPLS +
preprocesado), las referencias de literatura y la tabla diagnóstica de picos
PANI / PSS / Agua.

Uso:
    python Compositos/raman/export_raman_html.py              # ~1 MB (Plotly CDN, ideal GitHub Pages)
    python Compositos/raman/export_raman_html.py --offline    # ~5.6 MB (Plotly embebido, 100% sin internet)
    python Compositos/raman/export_raman_html.py --out ruta/index.html
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import raman_core as rc

DATA_DIR = BASE_DIR / "ramans" / "txt"
REF_DIR = BASE_DIR / "referencias_literatura"
PICOS_CSV = REF_DIR / "raman_peaks_pani_pss_water_532_633nm.csv"
DEFAULT_OUT = BASE_DIR / "web" / "index.html"
PLOTLY_CDN = "https://cdn.plot.ly/plotly-2.35.2.min.js"


def _round_list(arr: np.ndarray, ndigits: int = 3) -> List[float]:
    return [round(float(v), ndigits) for v in arr]


def _clasificar_serie(ruta: Path) -> Tuple[str, int]:
    s = ruta.stem.lower()
    if s.startswith("marron") and "verde" in s:
        return "marron_532", 532
    if s.startswith("rojo") and "verde" not in s:
        return "rojo_633", 633
    wl = 633 if ("rojo" in s.split()[1:] or "633" in s) else 532
    return "otros", wl


def recopilar_datos() -> Dict:
    """Carga y preprocesa todos los espectros experimentales, referencias y tabla de picos."""
    cfg_load = {"rango_espectral": None, "normalizar_por_exposicion": True}
    cfg_prep_base = {
        "activar_despiking": True,
        "despike_umbral_z": 6.0,
        "activar_linea_base": True,
        "metodo_linea_base": "arpls",
        "als_lam": 5e6,
        "activar_suavizado": True,
        "savgol_ventana": 9,
        "savgol_orden": 3,
        "modo_normalizacion": "ninguna",
    }
    lam_presets = [("1e5", 1e5), ("1e6", 1e6), ("5e6", 5e6), ("1e7", 1e7)]
    default_lam_key = "5e6"

    rutas = rc.ordenar_rutas_serie(DATA_DIR.glob("*.txt"))
    espectros_out = []
    for ruta, nombre in rc.asignar_nombres_unicos(rutas):
        try:
            esp0 = rc.cargar_espectro(ruta, cfg_load, nombre_custom=nombre)
            by_lam = {}
            for lk, lval in lam_presets:
                esp_l = {
                    "nombre": esp0["nombre"],
                    "ruta": esp0["ruta"],
                    "nu": esp0["nu"].copy(),
                    "intensidad_cruda": esp0["intensidad_cruda"].copy(),
                    "unidad_y": esp0["unidad_y"],
                    "metadatos": dict(esp0["metadatos"]),
                }
                rc.preprocesar(esp_l, {**cfg_prep_base, "als_lam": lval})
                by_lam[lk] = {
                    "baseline": _round_list(esp_l["linea_base"], 3),
                    "clean": _round_list(esp_l["intensidad_limpia"], 3),
                }
        except Exception as exc:
            print(f"[Aviso] Saltando '{ruta.name}': {exc}")
            continue
        serie, wl = _clasificar_serie(ruta)
        wl_meta = rc.detectar_laser_nm([esp0], default_nm=wl)
        espectros_out.append({
            "name": nombre,
            "file": ruta.name,
            "series": serie,
            "laser": int(wl_meta),
            "unit": esp0["unidad_y"],
            "nu": _round_list(esp0["nu"], 2),
            "raw": _round_list(esp0["intensidad_cruda"], 3),
            "baseline": by_lam[default_lam_key]["baseline"],
            "clean": by_lam[default_lam_key]["clean"],
            "byLam": by_lam,
        })

    refs_out = []
    cfg_ref = {"rango_espectral": None, "normalizar_por_exposicion": False}
    for p in sorted(REF_DIR.glob("ref_*.txt")):
        try:
            er = rc.cargar_espectro(p, cfg_ref, nombre_custom=p.stem)
            yn, _ = rc.normalizar(er["nu"], er["intensidad_cruda"], {"modo_normalizacion": "maximo"})
            refs_out.append({
                "name": p.stem,
                "nu": _round_list(er["nu"], 2),
                "y": _round_list(yn, 4),
            })
        except Exception as exc:
            print(f"[Aviso] Referencia '{p.name}': {exc}")

    picos_out = []
    if PICOS_CSV.exists():
        df_p = pd.read_csv(PICOS_CSV)
        for _, row in df_p.iterrows():
            v532 = pd.to_numeric(row.get("peak_532nm_cm1"), errors="coerce")
            v633 = pd.to_numeric(row.get("peak_633nm_cm1"), errors="coerce")
            picos_out.append({
                "species": str(row.get("species", "")),
                "name": str(row.get("peak_name", "")),
                "p532": None if pd.isna(v532) else round(float(v532), 1),
                "p633": None if pd.isna(v633) else round(float(v633), 1),
                "tier": str(row.get("diagnostic_tier", "Group_Coordinate")),
                "meaning": str(row.get("structural_meaning", "")),
                "note": str(row.get("phase_mixing_note", "")),
            })

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "species_colors": rc._COLOR_ESPECIE_PICO,
        "spectra": espectros_out,
        "references": refs_out,
        "peaks": picos_out,
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<meta name="robots" content="noindex, nofollow" />
<title>Raman Explorer — PANI:PSS (LB, LS, EB, ES, PB, PS)</title>
__PLOTLY_SCRIPT_TAG__
<style>
  :root {
    --bg: #f6f8fa;
    --panel: #ffffff;
    --card-bg: #fbfcfd;
    --subbar-bg: #fafbfc;
    --header-bg: #f3f6f9;
    --input-bg: #ffffff;
    --hover-bg: #eef3f8;
    --sel-bg: #e3f0fb;
    --border: #d8dee4;
    --text: #1f2328;
    --title: #0b3b60;
    --muted: #59636e;
    --accent: #1f77b4;
    --accent-hover: #175c8c;
  }
  body.dark {
    --bg: #0d1117;
    --panel: #161b22;
    --card-bg: #1c2128;
    --subbar-bg: #131820;
    --header-bg: #1c222b;
    --input-bg: #0d1117;
    --hover-bg: #262e3a;
    --sel-bg: #1d344d;
    --border: #30363d;
    --text: #e6edf3;
    --title: #79c0ff;
    --muted: #8b949e;
    --accent: #388bfd;
    --accent-hover: #58a6ff;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; height: 100%; width: 100%;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: var(--text); background: var(--bg); font-size: 13px;
  }
  .app { display: flex; height: 100vh; width: 100vw; overflow: hidden; }

  /* Sidebar */
  .sidebar {
    width: 310px; min-width: 270px; max-width: 350px;
    background: var(--panel); border-right: 1px solid var(--border);
    display: flex; flex-direction: column; overflow-y: auto; padding: 10px; gap: 9px;
  }
  .brand {
    display: flex; align-items: baseline; justify-content: space-between;
    border-bottom: 1px solid var(--border); padding-bottom: 6px;
  }
  .brand h1 { font-size: 15px; margin: 0; color: var(--title); }
  .brand span { font-size: 11px; color: var(--muted); }
  .card {
    border: 1px solid var(--border); border-radius: 6px; padding: 8px 9px; background: var(--card-bg);
  }
  .card-title {
    font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.4px;
    color: var(--muted); margin: 0 0 6px 0;
  }
  select, button, input[type="number"] {
    font-family: inherit; font-size: 12px; border: 1px solid var(--border);
    border-radius: 4px; background: var(--input-bg); color: var(--text); padding: 4px 7px;
  }
  select { width: 100%; }
  button { cursor: pointer; transition: background 0.12s, border-color 0.12s; }
  button:hover { background: var(--hover-bg); border-color: var(--muted); }
  .row { display: flex; gap: 6px; align-items: center; }
  .grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 4px; }
  .kv { display: grid; grid-template-columns: 95px 1fr; gap: 5px; align-items: center; margin-top: 6px; }
  .kv label { font-size: 12px; color: var(--muted); }

  /* Curve & Ref lists */
  .scroll-list {
    max-height: 205px; overflow-y: auto; border: 1px solid var(--border);
    border-radius: 4px; background: var(--input-bg); margin-top: 6px; padding: 3px;
  }
  .ref-list { max-height: 110px; }
  .list-item {
    display: flex; align-items: center; gap: 6px; padding: 2px 4px; border-radius: 3px;
    user-select: none;
  }
  .list-item:hover { background: var(--hover-bg); }
  .list-item.selected-row { background: var(--sel-bg); }
  .list-item label {
    flex: 1; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    font-size: 12px;
  }
  .swatch { width: 10px; height: 10px; border-radius: 2px; flex-shrink: 0; }
  .mini-btn {
    border: none; background: transparent; padding: 1px 4px; font-size: 12px; color: var(--muted);
  }
  .mini-btn:hover { background: var(--hover-bg); color: var(--text); border-radius: 3px; }
  .sp-chk { display: flex; align-items: center; gap: 4px; font-weight: 700; font-size: 12px; cursor: pointer; }
  .drop-hint {
    margin-top: 6px; padding: 5px; border: 1px dashed var(--border); border-radius: 4px;
    text-align: center; font-size: 11px; color: var(--muted); cursor: pointer; background: var(--input-bg);
  }
  .drop-hint.dragover { border-color: var(--accent); background: var(--sel-bg); color: var(--accent); }

  /* Main area */
  .main { flex: 1; display: flex; flex-direction: column; min-width: 0; height: 100vh; }
  .topbar {
    display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
    padding: 8px 12px; background: var(--panel); border-bottom: 1px solid var(--border);
  }
  .view-btn { font-weight: 600; padding: 5px 10px; }
  .view-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .ctx-bar {
    display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
    padding: 5px 12px; background: var(--subbar-bg); border-bottom: 1px solid var(--border);
    font-size: 12px; color: var(--muted);
  }
  .ctx-bar label { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; color: var(--text); }
  .spacer { flex: 1; }

  .workspace {
    flex: 1; display: flex; min-height: 0; position: relative; padding: 8px; gap: 8px;
  }
  .plot-pane {
    flex: 1; min-width: 0; background: var(--panel); border: 1px solid var(--border);
    border-radius: 6px; position: relative; display: flex; flex-direction: column; overflow: hidden;
  }
  .plot-div { flex: 1; width: 100%; height: 100%; min-height: 0; }
  .pinned-pane { display: none; }
  .pinned-pane.visible { display: flex; flex: 1; }
  .pane-header {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 4px 10px; background: var(--header-bg); border-bottom: 1px solid var(--border);
    font-size: 12px; font-weight: 600; color: var(--title);
  }
  .pane-header span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cross-wrap {
    flex: 1; min-height: 0; min-width: 0; overflow: auto;
    display: flex; flex-direction: column; align-items: stretch; padding: 8px;
  }
  .cross-toolbar {
    width: 100%; display: flex; justify-content: space-between; align-items: center; gap: 8px;
    margin-bottom: 6px; font-size: 12px; color: var(--muted); flex-shrink: 0;
  }
  .cross-canvas-host {
    flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; overflow: auto;
  }
  .cross-canvas { cursor: pointer; display: block; }

  .statusbar {
    padding: 4px 12px; font-size: 11px; color: var(--muted); background: var(--panel);
    border-top: 1px solid var(--border); display: flex; justify-content: space-between;
  }

  /* Modal */
  .modal-backdrop {
    display: none; position: fixed; inset: 0; background: rgba(0, 0, 0, 0.62);
    z-index: 1000; align-items: center; justify-content: center; padding: 20px;
  }
  .modal-backdrop.open { display: flex; }
  .modal-box {
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px;
    width: min(1100px, 94vw); height: min(720px, 90vh);
    display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 18px 48px rgba(0,0,0,0.4);
  }
  .modal-head {
    display: flex; justify-content: space-between; align-items: center;
    padding: 8px 14px; background: var(--header-bg); border-bottom: 1px solid var(--border);
    font-weight: 700; font-size: 13px; color: var(--title);
  }
  .modal-body { flex: 1; min-height: 0; position: relative; }

  @media (max-width: 900px) {
    .app { flex-direction: column; height: auto; min-height: 100vh; overflow: auto; }
    .sidebar { width: 100%; max-width: none; border-right: none; border-bottom: 1px solid var(--border); }
    .main { height: 82vh; }
    .workspace { flex-direction: column; }
  }
</style>
</head>
<body>
<div class="app">
  <!-- SIDEBAR -->
  <aside class="sidebar">
    <div class="brand">
      <h1>Raman Explorer</h1>
      <span id="metaStamp">PANI:PSS</span>
    </div>

    <div class="card">
      <div class="card-title">1. Serie / Archivos</div>
      <select id="seriesSelect">
        <option value="marron_532">Marron (532 nm)</option>
        <option value="rojo_633">Rojo (633 nm)</option>
        <option value="all">Todos los espectros</option>
      </select>
      <div id="dropZone" class="drop-hint" title="Podés arrastrar archivos .txt de Horiba para sumarlos en tu navegador">
        + Cargar o arrastrar .txt extra
      </div>
      <input id="fileInput" type="file" accept=".txt,.dat,.csv" multiple style="display:none" />
    </div>

    <div class="card">
      <div class="card-title">2. Curvas activas (clic en 🔍 = detalle)</div>
      <div class="grid3">
        <button id="btnAll">Todos</button>
        <button id="btnNone">Ninguno</button>
        <button id="btnSolo" title="Deja activa solo la curva seleccionada">Solo</button>
      </div>
      <div id="curveList" class="scroll-list"></div>
    </div>

    <div class="card">
      <div class="card-title">3. Preprocesamiento y escala</div>
      <label style="display:flex;align-items:center;gap:6px;font-weight:600;cursor:pointer;">
        <input type="checkbox" id="chkPrep" checked /> Preprocesar (Despike + arPLS + SG)
      </label>
      <div class="kv">
        <label for="lamSelect" title="Rigidez de la línea de base arPLS (mayor λ = curva más suave; 5e6 evita abultamiento en 1545 cm⁻¹)">arPLS λ:</label>
        <select id="lamSelect" title="Rigidez de la línea de base arPLS">
          <option value="5e6" selected>5e6 (recomendado)</option>
          <option value="1e7">1e7 (muy rígida)</option>
          <option value="1e6">1e6 (intermedia)</option>
          <option value="1e5">1e5 (flexible / ant.)</option>
        </select>
        <label for="normSelect">Normalización:</label>
        <select id="normSelect">
          <option value="maximo">maximo (0–1)</option>
          <option value="pico_ref">pico fijo (cm⁻¹)</option>
          <option value="area">area (= 1)</option>
          <option value="vector">vector (L2)</option>
          <option value="ninguna">ninguna</option>
        </select>
        <label for="refPeakCm1" id="refPeakLbl" style="display:none;">Pico ref (±15):</label>
        <input type="number" id="refPeakCm1" list="refPeakPresets" value="1165" min="200" max="3600" step="5"
               style="display:none;width:100%;" title="Número de onda del pico de referencia (busca el máximo local en ±15 cm⁻¹)" />
        <datalist id="refPeakPresets">
          <option value="815" label="815 (ES puente SQ)"></option>
          <option value="831" label="831 (LS respiración B)"></option>
          <option value="1004" label="1004 (PSS anillo)"></option>
          <option value="1036" label="1036 (PSS SO3-)"></option>
          <option value="1165" label="1165 (SQ/Q C-H)"></option>
          <option value="1192" label="1192 (LS B protonado)"></option>
          <option value="1220" label="1220 (Base C-N amina)"></option>
          <option value="1256" label="1256 (Sal C-N+)"></option>
          <option value="1325" label="1325 (ES polarón)"></option>
          <option value="1400" label="1400 (Fenazina)"></option>
          <option value="1485" label="1485 (C=N / bipolarón)"></option>
          <option value="1515" label="1515 (Sal δ(N-H))"></option>
          <option value="1585" label="1585 (Q/SQ C=C)"></option>
          <option value="1624" label="1624 (Sal B/SQ)"></option>
          <option value="1642" label="1642 (Fenazina / H2O)"></option>
        </datalist>
        <label for="laserSelect">Láser (picos):</label>
        <select id="laserSelect">
          <option value="auto">Auto</option>
          <option value="532">532 nm</option>
          <option value="633">633 nm</option>
        </select>
        <label for="paletteSelect">Colores:</label>
        <select id="paletteSelect">
          <option value="contrast">Alto contraste</option>
          <option value="viridis">Viridis (gradiente)</option>
        </select>
        <label for="fontScaleSlider" title="Escala el tamaño de todas las fuentes de los gráficos (ejes, leyendas, títulos y números de picos)">Fuente (<span id="fontScaleVal">1.00×</span>):</label>
        <input type="range" id="fontScaleSlider" min="0.70" max="1.80" step="0.05" value="1.00" style="width:100%;" />
      </div>
    </div>

    <div class="card">
      <div class="card-title">4. Líneas de picos (PANI / PSS / Agua)</div>
      <div class="row" style="justify-content:space-between;margin-bottom:6px;flex-wrap:wrap;">
        <label style="cursor:pointer;"><input type="checkbox" id="chkPeaksOn" checked /> Líneas</label>
        <label style="cursor:pointer;"><input type="checkbox" id="chkPeakLabels" checked /> Números</label>
        <label style="cursor:pointer;" title="Mostrar solo marcadores Primary_Unique (*)"><input type="checkbox" id="chkPrimaryOnly" /> Solo (*)</label>
      </div>
      <div id="speciesGrid" class="grid3"></div>
    </div>

    <div class="card">
      <div class="card-title">5. Referencias (vista vs Referencias)</div>
      <div id="refList" class="scroll-list ref-list"></div>
    </div>
  </aside>

  <!-- MAIN AREA -->
  <main class="main">
    <div class="topbar">
      <button class="view-btn active" data-view="overlay">Superposición</button>
      <button class="view-btn" data-view="waterfall">Waterfall</button>
      <button class="view-btn" data-view="cascada_3x2">Cascada 3×2</button>
      <button class="view-btn" data-view="diferencia">Dif. vs Ref</button>
      <button class="view-btn" data-view="resta_cruzada">Resta cruzada</button>
      <button class="view-btn" data-view="comparar_picos">Comparar picos</button>
      <button class="view-btn" data-view="referencias">vs Referencias</button>
      <span class="spacer"></span>
      <button id="btnPinSnap" title="Congela una foto estática de este gráfico a la derecha">📌 Foto</button>
      <button id="btnPinLive" title="Abre esta vista a la derecha sincronizada en vivo con tus cambios">🔗 En vivo</button>
      <button id="btnTheme" title="Alternar modo claro / oscuro">🌙 Oscuro</button>
    </div>

    <div class="ctx-bar">
      <label id="wfWrap" style="display:none;">
        Espaciado waterfall:
        <input type="range" id="wfSlider" min="0.3" max="2.2" step="0.05" value="1.10" style="width:110px;" />
        <span id="wfVal">1.10</span>
      </label>
      <label id="diffRefWrap" style="display:none;">
        Curva referencia (I − I<sub>ref</sub>):
        <select id="diffRefSelect" style="width:auto;min-width:180px;"></select>
      </label>
      <div id="peakCmpWrap" style="display:none;align-items:center;gap:8px;flex-wrap:wrap;">
        <label>Preset:
          <select id="cmpPresetSelect" style="width:auto;max-width:340px;">
            <optgroup label="ES vs LS (Reducción — usar 532 nm)">
              <option value="1192|1165|ratio|8" selected>★ 1192 / 1165 — LS vs ES (modo 9a B/SQ)</option>
              <option value="1325|1624|ratio|12">1325 / 1624 — Polarón ES vs B protonado</option>
              <option value="831|815|ratio|7">831 / 815 — Respiración LS vs puente ES</option>
              <option value="1624|1585|ratio|10">1624 / 1585 — Benzenoide vs Quinoide</option>
            </optgroup>
            <optgroup label="ES vs PS (Oxidación — 532 y 633 nm)">
              <option value="1485|1325|ratio|12">★ 1485 / 1325 — Bipolarón vs Polarón (Bernard)</option>
              <option value="1515|1325|ratio|10">1515 / 1325 — δ(N-H) protonado vs Polarón</option>
              <option value="1583|1624|ratio|9">1583 / 1624 — Quinoide vs Benzenoide (8a)</option>
              <option value="751|815|ratio|10">751 / 815 — Imina PS vs puente ES (gatekeeper)</option>
              <option value="1375|1325|ratio|10">1375 / 1325 — Polarón local. L+• vs deloc. D+•</option>
            </optgroup>
            <optgroup label="3 Estados (LS / ES / PS)">
              <option value="1325|1585|ratio|12">1325 / 1585 — Dominancia ES (cae en LS y PS)</option>
              <option value="1485|1585|ratio|10">1485 / 1585 — Monotónico LS &lt; ES &lt; PS</option>
            </optgroup>
            <optgroup label="Base vs Sal (Protonación)">
              <option value="1256|1220|frac|8">★ 1256 / (1256+1220) — Fracción Sal (C-N+ vs C-N)</option>
              <option value="1515|1485|ratio|9">1515 / 1485 — δ(N-H) Sal vs imina</option>
              <option value="1455|1325|ratio|12">1455 / 1325 — Base EB vs ES a 633 nm (Lindfors)</option>
              <option value="880|815|ratio|10">880 / 815 — Deformación ácida Sal</option>
            </optgroup>
            <optgroup label="Guardrail (Daño láser / Fenazina / H2O)">
              <option value="1400|1642|ratio|10">1400 / 1642 — Fenazina vs H2O</option>
              <option value="1600|1165|ratio|10">1600 / 1165 — PSS / fotodegradación vs PANI</option>
            </optgroup>
            <option value="custom">Personalizado</option>
          </select>
        </label>
        <label>Pico A:
          <input type="number" id="cmpPeakA" list="refPeakPresets" value="1192" min="200" max="3600" step="5" style="width:74px;" />
        </label>
        <label>Pico B:
          <input type="number" id="cmpPeakB" list="refPeakPresets" value="1165" min="200" max="3600" step="5" style="width:74px;" />
        </label>
        <label>±:
          <input type="number" id="cmpTol" value="8" min="2" max="60" step="1" style="width:54px;" title="Semiancho de búsqueda en cm⁻¹" />
        </label>
        <label>Métrica:
          <select id="cmpMetric" style="width:auto;">
            <option value="altura">Altura máx.</option>
            <option value="area">Área integrada</option>
          </select>
        </label>
        <label>Modo:
          <select id="cmpMode" style="width:auto;">
            <option value="ratio">Cociente A / B</option>
            <option value="frac">Fracción A / (A+B)</option>
            <option value="diff">Diferencia A − B</option>
          </select>
        </label>
        <button id="btnExportCmpCsv" title="Descargar tabla CSV con los valores y cocientes">Exportar CSV</button>
      </div>
      <span class="spacer"></span>
      <label title="Mantiene tu zoom horizontal actual al encender/apagar curvas o cambiar preprocesamiento">
        <input type="checkbox" id="chkLockX" /> Mantener zoom X
      </label>
    </div>

    <div class="workspace">
      <div class="plot-pane" id="mainPane">
        <div id="mainPlot" class="plot-div"></div>
        <div id="crossWrap" class="cross-wrap" style="display:none;">
          <div class="cross-toolbar">
            <span>Resta cruzada (I<sub>fila</sub> − I<sub>col</sub>): azul &gt; 0, rojo &lt; 0 — <b>clic en cualquier celda para zoom</b></span>
            <button id="btnSaveCross">Guardar PNG</button>
          </div>
          <div class="cross-canvas-host" id="crossHost">
            <canvas id="crossCanvas" class="cross-canvas"></canvas>
          </div>
        </div>
      </div>

      <div class="plot-pane pinned-pane" id="pinnedPane">
        <div class="pane-header">
          <div style="display:flex;align-items:center;gap:6px;min-width:0;flex:1;">
            <button id="btnPinnedMode" style="padding:2px 7px;font-size:11px;font-weight:600;flex-shrink:0;" title="Alternar entre foto estática (congelada) y panel en vivo (sincronizado)">🔒 Foto</button>
            <select id="pinnedViewSelect" style="display:none;width:auto;padding:2px 6px;font-size:11px;">
              <option value="overlay">Superposición</option>
              <option value="waterfall">Waterfall</option>
              <option value="cascada_3x2">Cascada 3×2</option>
              <option value="diferencia">Dif. vs Ref</option>
              <option value="resta_cruzada">Resta cruzada</option>
              <option value="comparar_picos">Comparar picos</option>
              <option value="referencias">vs Referencias</option>
            </select>
            <span id="pinnedTitle">Gráfico fijado</span>
          </div>
          <button id="btnUnpin" style="padding:2px 7px;font-size:11px;flex-shrink:0;">Cerrar ✕</button>
        </div>
        <div id="pinnedPlot" class="plot-div"></div>
        <div id="pinnedCrossWrap" class="cross-wrap" style="display:none;">
          <div class="cross-canvas-host" id="pinnedCrossHost">
            <canvas id="pinnedCrossCanvas" class="cross-canvas"></canvas>
          </div>
        </div>
      </div>
    </div>

    <div class="statusbar">
      <span id="statusInfo">Listo</span>
      <span>Tip: arrastrá con el mouse para zoom, doble clic para resetear</span>
    </div>
  </main>
</div>

<!-- MODAL -->
<div class="modal-backdrop" id="modalBackdrop">
  <div class="modal-box">
    <div class="modal-head">
      <span id="modalTitle">Detalle</span>
      <button id="btnCloseModal">Cerrar ✕</button>
    </div>
    <div class="modal-body">
      <div id="modalPlot" class="plot-div"></div>
    </div>
  </div>
</div>

<script>
const DATA = __EMBEDDED_JSON__;

const SPECIES_ORDER = ["PB", "PS", "EB", "ES", "LB", "LS", "Phenazine", "PSS", "Water"];

// Paleta cualitativa de alto contraste (16 tonos bien separados, legibles en modo claro y oscuro)
const CONTRAST_LIGHT = [
  "#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#7B2CBF",
  "#D62728", "#0096C7", "#52B788", "#B5179E", "#6C757D", "#3A0CA3",
  "#BC4749", "#2A9D8F", "#F77F00", "#1D3557"
];
const CONTRAST_DARK = [
  "#4EA8DE", "#FF8C42", "#2EC4B6", "#F15BB5", "#FFD166", "#B388EB",
  "#FF595E", "#00BBF9", "#8AC926", "#FF99C8", "#ADB5BD", "#72EFDD",
  "#F4A261", "#9BF6FF", "#CAFFBF", "#E0AAFF"
];
const VIRIDIS = [
  "#440154","#481b6d","#46327e","#3f4788","#365c8d","#2e6e8e","#277f8e",
  "#21918c","#1fa187","#2db27d","#4ac16d","#73d056","#9fda3a","#cde11d"
];
const REF_PALETTE = ["#ef4444","#3b82f6","#f97316","#a855f7","#22c55e","#a16207","#ec4899"];
const PLOT_CFG = {
  responsive: true,
  displaylogo: false,
  toImageButtonOptions: { format: "png", scale: 2, filename: "raman_plot" }
};

let isDark = false;
let currentView = "overlay";
let visibleIndices = [];
let checkedSet = new Set();
let selectedRowIdx = -1;
let checkedRefs = new Set();
let checkedSpecies = new Set(["PB", "PS", "EB", "ES", "LB", "LS"]);
let lastPlotSpec = null;      // { kind: 'plotly', data, layout, title } | { kind: 'cross', payload, title }
let pinnedState = null;       // { kind: 'plotly', data, layout, title } | { kind: 'cross', payload, title }
let crossMeta = null;
let pinnedCrossMeta = null;

function themeColors() {
  if (isDark) {
    return {
      paper: "#161b22",
      plot: "#161b22",
      text: "#e6edf3",
      muted: "#8b949e",
      grid: "#28303c",
      zeroLine: "#9da7b3",
      annBg: "rgba(22,27,34,0.88)",
      diagBg: "#1d2430",
      cellBorder: "#30363d",
      diffLine: "#e6edf3",
      posFill: "rgba(78,168,222,0.34)",
      negFill: "rgba(255,89,94,0.34)"
    };
  }
  return {
    paper: "#ffffff",
    plot: "#ffffff",
    text: "#1f2328",
    muted: "#59636e",
    grid: "#eef1f4",
    zeroLine: "#444444",
    annBg: "rgba(255,255,255,0.88)",
    diagBg: "#f5f7fa",
    cellBorder: "#cfd7df",
    diffLine: "#222222",
    posFill: "rgba(31,119,180,0.28)",
    negFill: "rgba(214,39,40,0.28)"
  };
}

function speciesColor(sp) {
  const base = DATA.species_colors[sp] || "#666666";
  if (!isDark) return base;
  const darkMap = {
    LB: "#b0b8c2", LS: "#38d9e8", EB: "#58a6ff", ES: "#3fb950",
    PB: "#c297ff", PS: "#ff6b6b", Phenazine: "#d29973", PSS: "#ffa657", Water: "#39c5bb"
  };
  return darkMap[sp] || base;
}

function curveColor(posInVisible, totalVisible) {
  const pal = document.getElementById("paletteSelect").value;
  if (pal === "viridis") {
    if (totalVisible <= 1) return VIRIDIS[6];
    const t = Math.max(0, Math.min(1, posInVisible / (totalVisible - 1)));
    return VIRIDIS[Math.round(t * (VIRIDIS.length - 1))];
  }
  const arr = isDark ? CONTRAST_DARK : CONTRAST_LIGHT;
  return arr[posInVisible % arr.length];
}

function normalizeArray(nu, y, mode) {
  if (mode === "ninguna") return { y: y.slice(), label: "Intensidad" };
  if (mode === "maximo") {
    let mx = -Infinity;
    for (let i = 0; i < y.length; i++) if (y[i] > mx) mx = y[i];
    return { y: mx > 0 ? y.map(v => v / mx) : y.slice(), label: "Intensidad norm. (máx = 1)" };
  }
  if (mode === "pico_ref") {
    const el = document.getElementById("refPeakCm1");
    const refCm1 = el ? (parseFloat(el.value) || 1165) : 1165;
    const tol = 15;
    let mx = -Infinity;
    for (let i = 0; i < nu.length; i++) {
      if (Math.abs(nu[i] - refCm1) <= tol && y[i] > mx) mx = y[i];
    }
    if (!isFinite(mx) || mx <= 0) {
      let bestIdx = 0, bestDist = Infinity;
      for (let i = 0; i < nu.length; i++) {
        const d = Math.abs(nu[i] - refCm1);
        if (d < bestDist) { bestDist = d; bestIdx = i; }
      }
      mx = y[bestIdx];
    }
    return {
      y: mx > 0 ? y.map(v => v / mx) : y.slice(),
      label: `Intensidad norm. (pico ${Math.round(refCm1)} cm⁻¹ = 1)`
    };
  }
  if (mode === "area") {
    let area = 0;
    for (let i = 1; i < nu.length; i++) {
      area += 0.5 * (Math.max(0, y[i - 1]) + Math.max(0, y[i])) * (nu[i] - nu[i - 1]);
    }
    return { y: area > 0 ? y.map(v => v / area) : y.slice(), label: "Intensidad norm. (área = 1)" };
  }
  if (mode === "vector") {
    let s2 = 0;
    for (let i = 0; i < y.length; i++) s2 += y[i] * y[i];
    const nm = Math.sqrt(s2);
    return { y: nm > 0 ? y.map(v => v / nm) : y.slice(), label: "Intensidad norm. (L2)" };
  }
  return { y: y.slice(), label: "Intensidad" };
}

function interpLinear(xGrid, xSrc, ySrc) {
  const out = new Float64Array(xGrid.length);
  let j = 0, n = xSrc.length;
  for (let i = 0; i < xGrid.length; i++) {
    const x = xGrid[i];
    while (j < n - 2 && xSrc[j + 1] < x) j++;
    const x0 = xSrc[j], x1 = xSrc[j + 1];
    const t = (x1 !== x0) ? (x - x0) / (x1 - x0) : 0;
    out[i] = ySrc[j] + t * (ySrc[j + 1] - ySrc[j]);
  }
  return Array.from(out);
}

function getActiveLaser() {
  const val = document.getElementById("laserSelect").value;
  if (val === "532") return 532;
  if (val === "633") return 633;
  const act = getActiveSpectra();
  if (!act.length) return 532;
  let c532 = 0, c633 = 0;
  for (const s of act) { if (s.spec.laser === 633) c633++; else c532++; }
  return c633 > c532 ? 633 : 532;
}

function getSpecArrays(spec) {
  const lamKey = document.getElementById("lamSelect")?.value || "5e6";
  if (spec.byLam && spec.byLam[lamKey]) {
    return { clean: spec.byLam[lamKey].clean, baseline: spec.byLam[lamKey].baseline, lamKey };
  }
  return { clean: spec.clean, baseline: spec.baseline, lamKey: "custom" };
}

function getActiveSpectra() {
  const prep = document.getElementById("chkPrep").checked;
  const norm = document.getElementById("normSelect").value;
  const list = [];
  for (let k = 0; k < visibleIndices.length; k++) {
    const gi = visibleIndices[k];
    if (!checkedSet.has(gi)) continue;
    const spec = DATA.spectra[gi];
    const { clean } = getSpecArrays(spec);
    const { y, label } = normalizeArray(spec.nu, prep ? clean : spec.raw, norm);
    list.push({ gi, spec, y, yLabel: label, color: curveColor(k, visibleIndices.length) });
  }
  return list;
}

function isPeakIsolated(peak, laser, tol = 6) {
  const pos = laser === 633 ? peak.p633 : peak.p532;
  if (pos == null) return false;
  for (const other of DATA.peaks) {
    if (other.species === peak.species) continue;
    const opos = laser === 633 ? other.p633 : other.p532;
    if (opos != null && Math.abs(opos - pos) <= tol) return false;
  }
  return true;
}

function getFilteredPeaks(laser, nuLo, nuHi, onlySpecies = null) {
  if (!document.getElementById("chkPeaksOn").checked) return [];
  const primOnly = document.getElementById("chkPrimaryOnly").checked;
  const out = [];
  for (const p of DATA.peaks) {
    const pos = laser === 633 ? p.p633 : p.p532;
    if (pos == null || pos < nuLo || pos > nuHi) continue;
    if (onlySpecies) { if (p.species !== onlySpecies) continue; }
    else if (!checkedSpecies.has(p.species)) continue;
    const isUnique = (p.tier === "Primary_Unique") && isPeakIsolated(p, laser, 6);
    if (primOnly && !isUnique) continue;
    out.push({ ...p, pos, isUnique });
  }
  out.sort((a, b) => a.pos - b.pos);
  return out;
}

function _shortSpecies(sp) {
  if (sp === "Phenazine") return "Phen";
  if (sp === "Water") return "H2O";
  return sp;
}

function getFontScale() {
  const el = document.getElementById("fontScaleSlider");
  const v = el ? parseFloat(el.value) : 1.0;
  return Number.isFinite(v) ? v : 1.0;
}

function fs(basePx) {
  return Math.round(basePx * getFontScale() * 10) / 10;
}

function buildPeakShapesAndAnnotations(peaks, {
  xref = "x", yrefLine = "paper", yLine0 = 0, yLine1 = 0.81,
  yrefText = "paper", yText = 0.825, showLabels = true, minSpacing = 14
} = {}) {
  const tc = themeColors();
  const shapes = [], annotations = [];
  const tierOrder = { Primary_Unique: 0, Group_Coordinate: 1, Secondary_Shared: 2 };

  for (const p of peaks) {
    const col = speciesColor(p.species);
    const isPrim = !!p.isUnique;
    const isSec = p.tier === "Secondary_Shared";
    shapes.push({
      type: "line", xref, yref: yrefLine,
      x0: p.pos, x1: p.pos, y0: yLine0, y1: yLine1,
      line: { color: col, width: isPrim ? 1.8 : (isSec ? 1.05 : 1.3), dash: isSec ? "dot" : "dash" },
      opacity: isPrim ? 0.88 : (isSec ? 0.45 : 0.68),
      layer: "below"
    });
  }

  if (showLabels && peaks.length) {
    // Agrupar picos cercanos escalando la tolerancia con el tamaño de fuente para evitar superposiciones
    const fsc = getFontScale();
    const xLock = getLockedXRange();
    const zoomFactor = xLock ? Math.max(0.25, Math.min(1.5, (xLock[1] - xLock[0]) / 1600)) : 1.0;
    const clusterTol = Math.max(6, Math.round(Math.max(18, minSpacing) * fsc * zoomFactor));
    const ordered = peaks.slice().sort((a, b) => a.pos - b.pos);
    const clusters = [];
    for (const p of ordered) {
      const last = clusters[clusters.length - 1];
      if (last && (p.pos - last[last.length - 1].pos) <= clusterTol && (p.pos - last[0].pos) <= clusterTol * 1.6) {
        last.push(p);
      } else {
        clusters.push([p]);
      }
    }

    for (const grp of clusters) {
      grp.sort((a, b) =>
        (a.isUnique === b.isUnique ? 0 : (a.isUnique ? -1 : 1)) ||
        (tierOrder[a.tier] ?? 2) - (tierOrder[b.tier] ?? 2) ||
        a.pos - b.pos
      );
      const cx = grp.reduce((s, p) => s + p.pos, 0) / grp.length;

      let textHtml = "";
      if (grp.length === 1) {
        const p = grp[0];
        const col = speciesColor(p.species);
        const num = `${Math.round(p.pos)}${p.isUnique ? "*" : ""}`;
        textHtml = `<span style="color:${col}">${p.isUnique ? "<b>" : ""}${num}${p.isUnique ? "</b>" : ""}</span>`;
      } else {
        // Múltiples picos superpuestos: apilar etiquetas verticalmente (textangle -90) sin ensanchar el pico
        const tokens = grp.map(p => {
          const col = speciesColor(p.species);
          const sp = _shortSpecies(p.species);
          const num = `${Math.round(p.pos)}${p.isUnique ? "*" : ""}`;
          return `<span style="color:${col}">${p.isUnique ? "<b>" : ""}${num} ${sp}${p.isUnique ? "</b>" : ""}</span>`;
        });
        // Si hay más de 2, dividir en columnas compactas de a 2 para no desbordar arriba
        const cols = [];
        for (let i = 0; i < tokens.length; i += 2) {
          cols.push(tokens.slice(i, i + 2).join(" · "));
        }
        textHtml = cols.join("<br>");
      }

      const hoverHtml = grp.map(p =>
        `<b>${p.species}</b>${p.isUnique ? " (*)" : ""}: ${p.name} (${p.pos} cm⁻¹)<br>${p.meaning}`
      ).join("<br><br>");

      annotations.push({
        x: cx, y: yText, xref, yref: yrefText,
        text: textHtml,
        textangle: -90, showarrow: false, xanchor: "center", yanchor: "bottom",
        bgcolor: tc.annBg,
        font: { size: fs(grp.length === 1 ? (grp[0].isUnique ? 13 : 12) : 11) },
        hovertext: hoverHtml
      });
    }
  }
  return { shapes, annotations };
}

function applyThemeToLayout(layout) {
  const tc = themeColors();
  layout.paper_bgcolor = tc.paper;
  layout.plot_bgcolor = tc.plot;
  layout.font = { size: fs(14), ...(layout.font || {}), color: tc.text };
  for (const k of Object.keys(layout)) {
    if (k.startsWith("xaxis") || k.startsWith("yaxis")) {
      const ax = { ...layout[k] };
      if (typeof ax.title === "string") {
        ax.title = { text: ax.title, font: { size: fs(15) } };
      } else if (ax.title && typeof ax.title === "object") {
        ax.title = { ...ax.title, font: { size: fs(15), ...(ax.title.font || {}) } };
      }
      ax.tickfont = { size: fs(13), ...(ax.tickfont || {}) };
      layout[k] = {
        ...ax,
        gridcolor: tc.grid,
        zerolinecolor: tc.grid,
        linecolor: tc.cellBorder
      };
    }
  }
  return layout;
}

function getLockedXRange() {
  if (!document.getElementById("chkLockX").checked) return null;
  const gd = document.getElementById("mainPlot");
  if (gd && gd._fullLayout && gd._fullLayout.xaxis && gd._fullLayout.xaxis.range) {
    return gd._fullLayout.xaxis.range.slice();
  }
  return null;
}

// ========================================================================= Theme
function applyDarkMode(dark) {
  isDark = dark;
  document.body.classList.toggle("dark", isDark);
  document.getElementById("btnTheme").textContent = isDark ? "☀️ Claro" : "🌙 Oscuro";
  try { localStorage.setItem("raman_explorer_dark", isDark ? "1" : "0"); } catch (_) {}

  // Actualizar colores de checkboxes de especies y swatches de curvas
  document.querySelectorAll("#speciesGrid .sp-chk").forEach(lbl => {
    lbl.style.color = speciesColor(lbl.dataset.species);
  });
  updateSwatches();
  render();
  rerenderPinned();
}

function updateSwatches() {
  document.querySelectorAll("#curveList .list-item").forEach((row, k) => {
    const sw = row.querySelector(".swatch");
    if (sw) sw.style.background = curveColor(k, visibleIndices.length);
  });
}

// ========================================================================= UI Init
function initControls() {
  document.getElementById("metaStamp").textContent = `${DATA.spectra.length} esp. · ${DATA.generated_at}`;

  try {
    if (localStorage.getItem("raman_explorer_dark") === "1") {
      isDark = true;
      document.body.classList.add("dark");
      document.getElementById("btnTheme").textContent = "☀️ Claro";
    }
  } catch (_) {}

  const spGrid = document.getElementById("speciesGrid");
  for (const sp of SPECIES_ORDER) {
    const lbl = document.createElement("label");
    lbl.className = "sp-chk";
    lbl.dataset.species = sp;
    lbl.style.color = speciesColor(sp);
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = checkedSpecies.has(sp);
    cb.addEventListener("change", () => {
      if (cb.checked) checkedSpecies.add(sp); else checkedSpecies.delete(sp);
      render();
    });
    lbl.appendChild(cb);
    lbl.appendChild(document.createTextNode(sp));
    spGrid.appendChild(lbl);
  }

  const refList = document.getElementById("refList");
  for (const r of DATA.references) {
    const div = document.createElement("div");
    div.className = "list-item";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.dataset.refName = r.name;
    cb.addEventListener("change", () => {
      if (cb.checked) checkedRefs.add(r.name); else checkedRefs.delete(r.name);
      if (currentView === "referencias") render();
    });
    const lbl = document.createElement("label");
    lbl.textContent = r.name;
    lbl.title = r.name;
    lbl.addEventListener("click", () => { cb.checked = !cb.checked; cb.dispatchEvent(new Event("change")); });
    div.appendChild(cb);
    div.appendChild(lbl);
    refList.appendChild(div);
  }

  document.getElementById("seriesSelect").addEventListener("change", loadSeries);
  document.getElementById("chkPrep").addEventListener("change", () => {
    document.getElementById("lamSelect").disabled = !document.getElementById("chkPrep").checked;
    render();
  });
  document.getElementById("lamSelect").addEventListener("change", render);
  document.getElementById("normSelect").addEventListener("change", () => {
    const isPico = document.getElementById("normSelect").value === "pico_ref";
    document.getElementById("refPeakLbl").style.display = isPico ? "" : "none";
    document.getElementById("refPeakCm1").style.display = isPico ? "" : "none";
    render();
  });
  document.getElementById("refPeakCm1").addEventListener("change", render);
  document.getElementById("refPeakCm1").addEventListener("input", render);
  document.getElementById("laserSelect").addEventListener("change", render);
  document.getElementById("paletteSelect").addEventListener("change", () => { updateSwatches(); render(); });
  document.getElementById("fontScaleSlider").addEventListener("input", (e) => {
    document.getElementById("fontScaleVal").textContent = parseFloat(e.target.value).toFixed(2) + "×";
    render();
  });
  document.getElementById("chkPeaksOn").addEventListener("change", render);
  document.getElementById("chkPeakLabels").addEventListener("change", render);
  document.getElementById("chkPrimaryOnly").addEventListener("change", render);
  document.getElementById("diffRefSelect").addEventListener("change", render);
  document.getElementById("cmpPresetSelect").addEventListener("change", (e) => {
    if (e.target.value !== "custom") {
      const [a, b, mode, tol] = e.target.value.split("|");
      document.getElementById("cmpPeakA").value = a;
      document.getElementById("cmpPeakB").value = b;
      if (mode) document.getElementById("cmpMode").value = mode;
      if (tol) document.getElementById("cmpTol").value = tol;
      render();
    }
  });
  for (const id of ["cmpPeakA", "cmpPeakB", "cmpTol"]) {
    document.getElementById(id).addEventListener("input", () => {
      if (id !== "cmpTol") document.getElementById("cmpPresetSelect").value = "custom";
      render();
    });
    document.getElementById(id).addEventListener("change", render);
  }
  document.getElementById("cmpMetric").addEventListener("change", render);
  document.getElementById("cmpMode").addEventListener("change", render);
  document.getElementById("btnExportCmpCsv").addEventListener("click", exportPeakComparerCsv);
  document.getElementById("wfSlider").addEventListener("input", (e) => {
    document.getElementById("wfVal").textContent = parseFloat(e.target.value).toFixed(2);
    render();
  });

  document.getElementById("btnAll").addEventListener("click", () => {
    visibleIndices.forEach(gi => checkedSet.add(gi));
    syncCurveCheckboxes(); render();
  });
  document.getElementById("btnNone").addEventListener("click", () => {
    visibleIndices.forEach(gi => checkedSet.delete(gi));
    syncCurveCheckboxes(); render();
  });
  document.getElementById("btnSolo").addEventListener("click", () => {
    if (selectedRowIdx < 0 && visibleIndices.length) selectedRowIdx = visibleIndices[0];
    if (selectedRowIdx < 0) return;
    visibleIndices.forEach(gi => checkedSet.delete(gi));
    checkedSet.add(selectedRowIdx);
    syncCurveCheckboxes(); render();
  });

  document.querySelectorAll(".view-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".view-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      currentView = btn.dataset.view;
      updateContextBar();
      render(true);
    });
  });

  document.getElementById("btnTheme").addEventListener("click", () => applyDarkMode(!isDark));
  document.getElementById("btnPinSnap").addEventListener("click", () => pinCurrentPlot("snapshot"));
  document.getElementById("btnPinLive").addEventListener("click", () => pinCurrentPlot("live"));
  document.getElementById("btnPinnedMode").addEventListener("click", togglePinnedMode);
  document.getElementById("pinnedViewSelect").addEventListener("change", (e) => {
    if (pinnedState && pinnedState.mode === "live") {
      pinnedState.view = e.target.value;
      rerenderPinned();
    }
  });
  document.getElementById("btnUnpin").addEventListener("click", () => {
    pinnedState = null;
    pinnedCrossMeta = null;
    document.getElementById("pinnedPane").classList.remove("visible");
    setTimeout(handleLayoutResize, 60);
  });

  document.getElementById("btnCloseModal").addEventListener("click", closeModal);
  document.getElementById("modalBackdrop").addEventListener("click", (e) => {
    if (e.target.id === "modalBackdrop") closeModal();
  });

  document.getElementById("btnSaveCross").addEventListener("click", () => {
    const a = document.createElement("a");
    a.download = "espectros_resta_cruzada.png";
    a.href = document.getElementById("crossCanvas").toDataURL("image/png");
    a.click();
  });

  document.getElementById("crossCanvas").addEventListener("click", (e) => onCrossCanvasClick(e, crossMeta));
  document.getElementById("pinnedCrossCanvas").addEventListener("click", (e) => onCrossCanvasClick(e, pinnedCrossMeta));

  const dz = document.getElementById("dropZone");
  const fi = document.getElementById("fileInput");
  dz.addEventListener("click", () => fi.click());
  fi.addEventListener("change", (e) => handleUploadedFiles(e.target.files));
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault(); dz.classList.remove("dragover");
    handleUploadedFiles(e.dataTransfer.files);
  });

  loadSeries();
}

function selectDefaultRefs(laser) {
  const defs = laser === 633
    ? new Set(["ref_c_emeraldina_647nm", "ref_d_pernigranilina_647nm", "ref_fig4_pani_pss_hidrogel_647nm"])
    : new Set(["ref_a_leucoemeraldina_458nm", "ref_b_emeraldina_458nm", "ref_fig1_K2SO4_EB_583nm", "ref_fig4_pani_pss_hidrogel_647nm"]);
  checkedRefs = new Set();
  document.querySelectorAll("#refList input[type=checkbox]").forEach(cb => {
    const on = defs.has(cb.dataset.refName);
    cb.checked = on;
    if (on) checkedRefs.add(cb.dataset.refName);
  });
}

function loadSeries() {
  const sKey = document.getElementById("seriesSelect").value;
  visibleIndices = [];
  checkedSet = new Set();
  for (let i = 0; i < DATA.spectra.length; i++) {
    const sp = DATA.spectra[i];
    if (sKey === "all" || sp.series === sKey || sp.series === "uploaded") {
      visibleIndices.push(i);
      checkedSet.add(i);
    }
  }
  selectedRowIdx = visibleIndices.length ? visibleIndices[0] : -1;
  rebuildCurveList();
  selectDefaultRefs(getActiveLaser());
  updateContextBar();
  render(true);
}

function rebuildCurveList() {
  const el = document.getElementById("curveList");
  const diffSel = document.getElementById("diffRefSelect");
  const prevDiff = diffSel.value;
  el.innerHTML = "";
  diffSel.innerHTML = "";

  visibleIndices.forEach((gi, k) => {
    const sp = DATA.spectra[gi];
    const col = curveColor(k, visibleIndices.length);
    const row = document.createElement("div");
    row.className = "list-item" + (gi === selectedRowIdx ? " selected-row" : "");
    row.dataset.gi = gi;

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = checkedSet.has(gi);
    cb.dataset.gi = gi;
    cb.addEventListener("change", () => {
      if (cb.checked) checkedSet.add(gi); else checkedSet.delete(gi);
      render();
    });

    const sw = document.createElement("span");
    sw.className = "swatch";
    sw.style.background = col;

    const lbl = document.createElement("label");
    lbl.textContent = sp.name;
    lbl.title = `${sp.name} (${sp.laser} nm)`;
    lbl.addEventListener("click", () => {
      selectedRowIdx = gi;
      document.querySelectorAll("#curveList .list-item").forEach(r =>
        r.classList.toggle("selected-row", Number(r.dataset.gi) === gi)
      );
    });
    lbl.addEventListener("dblclick", () => openSingleCurveModal(gi));

    const btn = document.createElement("button");
    btn.className = "mini-btn";
    btn.textContent = "🔍";
    btn.title = "Inspeccionar crudo + línea de base + procesado";
    btn.addEventListener("click", () => openSingleCurveModal(gi));

    row.appendChild(cb);
    row.appendChild(sw);
    row.appendChild(lbl);
    row.appendChild(btn);
    el.appendChild(row);

    const opt = document.createElement("option");
    opt.value = gi;
    opt.textContent = sp.name;
    diffSel.appendChild(opt);
  });

  if (prevDiff && visibleIndices.includes(Number(prevDiff))) diffSel.value = prevDiff;
}

function syncCurveCheckboxes() {
  document.querySelectorAll("#curveList input[type=checkbox]").forEach(cb => {
    cb.checked = checkedSet.has(Number(cb.dataset.gi));
  });
}

function updateContextBar() {
  const showWf = ["waterfall", "cascada_3x2", "referencias"].includes(currentView);
  const showDiff = currentView === "diferencia";
  const showCmp = currentView === "comparar_picos";
  document.getElementById("wfWrap").style.display = showWf ? "inline-flex" : "none";
  document.getElementById("diffRefWrap").style.display = showDiff ? "inline-flex" : "none";
  document.getElementById("peakCmpWrap").style.display = showCmp ? "inline-flex" : "none";
}

function measurePeakWindow(nu, y, center, tol) {
  let maxVal = -Infinity, peakNu = center, area = 0, count = 0;
  let prevNu = null, prevY = null;
  for (let i = 0; i < nu.length; i++) {
    if (Math.abs(nu[i] - center) <= tol) {
      count++;
      if (y[i] > maxVal) { maxVal = y[i]; peakNu = nu[i]; }
      if (prevNu !== null) {
        area += 0.5 * (Math.max(0, prevY) + Math.max(0, y[i])) * (nu[i] - prevNu);
      }
      prevNu = nu[i];
      prevY = y[i];
    }
  }
  if (count === 0) return { inRange: false, maxVal: NaN, area: NaN, peakNu: NaN };
  return { inRange: true, maxVal, area, peakNu };
}

function computePeakComparisonRows() {
  const active = getActiveSpectra();
  const pA = parseFloat(document.getElementById("cmpPeakA").value) || 1325;
  const pB = parseFloat(document.getElementById("cmpPeakB").value) || 1485;
  const tol = Math.max(2, parseFloat(document.getElementById("cmpTol").value) || 15);
  const metric = document.getElementById("cmpMetric").value;
  const rows = active.map(a => {
    const mA = measurePeakWindow(a.spec.nu, a.y, pA, tol);
    const mB = measurePeakWindow(a.spec.nu, a.y, pB, tol);
    const vA = metric === "area" ? mA.area : mA.maxVal;
    const vB = metric === "area" ? mB.area : mB.maxVal;
    const ratio = (Number.isFinite(vA) && Number.isFinite(vB) && Math.abs(vB) > 1e-9) ? vA / vB : NaN;
    const denom = (Number.isFinite(vA) && Number.isFinite(vB)) ? (Math.max(0, vA) + Math.max(0, vB)) : NaN;
    const frac = (Number.isFinite(denom) && denom > 1e-9) ? Math.max(0, vA) / denom : NaN;
    const diff = (Number.isFinite(vA) && Number.isFinite(vB)) ? (vA - vB) : NaN;
    return {
      name: a.spec.name, color: a.color,
      mA, mB, vA, vB, ratio, frac, diff
    };
  });
  return { pA, pB, tol, metric, rows };
}

function exportPeakComparerCsv() {
  const { pA, pB, tol, rows } = computePeakComparisonRows();
  if (!rows.length) return;
  const hdr = [
    "muestra",
    `nu_A_${Math.round(pA)}_cm1`, `altura_A_${Math.round(pA)}`, `area_A_${Math.round(pA)}`,
    `nu_B_${Math.round(pB)}_cm1`, `altura_B_${Math.round(pB)}`, `area_B_${Math.round(pB)}`,
    "ratio_A_B", "frac_A_AB", "diff_A_B"
  ];
  const fmt = v => Number.isFinite(v) ? v.toFixed(5) : "";
  const lines = [hdr.join(",")];
  for (const r of rows) {
    lines.push([
      `"${r.name.replace(/"/g, '""')}"`,
      fmt(r.mA.peakNu), fmt(r.mA.maxVal), fmt(r.mA.area),
      fmt(r.mB.peakNu), fmt(r.mB.maxVal), fmt(r.mB.area),
      fmt(r.ratio), fmt(r.frac), fmt(r.diff)
    ].join(","));
  }
  const blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.download = `comparacion_picos_${Math.round(pA)}_vs_${Math.round(pB)}_pm${Math.round(tol)}.csv`;
  a.href = URL.createObjectURL(blob);
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// ========================================================================= Upload extra .txt
function simpleBaselineAndSmooth(y) {
  const n = y.length;
  const win = Math.max(15, Math.min(81, Math.floor(n / 12) | 1));
  const half = Math.floor(win / 2);
  const blMin = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let mn = Infinity;
    for (let j = Math.max(0, i - half); j <= Math.min(n - 1, i + half); j++) if (y[j] < mn) mn = y[j];
    blMin[i] = mn;
  }
  const bl = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let s = 0, c = 0;
    for (let j = Math.max(0, i - half); j <= Math.min(n - 1, i + half); j++) { s += blMin[j]; c++; }
    bl[i] = s / c;
  }
  const sub = y.map((v, i) => v - bl[i]);
  const clean = sub.map((_, i) => {
    let s = 0, c = 0;
    for (let j = Math.max(0, i - 2); j <= Math.min(n - 1, i + 2); j++) { s += sub[j]; c++; }
    return s / c;
  });
  return { baseline: Array.from(bl), clean };
}

function handleUploadedFiles(fileList) {
  if (!fileList || !fileList.length) return;
  let pending = fileList.length;
  for (const file of fileList) {
    const reader = new FileReader();
    reader.onload = (ev) => {
      const lines = String(ev.target.result || "").split(/\r?\n/);
      const pairs = [];
      for (const rawLine of lines) {
        const s = rawLine.trim();
        if (!s || s.startsWith("#")) continue;
        const parts = s.split(/[\t;\s]+/).filter(Boolean);
        if (parts.length >= 2) {
          const x = parseFloat(parts[0].replace(",", "."));
          const y = parseFloat(parts[1].replace(",", "."));
          if (Number.isFinite(x) && Number.isFinite(y)) pairs.push([x, y]);
        }
      }
      if (pairs.length >= 10) {
        pairs.sort((a, b) => a[0] - b[0]);
        const nu = pairs.map(p => p[0]);
        const raw = pairs.map(p => p[1]);
        const { baseline, clean } = simpleBaselineAndSmooth(raw);
        const name = file.name.replace(/\.[^.]+$/, "");
        const wl = /633|rojo/i.test(file.name) ? 633 : 532;
        const newIdx = DATA.spectra.length;
        DATA.spectra.push({ name: `[+] ${name}`, file: file.name, series: "uploaded", laser: wl, unit: "u.a.", nu, raw, baseline, clean });
        visibleIndices.push(newIdx);
        checkedSet.add(newIdx);
      }
      pending--;
      if (pending === 0) { rebuildCurveList(); render(); }
    };
    reader.readAsText(file);
  }
}

// ========================================================================= Rendering
function render(resetX = false) {
  const t0 = performance.now();
  const mainPlot = document.getElementById("mainPlot");
  const crossWrap = document.getElementById("crossWrap");

  if (currentView === "resta_cruzada") {
    mainPlot.style.display = "none";
    crossWrap.style.display = "flex";
    const payload = computeCrossPayload();
    crossMeta = drawCrossCanvas(document.getElementById("crossCanvas"), document.getElementById("crossHost"), payload);
    lastPlotSpec = payload
      ? { kind: "cross", view: "resta_cruzada", payload, title: `Resta cruzada (${payload.sub.length} curvas)` }
      : null;
    document.getElementById("statusInfo").textContent =
      `Vista: Resta cruzada | Curvas activas: ${getActiveSpectra().length}/${visibleIndices.length} | ${(performance.now() - t0).toFixed(0)} ms`;
    if (pinnedState && pinnedState.mode === "live") rerenderPinned();
    return;
  }

  mainPlot.style.display = "block";
  crossWrap.style.display = "none";

  const xLock = resetX ? null : getLockedXRange();
  const spec = buildPlotlySpec(currentView, xLock);
  applyThemeToLayout(spec.layout);
  lastPlotSpec = { kind: "plotly", view: currentView, data: spec.data, layout: spec.layout, title: spec.title };
  Plotly.react("mainPlot", spec.data, spec.layout, PLOT_CFG);

  document.getElementById("statusInfo").textContent =
    `Vista: ${currentView} | Curvas activas: ${getActiveSpectra().length}/${visibleIndices.length} | Láser: ${getActiveLaser()} nm | ${(performance.now() - t0).toFixed(0)} ms`;
  if (pinnedState && pinnedState.mode === "live") rerenderPinned();
}

function buildPlotlySpec(view, xLock) {
  const tc = themeColors();
  const active = getActiveSpectra();
  const wl = getActiveLaser();
  const showLabels = document.getElementById("chkPeakLabels").checked;
  const prepOn = document.getElementById("chkPrep").checked;
  const wfStep = parseFloat(document.getElementById("wfSlider").value);

  if (!active.length) {
    return {
      title: "Sin curvas",
      data: [],
      layout: {
        annotations: [{ text: "Seleccioná al menos una curva en el panel izquierdo.", showarrow: false, font: { size: 14, color: tc.muted } }],
        xaxis: { visible: false }, yaxis: { visible: false }
      }
    };
  }

  let nuLo = Infinity, nuHi = -Infinity;
  for (const a of active) {
    if (a.spec.nu[0] < nuLo) nuLo = a.spec.nu[0];
    if (a.spec.nu[a.spec.nu.length - 1] > nuHi) nuHi = a.spec.nu[a.spec.nu.length - 1];
  }

  const fsc = getFontScale();
  const extraTop = Math.max(0, (fsc - 1.0) * 0.14);
  const mL = Math.round(72 * (0.7 + 0.3 * fsc));
  const mT = Math.round(48 * (0.7 + 0.3 * fsc));
  const mB = Math.round(112 * (0.7 + 0.3 * fsc));

  // Leyenda horizontal abajo para que nunca aplaste el ancho del gráfico (ni siquiera en modo Pin)
  const bottomLegend = {
    orientation: "h",
    x: 0, xanchor: "left",
    y: -0.17 - Math.max(0, (fsc - 1.0) * 0.05), yanchor: "top",
    font: { size: fs(13) },
    bgcolor: "rgba(0,0,0,0)"
  };

  if (view === "overlay") {
    const traces = active.map(a => ({
      x: a.spec.nu, y: a.y, type: "scatter", mode: "lines",
      name: a.spec.name, line: { color: a.color, width: 1.9 },
      hovertemplate: `<b>${a.spec.name}</b><br>ν̃ = %{x:.1f} cm⁻¹<br>I = %{y:.4g}<extra></extra>`
    }));
    const peaks = getFilteredPeaks(wl, nuLo, nuHi);
    const { shapes, annotations } = buildPeakShapesAndAnnotations(peaks, {
      yLine0: 0, yLine1: showLabels ? Math.max(0.68, 0.79 - extraTop) : 1.0,
      yText: Math.max(0.695, 0.805 - extraTop), showLabels
    });
    let yMin = Infinity, yMax = -Infinity;
    for (const a of active) for (const v of a.y) { if (v < yMin) yMin = v; if (v > yMax) yMax = v; }
    const span = Math.max(yMax - yMin, 1e-6);
    const title = `Superposición — ${active.length} curvas (${wl} nm | prep=${prepOn ? "ON" : "OFF"})`;
    return {
      title,
      data: traces,
      layout: {
        title: { text: title, font: { size: fs(17) } },
        margin: { l: mL, r: 18, t: mT, b: mB },
        xaxis: { title: "Desplazamiento Raman (cm⁻¹)", range: xLock || [nuLo, nuHi], showgrid: true },
        yaxis: { title: active[0].yLabel, range: [yMin - 0.06 * span, yMin + (showLabels ? (1.32 + extraTop * 1.6) : 1.06) * span], showgrid: true },
        legend: bottomLegend,
        shapes, annotations, hovermode: "closest"
      }
    };
  }

  if (view === "waterfall") {
    let amp = 0;
    for (const a of active) {
      let mn = Infinity, mx = -Infinity;
      for (const v of a.y) { if (v < mn) mn = v; if (v > mx) mx = v; }
      if (mx - mn > amp) amp = mx - mn;
    }
    amp = amp || 1.0;
    const step = wfStep * amp;
    const traces = [], textAnn = [];
    active.forEach((a, k) => {
      const off = k * step;
      traces.push({
        x: a.spec.nu, y: a.y.map(v => v + off), type: "scatter", mode: "lines",
        name: a.spec.name, line: { color: a.color, width: 1.8 }, showlegend: false,
        hovertemplate: `<b>${a.spec.name}</b><br>ν̃ = %{x:.1f} cm⁻¹<extra></extra>`
      });
      textAnn.push({
        x: nuHi + 14, y: a.y[a.y.length - 1] + off, xref: "x", yref: "y",
        text: a.spec.name, showarrow: false, xanchor: "left", yanchor: "middle",
        font: { size: fs(13), color: a.color }
      });
    });
    const yDataTop = active.length * step + 0.15 * amp;
    const yLimHi = showLabels ? yDataTop * (1.24 + extraTop) + 0.55 * amp * fsc : yDataTop + 0.25 * amp;
    const peaks = getFilteredPeaks(wl, nuLo, nuHi);
    const { shapes, annotations } = buildPeakShapesAndAnnotations(peaks, {
      yrefLine: "y", yLine0: -0.15 * amp, yLine1: yDataTop - 0.06 * amp,
      yrefText: "y", yText: yDataTop, showLabels
    });
    const title = `Waterfall — ${active.length} curvas (${wl} nm)`;
    return {
      title,
      data: traces,
      layout: {
        title: { text: title, font: { size: fs(17) } },
        margin: { l: Math.round(52 * (0.7 + 0.3 * fsc)), r: 18, t: mT, b: Math.round(58 * (0.7 + 0.3 * fsc)) },
        xaxis: { title: "Desplazamiento Raman (cm⁻¹)", range: xLock || [nuLo, nuHi + (0.34 * fsc) * (nuHi - nuLo)], showgrid: true },
        yaxis: { title: `${active[0].yLabel} (apilado)`, showticklabels: false, range: [-0.15 * amp, yLimHi], showgrid: false },
        shapes, annotations: annotations.concat(textAnn), hovermode: "closest"
      }
    };
  }

  if (view === "cascada_3x2") {
    const panels = [
      ["PB", "Pernigranilina Base (PB)"],
      ["PS", "Pernigranilina Sal (PS)"],
      ["EB", "Emeraldina Base (EB)"],
      ["ES", "Emeraldina Sal (ES)"],
      ["LB", "Leucoemeraldina Base (LB)"],
      ["LS", "Leucoemeraldina Sal (LS)"]
    ];
    const traces = [], allShapes = [], allAnns = [];
    const yDataTop = active.length * wfStep + 0.18;
    const yLimHi = yDataTop * (1.40 + extraTop) + 0.70 * fsc;
    const xRange = xLock || [nuLo, nuHi + (0.40 * fsc) * (nuHi - nuLo)];

    const layout = {
      title: { text: `Cascada por forma PANI (${wl} nm) — (*) marcador primario diagnóstico`, font: { size: fs(16) } },
      margin: { l: 38, r: 16, t: Math.round(54 * (0.7 + 0.3 * fsc)), b: Math.round(54 * (0.7 + 0.3 * fsc)) },
      showlegend: false, hovermode: "closest"
    };

    const rowDomains = [[0.70, 0.96], [0.36, 0.62], [0.02, 0.28]];
    const colDomains = [[0.00, 0.48], [0.52, 1.00]];

    panels.forEach(([cod, tit], idx) => {
      const r = Math.floor(idx / 2), c = idx % 2;
      const axNum = idx === 0 ? "" : String(idx + 1);
      const xId = "x" + axNum, yId = "y" + axNum;
      const colForm = speciesColor(cod);

      layout["xaxis" + axNum] = {
        domain: colDomains[c], anchor: yId, range: xRange,
        matches: idx === 0 ? undefined : "x",
        showticklabels: r === 2,
        title: r === 2 ? { text: "Desplazamiento Raman (cm⁻¹)", font: { size: fs(13.5) } } : undefined,
        tickfont: { size: fs(12) },
        showgrid: true
      };
      layout["yaxis" + axNum] = {
        domain: rowDomains[r], anchor: xId, range: [-0.15, yLimHi],
        showticklabels: false, showgrid: false
      };

      allAnns.push({
        x: 0.5 * (colDomains[c][0] + colDomains[c][1]),
        y: rowDomains[r][1] + 0.006,
        xref: "paper", yref: "paper",
        text: `<b>${tit}</b>`, showarrow: false, xanchor: "center", yanchor: "bottom",
        font: { size: fs(14), color: colForm }
      });

      active.forEach((a, k) => {
        let mx = -Infinity;
        for (const v of a.y) if (v > mx) mx = v;
        const inv = mx > 0 ? 1 / mx : 1;
        const off = k * wfStep;
        traces.push({
          x: a.spec.nu, y: a.y.map(v => v * inv + off),
          xaxis: xId, yaxis: yId, type: "scatter", mode: "lines",
          line: { color: a.color, width: 1.5 }, name: a.spec.name,
          hovertemplate: `<b>${a.spec.name}</b><br>ν̃ = %{x:.1f} cm⁻¹<extra></extra>`
        });
        allAnns.push({
          x: nuHi + 10, y: off + 0.35, xref: xId, yref: yId,
          text: a.spec.name, showarrow: false, xanchor: "left", yanchor: "middle",
          font: { size: fs(11), color: a.color }
        });
      });

      const pf = getFilteredPeaks(wl, nuLo, nuHi, cod);
      const { shapes, annotations } = buildPeakShapesAndAnnotations(pf, {
        xref: xId, yrefLine: yId, yLine0: -0.15, yLine1: yDataTop - 0.08,
        yrefText: yId, yText: yDataTop, showLabels, minSpacing: 26
      });
      allShapes.push(...shapes);
      allAnns.push(...annotations);
    });

    layout.shapes = allShapes;
    layout.annotations = allAnns;
    return { title: `Cascada 3×2 (${wl} nm)`, data: traces, layout };
  }

  if (view === "diferencia") {
    const refGi = Number(document.getElementById("diffRefSelect").value);
    const refSpec = DATA.spectra[refGi] || active[0].spec;
    const norm = document.getElementById("normSelect").value;
    const { clean: refClean } = getSpecArrays(refSpec);
    const yRef = normalizeArray(refSpec.nu, prepOn ? refClean : refSpec.raw, norm).y;

    const cLo = Math.max(nuLo, refSpec.nu[0]);
    const cHi = Math.min(nuHi, refSpec.nu[refSpec.nu.length - 1]);
    const nPts = Math.min(1200, Math.max(300, refSpec.nu.length));
    const grid = Array.from({ length: nPts }, (_, i) => cLo + (i / (nPts - 1)) * (cHi - cLo));
    const yrI = interpLinear(grid, refSpec.nu, yRef);

    const traces = [];
    let yMin = 0, yMax = 0;
    for (const a of active) {
      if (a.gi === refGi) continue;
      const yi = interpLinear(grid, a.spec.nu, a.y);
      const diff = yi.map((v, i) => v - yrI[i]);
      for (const v of diff) { if (v < yMin) yMin = v; if (v > yMax) yMax = v; }
      traces.push({
        x: grid, y: diff, type: "scatter", mode: "lines",
        // Nombre corto en la leyenda (la referencia ya figura en el título)
        name: a.spec.name, line: { color: a.color, width: 1.7 },
        hovertemplate: `<b>${a.spec.name} − ${refSpec.name}</b><br>ν̃ = %{x:.1f} cm⁻¹<br>ΔI = %{y:.4g}<extra></extra>`
      });
    }
    const span = Math.max(yMax - yMin, 1e-4);
    const peaks = getFilteredPeaks(wl, cLo, cHi);
    const { shapes, annotations } = buildPeakShapesAndAnnotations(peaks, {
      yLine0: 0, yLine1: showLabels ? Math.max(0.68, 0.79 - extraTop) : 1.0,
      yText: Math.max(0.695, 0.805 - extraTop), showLabels
    });
    shapes.push({
      type: "line", xref: "paper", yref: "y", x0: 0, x1: 1, y0: 0, y1: 0,
      line: { color: tc.zeroLine, width: 1, dash: "dash" }
    });
    const title = `Diferencia vs. '${refSpec.name}' (${wl} nm)`;
    return {
      title,
      data: traces,
      layout: {
        title: { text: title, font: { size: fs(17) } },
        margin: { l: mL, r: 18, t: mT, b: mB },
        xaxis: { title: "Desplazamiento Raman (cm⁻¹)", range: xLock || [cLo, cHi], showgrid: true },
        yaxis: { title: "I_muestra − I_ref", range: [yMin - 0.08 * span, yMin + (showLabels ? (1.36 + extraTop * 1.6) : 1.08) * span], showgrid: true },
        legend: bottomLegend,
        shapes, annotations, hovermode: "closest"
      }
    };
  }

  if (view === "referencias") {
    const items = [];
    for (const a of active) {
      let mx = -Infinity;
      for (const v of a.y) if (v > mx) mx = v;
      const inv = mx > 0 ? 1 / mx : 1;
      items.push({ name: a.spec.name, nu: a.spec.nu, y: a.y.map(v => v * inv), isRef: false, color: a.color });
    }
    let ri = 0;
    for (const r of DATA.references) {
      if (!checkedRefs.has(r.name)) continue;
      items.push({ name: `REF: ${r.name}`, nu: r.nu, y: r.y, isRef: true, color: REF_PALETTE[ri % REF_PALETTE.length] });
      ri++;
    }
    let xLo = Infinity, xHi = -Infinity;
    for (const it of items) {
      if (it.nu[0] < xLo) xLo = it.nu[0];
      if (it.nu[it.nu.length - 1] > xHi) xHi = it.nu[it.nu.length - 1];
    }
    const traces = [], textAnn = [];
    items.forEach((it, k) => {
      const off = k * wfStep;
      traces.push({
        x: it.nu, y: it.y.map(v => v + off), type: "scatter", mode: "lines",
        name: it.name, showlegend: false,
        line: { color: it.color, width: it.isRef ? 1.7 : 1.8, dash: it.isRef ? "dash" : "solid" },
        hovertemplate: `<b>${it.name}</b><br>ν̃ = %{x:.1f} cm⁻¹<extra></extra>`
      });
      textAnn.push({
        x: xHi + 14, y: off + 0.35, xref: "x", yref: "y",
        text: it.isRef ? `<b>${it.name}</b>` : it.name,
        showarrow: false, xanchor: "left", yanchor: "middle",
        font: { size: fs(12.5), color: it.color }
      });
    });
    const yDataTop = items.length * wfStep + 0.15;
    const yLimHi = showLabels ? yDataTop * (1.24 + extraTop) + 0.60 * fsc : yDataTop + 0.3;
    const peaks = getFilteredPeaks(wl, xLo, xHi);
    const { shapes, annotations } = buildPeakShapesAndAnnotations(peaks, {
      yrefLine: "y", yLine0: -0.15, yLine1: yDataTop - 0.08,
      yrefText: "y", yText: yDataTop, showLabels
    });
    const title = `Experimentales (sólida) vs. Referencias (punteada) — ${wl} nm`;
    return {
      title,
      data: traces,
      layout: {
        title: { text: title, font: { size: fs(17) } },
        margin: { l: Math.round(52 * (0.7 + 0.3 * fsc)), r: 18, t: mT, b: Math.round(58 * (0.7 + 0.3 * fsc)) },
        xaxis: { title: "Desplazamiento Raman (cm⁻¹)", range: xLock || [xLo, xHi + (0.40 * fsc) * (xHi - xLo)], showgrid: true },
        yaxis: { title: "Intensidad normalizada (apilada)", showticklabels: false, range: [-0.15, yLimHi], showgrid: false },
        shapes, annotations: annotations.concat(textAnn), hovermode: "closest"
      }
    };
  }

  if (view === "comparar_picos") {
    const { pA, pB, tol, metric, rows } = computePeakComparisonRows();
    const mode = document.getElementById("cmpMode").value;
    const names = rows.map(r => r.name);
    const yTop = rows.map(r => mode === "frac" ? r.frac : (mode === "diff" ? r.diff : r.ratio));
    const yTopText = yTop.map(v => Number.isFinite(v) ? v.toFixed(2) : "N/A");
    const metricLbl = metric === "area" ? "Área" : "Altura";
    const modeLbl = mode === "frac"
      ? `Fracción ${Math.round(pA)} / (${Math.round(pA)} + ${Math.round(pB)})`
      : (mode === "diff" ? `Diferencia ${Math.round(pA)} − ${Math.round(pB)}` : `Cociente ${Math.round(pA)} / ${Math.round(pB)}`);
    const refVal = mode === "frac" ? 0.5 : (mode === "diff" ? 0.0 : 1.0);

    const hoverTop = rows.map(r =>
      `<b>${r.name}</b><br>` +
      `Pico A (${Math.round(pA)}±${tol}): ν̃=${Number.isFinite(r.mA.peakNu) ? r.mA.peakNu.toFixed(1) : "—"} cm⁻¹, ${metricLbl}=${Number.isFinite(r.vA) ? r.vA.toFixed(4) : "—"}<br>` +
      `Pico B (${Math.round(pB)}±${tol}): ν̃=${Number.isFinite(r.mB.peakNu) ? r.mB.peakNu.toFixed(1) : "—"} cm⁻¹, ${metricLbl}=${Number.isFinite(r.vB) ? r.vB.toFixed(4) : "—"}<br>` +
      `A/B = ${Number.isFinite(r.ratio) ? r.ratio.toFixed(3) : "—"} | A/(A+B) = ${Number.isFinite(r.frac) ? r.frac.toFixed(3) : "—"}`
    );

    const shortMode = mode === "frac"
      ? `${Math.round(pA)}/(${Math.round(pA)}+${Math.round(pB)})`
      : (mode === "diff" ? `${Math.round(pA)}−${Math.round(pB)}` : `${Math.round(pA)}/${Math.round(pB)}`);
    const finiteTop = yTop.filter(Number.isFinite);
    const yTopMin = finiteTop.length ? Math.min(refVal, ...finiteTop) : refVal - 0.5;
    const yTopMax = finiteTop.length ? Math.max(refVal, ...finiteTop) : refVal + 0.5;
    const yTopSpan = Math.max(yTopMax - yTopMin, 0.2);

    const colA = isDark ? "#4EA8DE" : "#1f77b4";
    const colB = isDark ? "#FF8C42" : "#d62728";
    const traces = [
      {
        x: names, y: yTop, xaxis: "x", yaxis: "y",
        type: "scatter", mode: "lines+markers+text",
        name: shortMode,
        text: yTopText, textposition: "top center",
        textfont: { size: fs(12.5), color: tc.text },
        line: { color: isDark ? "#3fb950" : "#2ca02c", width: 2.2 },
        marker: { size: Math.round(10 * (0.8 + 0.2 * fsc)), color: rows.map(r => r.color), line: { width: 1.2, color: tc.paper } },
        hovertext: hoverTop, hovertemplate: "%{hovertext}<extra></extra>"
      },
      {
        x: names, y: rows.map(r => r.vA), xaxis: "x2", yaxis: "y2",
        type: "bar", name: `Pico A (${Math.round(pA)})`,
        marker: { color: colA },
        customdata: rows.map(r => Number.isFinite(r.mA.peakNu) ? r.mA.peakNu.toFixed(1) : "—"),
        hovertemplate: `<b>%{x}</b><br>Pico A (${Math.round(pA)}±${tol} cm⁻¹)<br>Máx en ν̃ = %{customdata} cm⁻¹<br>${metricLbl} = %{y:.4g}<extra></extra>`
      },
      {
        x: names, y: rows.map(r => r.vB), xaxis: "x2", yaxis: "y2",
        type: "bar", name: `Pico B (${Math.round(pB)})`,
        marker: { color: colB },
        customdata: rows.map(r => Number.isFinite(r.mB.peakNu) ? r.mB.peakNu.toFixed(1) : "—"),
        hovertemplate: `<b>%{x}</b><br>Pico B (${Math.round(pB)}±${tol} cm⁻¹)<br>Máx en ν̃ = %{customdata} cm⁻¹<br>${metricLbl} = %{y:.4g}<extra></extra>`
      }
    ];

    const title = `Comparación de picos: ${Math.round(pA)} vs ${Math.round(pB)} cm⁻¹ (±${tol}, ${metricLbl}) — ${wl} nm`;
    return {
      title,
      data: traces,
      layout: {
        title: { text: title, font: { size: fs(15) }, x: 0.01, xanchor: "left", y: 0.98, yref: "container" },
        margin: { l: Math.round(74 * (0.7 + 0.3 * fsc)), r: 18, t: Math.round(92 * (0.7 + 0.3 * fsc)), b: Math.round(130 * (0.65 + 0.35 * fsc)) },
        barmode: "group",
        xaxis: { domain: [0, 1], anchor: "y", showticklabels: false, showgrid: true },
        yaxis: {
          domain: [0.55, 0.96], anchor: "x", title: modeLbl, showgrid: true,
          range: [yTopMin - 0.14 * yTopSpan, yTopMax + (0.28 + Math.max(0, (fsc - 1.0) * 0.14)) * yTopSpan]
        },
        xaxis2: { domain: [0, 1], anchor: "y2", matches: "x", tickangle: -30, tickfont: { size: fs(12) }, showgrid: true },
        yaxis2: { domain: [0.06, 0.45], anchor: "x2", title: `${metricLbl} individual`, showgrid: true },
        legend: { orientation: "h", x: 0, xanchor: "left", y: 1.02, yanchor: "bottom", font: { size: fs(12.5) }, bgcolor: "rgba(0,0,0,0)" },
        shapes: [{
          type: "line", xref: "paper", yref: "y", x0: 0, x1: 1, y0: refVal, y1: refVal,
          line: { color: tc.zeroLine, width: 1, dash: "dash" }
        }],
        hovermode: "closest"
      }
    };
  }

  return { title: "", data: [], layout: {} };
}

// ========================================================================= Dynamic Full-Size Canvas Cross-Subtraction
function computeCrossPayload() {
  const active = getActiveSpectra();
  if (active.length < 2) return null;
  const maxN = 8;
  const sub = active.length > maxN
    ? Array.from({ length: maxN }, (_, i) => active[Math.round(i * (active.length - 1) / (maxN - 1))])
    : active;
  let cLo = -Infinity, cHi = Infinity;
  for (const a of sub) {
    if (a.spec.nu[0] > cLo) cLo = a.spec.nu[0];
    if (a.spec.nu[a.spec.nu.length - 1] < cHi) cHi = a.spec.nu[a.spec.nu.length - 1];
  }
  const nPts = 360;
  const grid = Array.from({ length: nPts }, (_, i) => cLo + (i / (nPts - 1)) * (cHi - cLo));
  const mat = sub.map(a => interpLinear(grid, a.spec.nu, a.y));

  let dMax = 1e-6, yMaxD = 1e-6, yMinD = 0;
  for (let r = 0; r < sub.length; r++) {
    for (const v of mat[r]) { if (v > yMaxD) yMaxD = v; if (v < yMinD) yMinD = v; }
    for (let c = 0; c < sub.length; c++) {
      if (r === c) continue;
      for (let i = 0; i < nPts; i++) {
        const d = Math.abs(mat[r][i] - mat[c][i]);
        if (d > dMax) dMax = d;
      }
    }
  }
  return { sub, grid, mat, dMax, yMaxD, yMinD, nPts, laser: getActiveLaser() };
}

function drawCrossCanvas(canvas, hostEl, payload) {
  const tc = themeColors();
  const ctx = canvas.getContext("2d");
  if (!payload) {
    const w = Math.max(420, (hostEl.clientWidth || 500) - 16);
    canvas.width = w; canvas.height = 120;
    canvas.style.width = w + "px"; canvas.style.height = "120px";
    ctx.fillStyle = tc.paper; ctx.fillRect(0, 0, w, 120);
    ctx.fillStyle = tc.muted; ctx.font = "14px sans-serif"; ctx.textAlign = "center";
    ctx.fillText("Seleccioná al menos 2 curvas para la resta cruzada.", w / 2, 65);
    return null;
  }

  const { sub, grid, mat, dMax, yMaxD, yMinD, nPts, laser } = payload;
  const nc = sub.length;

  // Escalar dinámicamente al tamaño real del contenedor disponible
  const fsc = getFontScale();
  const hdrPx = fs(13.5);
  const tagPx = fs(11.5);
  const availW = Math.max(460, (hostEl.clientWidth || 960) - 12);
  const availH = Math.max(360, (hostEl.clientHeight || 640) - 12);
  const padL = Math.min(Math.round(220 * fsc), Math.max(Math.round(125 * fsc), Math.floor(availW * 0.15)));
  const padT = Math.round(34 * (0.7 + 0.3 * fsc)), padR = 12, padB = 18, gap = 7;

  const cellW = Math.max(115, Math.floor((availW - padL - padR - (nc - 1) * gap) / nc));
  const cellH = Math.max(82, Math.floor((availH - padT - padB - (nc - 1) * gap) / nc));
  const W = padL + nc * cellW + (nc - 1) * gap + padR;
  const H = padT + nc * cellH + (nc - 1) * gap + padB;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);

  canvas.width = W * dpr;
  canvas.height = H * dpr;
  canvas.style.width = W + "px";
  canvas.style.height = H + "px";
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = tc.paper;
  ctx.fillRect(0, 0, W, H);

  const maxColChars = Math.max(8, Math.floor(cellW / (0.62 * hdrPx)));
  const maxRowChars = Math.max(10, Math.floor((padL - 14) / (0.60 * hdrPx)));

  for (let r = 0; r < nc; r++) {
    for (let c = 0; c < nc; c++) {
      const x0 = padL + c * (cellW + gap);
      const y0 = padT + r * (cellH + gap);

      ctx.fillStyle = (r === c) ? tc.diagBg : tc.plot;
      ctx.fillRect(x0, y0, cellW, cellH);
      ctx.strokeStyle = tc.cellBorder;
      ctx.lineWidth = 1;
      ctx.strokeRect(x0, y0, cellW, cellH);

      if (r === 0) {
        ctx.fillStyle = tc.text;
        ctx.font = `600 ${hdrPx}px sans-serif`;
        ctx.textAlign = "center";
        const nm = sub[c].spec.name;
        const cut = nm.length > maxColChars ? nm.slice(0, maxColChars - 1) + "…" : nm;
        ctx.fillText(`− ${cut}`, x0 + cellW / 2, padT - 10);
      }
      if (c === 0) {
        ctx.fillStyle = tc.text;
        ctx.font = `600 ${hdrPx}px sans-serif`;
        ctx.textAlign = "right";
        const nm = sub[r].spec.name;
        const cut = nm.length > maxRowChars ? nm.slice(0, maxRowChars - 1) + "…" : nm;
        ctx.fillText(cut, padL - 9, y0 + cellH / 2 + Math.round(hdrPx * 0.32));
      }

      if (r === c) {
        ctx.beginPath();
        const span = Math.max(yMaxD - yMinD, 1e-6);
        for (let i = 0; i < nPts; i++) {
          const px = x0 + 3 + (i / (nPts - 1)) * (cellW - 6);
          const py = y0 + cellH - 5 - ((mat[r][i] - yMinD) / span) * (cellH - 16);
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.strokeStyle = sub[r].color;
        ctx.lineWidth = 1.8;
        ctx.stroke();
        ctx.fillStyle = tc.muted; ctx.font = `${tagPx}px sans-serif`; ctx.textAlign = "left";
        ctx.fillText("espectro", x0 + 5, y0 + Math.round(tagPx + 4));
      } else {
        const yMid = y0 + cellH / 2;
        ctx.beginPath();
        ctx.setLineDash([2, 2]);
        ctx.moveTo(x0, yMid); ctx.lineTo(x0 + cellW, yMid);
        ctx.strokeStyle = tc.muted; ctx.lineWidth = 0.7; ctx.stroke();
        ctx.setLineDash([]);

        const scaleY = (cellH / 2 - 5) / (1.05 * dMax);
        const diff = mat[r].map((v, i) => v - mat[c][i]);

        for (const sign of [1, -1]) {
          ctx.beginPath();
          ctx.moveTo(x0 + 3, yMid);
          for (let i = 0; i < nPts; i++) {
            const px = x0 + 3 + (i / (nPts - 1)) * (cellW - 6);
            const val = sign > 0 ? Math.max(0, diff[i]) : Math.min(0, diff[i]);
            ctx.lineTo(px, yMid - val * scaleY);
          }
          ctx.lineTo(x0 + cellW - 3, yMid);
          ctx.closePath();
          ctx.fillStyle = sign > 0 ? tc.posFill : tc.negFill;
          ctx.fill();
        }
        ctx.beginPath();
        for (let i = 0; i < nPts; i++) {
          const px = x0 + 3 + (i / (nPts - 1)) * (cellW - 6);
          const py = yMid - diff[i] * scaleY;
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.strokeStyle = tc.diffLine; ctx.lineWidth = 1.0; ctx.stroke();
      }
    }
  }
  return { padL, padT, cellW, cellH, gap, nc, sub, grid, mat, laser };
}

function onCrossCanvasClick(ev, meta) {
  if (!meta) return;
  const tc = themeColors();
  const rect = ev.target.getBoundingClientRect();
  const x = (ev.clientX - rect.left) * (parseFloat(ev.target.style.width) / rect.width);
  const y = (ev.clientY - rect.top) * (parseFloat(ev.target.style.height) / rect.height);
  const { padL, padT, cellW, cellH, gap, nc, sub, grid, mat, laser } = meta;
  const c = Math.floor((x - padL) / (cellW + gap));
  const r = Math.floor((y - padT) / (cellH + gap));
  if (r < 0 || r >= nc || c < 0 || c >= nc) return;
  if (r === c) { openSingleCurveModal(sub[r].gi); return; }

  const diff = mat[r].map((v, i) => v - mat[c][i]);
  const showLabels = document.getElementById("chkPeakLabels").checked;
  const peaks = getFilteredPeaks(laser, grid[0], grid[grid.length - 1]);
  const { shapes, annotations } = buildPeakShapesAndAnnotations(peaks, {
    yLine0: 0, yLine1: showLabels ? 0.79 : 1.0, yText: 0.805, showLabels
  });
  shapes.push({ type: "line", xref: "paper", yref: "y", x0: 0, x1: 1, y0: 0, y1: 0, line: { color: tc.zeroLine, width: 1, dash: "dash" } });
  const fsc = getFontScale();
  const title = `Resta: ${sub[r].spec.name} − ${sub[c].spec.name} (${laser} nm)`;
  const layout = applyThemeToLayout({
    title: { text: title, font: { size: fs(16.5) } },
    margin: { l: Math.round(74 * (0.7 + 0.3 * fsc)), r: 24, t: Math.round(48 * (0.7 + 0.3 * fsc)), b: Math.round(58 * (0.7 + 0.3 * fsc)) },
    xaxis: { title: "Desplazamiento Raman (cm⁻¹)", showgrid: true },
    yaxis: { title: "I_fila − I_col", showgrid: true },
    shapes, annotations, showlegend: false
  });
  openModalWithPlot(title, [
    { x: grid, y: diff.map(v => Math.max(0, v)), type: "scatter", mode: "none", fill: "tozeroy", fillcolor: tc.posFill, showlegend: false, hoverinfo: "skip" },
    { x: grid, y: diff.map(v => Math.min(0, v)), type: "scatter", mode: "none", fill: "tozeroy", fillcolor: tc.negFill, showlegend: false, hoverinfo: "skip" },
    { x: grid, y: diff, type: "scatter", mode: "lines", name: title, line: { color: tc.diffLine, width: 1.6 }, hovertemplate: "ν̃ = %{x:.1f} cm⁻¹<br>ΔI = %{y:.4g}<extra></extra>" }
  ], layout);
}

// ========================================================================= Pin & Modals
function syncPinnedHeaderUI() {
  if (!pinnedState) return;
  const isLive = pinnedState.mode === "live";
  const btnMode = document.getElementById("btnPinnedMode");
  const viewSel = document.getElementById("pinnedViewSelect");
  const titleEl = document.getElementById("pinnedTitle");
  btnMode.textContent = isLive ? "🔄 En vivo" : "🔒 Foto";
  btnMode.style.borderColor = isLive ? "var(--accent)" : "var(--border)";
  btnMode.style.color = isLive ? "var(--accent)" : "var(--text)";
  viewSel.style.display = isLive ? "" : "none";
  if (isLive) viewSel.value = pinnedState.view || "overlay";
  titleEl.textContent = isLive ? "(sincronizado)" : `Foto: ${pinnedState.title}`;
}

function pinCurrentPlot(mode = "snapshot") {
  if (!lastPlotSpec && mode === "snapshot") return;
  const pane = document.getElementById("pinnedPane");
  pane.classList.add("visible");
  const viewName = (lastPlotSpec && lastPlotSpec.view) || currentView;

  if (mode === "live") {
    pinnedState = { mode: "live", view: viewName, kind: viewName === "resta_cruzada" ? "cross" : "plotly", title: "" };
  } else if (lastPlotSpec.kind === "cross") {
    pinnedState = { mode: "snapshot", view: viewName, kind: "cross", payload: lastPlotSpec.payload, title: lastPlotSpec.title };
  } else {
    pinnedState = {
      mode: "snapshot",
      view: viewName,
      kind: "plotly",
      data: JSON.parse(JSON.stringify(lastPlotSpec.data)),
      layout: JSON.parse(JSON.stringify(lastPlotSpec.layout)),
      title: lastPlotSpec.title
    };
  }
  syncPinnedHeaderUI();
  setTimeout(() => {
    rerenderPinned();
    handleLayoutResize();
  }, 50);
}

function togglePinnedMode() {
  if (!pinnedState) return;
  if (pinnedState.mode === "live") {
    // Congelar el estado actual del panel derecho como foto estática
    const v = pinnedState.view || "overlay";
    if (v === "resta_cruzada") {
      const payload = computeCrossPayload();
      pinnedState = { mode: "snapshot", view: v, kind: "cross", payload, title: payload ? `Resta cruzada (${payload.sub.length} curvas)` : "Resta cruzada" };
    } else {
      const spec = buildPlotlySpec(v, null);
      applyThemeToLayout(spec.layout);
      pinnedState = {
        mode: "snapshot", view: v, kind: "plotly",
        data: JSON.parse(JSON.stringify(spec.data)),
        layout: JSON.parse(JSON.stringify(spec.layout)),
        title: spec.title
      };
    }
  } else {
    // Volver a modo en vivo con la misma vista que se había fijado
    const v = pinnedState.view || "overlay";
    pinnedState = { mode: "live", view: v, kind: v === "resta_cruzada" ? "cross" : "plotly", title: "" };
  }
  syncPinnedHeaderUI();
  rerenderPinned();
}

function rerenderPinned() {
  if (!pinnedState || !document.getElementById("pinnedPane").classList.contains("visible")) return;
  const pPlot = document.getElementById("pinnedPlot");
  const pCross = document.getElementById("pinnedCrossWrap");

  if (pinnedState.mode === "live") {
    const v = pinnedState.view || "overlay";
    if (v === "resta_cruzada") {
      pPlot.style.display = "none";
      pCross.style.display = "flex";
      const payload = computeCrossPayload();
      pinnedState.kind = "cross";
      pinnedCrossMeta = drawCrossCanvas(
        document.getElementById("pinnedCrossCanvas"),
        document.getElementById("pinnedCrossHost"),
        payload
      );
    } else {
      pPlot.style.display = "block";
      pCross.style.display = "none";
      const spec = buildPlotlySpec(v, null);
      applyThemeToLayout(spec.layout);
      pinnedState.kind = "plotly";
      Plotly.react("pinnedPlot", spec.data, spec.layout, PLOT_CFG);
    }
    return;
  }

  if (pinnedState.kind === "cross") {
    pPlot.style.display = "none";
    pCross.style.display = "flex";
    pinnedCrossMeta = drawCrossCanvas(
      document.getElementById("pinnedCrossCanvas"),
      document.getElementById("pinnedCrossHost"),
      pinnedState.payload
    );
  } else {
    pPlot.style.display = "block";
    pCross.style.display = "none";
    const lay = applyThemeToLayout(JSON.parse(JSON.stringify(pinnedState.layout)));
    Plotly.react("pinnedPlot", pinnedState.data, lay, PLOT_CFG);
  }
}

function openSingleCurveModal(gi) {
  const sp = DATA.spectra[gi];
  if (!sp) return;
  const tc = themeColors();
  const wl = getActiveLaser();
  const prepOn = document.getElementById("chkPrep").checked;
  const norm = document.getElementById("normSelect").value;
  const { clean: spClean, baseline: spBaseline, lamKey } = getSpecArrays(sp);
  const { y: yProc, label: yLab } = normalizeArray(sp.nu, prepOn ? spClean : sp.raw, norm);
  const showLabels = document.getElementById("chkPeakLabels").checked;
  const peaks = getFilteredPeaks(wl, sp.nu[0], sp.nu[sp.nu.length - 1]);
  const { shapes, annotations } = buildPeakShapesAndAnnotations(peaks, {
    xref: "x2", yrefLine: "paper", yLine0: 0.0, yLine1: showLabels ? 0.34 : 0.44,
    yrefText: "paper", yText: 0.35, showLabels
  });

  let y2Min = Infinity, y2Max = -Infinity;
  for (const v of yProc) { if (v < y2Min) y2Min = v; if (v > y2Max) y2Max = v; }
  const y2Span = Math.max(y2Max - y2Min, 1e-6);

  const traces = [
    { x: sp.nu, y: sp.raw, xaxis: "x", yaxis: "y", type: "scatter", mode: "lines", name: "Crudo", line: { color: "#4ea8de", width: 1.7 } },
    { x: sp.nu, y: spBaseline, xaxis: "x", yaxis: "y", type: "scatter", mode: "lines", name: `Línea de base (arPLS λ=${lamKey})`, line: { color: "#ff8c42", width: 1.7, dash: "dash" } },
    { x: sp.nu, y: yProc, xaxis: "x2", yaxis: "y2", type: "scatter", mode: "lines", name: "Procesado", line: { color: tc.text, width: 1.8 } }
  ];
  const fsc = getFontScale();
  const layout = applyThemeToLayout({
    margin: { l: Math.round(74 * (0.7 + 0.3 * fsc)), r: 24, t: Math.round(42 * (0.7 + 0.3 * fsc)), b: Math.round(58 * (0.7 + 0.3 * fsc)) },
    xaxis: { domain: [0, 1], anchor: "y", showticklabels: false, showgrid: true },
    yaxis: { domain: [0.55, 0.96], anchor: "x", title: `Crudo (${sp.unit})`, showgrid: true },
    xaxis2: { domain: [0, 1], anchor: "y2", matches: "x", title: "Desplazamiento Raman (cm⁻¹)", showgrid: true },
    yaxis2: {
      domain: [0.02, 0.46], anchor: "x2", title: yLab, showgrid: true,
      range: [y2Min - 0.06 * y2Span, y2Min + (showLabels ? (1.38 + Math.max(0, (fsc - 1.0) * 0.25)) : 1.06) * y2Span]
    },
    legend: { orientation: "h", y: 1.03, x: 0, font: { size: fs(13) } },
    shapes, annotations, hovermode: "closest"
  });
  openModalWithPlot(`Diagnóstico individual — ${sp.name} (${sp.laser} nm)`, traces, layout);
}

function openModalWithPlot(title, data, layout) {
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalBackdrop").classList.add("open");
  setTimeout(() => Plotly.react("modalPlot", data, layout, PLOT_CFG), 40);
}

function closeModal() {
  document.getElementById("modalBackdrop").classList.remove("open");
}

function handleLayoutResize() {
  if (currentView === "resta_cruzada") {
    if (lastPlotSpec && lastPlotSpec.kind === "cross") {
      crossMeta = drawCrossCanvas(document.getElementById("crossCanvas"), document.getElementById("crossHost"), lastPlotSpec.payload);
    }
  } else {
    Plotly.Plots.resize("mainPlot");
  }
  if (document.getElementById("pinnedPane").classList.contains("visible")) {
    if (pinnedState && pinnedState.kind === "cross") {
      if (pinnedState.mode === "live") {
        rerenderPinned();
      } else {
        pinnedCrossMeta = drawCrossCanvas(document.getElementById("pinnedCrossCanvas"), document.getElementById("pinnedCrossHost"), pinnedState.payload);
      }
    } else {
      Plotly.Plots.resize("pinnedPlot");
    }
  }
}

let resizeTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(handleLayoutResize, 80);
});

initControls();
</script>
</body>
</html>
"""


def generar_html(salida: Path, offline: bool = False) -> Path:
    datos = recopilar_datos()
    payload = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")

    if offline:
        import plotly
        pjs = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
        if not pjs.exists():
            raise FileNotFoundError(f"No se encontró plotly.min.js en {pjs}")
        plotly_tag = f"<script>{pjs.read_text(encoding='utf-8')}</script>"
    else:
        plotly_tag = f'<script src="{PLOTLY_CDN}"></script>'

    html = (
        HTML_TEMPLATE
        .replace("__PLOTLY_SCRIPT_TAG__", plotly_tag)
        .replace("__EMBEDDED_JSON__", payload)
    )
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(html, encoding="utf-8")
    kb = salida.stat().st_size / 1024.0
    print(
        f"Generado: {salida} ({kb:.1f} KB | modo={'offline' if offline else 'CDN'}) — "
        f"{len(datos['spectra'])} espectros, {len(datos['references'])} refs, {len(datos['peaks'])} picos."
    )
    return salida


def main() -> None:
    parser = argparse.ArgumentParser(description="Exporta el explorador interactivo Raman a un único index.html")
    parser.add_argument("--offline", action="store_true", help="Embebe plotly.min.js para uso 100% sin internet (~5.6 MB)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Ruta de salida del HTML")
    args = parser.parse_args()
    generar_html(args.out, offline=args.offline)


if __name__ == "__main__":
    main()
