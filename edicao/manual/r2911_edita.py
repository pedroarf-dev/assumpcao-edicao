"""Reel 29/11 (Por onde eu começo) — estilo ESPECIAL.
Regras: áudio SEMPRE contínuo da principal (só a imagem alterna: apoio/punch-in entram como OVERLAY por cima da base, nunca
como segmento do concat); troca em início de frase/palavra, 2–4 s, a cada ~6–10 s (variado); sem troca no gancho (0–3 s),
na pergunta final, nas obras e na frase destaque; apoio reprovado no QC de imagem -> punch-in.
Obras: cartão plano (sem distorcer), fundo da obra desfocado, zoom lento, crédito. Motion: frase destaque e pergunta final
animadas (Fraunces + marca-texto amarelo), vinheta. QC por corte; com falha não entrega.
CFG: {versao, sel:[[fid, w0, w1]] (índices de palavra, -1 = última), pausa:[fid] (respiro maior depois), fix, fixf,
      obras:[{"arq","artista","titulo","ano","palavra":"Miró"}], destaque:{"fid","texto","marca"}, final:{"fid","texto","marca"},
      nota, resumo, titulo}"""
import json, os, re, shutil, subprocess, difflib, wave, random
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
SLUG = os.environ.get("SLUG", "r2911"); PRI = os.environ.get("PRI", "principal2911.mp4"); APO = os.environ.get("APO", "apoio2911.mp4")
B = Path(os.environ.get("BASE", f"/dados/{SLUG}")); RAW = B / "raw"; AN = B / "an"; OUT = B / "out"; TMP = B / "tmp"; OB = B / "obras"; FONTS = Path(os.environ.get("FONTS", "/cache/fonts"))
for p in (OUT, TMP): p.mkdir(parents=True, exist_ok=True)
FR = json.load(open(AN / "frases.json")); CFG = json.loads(os.environ["CFG"]); V = CFG["versao"]
SY = json.load(open(AN / "sync.json")); OFFA = SY["off"].get("por_palma") if SY.get("off") else None
QA = json.load(open(AN / "apoio_q.json")) if (AN / "apoio_q.json").exists() else []
W, H, FPS = 1080, 1920, 30; YEL = (255, 204, 0)
def sh(*c):
    print("+", " ".join(map(str, c))[:180], flush=True); subprocess.run([str(x) for x in c], check=True)
def saida(*c):
    r = subprocess.run([str(x) for x in c], capture_output=True, text=True); return r.stdout + r.stderr
FIX = CFG.get("fix", {}); FIXF = CFG.get("fixf", {})
def corrige(fid, p):
    for a, b in list(FIX.items()) + list(FIXF.get(str(fid), {}).items()): p = re.sub(r"(?<!\w)" + re.escape(a) + r"(?!\w)", b, p, flags=re.I)
    return p
PRE, POS = 0.08, 0.14
CFR = TMP / "principal_cfr30.mov"
if not CFR.exists():
    sh("ffmpeg", "-y", "-v", "error", "-i", RAW / PRI, "-vf", "fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,format=yuv420p",
       "-af", "aresample=48000:async=1,aformat=channel_layouts=mono", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-g", "30",
       "-c:a", "pcm_s16le", "-video_track_timescale", "30", TMP / "cfr_tmp.mov"); os.replace(TMP / "cfr_tmp.mov", CFR)
# ---------- plano (só principal; base contínua) ----------
clips, t = [], 0.0
for k, s in enumerate(CFG["sel"]):
    fid, w0, w1 = s; u = FR[fid]; ws = u["w"][w0:(None if w1 == -1 else w1 + 1)]
    a = ws[0][0] - PRE; b = ws[-1][1] + float(CFG.get("pos", {}).get(str(fid), POS)) + (0.25 if fid in CFG.get("pausa", []) else 0)
    if k == len(CFG["sel"]) - 1: b += float(CFG.get("parado", 1.4))
    f0 = round(a * FPS); nf = max(1, round(b * FPS) - f0)
    clips.append({"fid": fid, "a": f0 / FPS, "nf": nf, "o": t, "ws": ws}); t += nf / FPS
