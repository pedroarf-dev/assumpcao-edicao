"""Teste: a Graph API entrega os Trials e o % que passa dos 3 s? (lê a chave do VPS; nunca imprime a chave)"""
import json, urllib.request, urllib.parse, urllib.error
TOK = open("/segredos/ig_token").read().strip(); IG = "17841401783084548"; V = "https://graph.facebook.com/v23.0/"
def get(path, **q):
    q["access_token"] = TOK
    try:
        with urllib.request.urlopen(V + path + "?" + urllib.parse.urlencode(q), timeout=30) as r: return json.load(r)
    except urllib.error.HTTPError as e: return {"erro": json.load(e).get("error", {}).get("message", "")[:200]}
m = get(f"{IG}/media", fields="id,caption,media_product_type,timestamp,permalink,is_shared_to_feed", limit=12)
print("MEDIA", json.dumps([{k: (v[:40] if k == "caption" else v) for k, v in x.items()} for x in m.get("data", [])], ensure_ascii=False) if "data" in m else m, flush=True)
METS = ["reach", "views", "saved", "shares", "likes", "comments", "ig_reels_avg_watch_time", "ig_reels_video_view_total_time", "reels_skip_rate", "total_interactions"]
for x in m.get("data", [])[:6]:
    if x.get("media_product_type") != "REELS": continue
    r = {}
    for k in METS:                                     # uma por vez: uma métrica inválida não derruba as outras
        d = get(f"{x['id']}/insights", metric=k)
        r[k] = d["data"][0]["values"][0]["value"] if "data" in d and d["data"] else d.get("erro", "vazio")
    print("REEL", x["timestamp"], x.get("permalink"), json.dumps(r, ensure_ascii=False), flush=True)
print("FIM-TESTE", flush=True)
