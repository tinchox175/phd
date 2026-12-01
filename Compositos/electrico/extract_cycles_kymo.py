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

%matplotlib qt  

VIDEO = Path("Archivos/271126/2026-11-27 15-03-35.mkv")
OUT_NPZ = VIDEO.with_suffix(".npz")
UM_PER_PX = 1.0       # Calibración: 1 px = 1 µm

# Coordenadas ROI de la tira en píxeles (se actualizan al correr Celda 2 con PICK_ROI = True)
PICK_ROI = True
x1, x2 = 670, 1270    # Bordes izquierdo y derecho de los contactos
y1, y2 = 500, 570     # Borde superior e inferior de la tira

start_s = 0.0         # Tiempo inicial en el video (s)
length_s = None       # Duración a extraer (s); None = video completo
target_fps = 2.0      # Submuestreo temporal (Hz) para videos de 1+ hora (None = FPS nativo)
snap_every_s = 300.0  # Guardar cuadro 2D de a* cada N segundos (None = desactivado)
use_blur = False      # Opcional: desenfoque Gaussiano 5x5 por cuadro


# %% 2. Selector interactivo de ROI (solo cuando PICK_ROI = True)
if PICK_ROI:
    cap = cv2.VideoCapture(str(VIDEO))
    cap.set(cv2.CAP_PROP_POS_MSEC, 28 * 1000)
    _, frame = cap.read()
    cap.release()

    def on_select(e1, e2):
        global x1, x2, y1, y2
        x1, x2 = sorted([int(e1.xdata), int(e2.xdata)])
        y1, y2 = sorted([int(e1.ydata), int(e2.ydata)])
        x2 = x1 + ((x2 - x1) & ~1)
        y2 = y1 + ((y2 - y1) & ~1)
        print(f"x1, x2 = {x1}, {x2}\ny1, y2 = {y1}, {y2}\n")

    fig, ax = plt.subplots()
    ax.imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    ax.set_title("Arrastrar caja sobre la tira y cerrar ventana")
    selector = RectangleSelector(ax, on_select, interactive=True)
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

fps_eff = float(target_fps) if target_fps else float(fps_in)
if length_s is None:
    length_s = max(0.0, dur_s - start_s) if dur_s > start_s else 7200.0
n_est = int(np.ceil(length_s * fps_eff))

# Dimensiones pares obligatorias para yuv420p en ffmpeg crop
w, h = (x2 - x1) & ~1, (y2 - y1) & ~1
x2, y2 = x1 + w, y1 + h
frame_bytes = w * h * 3
lab_offset = np.array([0.0, 128.0, 128.0], dtype=np.float32)

vf_parts = []
if target_fps:
    vf_parts.append(f"fps={fps_eff}")
vf_parts.append(f"crop={w}:{h}:{x1}:{y1}")

cmd = [ffmpeg_exe, "-hwaccel", "auto", "-threads", "0"]
if start_s > 0:
    cmd += ["-ss", str(start_s)]
if dur_s > 0 or length_s < 7200.0:
    cmd += ["-t", str(length_s)]
cmd += ["-i", str(VIDEO), "-vf", ",".join(vf_parts),
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-v", "error", "-"]

snap_step = int(round(snap_every_s * fps_eff)) if snap_every_s else 0
kymo_L, kymo_a, kymo_b = [], [], []
snap_t_s, snap_a = [], []

pipe = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 16)
for i in tqdm(range(n_est), desc=f"Extrayendo ({fps_eff:.1f} Hz)"):
    raw = pipe.stdout.read(frame_bytes)
    if len(raw) < frame_bytes:
        break
    strip = np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3))
    img = cv2.GaussianBlur(strip, (5, 5), 0) if use_blur else strip
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32) - lab_offset
    mean_prof = lab.mean(axis=0)
    kymo_L.append(mean_prof[:, 0])
    kymo_a.append(mean_prof[:, 1])
    kymo_b.append(mean_prof[:, 2])
    if snap_step > 0 and (i % snap_step == 0):
        snap_t_s.append(i / fps_eff + start_s)
        snap_a.append(lab[:, :, 1].copy())
pipe.stdout.close()
pipe.wait()

kymo_L = np.asarray(kymo_L, dtype=np.float32)
kymo_a = np.asarray(kymo_a, dtype=np.float32)
kymo_b = np.asarray(kymo_b, dtype=np.float32)
x_um = np.arange(kymo_a.shape[1], dtype=np.float32) * UM_PER_PX
t_s = np.arange(kymo_a.shape[0], dtype=np.float32) / fps_eff + start_s

np.savez_compressed(
    OUT_NPZ,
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
)
print(
    f"Guardado {OUT_NPZ} | cuadros={len(t_s)}, t=[{t_s[0]:.1f}->{t_s[-1]:.1f}] s @ {fps_eff:.1f} Hz, "
    f"roi=[{x1},{x2},{y1},{y2}] ({w}x{h}), a*=[{kymo_a.min():.1f}, {kymo_a.max():.1f}], "
    f"cuadros_2D={len(snap_t_s)}"
)