dur = t
def tl(c, x): return c["o"] + x - c["a"]          # tempo da fonte -> tempo do vídeo
print("PLANO", len(clips), "cortes", round(dur, 1), "s", flush=True)
linhas = []
for i, c in enumerate(clips):
    seg = TMP / f"{V}_{i:03d}.mov"; d = c["nf"] / FPS; fo = min(0.012, d / 4)
    sh("ffmpeg", "-y", "-v", "error", "-ss", f"{c['a']:.4f}", "-i", CFR, "-frames:v", str(c["nf"]), "-vf", "setsar=1,format=yuv420p",
       "-af", f"atrim=0:{d:.4f},apad=whole_dur={d:.4f},afade=t=in:d={fo:.3f},afade=t=out:st={d - fo:.4f}:d={fo:.3f}", "-t", f"{d:.4f}",
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "pcm_s16le", "-video_track_timescale", "30", seg)
    linhas.append(f"file '{seg}'")
(TMP / f"lista_{V}.txt").write_text("\n".join(linhas)); junto = TMP / f"junto_{V}.mov"
sh("ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", TMP / f"lista_{V}.txt", "-c", "copy", junto)
# ---------- legenda (palavras) ----------
ws = [(tl(c, w[0]), tl(c, w[1]), corrige(c["fid"], w[2]), c["fid"]) for c in clips for w in c["ws"]]
def acha_palavra(fid, palavra):
    for x in ws:
        if x[3] == fid and re.sub(r"\W", "", x[2].lower()).startswith(re.sub(r"\W", "", palavra.lower())): return x
    return None
# ---------- janelas proibidas para troca ----------
bloq = [(0, 3.2)]
cf = next((c for c in clips if c["fid"] == CFG.get("final", {}).get("fid")), clips[-1]); bloq.append((cf["o"] - 0.2, dur))
obras_ev = []
if CFG.get("obras"):
    fid_o = CFG["obras"][0]["fid"]; co = next(c for c in clips if c["fid"] == fid_o)
    for j, ob in enumerate(CFG["obras"]):
        x = acha_palavra(fid_o, ob["palavra"]); t0 = max(0.0, x[0] - 0.05 - float(CFG.get("obra_antes", 0))) if x else co["o"] + 0.3 + j * 2.8
        obras_ev.append([t0, None, ob])
    for j, e in enumerate(obras_ev):
        prox = obras_ev[j + 1][0] if j + 1 < len(obras_ev) else None
        OD = float(CFG.get("obra_dur", 2.8))
        e[1] = min(prox, e[0] + max(OD, 1.0) + 0.2) if prox else e[0] + OD
        if prox and prox - e[0] < min(OD, 2.0):    # nomes muito colados: cada obra fica OD s em sequência
            e[1] = e[0] + OD; obras_ev[j + 1][0] = e[1]
    if CFG.get("obras_no_corte"):    # obras terminam antes da frase seguinte (volta ao rosto)
        fim_c = co["o"] + co["nf"] / FPS - 0.03; d_ = obras_ev[-1][1] - fim_c
        if d_ > 0:
            for e in obras_ev: e[0] = max(0.0, e[0] - d_); e[1] -= d_
    bloq += [(e[0] - 0.5, e[1] + 0.5) for e in obras_ev]
dest_ev = None
if CFG.get("destaque"):
    cd = next(c for c in clips if c["fid"] == CFG["destaque"]["fid"]); x = acha_palavra(cd["fid"], CFG["destaque"].get("palavra", "")) if CFG["destaque"].get("palavra") else None
    t0 = x[0] - 0.1 if x else cd["o"]; dest_ev = (t0, t0 + float(CFG["destaque"].get("dur", 2.6))); bloq.append((dest_ev[0] - 0.4, dest_ev[1] + 0.4))
