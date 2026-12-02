# %% 1. Settings
from pathlib import Path
import shutil
import subprocess
import cv2
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.widgets import RectangleSelector

try:
    from tqdm import tqdm
except ImportError:
    def tqdm(it, **_):
        return it

#%matplotlib qt  

BASE_DIR = (
    Path(__file__).resolve().parent
    if "__file__" in globals()
    else next(
        (
            d
            for p in (Path.cwd().resolve(), *Path.cwd().resolve().parents)
            for d in (p, p / "Compositos" / "electrico")
            if (d / "extract_cycles_kymo.py").is_file()
        ),
        Path.cwd().resolve(),
    )
)

VIDEO = BASE_DIR / "Archivos/271126/muchos ciclos 1.mkv"
OUT_NPZ = VIDEO.with_suffix(".npz")
UM_PER_PX = 1.0       # Calibración: 1 px = 1 µm

# Coordenadas ROI de la tira en píxeles (se actualizan al correr Celda 2 con PICK_ROI = True)
PICK_ROI = True
x1, x2 = 670, 1270    # Bordes izquierdo y derecho de los contactos
y1, y2 = 500, 570     # Borde superior e inferior de la tira

# ROI opcional sobre el pad de contacto activo (núcleo bajo punta + borde del pad)
USE_PAD_ROI = True
PICK_PAD_ROI = True   # True = seleccionar caja del pad en Celda 2; False = usar pad_roi manual
pad_roi = None        # Tupla (px1, px2, py1, py2) o None si se desactiva

start_s = 0.0         # Tiempo inicial en el video (s)
length_s = None       # Duración a extraer (s); None = video completo
DOWNSAMPLE = False    # True = submuestrear a target_fps; False = extraer señal completa (FPS nativo)
target_fps = 2.0      # Frecuencia de submuestreo (Hz) usada solo si DOWNSAMPLE = True
snap_every_s = 300.0  # Guardar cuadros 2D de a* y b* cada N segundos (None = desactivado)
extra_snap_times_s = []  # Tiempos extra (s) para cuadros 2D (ej. justo antes/después de ruptura)
use_blur = False      # Opcional: desenfoque Gaussiano 5x5 por cuadro


# %% 2. Selector interactivo de ROI (tira + pad opcional)
if PICK_ROI or (USE_PAD_ROI and PICK_PAD_ROI):
    if not VIDEO.is_file():
        raise FileNotFoundError(f"Video no encontrado: {VIDEO}")
    cap = cv2.VideoCapture(str(VIDEO))
    cap.set(cv2.CAP_PROP_POS_MSEC, 28 * 1000)
    ok, frame = cap.read()
    if not ok or frame is None:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        raise RuntimeError(f"No se pudo leer ningún cuadro de {VIDEO}")
    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    if PICK_ROI:
        def on_select_strip(e1, e2):
            global x1, x2, y1, y2
            x1, x2 = sorted([int(e1.xdata), int(e2.xdata)])
            y1, y2 = sorted([int(e1.ydata), int(e2.ydata)])
            x2 = x1 + ((x2 - x1) & ~1)
            y2 = y1 + ((y2 - y1) & ~1)
            print(f"Strip ROI -> x1, x2 = {x1}, {x2} | y1, y2 = {y1}, {y2}")

        fig, ax = plt.subplots()
        ax.imshow(frame_rgb)
        ax.set_title("1) Arrastrar caja sobre la TIRA entre contactos y cerrar ventana")
        selector_strip = RectangleSelector(ax, on_select_strip, interactive=True)
        plt.show()

    if USE_PAD_ROI and PICK_PAD_ROI:
        def on_select_pad(e1, e2):
            global pad_roi
            px1, px2 = sorted([int(e1.xdata), int(e2.xdata)])
            py1, py2 = sorted([int(e1.ydata), int(e2.ydata)])
            px2 = px1 + ((px2 - px1) & ~1)
            py2 = py1 + ((py2 - py1) & ~1)
            pad_roi = (px1, px2, py1, py2)
            print(f"Pad ROI   -> pad_roi = {pad_roi}")

        fig, ax = plt.subplots()
        ax.imshow(frame_rgb)
        ax.add_patch(plt.Rectangle((x1, y1), x2 - x1, y2 - y1, fill=False, ec="lime", lw=1.5))
        ax.set_title("2) Arrastrar caja sobre el PAD ACTIVO (punta + borde) y cerrar ventana")
        selector_pad = RectangleSelector(ax, on_select_pad, interactive=True)
        plt.show()


