# %% 1. Settings
from pathlib import Path
import os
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

BASE_DIR = (
    Path(__file__).resolve().parent
    if "__file__" in globals()
    else next(
        (
            d
            for p in (Path.cwd().resolve(), *Path.cwd().resolve().parents)
            for d in (p, p / "Compositos" / "electrico")
            if (d / "extract_kymo.py").is_file()
        ),
        Path.cwd().resolve(),
    )
)

VIDEO = BASE_DIR / "Archivos/171126/-3uAx60s relajacion 2.mkv"
OUT_NPZ = VIDEO.with_suffix(".npz")
UM_PER_PX = 1.0  # Calibration: 1 px = 1 µm

# Strip ROI coordinates in pixels (updated if you run Cell 2 with PICK_ROI = True)
PICK_ROI = True
x1, x2 = 670, 1270  # Left and right contact edges
y1, y2 = 500, 570   # Top and bottom of the strip

start_s = 0.0       # Start time in video (s)
length_s = 660.0    # Duration to extract (s)
use_blur = False    # Optional 5x5 spatial Gaussian blur per frame

# Timestamps (s) at which to store full 2D a* ROI frames for geometry checks
SNAP_TIMES_S = [0, 2, 5, 10, 20, 40, 45, 80, 150, 300, 600]


# %% 2. Interactive ROI Selector (set PICK_ROI = True or run inner block interactively)
if PICK_ROI:
    if not VIDEO.is_file():
        raise FileNotFoundError(f"Video not found: {VIDEO}")
    cap = cv2.VideoCapture(str(VIDEO))
    cap.set(cv2.CAP_PROP_POS_MSEC, 28 * 1000)
    ok, frame = cap.read()
    if not ok or frame is None:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        raise RuntimeError(f"Could not read any frame from {VIDEO}")

    def on_select(e1, e2):
        global x1, x2, y1, y2
        x1, x2 = sorted([int(e1.xdata), int(e2.xdata)])
        y1, y2 = sorted([int(e1.ydata), int(e2.ydata)])
        x2 = x1 + ((x2 - x1) & ~1)  # Even width/height required for yuv420p ffmpeg crop
        y2 = y1 + ((y2 - y1) & ~1)
        print(f"x1, x2 = {x1}, {x2}\ny1, y2 = {y1}, {y2}\n")

    fig, ax = plt.subplots()
    ax.imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    ax.set_title("Drag box over strip, then close window")
    selector = RectangleSelector(ax, on_select, interactive=True)
    plt.show()


# %% 3. Extract CIELAB Kymographs (L*, a*, b*) + 2D a* Snapshots -> .npz
ffmpeg_exe = shutil.which("ffmpeg")
if ffmpeg_exe is None:
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        ffmpeg_exe = None

probe_exe = shutil.which("ffprobe")
fps = 0.0
if probe_exe is not None:
    out = subprocess.check_output(
        [probe_exe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0", str(VIDEO)],
        text=True,
    ).strip()
    num, den = out.split("/") if "/" in out else (out, "1")
    fps = float(num) / float(den)
else:
    probe = cv2.VideoCapture(str(VIDEO))
    fps = probe.get(cv2.CAP_PROP_FPS)
    probe.release()
if not fps or fps <= 0:
    raise RuntimeError(f"Could not read FPS from {VIDEO}")

n_frames = int(length_s * fps)
snap_frames = {int(round((t - start_s) * fps)): t for t in SNAP_TIMES_S if t >= start_s}
# Enforce even width/height: ffmpeg's crop on yuv420p silently rounds odd sizes down to even,
# which otherwise desynchronizes rawvideo byte reads and scrambles every frame.
w, h = (x2 - x1) & ~1, (y2 - y1) & ~1
x2, y2 = x1 + w, y1 + h
lab_offset = np.array([0.0, 128.0, 128.0], dtype=np.float32)

kymo_L, kymo_a, kymo_b = [], [], []
snap_t_s, snap_a = [], []


def process_strip(strip, idx):
    img = cv2.GaussianBlur(strip, (5, 5), 0) if use_blur else strip
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32) - lab_offset
    mean_prof = lab.mean(axis=0)  # (w, 3)
    kymo_L.append(mean_prof[:, 0])
    kymo_a.append(mean_prof[:, 1])
    kymo_b.append(mean_prof[:, 2])
    if idx in snap_frames:
        snap_t_s.append(idx / fps + start_s)
        snap_a.append(lab[:, :, 1].copy())


if ffmpeg_exe is not None:
    frame_bytes = w * h * 3
    cmd = [
        ffmpeg_exe, "-hwaccel", "auto", "-threads", "0",
        "-ss", str(start_s), "-t", str(length_s), "-i", str(VIDEO),
        "-vf", f"crop={w}:{h}:{x1}:{y1}",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-v", "error", "-",
    ]
    pipe = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 16)
    for i in tqdm(range(n_frames), desc="Extracting (ffmpeg)"):
        raw = pipe.stdout.read(frame_bytes)
        if len(raw) < frame_bytes:
            break
        process_strip(np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3)), i)
    pipe.stdout.close()
    pipe.wait()
else:
    cap = cv2.VideoCapture(
        str(VIDEO), cv2.CAP_FFMPEG,
        [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_ANY,
         cv2.CAP_PROP_N_THREADS, os.cpu_count() or 4],
    )
    cap.set(cv2.CAP_PROP_POS_MSEC, start_s * 1000)
    for i in tqdm(range(n_frames), desc="Extracting (OpenCV)"):
        ok, frame = cap.read()
        if not ok:
            break
        process_strip(frame[y1:y2, x1:x2], i)
    cap.release()

kymo_L = np.asarray(kymo_L, dtype=np.float32)
kymo_a = np.asarray(kymo_a, dtype=np.float32)
kymo_b = np.asarray(kymo_b, dtype=np.float32)
x_um = np.arange(kymo_a.shape[1], dtype=np.float32) * UM_PER_PX
t_s = np.arange(kymo_a.shape[0], dtype=np.float32) / fps + start_s

np.savez_compressed(
    OUT_NPZ,
    kymo_L=kymo_L,
    kymo_a=kymo_a,
    kymo_b=kymo_b,
    x_um=x_um,
    t_s=t_s,
    fps=np.float32(fps),
    um_per_px=np.float32(UM_PER_PX),
    roi=np.array([x1, x2, y1, y2], dtype=np.int32),
    snap_t_s=np.asarray(snap_t_s, dtype=np.float32),
    snap_a=np.asarray(snap_a, dtype=np.float32),
)
print(
    f"Saved {OUT_NPZ} | frames={len(t_s)}/{n_frames}, roi=[{x1},{x2},{y1},{y2}] ({w}x{h}), "
    f"a*=[{kymo_a.min():.1f}, {kymo_a.max():.1f}], snapshots={len(snap_t_s)}"
)

# %%