fin_ev = (cf["o"] + 0.05, dur - 0.1) if CFG.get("final") else None
livre = lambda a, b: all(b <= x0 or a >= x1 for x0, x1 in bloq)
# ---------- qualidade do apoio ----------
QAv = np.array(QA) if QA else None
def apoio_ok(s0, s1):
    if QAv is None or OFFA is None or not CFG.get("usar_apoio", True): return False
    a0, a1 = s0 - OFFA, s1 - OFFA                           # tempo no apoio = tempo na principal - off
    m = (QAv[:, 0] >= a0) & (QAv[:, 0] <= a1)
    if a0 < 0 or not m.any(): return False
    q = QAv[m]; L = CFG.get("apoio_lim", {"nit": 40, "bmin": 55, "bmax": 205, "est": 2.0})
    return bool(q[:, 1].min() >= L["nit"] and L["bmin"] <= q[:, 2].mean() <= L["bmax"] and q[:, 3].max() <= L["est"])
# ---------- trocas (início de palavra, 2–4 s, a cada 6–10 s variado, dentro do mesmo corte) ----------
AL = CFG.get("alvo", [6, 10]); random.seed(29); ev = []; ult = 3.0; alvo = random.uniform(AL[0], AL[1] - 1)
for c in clips:
    for i, w in enumerate(c["ws"]):
        t0 = tl(c, w[0]) - 0.04
        gap_ok = i == 0 or w[0] - c["ws"][i - 1][1] >= 0.12
        if t0 - ult < alvo or not gap_ok: continue
        dd = random.uniform(2.3, 3.6); fim_c = c["o"] + c["nf"] / FPS
        ends = [tl(c, x[1]) + 0.08 for x in c["ws"][i:] if 2.0 <= tl(c, x[1]) + 0.08 - t0 <= 4.0]
        if not ends: continue
        t1 = min(ends, key=lambda e: abs(e - t0 - dd)); t1 = min(t1, fim_c - 0.02)
        if t1 - t0 < 1.9 or not livre(t0, t1): continue
        s0 = c["a"] + (t0 - c["o"]); tipo = "apoio" if apoio_ok(s0, s0 + (t1 - t0)) else "zoom"
        if ev and ev[-1]["tipo"] == "zoom" and tipo == "zoom" and random.random() < 0.0: pass
        ev.append({"t0": round(t0, 3), "t1": round(t1, 3), "tipo": tipo, "s0": round(s0, 3)}); ult = t1; alvo = random.uniform(AL[0], AL[1])
print("TROCAS", json.dumps(ev), flush=True)
# ---------- arquivos de overlay ----------
entradas = ["-i", junto]; fc = []; base = "[0:v]"; idx = 1
zs = [e for e in ev if e["tipo"] == "zoom"]
if zs:
    en = "+".join(f"between(t,{e['t0']:.3f},{e['t1']:.3f})" for e in zs)
    fc.append(f"{base}split[b0][b1];[b1]scale=1210:2150,crop=1080:1920:(iw-1080)/2:(ih-1920)*0.28[bz];[b0][bz]overlay=enable='{en}'[v0]"); base = "[v0]"
def fx_apoio(d):   # efeito opcional no apoio: push-in lento ancorado (reenquadra) + P&B
    fx = CFG.get("apoio_fx")
    if not fx: return ""
    z0, z1 = fx.get("zoom", [1.0, 1.0]); ax, ay = fx.get("ax", 0.5), fx.get("ay", 0.5)
    z = f"({z0}+({z1}-{z0})*t/{d:.3f})"
    v = f",scale=w='trunc(1080*{z}/2)*2':h='trunc(1920*{z}/2)*2':eval=frame,crop=1080:1920:x='(iw-1080)*{ax}':y='(ih-1920)*{ay}'"
    if fx.get("pb"): v += ",hue=s=0,eq=contrast=1.08"
    elif fx.get("grade"): v += "," + fx["grade"]
    elif fx.get("contraste"): v += f",eq=contrast={fx['contraste']}:saturation={fx.get('sat', 1.0)}"
    return v
