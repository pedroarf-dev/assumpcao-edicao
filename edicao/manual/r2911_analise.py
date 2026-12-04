"""Reel 29/11 (Por onde eu começo) — análise: baixa brutos/obras/capa pelo id do Drive, sincronia (palma + correlação),
transcrição por frase com palavras, qualidade do apoio (nitidez/exposição por 0,5 s), quadros."""
import json, os, subprocess, wave
from pathlib import Path
import numpy as np
SLUG = os.environ.get("SLUG", "r2911"); PRI = os.environ.get("PRI", "principal2911.mp4"); APO = os.environ.get("APO", "apoio2911.mp4")
B = Path(f"/dados/{SLUG}"); RAW = B / "raw"; AN = B / "an"; FR = AN / "frames"; OB = B / "obras"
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
IDS = json.loads(os.environ["IDS"]) if os.environ.get("IDS") else {"raw": {PRI: "1dpMUVMiyxtHNnvLT0-02dH6KjO5jXv3u", APO: "1k5LW5rCRHte0RfRYP9DnNCyWigXJafwk"},
       "obras": {"miro.png": "1eh-VPriq23xqBeWCJUx8zVITByBs9dXU", "picasso.png": "12SHe7hBNVJKADndAJjiKuDRRXBOmLTVP", "capa2911.jpg": "1PD32puX2evMOLHDXH8TljRdc3gDRpOR6"}}
IDS = {B / k: v for k, v in IDS.items()}
for pasta, d in ([] if os.environ.get("SEM_DOWNLOAD") else IDS.items()):
    for n, fid in d.items():
        if not (pasta / n).exists():
            tmp = pasta / "_dl"; tmp.mkdir(exist_ok=True)
            print("baixando", n, rc("backend", "copyid", "gdrive:", fid, str(tmp) + "/"), flush=True)
            fs = [f for f in tmp.iterdir()]
            if fs: fs[0].rename(pasta / n)
            for f in tmp.iterdir(): f.unlink()
            tmp.rmdir()
if os.environ.get("QC"): subprocess.run(["python", "-u", str(Path(__file__).parent / "qc_bruto.py")])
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
er = env(X[PRI]); off = {}
def xcorr(a, b):  # lag (em amostras de 10 ms) tal que a[n] ~ b[n - lag]
    a = np.maximum(np.diff(a), 0); b = np.maximum(np.diff(b), 0); a = (a - a.mean()) / (a.std() + 1e-9); b = (b - b.mean()) / (b.std() + 1e-9)
    n = 1 << int(np.ceil(np.log2(len(a) + len(b)))); cc = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)
    cc = np.concatenate([cc[-(len(b) - 1):], cc[:len(a)]]); k = int(cc.argmax()); return k - (len(b) - 1), float(cc.max() / (np.sort(cc)[-50] + 1e-9))
if APO in X:
    e = env(X[APO]); lag, conf = xcorr(er, e)
    pa, pb = int(er[:3000].argmax()), int(e[:3000].argmax())
    h = len(er) // 2; lag1, _ = xcorr(er[:h], e); lag2, _ = xcorr(er[h:], e); lag2 += h
    off = {"por_palma": round(lag / 100, 2), "corr_total": round(lag / 100, 2), "conf": round(conf, 2), "corr_1a_metade": round(lag1 / 100, 2),
           "corr_2a_metade": round(lag2 / 100, 2), "pico_principal": pa / 100, "pico_apoio": pb / 100}
    del X[APO]
print("SYNC (t_principal = t_apoio + off)", json.dumps(off), flush=True)
json.dump({"info": info, "off": off}, open(AN / "sync.json", "w"))
# qualidade do apoio: a cada 0,5 s → nitidez (variância do laplaciano), média, % estourado
q = []
if APO in info:
    W, H = 180, 320
    pr = subprocess.run(["ffmpeg", "-v", "error", "-i", str(RAW / APO), "-vf", f"fps=2,scale={W}:{H},format=gray", "-f", "rawvideo", "-"], capture_output=True)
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
x = X[PRI]; m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=2)
U = []
for t in get_speech_timestamps(x, VadOptions(min_silence_duration_ms=350, speech_pad_ms=120, threshold=0.45)):
    a, b = t["start"], t["end"]
    if (b - a) / SR < 0.3: continue
    segs, _ = m.transcribe(x[a:b], language="pt", word_timestamps=True, vad_filter=False, condition_on_previous_text=False, beam_size=5,
                           initial_prompt=os.environ.get("PROMPT", "Pega um café e bora trocar uma ideia sobre isso."))
    ws = [[round(a / SR + w.start, 2), round(a / SR + w.end, 2), w.word.strip(), round(w.probability, 2)] for s in segs for w in (s.words or [])]
    if ws: U.append({"ini": ws[0][0], "fim": ws[-1][1], "t": " ".join(w[2] for w in ws), "w": ws})
for i, u in enumerate(U):
    pm = np.mean([w[3] for w in u["w"]]); print(f"F{i:03d} {u['ini']:7.2f}-{u['fim']:7.2f} p={pm:.2f} | {u['t']}", flush=True)
json.dump(U, open(AN / "frases.json", "w"), ensure_ascii=False)
for p in sorted(RAW.glob("*.mp4")):
    d = info[p.name]["dur"]
    for k in range(8):
        tt = d * (k + 0.5) / 8; sh("ffmpeg", "-y", "-v", "error", "-ss", f"{tt:.1f}", "-i", p, "-frames:v", "1", "-vf", "scale=360:-2", FR / f"{p.stem}_{int(tt):04d}.jpg")
print(rc("copy", f"/dados/{SLUG}/an", f"gdrive:_analises/{SLUG}", "--exclude", "*.wav"), flush=True)
print("FIM-ANALISE", flush=True)
