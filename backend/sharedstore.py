"""Durable, expiring shared state for stateless Vercel instances (Upstash REST).
No secret is sent to the browser. The local server keeps its original workflow.
"""
import os, json, gzip, base64, time, uuid
from urllib.request import Request, urlopen

ENABLED = os.environ.get("VERCEL") == "1" or os.environ.get("COAST_VERCEL") == "1"
PREFIX = "coastia:v1:"
TTL = 3600

def _settings():
    url = os.getenv("UPSTASH_REDIS_REST_URL") or os.getenv("KV_REST_API_URL")
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN") or os.getenv("KV_REST_API_TOKEN")
    if not url or not token:
        raise RuntimeError("Stockage temporaire Redis à configurer sur Vercel.")
    if not url.startswith("https://"):
        raise RuntimeError("URL Redis HTTPS requise.")
    return url.rstrip("/"), token

def command(*args):
    url, token = _settings()
    req = Request(url, json.dumps(args, separators=(",", ":")).encode(),
                  {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urlopen(req, timeout=15) as resp:
        data = json.load(resp)
    if data.get("error"):
        raise RuntimeError("Erreur du stockage partagé.")
    return data.get("result")

def ready():
    try:
        return command("PING") == "PONG"
    except Exception:
        return False

def save(key, value, ttl=TTL):
    payload = base64.b64encode(gzip.compress(json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode())).decode()
    command("SET", PREFIX + key, payload, "EX", ttl)

def load(key):
    raw = command("GET", PREFIX + key)
    return None if raw is None else json.loads(gzip.decompress(base64.b64decode(raw)))

def acquire():
    token = uuid.uuid4().hex
    return token if command("SET", PREFIX+"lock", token, "NX", "EX", 330) == "OK" else None

def release(token):
    command("EVAL", "if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('DEL',KEYS[1]) else return 0 end", 1,PREFIX+"lock",token)

def admit(bucket,limit,seconds):
    now=int(time.time())
    key=PREFIX+"rate:"+bucket+":"+str(now//seconds)
    return int(command("EVAL","local v=redis.call('INCR',KEYS[1]); if v==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return v",1,key,seconds+5))<=limit
