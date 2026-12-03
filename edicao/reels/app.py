"""Serviço 'reels' (rede n8n_default): GET /reels -> {"reels":[...]} com os insights dos últimos Reels (Graph API).
Lê a chave do Instagram de /segredos/ig_token (só leitura). Nunca devolve a chave. Só stdlib."""
import json, urllib.request, urllib.parse, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
IG = "17841401783084548"; V = "https://graph.facebook.com/v23.0/"
METS = ["reach", "views", "saved", "shares", "likes", "comments", "ig_reels_avg_watch_time", "reels_skip_rate"]
def get(path, **q):
    q["access_token"] = open("/segredos/ig_token").read().strip()
    try:
        with urllib.request.urlopen(V + path + "?" + urllib.parse.urlencode(q), timeout=30) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        try: return {"erro": json.load(e).get("error", {}).get("message", "")[:200]}
        except Exception: return {"erro": f"HTTP {e.code}"}
    except Exception as e: return {"erro": str(e)[:200]}
def coletar(n=15):
    m = get(f"{IG}/media", fields="id,caption,media_product_type,timestamp,permalink,is_shared_to_feed", limit=25)
    if "erro" in m: return {"erro": m["erro"], "reels": []}
    out = []
    for x in [x for x in m.get("data", []) if x.get("media_product_type") == "REELS"][:n]:
        d = get(f"{x['id']}/insights", metric=",".join(METS))
        if "erro" in d:                      # se uma métrica falhar, tenta uma a uma
            d = {"data": []}
            for k in METS:
                e = get(f"{x['id']}/insights", metric=k)
                d["data"] += e.get("data", [])
        for it in d.get("data", []):
            v = it.get("values", [{}])[0].get("value", it.get("total_value", {}).get("value"))
            x[it["name"]] = v
        out.append(x)
    return {"reels": out}
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/saude"): b = {"ok": True}
        elif self.path.startswith("/reels"): b = coletar()
        else: self.send_response(404); self.end_headers(); return
        s = json.dumps(b, ensure_ascii=False).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(s))); self.end_headers(); self.wfile.write(s)
    def log_message(self, *a): pass
ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
