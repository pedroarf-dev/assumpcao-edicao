"""Olhar um vídeo entregue: folha de quadros (0,5 s) + medida de movimento na parte de baixo (mão entrando).
Env: SLUG, VID (arquivo em /dados/entregas), CFG (para listar os cortes), PASSO (s, padrão 0.5)."""
import os, json, subprocess, numpy as np
from pathlib import Path
SLUG = os.environ["SLUG"]; VID = max(Path("/dados/entregas").glob(os.environ["VID"]), key=lambda p: p.stat().st_mtime); print("VID", VID, flush=True); PASSO = float(os.environ.get("PASSO", "0.5"))
OUT = Path(f"/dados/{SLUG}/olhar"); OUT.mkdir(parents=True, exist_ok=True)
# cortes (mesma conta do r2911_edita)
CFG = json.loads(os.environ.get("CFG", "{}"))
if CFG.get("sel"):
    FR = json.load(open(f"/dados/{SLUG}/an/frases.json"))
    t = 0.0
    for k, (fid, w0, w1) in enumerate(CFG["sel"]):
        u = FR[fid]; ws = u["w"][w0:(None if w1 == -1 else w1 + 1)]
        a = ws[0][0] - 0.08; b = ws[-1][1] + 0.14 + (0.25 if fid in CFG.get("pausa", []) else 0)
        if k == len(CFG["sel"]) - 1: b += float(CFG.get("parado", 1.4))
        nf = max(1, round(b * 30) - round(a * 30))
        print(f"CORTE {k:02d} fid {fid:02d} {t:6.2f}-{t + nf / 30:6.2f} | {' '.join(w[2] for w in ws)[:70]}", flush=True); t += nf / 30
# movimento na faixa de baixo (35% inferior), quadros 90x160 em cinza
w, h = 90, 160
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(VID), "-vf", f"fps={1 / PASSO},scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
med = np.median(fr, axis=0); baixo = slice(int(h * 0.65), h)
d = np.abs(fr[:, baixo, :] - med[baixo, :]).mean(axis=(1, 2))
lim = float(np.median(d) * 2.5 + 4)
for i, x in enumerate(d):
    print(f"MOV {i * PASSO:6.1f} {x:5.1f}{'  <<<' if x > lim else ''}", flush=True)
# folha de quadros com o tempo escrito
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(VID), "-vf",
                f"fps={1 / PASSO},scale=135:240,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='%{{eif\\:n*{PASSO}\\:d}}.%{{eif\\:mod(n*{int(PASSO * 10)}\\,10)\\:d}}':x=4:y=4:fontsize=22:fontcolor=yellow:box=1:boxcolor=black,tile=12x7",
                str(OUT / "folha_%02d.jpg")], check=True)
import docker
cs = docker.from_env().containers.get("assumpcao-sync")
cmd = ['sh', '-c', 'export RCLONE_CONFIG_GDRIVE_TOKEN="{\\"access_token\\":\\"\\",\\"token_type\\":\\"Bearer\\",\\"refresh_token\\":\\"$GDRIVE_REFRESH\\",\\"expiry\\":\\"2000-01-01T00:00:00Z\\"}"; exec rclone "$@"', 'x', "copy", str(OUT), f"gdrive:_analises/{SLUG}/olhar"]
print("rclone", cs.exec_run(cmd).exit_code, flush=True)
print("FIM-OLHAR", flush=True)
