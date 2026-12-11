#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Explorador interactivo de espectros Raman (PySide6 + Matplotlib).

Envuelve las funciones de `raman_core.py` con cacheo en memoria para alternar
en tiempo real entre curvas, preprocesamiento, normalización, marcadores de
formas de PANI (PB, PS, EB, ES, LB, LS, Phenazine, PSS, Water) y vistas de gráficos.

Uso:
    python Compositos/raman/raman_gui.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

os.environ.setdefault("QT_API", "pyside6")

import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
import numpy as np

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSlider,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import raman_core as rc

DATA_DIR = BASE_DIR / "ramans" / "txt"
REF_DIR = BASE_DIR / "referencias_literatura"
PICOS_CSV = REF_DIR / "raman_peaks_pani_pss_water_532_633nm.csv"

VISTAS = [
    ("overlay", "Superposición"),
    ("waterfall", "Waterfall"),
    ("cascada_3x2", "Cascada 3×2"),
    ("diferencia", "Dif. vs Ref"),
    ("resta_cruzada", "Resta cruzada"),
    ("referencias", "vs Referencias"),
]

ESPECIES_ORDEN = ["PB", "PS", "EB", "ES", "LB", "LS", "Phenazine", "PSS", "Water"]


def _swatch_icon(hex_color: str, size: int = 12) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(QColor(hex_color))
    return QIcon(pix)