for k, e in enumerate([e for e in ev if e["tipo"] == "apoio"]):
    f = TMP / f"{V}_apoio{k}.mov"; d = e["t1"] - e["t0"]
    sh("ffmpeg", "-y", "-v", "error", "-ss", f"{e['s0'] - OFFA:.4f}", "-i", RAW / APO, "-an", "-vf",
       "fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" + fx_apoio(d) + ",setsar=1,format=yuv420p", "-frames:v", str(round(d * FPS)),
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", f)
    entradas += ["-itsoffset", f"{e['t0']:.3f}", "-i", f]
    fc.append(f"{base}[{idx}:v]overlay=eof_action=pass:enable='between(t,{e['t0']:.3f},{e['t1']:.3f})'[v{idx}]"); base = f"[v{idx}]"; idx += 1
# ---------- obras (cartão plano, zoom lento, crédito) ----------
def fonte(n, tam, peso=None):
    p = FONTS / n
    if not p.exists(): p = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    f = ImageFont.truetype(str(p), tam)
    if peso:
        try: f.set_variation_by_axes([144, peso, 0, 0])
        except Exception: pass
    return f
def cartao(ob, d, nome):
    im = Image.open(OB / ob["arq"]).convert("RGB"); iw, ih = im.size
    s = max(W / iw, H / ih) * 1.1; fundo = im.resize((int(iw * s), int(ih * s)), Image.LANCZOS)
    fundo = fundo.crop(((fundo.width - W) // 2, (fundo.height - H) // 2, (fundo.width - W) // 2 + W, (fundo.height - H) // 2 + H)).filter(ImageFilter.GaussianBlur(40))
    fundo = Image.eval(fundo, lambda v: int(v * 0.35))
    mw, mh = 900, 860; e0 = min(mw / iw, mh / ih)            # cabe inteira, sem cortar nem distorcer
    f1, f2, f3 = fonte("Fraunces.ttf", 64, 600), fonte("Fraunces.ttf", 46, 400), fonte("Fraunces.ttf", 40, 400)
    pasta = TMP / nome; pasta.mkdir(exist_ok=True); n = round(d * FPS)
    for i in range(n):
        p = i / max(1, n - 1); e = e0 * (1.0 + 0.045 * p)        # zoom lento ~4,5%
        ow, oh = int(iw * e), int(ih * e); ob_im = im.resize((ow, oh), Image.LANCZOS)
        fr = fundo.copy(); cx, cy = W // 2, 860
        sombra = Image.new("L", (ow + 120, oh + 120), 0); ImageDraw.Draw(sombra).rectangle((60, 70, ow + 60, oh + 70), fill=170)
        fr.paste((0, 0, 0), (cx - ow // 2 - 60, cy - oh // 2 - 60), sombra.filter(ImageFilter.GaussianBlur(28)))
        fr.paste(ob_im, (cx - ow // 2, cy - oh // 2))
        d_ = ImageDraw.Draw(fr); al = min(1, i / 8)
        yt = 200
        cor = lambda c_: tuple(int(v * al) for v in c_)
        d_.text((90, yt), ob["artista"], font=f1, fill=cor((250, 250, 247)))
        d_.text((90, yt + 82), ob["titulo"], font=f2, fill=cor(YEL))
        d_.text((90, yt + 144), ob["ano"] + (" · " + ob["acervo"] if ob.get("acervo") else ""), font=f3, fill=cor((220, 220, 215)))
        fr.save(pasta / f"{i:04d}.png")
    f = TMP / f"{nome}.mov"
    sh("ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i", pasta / "%04d.png", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p", f)
    return f
for k, (t0, t1, ob) in enumerate(obras_ev):
    f = cartao(ob, t1 - t0, f"{V}_obra{k}")
    entradas += ["-itsoffset", f"{t0:.3f}", "-i", f]
    fc.append(f"{base}[{idx}:v]overlay=eof_action=pass:enable='between(t,{t0:.3f},{t1:.3f})'[v{idx}]"); base = f"[v{idx}]"; idx += 1
# ---------- motion de texto: frase destaque e pergunta final (marca-texto amarelo crescendo) ----------
def texto_anim(linhas_t, marca, d, nome, y0=330, tam=104):
    f = fonte("Fraunces.ttf", tam, 600); n = round(d * FPS); pasta = TMP / nome; pasta.mkdir(exist_ok=True)
    tmp = Image.new("RGBA", (W, H)); dm = ImageDraw.Draw(tmp)
    for i in range(n):
        p = i / max(1, n - 1); im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dr = ImageDraw.Draw(im)
        ent = min(1, i / 9); sai = min(1, (n - 1 - i) / 6); a = int(255 * min(ent, sai)); dy = int((1 - ent) * 40)
        y = y0 + dy
        for ln in linhas_t:
            larg = dm.textlength(ln, font=f); x = (W - larg) / 2
            if marca and marca.lower() in ln.lower():
                i0 = ln.lower().index(marca.lower()); xa = x + dm.textlength(ln[:i0], font=f); xb = xa + dm.textlength(ln[i0:i0 + len(marca)], font=f)
                g = min(1, max(0, (i - 8) / 10)); g = 1 - (1 - g) ** 3
                if g > 0: dr.rectangle((xa - 10, y + tam * 0.45, xa - 10 + (xb - xa + 20) * g, y + tam * 1.08), fill=YEL + (int(a * 0.95),))
            dr.text((x + 3, y + 5), ln, font=f, fill=(0, 0, 0, int(a * 0.55)))
            dr.text((x, y), ln, font=f, fill=(250, 250, 247, a) if not (marca and marca.lower() in ln.lower()) else (250, 250, 247, a))
            y += int(tam * 1.18)
        im.save(pasta / f"{i:04d}.png")
    fo = TMP / f"{nome}.mov"
    sh("ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i", pasta / "%04d.png", "-c:v", "qtrle", "-pix_fmt", "argb", fo)
    return fo
for nome, evt, cfgk in (("dest", dest_ev, "destaque"), ("final", fin_ev, "final")):
    if not evt: continue
    cc = CFG[cfgk]; d = min(evt[1] - evt[0], float(cc.get("dur", 99)))
    f = texto_anim(cc["texto"], cc.get("marca"), d, f"{V}_{nome}", y0=int(cc.get("y", 330)))
    entradas += ["-itsoffset", f"{evt[0]:.3f}", "-i", f]
    fc.append(f"{base}[{idx}:v]overlay=eof_action=pass:enable='between(t,{evt[0]:.3f},{evt[0] + d:.3f})'[v{idx}]"); base = f"[v{idx}]"; idx += 1
# ---------- legenda ASS (some durante obras/destaque/pergunta final para não duplicar) ----------
oculto = [(e[0], e[1]) for e in obras_ev if False] + ([dest_ev] if dest_ev else []) + ([fin_ev] if fin_ev else [])
wsl = [x for x in ws if not any(a <= x[0] < b for a, b in oculto)]
def ts(x):
    h, r = divmod(max(0, x), 3600); m, s = divmod(r, 60); return f"{int(h)}:{int(m):02d}:{s:05.2f}"
L = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "WrapStyle: 2", "", "[V4+ Styles]",
     "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
     "Style: L,DejaVu Sans,68,&H00FFFFFF,&H0000CCFF,&H00101010,&H00000000,1,0,0,0,100,100,0,0,1,5,0,2,90,90,500,1", "", "[Events]",
     "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
grupos, g = [], []
for x in wsl:                                   # grupo de até 3 palavras, quebra em pausa > 0,6 s (não antecipa palavra)
    if g and (len(g) == 3 or x[0] - g[-1][1] > 0.6): grupos.append(g); g = []
    g.append(x)
if g: grupos.append(g)
for gi, g in enumerate(grupos):
    prox = grupos[gi + 1][0][0] if gi + 1 < len(grupos) else 1e9
    for j, w in enumerate(g):
        txt = " ".join(("{\\c&H00CCFF&}" + x[2] + "{\\c&HFFFFFF&}") if k == j else x[2] for k, x in enumerate(g))
        fim = g[j + 1][0] if j + 1 < len(g) else min(w[1] + 0.25, prox)
        L.append(f"Dialogue: 0,{ts(w[0])},{ts(max(fim, w[0] + 0.06))},L,,0,0,0,,{txt}")
leg = TMP / f"leg_{V}.ass"; leg.write_text("\n".join(L), encoding="utf-8")
# ---------- vinheta + cor + legenda + áudio ----------
assin = Path(os.environ.get("ASSIN", "/dados/marca/assinatura-amarelo.mov"))
if assin.exists():
    da = 1.7; ini = max(0, dur - da - 0.1); f = TMP / "vinheta.mov"
    sh("ffmpeg", "-y", "-v", "error", "-i", assin, "-t", f"{da:.2f}", "-vf", "fps=30,format=rgba,scale=300:-1,pad=1080:1920:1080-iw-70:1920-ih-260:color=black@0", "-an", "-c:v", "png", f)
    entradas += ["-itsoffset", f"{ini:.3f}", "-i", f]
    fc.append(f"{base}[{idx}:v]overlay=eof_action=pass:enable='between(t,{ini:.3f},{dur:.3f})'[v{idx}]"); base = f"[v{idx}]"; idx += 1
pens = [(c["o"], c["o"] + c["nf"] / FPS) for c in clips if c["fid"] in CFG.get("pensamento", [])]
en_p = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in pens)
pb = f",hue=s=0:enable='{en_p}',eq=contrast=1.12:brightness=-0.03:enable='{en_p}'" if pens else ""
fc.append(f"{base}{CFG.get('base_eq', 'eq=contrast=1.04:saturation=1.08')}{pb},subtitles='{leg}':fontsdir='{FONTS}'[vf]")
rnn = Path("/cache/sh.rnnn")
pre_a = "[0:a]highpass=f=80" + (f",arnndn=m='{rnn}':mix=0.7" if rnn.exists() else "") + ",acompressor=threshold=-20dB:ratio=2.5:attack=5:release=150"
if pens:   # pensamento: eco só nesses trechos (mesmo áudio contínuo da câmera principal)
    en_e = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in pens)
    fc.append(pre_a + "[ad];[ad]asplit[seco][pe];[pe]volume=0:enable='not(" + en_e + ")',asplit[p1][p2];[p1]adelay=60:all=1,volume=0.09[e1];[p2]adelay=120:all=1,volume=0.035[e2];[e1][e2]amix=inputs=2:normalize=0:duration=longest,volume=0:enable='not(" + en_e + ")'[eco];[seco][eco]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=9[a]")
else:
    fc.append(pre_a + ",loudnorm=I=-14:TP=-1.5:LRA=9[a]")
final = OUT / f"{CFG.get('titulo', 'Por onde eu comeco')} - {V}.mp4"
sh("ffmpeg", "-y", "-v", "error", *entradas, "-filter_complex", ";".join(fc), "-map", "[vf]", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "22",
   "-maxrate", "2600k", "-bufsize", "5200k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", final)
def medir(f):
    e = saida("ffmpeg", "-hide_banner", "-nostats", "-i", f, "-af", "ebur128=peak=true", "-f", "null", "-")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", e); return float(m[-1]) if m else None
li = medir(final)
if li is not None and abs(li + 14) > 0.4:
    tmpf = TMP / "ganho.mp4"
    sh("ffmpeg", "-y", "-v", "error", "-i", final, "-c:v", "copy", "-af", f"volume={-14 - li:.2f}dB,alimiter=limit=0.84:level=false", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", tmpf)
    os.replace(tmpf, final); li = medir(final)
# ---------- QC ----------
TESTE = bool(os.environ.get("TESTE"))
qd = OUT / f"quadros_{V}"; qd.mkdir(exist_ok=True)
marcos = [3.5] + [(e["t0"] + e["t1"]) / 2 for e in ev] + [(a + b) / 2 for a, b, _ in obras_ev] + ([dest_ev[0] + 1.2] if dest_ev else []) + ([fin_ev[0] + 1.5] if fin_ev else [])
for tt in sorted(marcos): sh("ffmpeg", "-y", "-v", "error", "-ss", f"{tt:.2f}", "-i", final, "-frames:v", "1", "-vf", "scale=360:-2", qd / f"{tt:05.1f}.jpg")
if TESTE:
    print("TESTE: sem QC/entrega", final, flush=True); raise SystemExit
from faster_whisper import WhisperModel
m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=2)
wv = TMP / "qc.wav"; sh("ffmpeg", "-y", "-v", "error", "-i", final, "-ac", "1", "-ar", "16000", wv)
ww = wave.open(str(wv)); x = np.frombuffer(ww.readframes(ww.getnframes()), np.int16).astype(np.float32) / 32768
norm = lambda s: re.sub(r"[^\wà-ú ]", "", s.lower()).split(); us = []; falhas = []
dreal = float(saida("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", final).strip() or 0)
if abs(dreal - dur) > 0.3: falhas.append(f"duração {dreal:.1f}s ≠ plano {dur:.1f}s")
for i, c in enumerate(clips):
    a0, a1 = int(c["o"] * 16000), int((c["o"] + c["nf"] / FPS) * 16000)
    segs, _ = m.transcribe(x[a0:a1], language="pt", condition_on_previous_text=False, vad_filter=False)
    tx = " ".join(s_.text.strip() for s_ in segs).strip(); esp = " ".join(w[2] for w in c["ws"])
    r = difflib.SequenceMatcher(None, norm(tx), norm(esp)).ratio()
    us.append((c["o"], tx)); print(f"Q {c['o']:6.1f} [{c['fid']:02d}] {r:.2f} | {tx}", flush=True)
    if r < 0.6 and len(norm(esp)) > 2: falhas.append(f"{c['o']:.1f}s frase {c['fid']}: ouvi '{tx[:50]}' / esperado '{esp[:50]}'")
rep = [f"{us[i][0]:.1f}s '{us[i][1][:40]}'" for i in range(len(us)) for j in range(i + 1, min(i + 4, len(us)))
       if (lambda a, b: min(len(a), len(b), 6) >= 3 and difflib.SequenceMatcher(None, a[:6], b[:6]).ratio() >= 0.75)(norm(us[i][1]), norm(us[j][1]))
       and us[j][0] - us[i][0] < 30 and i != 0]
info = {"dur": round(dur, 1), "cortes": len(clips), "trocas": len(ev), "apoio": sum(e["tipo"] == "apoio" for e in ev), "mb": round(final.stat().st_size / 1e6, 1),
        "lufs": li, "repeticoes": rep, "falhas": falhas}
print("INFO", json.dumps(info, ensure_ascii=False), flush=True)
ENT = Path("/dados/entregas"); dst = ENT / f"{SLUG}-{V}.mp4"
resumo = (f"🎬 Reel · {CFG.get('titulo_tg', 'Por onde eu começo')} — {V} (especial)\n⏱ {info['dur']:.0f} s · {info['cortes']} cortes · {info['trocas']} trocas de câmera "
          f"({info['apoio']} no apoio) · {li} LUFS\n\nNota: {CFG['nota']}/10\n{CFG['resumo']}\n\nNota a partir da transcrição + medidas + quadros.")
if falhas or rep or info["mb"] > 48: print("NAO-ENTREGUE", flush=True)
elif not CFG.get("so_render"):
    shutil.copy(final, dst)
    json.dump({"arquivo": str(dst), "titulo": CFG.get("titulo_tg", "Por onde eu começo"), "versao": V, "estilo": "especial", "nota": str(CFG["nota"]).replace(",", "."),
               "resumo": resumo[:1020]}, open(ENT / f"{SLUG}-{V}.json", "w"), ensure_ascii=False)
    print("ENTREGUE", dst, flush=True)
import docker
cs = docker.from_env().containers.get("assumpcao-sync")
cmd = ['sh', '-c', 'export RCLONE_CONFIG_GDRIVE_TOKEN="{\\"access_token\\":\\"\\",\\"token_type\\":\\"Bearer\\",\\"refresh_token\\":\\"$GDRIVE_REFRESH\\",\\"expiry\\":\\"2000-01-01T00:00:00Z\\"}"; exec rclone "$@"', 'x', "copy", str(OUT), f"gdrive:_analises/{SLUG}/out"]
print("rclone", cs.exec_run(cmd).exit_code, flush=True)
# 04/12: depois da ÚLTIMA versão entregue, mover os brutos usados (vídeo e foto da capa) para "03 Brutos usados"
if CFG.get("mover") and not falhas and not rep and not CFG.get("so_render"):
    for src in CFG["mover"]:
        # caminhos relativos à pasta "Pedro Assumpção" (pai de Videos e de Fotos para capa)
        R = "gdrive,root_folder_id=16lnAdss_qLz6YVo-MfhwCz_uuCI6yqMJ:"
        dst = "Videos/03 Brutos usados/" + src.split("/")[-1]
        c2 = cmd[:-3] + ["moveto", R + src, R + dst]
        print("mover", src, "->", dst, cs.exec_run(c2).exit_code, flush=True)
print("FIM-EDITA", V, flush=True)
