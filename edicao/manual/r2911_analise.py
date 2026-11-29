"""Reel 29/11 (Por onde eu começo) — análise: baixa brutos/obras/capa pelo id do Drive, sincronia (palma + correlação),
transcrição por frase com palavras, qualidade do apoio (nitidez/exposição por 0,5 s), quadros."""
import json, subprocess, wave
from pathlib import Path
import numpy as np
B = Path("/dados/r2911"); RAW = B / "raw"; AN = B / "an"; FR = AN / "frames"; OB = B / "obras"
for p in (RAW, AN, FR, OB): p.mkdir(parents=True, exist_ok=True)
def sh(*c, cap=False):
    r = subprocess.run([str(x) for x in c], capture_output=True, text=True)
    if r.returncode: print("ERRO", c[:3], r.stderr[-300:], flush=True)
    return r.stdout if cap else r.returncode
import docker
c = docker.from_env().containers.get("assumpcao-sync")
def rc(*args):
    cmd = ['sh', '-c', 'export RCLONE_CONFIG_GDRIVE_TOKEN="{\\"access_token\\":\\"\\",\\"token_type\\":\\"Bearer\\",\\"refresh_token\\":\\"$GDRIVE_REFRESH\\",\\"expiry\\":\\"2000-01-01T00:00:00Z\\"}"; exec rclone "$@"', 'x', *args]
    r = c.exec_run(cmd, demux=True); return (r.output[0] or b"").decode() + (r.output[1] or b"").decode()[-300:]
IDS = {RAW: {"principal2911.mp4": "1dpMUVMiyxtHNnvLT0-02dH6KjO5jXv3u", "apoio2911.mp4": "1k5LW5rCRHte0RfRYP9DnNCyWigXJafwk"},
       OB: {"miro.png": "1eh-VPriq23xqBeWCJUx8zVITByBs9dXU", "picasso.png": "12SHe7hBNVJKADndAJjiKuDRRXBOmLTVP", "capa2911.jpg": "1PD32puX2evMOLHDXH8TljRdc3gDRpOR6"}}
for pasta, d in IDS.items():
    for n, fid in d.items():
        if not (pasta / n).exists():
            tmp = pasta / "_dl"; tmp.mkdir(exist_ok=True)
            print("baixando", n, rc("backend", "copyid", "gdrive:", fid, str(tmp) + "/"), flush=True)
            fs = [f for f in tmp.iterdir()]
            if fs: fs[0].rename(pasta / n)
            for f in tmp.iterdir(): f.unlink()
            tmp.rmdir()
info = {}
for p in sorted(RAW.glob("*.mp4")):
    j = json.loads(sh("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", p, cap=True) or "{}")
    v = next((s for s in j.get("streams", []) if s["codec_type"] == "video"), {}); a = next((s for s in j.get("streams", []) if s["codec_type"] == "audio"), None)
    rot = next((sd.get("rotation") for sd in v.get("side_data_list", []) if "rotation" in sd), 0)
    info[p.name] = {"dur": float(j["format"]["duration"]), "w": v.get("width"), "h": v.get("height"), "fps": v.get("r_frame_rate"), "rot": rot, "audio": bool(a)}
print("INFO", json.dumps(info), flush=True)
SR = 16000
def wav(p):
    o = AN / (p.stem + ".wav"); sh("ffmpeg", "-y", "-v", "error", "-i", p, "-vn", "-ac", "1", "-ar", SR, o)
    w = wave.open(str(o)); return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