def _rgba_to_hex(rgba: Tuple[float, float, float, float]) -> str:
    r, g, b = (int(round(255 * c)) for c in rgba[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


class SpectrumEntry:
    """Espectro en memoria con caché de combinaciones de preprocesamiento."""

    def __init__(self, ruta: Path, nombre: str, esp_base: Dict) -> None:
        self.ruta = ruta
        self.nombre = nombre
        self.nu: np.ndarray = esp_base["nu"]
        self.cruda: np.ndarray = esp_base["intensidad_cruda"]
        self.unidad_y: str = esp_base["unidad_y"]
        self.metadatos: Dict = esp_base["metadatos"]
        self._cache: Dict[Tuple[bool, bool, bool], Dict[str, np.ndarray]] = {}

    def obtener_procesado(self, despike: bool, baseline: bool, smooth: bool) -> Dict[str, np.ndarray]:
        clave = (despike, baseline, smooth)
        if clave not in self._cache:
            esp_tmp = {
                "nu": self.nu,
                "intensidad_cruda": self.cruda,
            }
            cfg_tmp = {
                "activar_despiking": despike,
                "despike_umbral_z": 6.0,
                "activar_linea_base": baseline,
                "metodo_linea_base": "arpls",
                "als_lam": 1e5,
                "activar_suavizado": smooth,
                "savgol_ventana": 9,
                "savgol_orden": 3,
                "modo_normalizacion": "ninguna",
            }
            rc.preprocesar(esp_tmp, cfg_tmp)
            self._cache[clave] = {
                "limpia": esp_tmp["intensidad_limpia"],
                "linea_base": esp_tmp["linea_base"],
                "rayos": esp_tmp["mascara_rayos"],
            }
        return self._cache[clave]

    def obtener_y(self, despike: bool, baseline: bool, smooth: bool, modo_norm: str) -> Tuple[np.ndarray, str]:
        proc = self.obtener_procesado(despike, baseline, smooth)
        return rc.normalizar(self.nu, proc["limpia"], {"modo_normalizacion": modo_norm})


class PopoutPlotWindow(QMainWindow):
    """Ventana independiente con toolbar de Matplotlib para comparar plots en paralelo."""

    def __init__(self, title: str, draw_fn, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(1050, 680)
        central = QWidget(self)
        lay = QVBoxLayout(central)
        lay.setContentsMargins(4, 4, 4, 4)

        self.fig = Figure(figsize=(10, 6.2), dpi=110)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        lay.addWidget(self.toolbar)
        lay.addWidget(self.canvas, stretch=1)
        self.setCentralWidget(central)

        draw_fn(self.fig)
        self.canvas.draw()


class RamanExplorerWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Raman Explorer — PANI:PSS (LB, LS, EB, ES, PB, PS)")
        self.resize(1460, 880)

        self.entries: List[SpectrumEntry] = []
        self.ref_cache: Dict[Path, Dict] = {}
        self.picos_por_laser: Dict[int, List[Tuple[float, str, str, str]]] = {
            532: rc.cargar_picos_csv(PICOS_CSV, 532),
            633: rc.cargar_picos_csv(PICOS_CSV, 633),
        }
        self.vista_actual: str = "overlay"
        self.popout_windows: List[PopoutPlotWindow] = []
        self._bloqueando_ui: bool = False
        self._last_xlim: Optional[Tuple[float, float]] = None

        self._redraw_timer = QTimer(self)
        self._redraw_timer.setSingleShot(True)
        self._redraw_timer.setInterval(25)
        self._redraw_timer.timeout.connect(self._render_main_canvas)

        self._build_ui()
        self._cargar_lista_referencias()
        self._cargar_serie_actual()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Horizontal, self)
        self.setCentralWidget(splitter)

        # === Panel izquierdo (controles en ScrollArea) ===
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(295)
        scroll.setMaximumWidth(370)
        left_container = QWidget()
        left_lay = QVBoxLayout(left_container)
        left_lay.setSpacing(8)
        left_lay.setContentsMargins(8, 8, 8, 8)
        scroll.setWidget(left_container)

        # 1) Datos / Serie
        gb_datos = QGroupBox("1. Serie / Archivos")
        l_datos = QVBoxLayout(gb_datos)
        self.combo_serie = QComboBox()
        self.combo_serie.addItems([
            "Marron (532 nm)",
            "Rojo (633 nm)",
            "Todos en ramans/txt",
        ])
        self.combo_serie.currentIndexChanged.connect(self._cargar_serie_actual)
        l_datos.addWidget(self.combo_serie)

        row_files = QHBoxLayout()
        btn_open = QPushButton("Abrir archivos...")
        btn_open.clicked.connect(self._abrir_archivos_dialogo)
        btn_reload = QPushButton("Recargar")
        btn_reload.clicked.connect(self._cargar_serie_actual)
        row_files.addWidget(btn_open)
        row_files.addWidget(btn_reload)
        l_datos.addLayout(row_files)
        left_lay.addWidget(gb_datos)

        # 2) Lista de espectros con checkboxes
        gb_esp = QGroupBox("2. Curvas activas (doble clic = pop-out)")
        l_esp = QVBoxLayout(gb_esp)
        grid_sel = QGridLayout()
        grid_sel.setSpacing(4)
        for idx_b, (txt, slot) in enumerate([
            ("Todos", self._sel_todos),
            ("Ninguno", self._sel_ninguno),
            ("Solo", self._sel_solo),
            ("Pop-out curva", self._popout_curva_actual),
        ]):
            b = QPushButton(txt)
            b.setStyleSheet("padding: 3px 6px; font-size: 11px;")
            b.clicked.connect(slot)
            grid_sel.addWidget(b, idx_b // 2, idx_b % 2)
        l_esp.addLayout(grid_sel)

        self.list_espectros = QListWidget()
        self.list_espectros.setMinimumHeight(195)
        self.list_espectros.itemChanged.connect(self._on_curvas_changed)
        self.list_espectros.itemDoubleClicked.connect(lambda _item: self._popout_curva_actual())
        l_esp.addWidget(self.list_espectros)
        left_lay.addWidget(gb_esp)

        # 3) Preprocesamiento y normalización
        gb_prep = QGroupBox("3. Preprocesamiento y escala")
        l_prep = QVBoxLayout(gb_prep)
        self.chk_prep_master = QCheckBox("Preprocesar (Despike + arPLS + SG)")
        self.chk_prep_master.setChecked(True)
        self.chk_prep_master.setStyleSheet("font-weight: bold;")
        self.chk_prep_master.toggled.connect(self._on_prep_master_toggled)
        l_prep.addWidget(self.chk_prep_master)

        row_subprep = QHBoxLayout()
        self.chk_despike = QCheckBox("Despike")
        self.chk_baseline = QCheckBox("Baseline")
        self.chk_smooth = QCheckBox("Suavizado")
        for c in (self.chk_despike, self.chk_baseline, self.chk_smooth):
            c.setChecked(True)
            c.toggled.connect(self._on_subprep_toggled)
            row_subprep.addWidget(c)
        l_prep.addLayout(row_subprep)

        grid_norm = QGridLayout()
        grid_norm.addWidget(QLabel("Normalización:"), 0, 0)
        self.combo_norm = QComboBox()
        self.combo_norm.addItems(["maximo", "area", "vector", "ninguna"])
        self.combo_norm.currentIndexChanged.connect(self._schedule_redraw)
        grid_norm.addWidget(self.combo_norm, 0, 1)

        grid_norm.addWidget(QLabel("Láser (picos):"), 1, 0)
        self.combo_laser = QComboBox()
        self.combo_laser.addItems(["Auto", "532 nm", "633 nm"])
        self.combo_laser.currentIndexChanged.connect(self._schedule_redraw)
        grid_norm.addWidget(self.combo_laser, 1, 1)
        l_prep.addLayout(grid_norm)
        left_lay.addWidget(gb_prep)

        # 4) Marcadores de formas PANI / PSS / Agua
        gb_picos = QGroupBox("4. Líneas de picos (PANI / PSS / Agua)")
        l_picos = QVBoxLayout(gb_picos)
        row_ptop = QHBoxLayout()
        self.chk_picos_on = QCheckBox("Mostrar líneas")
        self.chk_picos_on.setChecked(True)
        self.chk_picos_on.toggled.connect(self._schedule_redraw)
        self.chk_picos_etq = QCheckBox("Números")
        self.chk_picos_etq.setChecked(True)
        self.chk_picos_etq.toggled.connect(self._schedule_redraw)
        self.chk_solo_prim = QCheckBox("Solo (*)")
        self.chk_solo_prim.setToolTip("Mostrar únicamente marcadores Primary_Unique (*)")
        self.chk_solo_prim.toggled.connect(self._schedule_redraw)
        row_ptop.addWidget(self.chk_picos_on)
        row_ptop.addWidget(self.chk_picos_etq)
        row_ptop.addWidget(self.chk_solo_prim)
        l_picos.addLayout(row_ptop)

        grid_sp = QGridLayout()
        self.chk_especies: Dict[str, QCheckBox] = {}
        for idx, sp in enumerate(ESPECIES_ORDEN):
            cb = QCheckBox(sp)
            cb.setChecked(sp in {"PB", "PS", "EB", "ES", "LB", "LS"})
            col = rc._COLOR_ESPECIE_PICO.get(sp, "#444444")
            cb.setStyleSheet(f"color: {col}; font-weight: bold;")
            cb.toggled.connect(self._schedule_redraw)
            self.chk_especies[sp] = cb
            grid_sp.addWidget(cb, idx // 3, idx % 3)
        l_picos.addLayout(grid_sp)
        left_lay.addWidget(gb_picos)

        # 5) Referencias de literatura (para vista 'vs Referencias')
        gb_ref = QGroupBox("5. Referencias (para vista 'vs Referencias')")
        l_ref = QVBoxLayout(gb_ref)
        self.list_refs = QListWidget()
        self.list_refs.setMaximumHeight(125)
        self.list_refs.itemChanged.connect(self._schedule_redraw)
        l_ref.addWidget(self.list_refs)
        left_lay.addWidget(gb_ref)

        left_lay.addStretch(1)

        # === Panel derecho (selector de vistas + opciones + canvas Matplotlib) ===
        right_panel = QWidget()
        right_lay = QVBoxLayout(right_panel)
        right_lay.setContentsMargins(6, 6, 6, 6)
        right_lay.setSpacing(6)

        # Barra de botones de vista
        view_bar = QHBoxLayout()
        self.btn_group_vistas = QButtonGroup(self)
        self.btn_group_vistas.setExclusive(True)
        self.view_buttons: Dict[str, QPushButton] = {}
        for key, label in VISTAS:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setStyleSheet(
                "QPushButton { padding: 5px 10px; font-weight: 600; }"
                "QPushButton:checked { background-color: #1f77b4; color: white; border-radius: 3px; }"
            )
            if key == self.vista_actual:
                btn.setChecked(True)
            btn.clicked.connect(lambda _chk, k=key: self._cambiar_vista(k))
            self.btn_group_vistas.addButton(btn)
            self.view_buttons[key] = btn
            view_bar.addWidget(btn)

        view_bar.addStretch(1)
        btn_popout_view = QPushButton("Pop-out gráfico")
        btn_popout_view.setToolTip("Abre una copia independiente e interactiva de esta vista en otra ventana")
        btn_popout_view.setStyleSheet("padding: 5px 10px;")
        btn_popout_view.clicked.connect(self._popout_vista_actual)
        view_bar.addWidget(btn_popout_view)
        right_lay.addLayout(view_bar)

        # Barra contextual (espaciado waterfall, ref para diferencia, fijar zoom X)
        ctx_bar = QHBoxLayout()
        self.lbl_wf = QLabel("Espaciado waterfall:")
        self.slider_wf = QSlider(Qt.Horizontal)
        self.slider_wf.setRange(30, 220)
        self.slider_wf.setValue(110)
        self.slider_wf.setFixedWidth(130)
        self.slider_wf.valueChanged.connect(self._schedule_redraw)

        self.lbl_ref_diff = QLabel("Curva referencia (I − I_ref):")
        self.combo_ref_diff = QComboBox()
        self.combo_ref_diff.setMinimumWidth(190)
        self.combo_ref_diff.currentIndexChanged.connect(self._schedule_redraw)

        self.chk_lock_xlim = QCheckBox("Mantener zoom X al alternar")
        self.chk_lock_xlim.setChecked(False)
        self.chk_lock_xlim.setToolTip("Conserva el rango X actual al encender/apagar curvas o preprocesamiento")

        ctx_bar.addWidget(self.lbl_wf)
        ctx_bar.addWidget(self.slider_wf)
        ctx_bar.addWidget(self.lbl_ref_diff)
        ctx_bar.addWidget(self.combo_ref_diff)
        ctx_bar.addStretch(1)
        ctx_bar.addWidget(self.chk_lock_xlim)
        right_lay.addLayout(ctx_bar)

        # Canvas + Toolbar de Matplotlib
        self.fig = Figure(figsize=(10.5, 6.8), dpi=110)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.canvas.mpl_connect("motion_notify_event", self._on_mouse_move)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Sunken)
        right_lay.addWidget(sep)
        right_lay.addWidget(self.toolbar)
        right_lay.addWidget(self.canvas, stretch=1)

        splitter.addWidget(scroll)
        splitter.addWidget(right_panel)
        splitter.setSizes([325, 1135])

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.lbl_cursor = QLabel("Cursor: —")
        self.lbl_info = QLabel("")
        self.status_bar.addWidget(self.lbl_info, stretch=1)
        self.status_bar.addPermanentWidget(self.lbl_cursor)

        self._actualizar_controles_contextuales()

    # ------------------------------------------------------------------ Data
    def _cargar_lista_referencias(self) -> None:
        self._bloqueando_ui = True
        self.list_refs.clear()
        for p in sorted(REF_DIR.glob("ref_*.txt")):
            item = QListWidgetItem(p.stem)
            item.setData(Qt.UserRole, p)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            self.list_refs.addItem(item)
        self._bloqueando_ui = False

    def _seleccionar_refs_por_laser(self, laser_nm: int) -> None:
        if laser_nm == 633:
            def_names = {
                "ref_c_emeraldina_647nm",
                "ref_d_pernigranilina_647nm",
                "ref_fig4_pani_pss_hidrogel_647nm",
            }
        else:
            def_names = {
                "ref_a_leucoemeraldina_458nm",
                "ref_b_emeraldina_458nm",
                "ref_fig1_K2SO4_EB_583nm",
                "ref_fig4_pani_pss_hidrogel_647nm",
            }
        self._bloqueando_ui = True
        for i in range(self.list_refs.count()):
            it = self.list_refs.item(i)
            it.setCheckState(Qt.Checked if it.text() in def_names else Qt.Unchecked)
        self._bloqueando_ui = False

    def _cargar_serie_actual(self) -> None:
        idx = self.combo_serie.currentIndex()
        if idx == 0:
            rutas = rc.ordenar_rutas_serie(DATA_DIR.glob("Marron*verde*.txt"))
        elif idx == 1:
            rutas = rc.ordenar_rutas_serie(
                p for p in DATA_DIR.glob("Rojo*.txt") if "verde" not in p.stem.lower()
            )
        else:
            rutas = rc.ordenar_rutas_serie(DATA_DIR.glob("*.txt"))
        self._cargar_rutas(rutas)

    def _abrir_archivos_dialogo(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleccionar espectros Raman (.txt)",
            str(DATA_DIR if DATA_DIR.exists() else BASE_DIR),
            "Espectros (*.txt *.dat *.csv);;Todos (*.*)",
        )
        if files:
            self._cargar_rutas([Path(f) for f in files])

    def _cargar_rutas(self, rutas: List[Path]) -> None:
        t0 = time.perf_counter()
        self.entries = []
        cfg_load = {"rango_espectral": None, "normalizar_por_exposicion": True}
        for ruta, nombre in rc.asignar_nombres_unicos(rutas):
            try:
                esp = rc.cargar_espectro(ruta, cfg_load, nombre_custom=nombre)
                entry = SpectrumEntry(ruta, nombre, esp)
                # Pre-calentar caché de preprocesado estándar al cargar (rápido: ~15 ms/curva)
                entry.obtener_procesado(True, True, True)
                self.entries.append(entry)
            except Exception as exc:
                print(f"[Aviso] No se pudo cargar '{ruta.name}': {exc}")

        n = len(self.entries)
        cols = matplotlib.colormaps["viridis"](np.linspace(0.06, 0.90, max(n, 1)))

        self._bloqueando_ui = True
        self.list_espectros.clear()
        self.combo_ref_diff.clear()
        for entry, col in zip(self.entries, cols):
            it = QListWidgetItem(_swatch_icon(_rgba_to_hex(col)), entry.nombre)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            self.list_espectros.addItem(it)
            self.combo_ref_diff.addItem(entry.nombre)
        self._bloqueando_ui = False

        wl = self._obtener_laser_activo()
        self._seleccionar_refs_por_laser(wl)
        self._last_xlim = None
        dt_ms = (time.perf_counter() - t0) * 1000.0
        self.lbl_info.setText(f"Cargados {n} espectros ({wl} nm) en {dt_ms:.0f} ms.")
        self._render_main_canvas()

    def _obtener_ref_espectro(self, ruta: Path) -> Optional[Dict]:
        if ruta not in self.ref_cache:
            try:
                cfg_ref = {"rango_espectral": None, "normalizar_por_exposicion": False}
                er = rc.cargar_espectro(ruta, cfg_ref, nombre_custom=ruta.stem)
                er["intensidad_norm"], _ = rc.normalizar(er["nu"], er["intensidad_cruda"], {"modo_normalizacion": "maximo"})
                self.ref_cache[ruta] = er
            except Exception:
                return None
        return self.ref_cache[ruta]

    # ------------------------------------------------------------------ State helpers
    def _entradas_activas(self) -> List[Tuple[int, SpectrumEntry]]:
        activas = []
        for i in range(self.list_espectros.count()):
            if self.list_espectros.item(i).checkState() == Qt.Checked:
                activas.append((i, self.entries[i]))
        return activas

    def _color_entrada(self, idx: int) -> Tuple[float, float, float, float]:
        n = max(len(self.entries), 1)
        return matplotlib.colormaps["viridis"](0.06 + 0.84 * (idx / max(n - 1, 1)))

    def _params_prep(self) -> Tuple[bool, bool, bool, str]:
        return (
            self.chk_despike.isChecked(),
            self.chk_baseline.isChecked(),
            self.chk_smooth.isChecked(),
            self.combo_norm.currentText(),
        )

    def _obtener_laser_activo(self) -> int:
        txt = self.combo_laser.currentText()
        if "532" in txt:
            return 532
        if "633" in txt:
            return 633
        if not self.entries:
            return 532
        pseudo = [{"ruta": e.ruta, "metadatos": e.metadatos} for e in self.entries]
        return rc.detectar_laser_nm(pseudo, default_nm=532)

    def _picos_filtrados(self, wl: int, nu_lo: float, nu_hi: float) -> List[Tuple[float, str, str, str]]:
        if not self.chk_picos_on.isChecked():
            return []
        especies_on = {sp for sp, cb in self.chk_especies.items() if cb.isChecked()}
        solo_prim = self.chk_solo_prim.isChecked()
        picos = self.picos_por_laser.get(wl, [])
        return [
            p for p in picos
            if nu_lo <= p[0] <= nu_hi
            and p[1] in especies_on
            and (not solo_prim or p[3] == "Primary_Unique")
        ]

    # ------------------------------------------------------------------ Slots
    def _on_prep_master_toggled(self, checked: bool) -> None:
        self._bloqueando_ui = True
        self.chk_despike.setChecked(checked)
        self.chk_baseline.setChecked(checked)
        self.chk_smooth.setChecked(checked)
        self._bloqueando_ui = False
        self._schedule_redraw()

    def _on_subprep_toggled(self) -> None:
        if self._bloqueando_ui:
            return
        self._bloqueando_ui = True
        todos = self.chk_despike.isChecked() and self.chk_baseline.isChecked() and self.chk_smooth.isChecked()
        self.chk_prep_master.setChecked(todos)
        self._bloqueando_ui = False
        self._schedule_redraw()

    def _sel_todos(self) -> None:
        self._bloqueando_ui = True
        for i in range(self.list_espectros.count()):
            self.list_espectros.item(i).setCheckState(Qt.Checked)
        self._bloqueando_ui = False
        self._schedule_redraw()

    def _sel_ninguno(self) -> None:
        self._bloqueando_ui = True
        for i in range(self.list_espectros.count()):
            self.list_espectros.item(i).setCheckState(Qt.Unchecked)
        self._bloqueando_ui = False
        self._schedule_redraw()

    def _sel_solo(self) -> None:
        row = self.list_espectros.currentRow()
        if row < 0:
            return
        self._bloqueando_ui = True
        for i in range(self.list_espectros.count()):
            self.list_espectros.item(i).setCheckState(Qt.Checked if i == row else Qt.Unchecked)
        self._bloqueando_ui = False
        self._schedule_redraw()

    def _on_curvas_changed(self) -> None:
        if not self._bloqueando_ui:
            self._schedule_redraw()

    def _cambiar_vista(self, vista: str) -> None:
        self.vista_actual = vista
        self._last_xlim = None
        self._actualizar_controles_contextuales()
        self._render_main_canvas()

    def _actualizar_controles_contextuales(self) -> None:
        es_wf = self.vista_actual in ("waterfall", "cascada_3x2", "referencias")
        es_diff = self.vista_actual == "diferencia"
        self.lbl_wf.setVisible(es_wf)
        self.slider_wf.setVisible(es_wf)
        self.lbl_ref_diff.setVisible(es_diff)
        self.combo_ref_diff.setVisible(es_diff)

    def _schedule_redraw(self) -> None:
        if not self._bloqueando_ui:
            self._redraw_timer.start()

    def _on_mouse_move(self, event) -> None:
        if event.inaxes and event.xdata is not None and event.ydata is not None:
            self.lbl_cursor.setText(f"Cursor: ν̃ = {event.xdata:.1f} cm⁻¹  |  y = {event.ydata:.4g}")
        else:
            self.lbl_cursor.setText("Cursor: —")

    # ------------------------------------------------------------------ Peak overlay helper (zero line-text overlap)
    def _dibujar_picos_en_eje(
        self,
        ax,
        picos: List[Tuple[float, str, str, str]],
        y_top: Optional[float] = None,
        mostrar_etq: bool = True,
    ) -> None:
        if not picos:
            return
        y0_cur, y1_cur = ax.get_ylim()
        if y_top is not None:
            y_line_lo = min(y0_cur, -0.15)
            y_line_hi = y_top - 0.08
        else:
            ymax_frac = 0.84 if mostrar_etq else 1.0
            if mostrar_etq and y1_cur > y0_cur:
                ax.set_ylim(y0_cur, y0_cur + (y1_cur - y0_cur) / 0.82)

        orden = {"Primary_Unique": 0, "Group_Coordinate": 1, "Secondary_Shared": 2}
        for pos, sp, _nom, tier in picos:
            col = rc._COLOR_ESPECIE_PICO.get(sp, "gray")
            es_prim = tier == "Primary_Unique"
            ls = "--" if tier != "Secondary_Shared" else ":"
            lw = 1.15 if es_prim else 0.75
            al = 0.72 if es_prim else 0.40
            if y_top is not None:
                ax.vlines(pos, y_line_lo, y_line_hi, color=col, ls=ls, lw=lw, alpha=al, zorder=1)
            else:
                ax.axvline(pos, ymin=0.0, ymax=ymax_frac, color=col, ls=ls, lw=lw, alpha=al, zorder=1)

        if not mostrar_etq:
            return
        etiquetados: List[float] = []
        for pos, sp, _nom, tier in sorted(picos, key=lambda t: (orden.get(t[3], 2), t[0])):
            if all(abs(pos - prev) >= 22.0 for prev in etiquetados):
                col = rc._COLOR_ESPECIE_PICO.get(sp, "#333333")
                es_prim = tier == "Primary_Unique"
                txt = f"{pos:.0f}*" if es_prim else f"{pos:.0f}"
                kw = dict(
                    rotation=90, ha="center", va="bottom",
                    fontsize=7.2 if es_prim else 6.6,
                    color=col, fontweight="bold" if es_prim else "normal",
                    zorder=6,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.35),
                )
                if y_top is not None:
                    ax.text(pos, y_top, txt, **kw)
                else:
                    ax.text(pos, ymax_frac + 0.015, txt, transform=ax.get_xaxis_transform(), **kw)
                etiquetados.append(pos)

    # ------------------------------------------------------------------ Drawing views
    def _dibujar_vista_en_figura(self, fig: Figure, vista: str, preserve_xlim: Optional[Tuple[float, float]] = None) -> None:
        fig.clear()
        activas = self._entradas_activas()
        if not activas:
            ax = fig.add_subplot(111)
            ax.text(0.5, 0.5, "Seleccioná al menos una curva en el panel izquierdo.", ha="center", va="center", fontsize=11, color="#555555")
            ax.set_axis_off()
            return

        desp, base, smoo, modo_norm = self._params_prep()
        wl = self._obtener_laser_activo()
        paso_wf = self.slider_wf.value() / 100.0
        mostrar_etq = self.chk_picos_etq.isChecked()

        curvas = []
        etq_y = "Intensidad"
        for idx, entry in activas:
            y, etq_y = entry.obtener_y(desp, base, smoo, modo_norm)
            curvas.append((idx, entry, y))

        nu_lo = min(float(e.nu[0]) for _, e, _ in curvas)
        nu_hi = max(float(e.nu[-1]) for _, e, _ in curvas)
        picos = self._picos_filtrados(wl, nu_lo, nu_hi)

        if vista == "overlay":
            ax = fig.add_subplot(111)
            for idx, entry, y in curvas:
                ax.plot(entry.nu, y, lw=1.4, color=self._color_entrada(idx), label=entry.nombre)
            ax.set_xlim(preserve_xlim if preserve_xlim else (nu_lo, nu_hi))
            ax.relim()
            ax.autoscale_view(scalex=False, scaley=True)
            self._dibujar_picos_en_eje(ax, picos, y_top=None, mostrar_etq=mostrar_etq)
            ax.set(
                xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)",
                ylabel=etq_y,
                title=f"Superposición — {len(curvas)} curvas ({wl} nm | prep={'ON' if (desp or base or smoo) else 'OFF'})",
            )
            ax.legend(fontsize=7.8, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0)
            ax.grid(True, alpha=0.25)
            fig.tight_layout()

        elif vista == "waterfall":
            ax = fig.add_subplot(111)
            amp = max(float(np.ptp(y)) for _, _, y in curvas) or 1.0
            paso = paso_wf * amp
            for k, (idx, entry, y) in enumerate(curvas):
                col = self._color_entrada(idx)
                off = k * paso
                ax.plot(entry.nu, y + off, lw=1.4, color=col)
                ax.text(nu_hi + 12.0, y[-1] + off, f"  {entry.nombre}", va="center", fontsize=8.2, color=col)
            y_top = len(curvas) * paso + 0.12 * amp
            ax.set_ylim(-0.12 * amp, y_top + 0.78 * amp)
            self._dibujar_picos_en_eje(ax, picos, y_top=y_top, mostrar_etq=mostrar_etq)
            if preserve_xlim:
                ax.set_xlim(preserve_xlim)
            else:
                ax.set_xlim(nu_lo, nu_hi + 0.26 * (nu_hi - nu_lo))
            ax.set(
                xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)",
                ylabel=f"{etq_y} (apilado)",
                title=f"Waterfall — {len(curvas)} curvas ({wl} nm)",
            )
            ax.set_yticks([])
            ax.grid(True, axis="x", alpha=0.25)
            fig.tight_layout()

        elif vista == "cascada_3x2":
            disposicion = [
                ("PB", "Pernigranilina Base (PB)"),
                ("PS", "Pernigranilina Sal (PS)"),
                ("EB", "Emeraldina Base (EB)"),
                ("ES", "Emeraldina Sal (ES)"),
                ("LB", "Leucoemeraldina Base (LB)"),
                ("LS", "Leucoemeraldina Sal (LS)"),
            ]
            picos_todos = self.picos_por_laser.get(wl, [])
            solo_prim = self.chk_solo_prim.isChecked()
            n_c = len(curvas)
            h_data = n_c * paso_wf + 0.15
            # Reservar margen superior proporcional para que las etiquetas rotadas nunca invadan el título
            y_lim_hi = h_data * 1.28 + 0.55
            axes = fig.subplots(3, 2, sharex=True, sharey=True)
            for ax, (cod, tit) in zip(axes.flat, disposicion):
                col_f = rc._COLOR_ESPECIE_PICO.get(cod, "#444444")
                for k, (idx, entry, y) in enumerate(curvas):
                    mx = max(float(np.max(y)), 1e-9)
                    yn = y / mx
                    col = self._color_entrada(idx)
                    off = k * paso_wf
                    ax.plot(entry.nu, yn + off, lw=1.2, color=col)
                    ax.text(nu_hi + 10.0, off + 0.35, entry.nombre, va="center", fontsize=6.6, color=col)
                pf = [
                    p for p in picos_todos
                    if p[1] == cod and nu_lo <= p[0] <= nu_hi
                    and (not solo_prim or p[3] == "Primary_Unique")
                ]
                ax.set_ylim(-0.15, y_lim_hi)
                if self.chk_picos_on.isChecked():
                    self._dibujar_picos_en_eje(ax, pf, y_top=h_data, mostrar_etq=mostrar_etq)
                ax.set_title(f"{tit} ({wl} nm)", fontsize=9.5, fontweight="bold", color=col_f, pad=6)
                ax.set_xlim(preserve_xlim if preserve_xlim else (nu_lo, nu_hi + 0.34 * (nu_hi - nu_lo)))
                ax.set_yticks([])
                ax.grid(True, axis="x", alpha=0.2)
            for ax in axes[2, :]:
                ax.set_xlabel(r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", fontsize=9)
            for ax in axes[:, 0]:
                ax.set_ylabel("Intensidad norm.", fontsize=8.5)
            fig.suptitle("Marcadores por forma PANI — (*): primario diagnóstico", fontsize=9.5, y=0.995)
            fig.tight_layout(rect=[0, 0, 1, 0.975])

        elif vista == "diferencia":
            ax = fig.add_subplot(111)
            ref_name = self.combo_ref_diff.currentText()
            ref_entry = next((e for e in self.entries if e.nombre == ref_name), curvas[0][1])
            y_ref, _ = ref_entry.obtener_y(desp, base, smoo, modo_norm)
            nu_c_lo = max(nu_lo, float(ref_entry.nu[0]))
            nu_c_hi = min(nu_hi, float(ref_entry.nu[-1]))
            dnu = min(float(np.median(np.diff(e.nu))) for _, e, _ in curvas)
            grid = np.linspace(nu_c_lo, nu_c_hi, max(100, int(round((nu_c_hi - nu_c_lo) / max(dnu, 1e-4))) + 1))
            yr_i = np.interp(grid, ref_entry.nu, y_ref)

            ax.axhline(0.0, color="black", ls="--", lw=0.9)
            n_drawn = 0
            for idx, entry, y in curvas:
                if entry.nombre == ref_entry.nombre:
                    continue
                yi = np.interp(grid, entry.nu, y)
                ax.plot(grid, yi - yr_i, lw=1.35, color=self._color_entrada(idx), label=f"{entry.nombre} − {ref_entry.nombre}")
                n_drawn += 1
            if n_drawn == 0:
                ax.text(0.5, 0.5, "Activá al menos otra curva distinta a la referencia.", transform=ax.transAxes, ha="center", va="center")
            ax.set_xlim(preserve_xlim if preserve_xlim else (nu_c_lo, nu_c_hi))
            ax.relim()
            ax.autoscale_view(scalex=False, scaley=True)
            self._dibujar_picos_en_eje(ax, self._picos_filtrados(wl, nu_c_lo, nu_c_hi), y_top=None, mostrar_etq=mostrar_etq)
            ax.set(
                xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)",
                ylabel=r"$I_{\mathrm{muestra}} - I_{\mathrm{ref}}$",
                title=f"Diferencia respecto a '{ref_entry.nombre}' ({wl} nm)",
            )
            if n_drawn > 0:
                ax.legend(fontsize=7.8, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0)
            ax.grid(True, alpha=0.25)
            fig.tight_layout()

        elif vista == "resta_cruzada":
            if len(curvas) < 2:
                ax = fig.add_subplot(111)
                ax.text(0.5, 0.5, "Seleccioná al menos 2 curvas para la resta cruzada.", ha="center", va="center", fontsize=11)
                ax.set_axis_off()
                return
            max_cruz = 8
            sub = [curvas[k] for k in np.linspace(0, len(curvas) - 1, max_cruz, dtype=int)] if len(curvas) > max_cruz else curvas
            nc = len(sub)
            nu_c_lo = max(float(e.nu[0]) for _, e, _ in sub)
            nu_c_hi = min(float(e.nu[-1]) for _, e, _ in sub)
            dnu = min(float(np.median(np.diff(e.nu))) for _, e, _ in sub)
            grid = np.linspace(nu_c_lo, nu_c_hi, max(100, int(round((nu_c_hi - nu_c_lo) / max(dnu, 1e-4))) + 1))
            mat = np.vstack([np.interp(grid, e.nu, y) for _, e, y in sub])
            dmax = max(float(np.max(np.abs(mat[:, None, :] - mat[None, :, :]))), 1e-6)
            ymax_diag = max(float(np.max(mat)), 1e-6)
            ymin_diag = min(float(np.min(mat)), 0.0)

            axes = fig.subplots(nc, nc, sharex=True)
            for r in range(nc):
                for c in range(nc):
                    ax_rc = axes[r, c]
                    if r == c:
                        ax_rc.plot(grid, mat[r], lw=1.1, color=self._color_entrada(sub[r][0]))
                        ax_rc.set_facecolor("#f5f5f5")
                        ax_rc.set_ylim(ymin_diag - 0.05 * ymax_diag, 1.08 * ymax_diag)
                        ax_rc.text(0.04, 0.84, "espectro", transform=ax_rc.transAxes, fontsize=6.5, color="#555555")
                    else:
                        diff = mat[r] - mat[c]
                        ax_rc.axhline(0.0, color="#666666", ls=":", lw=0.7)
                        ax_rc.fill_between(grid, 0.0, diff, where=(diff >= 0), color="#1f77b4", alpha=0.25, lw=0)
                        ax_rc.fill_between(grid, 0.0, diff, where=(diff < 0), color="#d62728", alpha=0.25, lw=0)
                        ax_rc.plot(grid, diff, lw=0.85, color="#222222")
                        ax_rc.set_ylim(-1.05 * dmax, 1.05 * dmax)
                    ax_rc.grid(True, alpha=0.2)
                    ax_rc.set_yticks([])
                    if r == 0:
                        ax_rc.set_title(f"− {sub[c][1].nombre}", fontsize=7.5, pad=3)
                    if c == 0:
                        ax_rc.set_ylabel(sub[r][1].nombre, fontsize=7.2, rotation=0, ha="right", va="center", labelpad=5)
                    if r == nc - 1:
                        ax_rc.tick_params(axis="x", labelsize=7)
            if preserve_xlim:
                axes[0, 0].set_xlim(preserve_xlim)
            else:
                axes[0, 0].set_xlim(nu_c_lo, nu_c_hi)
            nota_cap = f" (mostrando {nc} de {len(curvas)})" if len(curvas) > max_cruz else ""
            fig.suptitle(rf"Resta cruzada ($I_{{\mathrm{{fila}}}} - I_{{\mathrm{{col}}}}$){nota_cap}: azul > 0, rojo < 0", fontsize=10, y=0.995)
            fig.tight_layout(rect=[0, 0, 1, 0.97])

        elif vista == "referencias":
            ax = fig.add_subplot(111)
            refs_activas = []
            for i in range(self.list_refs.count()):
                it = self.list_refs.item(i)
                if it.checkState() == Qt.Checked:
                    er = self._obtener_ref_espectro(it.data(Qt.UserRole))
                    if er is not None:
                        refs_activas.append(er)

            todos = []
            for idx, entry, y in curvas:
                mx = max(float(np.max(y)), 1e-9)
                todos.append((entry.nombre, entry.nu, y / mx, False, self._color_entrada(idx)))
            paleta_ref = ["#d62728", "#1f77b4", "#d95f02", "#984ea3", "#2ca02c", "#8c564b", "#e7298a"]
            for ir, er in enumerate(refs_activas):
                todos.append((f"REF: {er['nombre']}", er["nu"], er["intensidad_norm"], True, paleta_ref[ir % len(paleta_ref)]))

            x_lo = min(float(t[1][0]) for t in todos)
            x_hi = max(float(t[1][-1]) for t in todos)
            y_top = len(todos) * paso_wf + 0.12
            for k, (nm, nu_i, yn, es_ref, col) in enumerate(todos):
                off = k * paso_wf
                ax.plot(nu_i, yn + off, "--" if es_ref else "-", lw=1.45, color=col)
                ax.text(x_hi + 12.0, off + 0.35, nm, fontsize=8.0, color=col, fontweight="bold" if es_ref else "normal", va="center")
            ax.set_ylim(-0.15, y_top + 0.85)
            self._dibujar_picos_en_eje(ax, self._picos_filtrados(wl, x_lo, x_hi), y_top=y_top, mostrar_etq=mostrar_etq)
            ax.set_xlim(preserve_xlim if preserve_xlim else (x_lo, x_hi + 0.30 * (x_hi - x_lo)))
            ax.set(
                xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)",
                ylabel="Intensidad normalizada (apilada)",
                title=f"Experimentales (sólida) vs. Referencias de Literatura (punteada) — {wl} nm",
            )
            ax.set_yticks([])
            ax.grid(True, axis="x", alpha=0.2)
            fig.tight_layout()

    def _render_main_canvas(self) -> None:
        t0 = time.perf_counter()
        xlim_keep = None
        if self.chk_lock_xlim.isChecked() and self.fig.axes:
            xlim_keep = tuple(self.fig.axes[0].get_xlim())

        self._dibujar_vista_en_figura(self.fig, self.vista_actual, preserve_xlim=xlim_keep)
        self.canvas.draw()
        dt_ms = (time.perf_counter() - t0) * 1000.0
        n_act = len(self._entradas_activas())
        self.lbl_info.setText(
            f"Vista: {self.vista_actual}  |  Curvas activas: {n_act}/{len(self.entries)}  |  Láser: {self._obtener_laser_activo()} nm  |  Redibujado: {dt_ms:.0f} ms"
        )

    # ------------------------------------------------------------------ Pop-out windows
    def _popout_vista_actual(self) -> None:
        xlim_cur = tuple(self.fig.axes[0].get_xlim()) if self.fig.axes else None
        vista = self.vista_actual
        win = PopoutPlotWindow(
            f"Pop-out — {vista} ({self._obtener_laser_activo()} nm)",
            lambda fig: self._dibujar_vista_en_figura(fig, vista, preserve_xlim=xlim_cur),
            parent=None,
        )
        win.show()
        self.popout_windows.append(win)

    def _popout_curva_actual(self) -> None:
        row = self.list_espectros.currentRow()
        if row < 0 or row >= len(self.entries):
            activas = self._entradas_activas()
            if not activas:
                return
            row = activas[0][0]
        entry = self.entries[row]
        desp, base, smoo, modo_norm = self._params_prep()
        wl = self._obtener_laser_activo()
        proc = entry.obtener_procesado(desp, base, smoo)
        yn, etq_y = entry.obtener_y(desp, base, smoo, modo_norm)
        picos = self._picos_filtrados(wl, float(entry.nu[0]), float(entry.nu[-1]))
        mostrar_etq = self.chk_picos_etq.isChecked()

        def _draw_single(fig: Figure) -> None:
            ax1, ax2 = fig.subplots(2, 1, sharex=True)
            ax1.plot(entry.nu, entry.cruda, color="steelblue", lw=1.2, label="Crudo")
            if base:
                ax1.plot(entry.nu, proc["linea_base"], "--", color="darkorange", lw=1.3, label="Línea de base (arPLS)")
            if np.any(proc["rayos"]):
                m = proc["rayos"]
                ax1.scatter(entry.nu[m], entry.cruda[m], color="red", s=22, zorder=5, label="Rayos cósmicos")
            ax1.set(ylabel=f"Intensidad ({entry.unidad_y})", title=f"{entry.nombre} — 1. Crudo y línea de base")
            ax1.legend(fontsize=8); ax1.grid(True, alpha=0.25)

            ax2.plot(entry.nu, yn, color="black", lw=1.4, label="Procesado")
            ax2.set_xlim(float(entry.nu[0]), float(entry.nu[-1]))
            ax2.relim(); ax2.autoscale_view(scalex=False, scaley=True)
            self._dibujar_picos_en_eje(ax2, picos, y_top=None, mostrar_etq=mostrar_etq)
            ax2.set(xlabel=r"Desplazamiento Raman ($\mathrm{cm}^{-1}$)", ylabel=etq_y, title="2. Espectro procesado y picos de referencia")
            ax2.grid(True, alpha=0.25)
            fig.tight_layout()

        win = PopoutPlotWindow(f"Curva — {entry.nombre}", _draw_single, parent=None)
        win.show()
        self.popout_windows.append(win)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = RamanExplorerWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