# %% 3. Extracción rápida CIELAB (L*, a*, b*) para videos largos -> .npz
ffmpeg_exe = shutil.which("ffmpeg")
if ffmpeg_exe is None:
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        ffmpeg_exe = None
if ffmpeg_exe is None:
    raise RuntimeError("ffmpeg no encontrado en PATH ni vía imageio_ffmpeg.")

probe_exe = shutil.which("ffprobe")
fps_in, dur_s = 0.0, 0.0
if probe_exe is not None:
    out = subprocess.check_output(
        [probe_exe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=avg_frame_rate,duration", "-of", "csv=p=0", str(VIDEO)],
        text=True,
    ).strip()
    parts = [p.strip() for p in out.split(",")]
    num, den = parts[0].split("/") if "/" in parts[0] else (parts[0], "1")
    fps_in = float(num) / float(den)
    if len(parts) > 1 and parts[1] not in ("", "N/A"):
        dur_s = float(parts[1])
if not fps_in or fps_in <= 0:
    probe = cv2.VideoCapture(str(VIDEO))
    fps_in = probe.get(cv2.CAP_PROP_FPS)
    if dur_s <= 0:
        n_tot = probe.get(cv2.CAP_PROP_FRAME_COUNT)
        dur_s = n_tot / fps_in if fps_in > 0 and n_tot > 0 else 0.0
    probe.release()
if not fps_in or fps_in <= 0:
    raise RuntimeError(f"No se pudo leer FPS de {VIDEO}")

fps_eff = float(target_fps) if (DOWNSAMPLE and target_fps) else float(fps_in)
if length_s is None:
    length_s = max(0.0, dur_s - start_s) if dur_s > start_s else 7200.0
n_est = int(np.ceil(length_s * fps_eff))

# Dimensiones pares obligatorias para yuv420p en ffmpeg crop
w, h = (x2 - x1) & ~1, (y2 - y1) & ~1
x2, y2 = x1 + w, y1 + h
has_pad = bool(USE_PAD_ROI and pad_roi is not None)
if has_pad:
    px1, px2, py1, py2 = [int(v) for v in pad_roi]
    pw, ph = (px2 - px1) & ~1, (py2 - py1) & ~1
    px2, py2 = px1 + pw, py1 + ph
    has_pad = pw > 0 and ph > 0

# Un solo pipe ffmpeg recortando la caja envolvente de strip (+ pad si está activo)
if has_pad:
    cx1 = min(x1, px1) & ~1
    cy1 = min(y1, py1) & ~1
    cx2 = max(x2, px2)
    cy2 = max(y2, py2)
    cw, ch = ((cx2 - cx1 + 1) & ~1), ((cy2 - cy1 + 1) & ~1)
    sx0, sy0 = x1 - cx1, y1 - cy1
    px0, py0 = px1 - cx1, py1 - cy1
else:
    cx1, cy1, cw, ch = x1, y1, w, h
    sx0, sy0 = 0, 0

frame_bytes = cw * ch * 3
lab_offset = np.array([0.0, 128.0, 128.0], dtype=np.float32)

vf_parts = []
if DOWNSAMPLE and target_fps:
    vf_parts.append(f"fps={fps_eff}")
vf_parts.append(f"crop={cw}:{ch}:{cx1}:{cy1}")

cmd = [ffmpeg_exe, "-hwaccel", "auto", "-threads", "0"]
if start_s > 0:
    cmd += ["-ss", str(start_s)]
if dur_s > 0 or length_s < 7200.0:
    cmd += ["-t", str(length_s)]
cmd += ["-i", str(VIDEO), "-vf", ",".join(vf_parts),
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-v", "error", "-"]

snap_step = int(round(snap_every_s * fps_eff)) if snap_every_s else 0
extra_snap_idx = {
    int(round((t - start_s) * fps_eff))
    for t in (extra_snap_times_s or [])
    if t >= start_s
}
kymo_L, kymo_a, kymo_b = [], [], []
pad_L, pad_a, pad_b, pad_L_std = [], [], [], []
snap_t_s, snap_a, snap_b = [], [], []

pipe = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 16)
for i in tqdm(range(n_est), desc=f"Extrayendo ({fps_eff:.1f} Hz)"):
    raw = pipe.stdout.read(frame_bytes)
    if len(raw) < frame_bytes:
        break
    crop = np.frombuffer(raw, dtype=np.uint8).reshape((ch, cw, 3))
    strip = crop[sy0:sy0 + h, sx0:sx0 + w]
    img = cv2.GaussianBlur(strip, (5, 5), 0) if use_blur else strip
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32) - lab_offset
    mean_prof = lab.mean(axis=0)
    kymo_L.append(mean_prof[:, 0])
    kymo_a.append(mean_prof[:, 1])
    kymo_b.append(mean_prof[:, 2])

    if has_pad:
        pad_patch = crop[py0:py0 + ph, px0:px0 + pw]
        pad_lab = cv2.cvtColor(pad_patch, cv2.COLOR_BGR2LAB).astype(np.float32) - lab_offset
        pad_L.append(float(pad_lab[:, :, 0].mean()))
        pad_a.append(float(pad_lab[:, :, 1].mean()))
        pad_b.append(float(pad_lab[:, :, 2].mean()))
        pad_L_std.append(float(pad_lab[:, :, 0].std()))

    if (snap_step > 0 and (i % snap_step == 0)) or (i in extra_snap_idx):
        snap_t_s.append(i / fps_eff + start_s)
        snap_a.append(lab[:, :, 1].copy())
        snap_b.append(lab[:, :, 2].copy())
