"""QC do bruto antes de editar: ffprobe, volume (EBU R128 + astats), ruído de fundo, foco/exposição em 4 quadros.
Uso: SLUG, PRI (arquivo em /dados/<SLUG>/raw). Escreve /dados/<SLUG>/an/qc.json e imprime QC-JSON."""
import json, os, re, subprocess
from pathlib import Path
import numpy as np
SLUG = os.environ.get("SLUG"); PRI = os.environ.get("PRI"); B = Path(f"/dados/{SLUG}"); f = B / "raw" / PRI; (B / "an").mkdir(parents=True, exist_ok=True)
def run(*c): return subprocess.run([str(x) for x in c], capture_output=True, text=True)
j = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", f).stdout)
v = next(s for s in j["streams"] if s["codec_type"] == "video"); a = next((s for s in j["streams"] if s["codec_type"] == "audio"), {})
rot = next((sd.get("rotation") for sd in v.get("side_data_list", []) if "rotation" in sd), 0)
num, den = (v.get("avg_frame_rate", "0/1").split("/") + ["1"])[:2]
info = {"dur_s": round(float(j["format"]["duration"]), 1), "res": f"{v['width']}x{v['height']}", "rot": rot, "fps": round(float(num) / float(den or 1), 2),
        "codec": v.get("codec_name"), "audio": f"{a.get('codec_name')} {a.get('sample_rate')} Hz {a.get('channels')} ch" if a else None}
e = run("ffmpeg", "-hide_banner", "-nostats", "-i", f, "-af", "ebur128=peak=true,astats=metadata=0:reset=0", "-f", "null", "-").stderr
g = lambda p: (re.findall(p, e) or [None])[-1]
info.update({"lufs": g(r"I:\s+(-?[\d.]+) LUFS"), "lra": g(r"LRA:\s+([\d.]+) LU"), "pico_dbtp": g(r"Peak:\s+(-?[\d.]+) dBFS"),
             "rms_db": g(r"RMS level dB:\s+(-?[\d.]+)"), "clip_amostras": g(r"Number of samples clipped:\s+(\d+)") or g(r"Peak count:\s+(\d+)")})
# ruído de fundo: percentil 10 do RMS por janela de 50 ms vs percentil 90 (fala)
x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout, np.int16).astype(np.float32) / 32768
n = len(x) // 800; r = np.sqrt((x[:n * 800].reshape(n, 800) ** 2).mean(1) + 1e-12); db = 20 * np.log10(r)
info.update({"ruido_db": round(float(np.percentile(db, 10)), 1), "fala_db": round(float(np.percentile(db, 90)), 1)})
info["snr_db"] = round(info["fala_db"] - info["ruido_db"], 1)
info["clip_pct"] = round(float((np.abs(x) > 0.985).mean() * 100), 4)
# quadros: nitidez (var. do laplaciano), brilho médio, % estourado, % preto
q = []
for k in range(4):
    t = info["dur_s"] * (k + 0.5) / 4
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.1f}", "-i", str(f), "-frames:v", "1", "-vf", "scale=360:640:force_original_aspect_ratio=decrease,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    if not p: continue
    W = 360; H = len(p) // W; im = np.frombuffer(p[:W * H], np.uint8).reshape(H, W).astype(np.float32)
    lap = im[1:-1, 1:-1] * 4 - im[:-2, 1:-1] - im[2:, 1:-1] - im[1:-1, :-2] - im[1:-1, 2:]
    q.append({"t": round(t), "nitidez": round(float(lap.var()), 1), "brilho": round(float(im.mean()), 1),
              "estourado_pct": round(float((im > 245).mean() * 100), 2), "preto_pct": round(float((im < 12).mean() * 100), 2)})
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.1f}", "-i", str(f), "-frames:v", "1", "-vf", "scale=360:-2", str(B / "an" / f"qc_{k}.jpg")])
info["quadros"] = q
json.dump(info, open(B / "an" / "qc.json", "w"), ensure_ascii=False)
print("QC-JSON", json.dumps(info, ensure_ascii=False), flush=True)