X = {p.name: wav(p) for p in sorted(RAW.glob("*.mp4")) if info[p.name]["audio"]}
def env(x, hop=160): n = len(x) // hop; return np.abs(x[:n * hop]).reshape(n, hop).max(1)
er = env(X["principal2911.mp4"]); off = {}
if "apoio2911.mp4" in X:
    e = env(X["apoio2911.mp4"]); pa, pb = int(er[:3000].argmax()), int(e[:3000].argmax())
    # correlação do envelope em 60 s em volta da palma (confere a palma)
    a = er[max(0, pa - 500):pa + 5500].copy(); b = e[max(0, pb - 500):pb + 5500].copy(); a -= a.mean(); b -= b.mean()
    cc = np.correlate(a, b, "full"); lag = (int(cc.argmax()) - (len(b) - 1)) + (max(0, pa - 500) - max(0, pb - 500))
    # correlação no meio do vídeo (deriva)
    mid = len(er) // 2; a2 = er[mid:mid + 3000].copy(); a2 -= a2.mean(); best = None
    for d in range(-400, 401, 1):
        j0 = mid - (pa - pb) + d
        if j0 < 0 or j0 + 3000 > len(e): continue
        b2 = e[j0:j0 + 3000] - e[j0:j0 + 3000].mean(); s = float(np.dot(a2, b2))
        if best is None or s > best[0]: best = (s, d)
    off = {"palma_principal": pa / 100, "palma_apoio": pb / 100, "por_palma": round((pa - pb) / 100, 2), "corr": round(lag / 100, 2),
           "deriva_meio": (best[1] / 100) if best else None}
print("SYNC (t_principal = t_apoio + off)", json.dumps(off), flush=True)
json.dump({"info": info, "off": off}, open(AN / "sync.json", "w"))
# qualidade do apoio: a cada 0,5 s → nitidez (variância do laplaciano), média, % estourado
q = []
if "apoio2911.mp4" in info:
    W, H = 180, 320
    pr = subprocess.run(["ffmpeg", "-v", "error", "-i", str(RAW / "apoio2911.mp4"), "-vf", f"fps=2,scale={W}:{H},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    fr = np.frombuffer(pr.stdout, np.uint8)
    n = len(fr) // (W * H); fr = fr[:n * W * H].reshape(n, H, W).astype(np.float32)
    for i in range(n):
        g = fr[i]; lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
        q.append([round(i / 2, 1), round(float(lap.var()), 1), round(float(g.mean()), 1), round(float((g > 245).mean() * 100), 2)])
    arr = np.array(q)
    print("APOIO qualidade: nitidez med", round(float(np.median(arr[:, 1])), 1), "brilho med", round(float(np.median(arr[:, 2])), 1),
          "estourado med %", round(float(np.median(arr[:, 3])), 2), flush=True)
json.dump(q, open(AN / "apoio_q.json", "w"))
from faster_whisper import WhisperModel
from faster_whisper.vad import get_speech_timestamps, VadOptions
x = X["principal2911.mp4"]; m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=2)
U = []
for t in get_speech_timestamps(x, VadOptions(min_silence_duration_ms=350, speech_pad_ms=120, threshold=0.45)):
    a, b = t["start"], t["end"]
    if (b - a) / SR < 0.3: continue
    segs, _ = m.transcribe(x[a:b], language="pt", word_timestamps=True, vad_filter=False, condition_on_previous_text=False, beam_size=5,
                           initial_prompt="Por onde eu começo se nunca pintei? Pega um café. Miró, Picasso. Horrível pra quem?")
    ws = [[round(a / SR + w.start, 2), round(a / SR + w.end, 2), w.word.strip(), round(w.probability, 2)] for s in segs for w in (s.words or [])]
    if ws: U.append({"ini": ws[0][0], "fim": ws[-1][1], "t": " ".join(w[2] for w in ws), "w": ws})
for i, u in enumerate(U):
    pm = np.mean([w[3] for w in u["w"]]); print(f"F{i:03d} {u['ini']:7.2f}-{u['fim']:7.2f} p={pm:.2f} | {u['t']}", flush=True)
json.dump(U, open(AN / "frases.json", "w"), ensure_ascii=False)
for p in sorted(RAW.glob("*.mp4")):
    d = info[p.name]["dur"]
    for k in range(8):
        tt = d * (k + 0.5) / 8; sh("ffmpeg", "-y", "-v", "error", "-ss", f"{tt:.1f}", "-i", p, "-frames:v", "1", "-vf", "scale=360:-2", FR / f"{p.stem}_{int(tt):04d}.jpg")
print(rc("copy", "/dados/r2911/an", "gdrive:_analises/r2911", "--exclude", "*.wav"), flush=True)
print("FIM-ANALISE", flush=True)