pipe.stdout.close()
pipe.wait()

kymo_L = np.asarray(kymo_L, dtype=np.float32)
kymo_a = np.asarray(kymo_a, dtype=np.float32)
kymo_b = np.asarray(kymo_b, dtype=np.float32)
x_um = np.arange(kymo_a.shape[1], dtype=np.float32) * UM_PER_PX
t_s = np.arange(kymo_a.shape[0], dtype=np.float32) / fps_eff + start_s

save_dict = dict(
    kymo_L=kymo_L,
    kymo_a=kymo_a,
    kymo_b=kymo_b,
    x_um=x_um,
    t_s=t_s,
    fps=np.float32(fps_eff),
    um_per_px=np.float32(UM_PER_PX),
    roi=np.array([x1, x2, y1, y2], dtype=np.int32),
    snap_t_s=np.asarray(snap_t_s, dtype=np.float32),
    snap_a=np.asarray(snap_a, dtype=np.float32),
    snap_b=np.asarray(snap_b, dtype=np.float32),
)
if has_pad:
    save_dict.update(
        pad_L=np.asarray(pad_L, dtype=np.float32),
        pad_a=np.asarray(pad_a, dtype=np.float32),
        pad_b=np.asarray(pad_b, dtype=np.float32),
        pad_L_std=np.asarray(pad_L_std, dtype=np.float32),
        pad_roi=np.array([px1, px2, py1, py2], dtype=np.int32),
    )

np.savez_compressed(OUT_NPZ, **save_dict)
pad_msg = f", pad_roi=[{px1},{px2},{py1},{py2}]" if has_pad else ""
print(
    f"Guardado {OUT_NPZ} | cuadros={len(t_s)}, t=[{t_s[0]:.1f}->{t_s[-1]:.1f}] s @ {fps_eff:.1f} Hz, "
    f"roi=[{x1},{x2},{y1},{y2}] ({w}x{h}){pad_msg}, a*=[{kymo_a.min():.1f}, {kymo_a.max():.1f}], "
    f"cuadros_2D={len(snap_t_s)}"
)
