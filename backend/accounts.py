"""Private accounts. Redis on Vercel; SQLite for local development."""
import hashlib, hmac, json, os, re, secrets, sqlite3, time
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from . import sharedstore

router = APIRouter(prefix="/api")
COOKIE = "coast_session"
SESSION_TTL = 12 * 3600
PREFIX = "coastia:accounts:v1:"
ROLES = ("user", "sig", "expert", "admin")
ITERATIONS = 600_000
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

def _local():
    path = os.getenv("COAST_ACCOUNTS_DB") or str(Path(__file__).resolve().parents[1]/".coast-accounts.sqlite3")
    conn = sqlite3.connect(path, timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL, expiry INTEGER)")
    return conn

def get(key):
    key=PREFIX+key
    if sharedstore.ENABLED:
        value=sharedstore.command("GET",key)
    else:
        with _local() as c:
            row=c.execute("SELECT v FROM kv WHERE k=? AND (expiry IS NULL OR expiry>?)",(key,int(time.time()))).fetchone()
            value=row[0] if row else None
    return json.loads(value) if value is not None else None

def put(key, value, ttl=None, nx=False):
    key=PREFIX+key
    value=json.dumps(value,ensure_ascii=False,separators=(",",":"))
    if sharedstore.ENABLED:
        args=["SET",key,value]
        if nx: args.append("NX")
        if ttl: args.extend(["EX",ttl])
        return sharedstore.command(*args)=="OK"
    with _local() as c:
        c.execute("DELETE FROM kv WHERE k=? AND expiry IS NOT NULL AND expiry<=?",(key,int(time.time())))
        query="INSERT OR IGNORE" if nx else "INSERT OR REPLACE"
        cur=c.execute(query+" INTO kv(k,v,expiry) VALUES(?,?,?)",(key,value,int(time.time())+ttl if ttl else None))
        return cur.rowcount==1

def replace_if_current(key, previous, updated):
    """Atomic update, prevents a concurrent password change undoing a role change."""
    key=PREFIX+key
    old=json.dumps(previous,ensure_ascii=False,separators=(",",":"))
    new=json.dumps(updated,ensure_ascii=False,separators=(",",":"))
    if sharedstore.ENABLED:
        return bool(sharedstore.command("EVAL","if redis.call('GET',KEYS[1])==ARGV[1] then redis.call('SET',KEYS[1],ARGV[2]); return 1 else return 0 end",1,key,old,new))
    with _local() as c:
        return c.execute("UPDATE kv SET v=? WHERE k=? AND v=?",(new,key,old)).rowcount==1

def delete(key):
    key=PREFIX+key
    if sharedstore.ENABLED: sharedstore.command("DEL",key)
    else:
        with _local() as c: c.execute("DELETE FROM kv WHERE k=?",(key,))

def list_users():
    prefix=PREFIX+"user:"
    if sharedstore.ENABLED:
        cursor="0"; keys=set()
        for _ in range(30):
            cursor,found=sharedstore.command("SCAN",cursor,"MATCH",prefix+"*","COUNT",100)
            keys.update(found)
            if str(cursor)=="0" or len(keys)>=200: break
        records=[get(key[len(PREFIX):]) for key in sorted(keys)[:200]]
        truncated=str(cursor)!="0" or len(keys)>200
    else:
        with _local() as c:
            rows=c.execute("SELECT v FROM kv WHERE k LIKE ? ORDER BY k LIMIT 201",(prefix+"%",)).fetchall()
        records=[json.loads(row[0]) for row in rows[:200]];truncated=len(rows)>200
    return {"users":[public(u) for u in records if u],"truncated":truncated}

def normalize(email):
    return email.strip().lower()

def uid(email):
    return hashlib.sha256(normalize(email).encode()).hexdigest()

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def password_hash(password):
    salt=secrets.token_hex(16)
    value=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),ITERATIONS).hex()
    return "pbkdf2_sha256$"+str(ITERATIONS)+"$"+salt+"$"+value

def verify(password, saved):
    try:
        alg,n,salt,expected=saved.split("$")
        if alg!="pbkdf2_sha256" or int(n)!=ITERATIONS:return False
        value=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),int(n)).hex()
        return hmac.compare_digest(value,expected)
    except (ValueError,TypeError,AttributeError): return False

DUMMY="pbkdf2_sha256$600000$"+("0"*32)+"$"+("0"*64)

def validate_email(email):
    email=normalize(email)
    if len(email)>254 or not EMAIL.fullmatch(email):raise HTTPException(422,"Adresse e-mail invalide.")
    return email

def validate_password(password):
    if not 12<=len(password)<=128:raise HTTPException(422,"Mot de passe : 12 à 128 caractères.")

def public(u):
    return {k:u[k] for k in ("id","email","name","role","active","created")}

def new_user(email,name,password,role="user"):
    return dict(id=uid(email),email=email,name=name,role=role,active=True,created=int(time.time()),password=password_hash(password),version=secrets.token_hex(16))

def user_from_request(request):
    token=request.cookies.get(COOKIE,"")
    if not 30<=len(token)<=100:return None
    session=get("session:"+digest(token))
    if not session:return None
    user=get("user:"+session["uid"])
    if not user or not user["active"] or not hmac.compare_digest(user["version"],session["version"]):return None
    return user

def require(request, roles=ROLES):
    user=getattr(request.state,"user",None)
    if not user:raise HTTPException(401,"Connectez-vous pour accéder à cet espace.")
    if user["role"] not in roles:raise HTTPException(403,"Votre profil ne permet pas cette action.")
    return user

def secure_cookie(request):
    return sharedstore.ENABLED or request.url.scheme=="https"

def issue_session(user,request,response):
    previous=request.cookies.get(COOKIE)
    if previous and 30<=len(previous)<=100:delete("session:"+digest(previous))
    token=secrets.token_urlsafe(32)
    put("session:"+digest(token),{"uid":user["id"],"version":user["version"]},ttl=SESSION_TTL)
    response.set_cookie(COOKIE,token,max_age=SESSION_TTL,httponly=True,secure=secure_cookie(request),samesite="strict",path="/")
    return public(user)

def throttle(key,limit,seconds):
    if sharedstore.ENABLED:return sharedstore.admit("auth:"+key,limit,seconds)
    key=PREFIX+"rate:"+key+":"+str(int(time.time())//seconds)
    with _local() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT v FROM kv WHERE k=?",(key,)).fetchone()
        n=int(row[0])+1 if row else 1
        c.execute("INSERT OR REPLACE INTO kv VALUES(?,?,?)",(key,str(n),int(time.time())+seconds))
        c.execute("DELETE FROM kv WHERE expiry IS NOT NULL AND expiry<=?",(int(time.time()),))
        return n<=limit

def limit_auth(email,kind):
    # Global limit caps password hashing work; per-address limit caps repeated guesses.
    if not throttle(kind+":all",120,600) or not throttle(kind+":"+uid(email),12,600):
        raise HTTPException(429,"Trop de tentatives. Réessayez dans quelques minutes.")

class Login(BaseModel):
    email: str=Field(max_length=254)
    password: str=Field(max_length=128)
class Register(Login):
    name: str=Field(min_length=2,max_length=80)
class UpdateUser(BaseModel):
    role: Literal["user","sig","expert","admin"]
    active: bool
class PasswordChange(BaseModel):
    current_password: str=Field(max_length=128)
    new_password: str=Field(max_length=128)

@router.get("/auth/me")
def me(request:Request):
    user=getattr(request.state,"user",None)
    return {"user":public(user) if user else None}

@router.post("/auth/register",status_code=201)
def register(body:Register,request:Request,response:Response):
    email=validate_email(body.email);validate_password(body.password)
    name=body.name.strip()
    if len(name)<2:raise HTTPException(422,"Nom trop court.")
    limit_auth(email,"register")
    if email==normalize(os.getenv("COAST_ADMIN_EMAIL","")):
        raise HTTPException(409,"Cette adresse ne peut pas être inscrite.")
    if get("user:"+uid(email)):raise HTTPException(409,"Inscription impossible pour cette adresse.")
    user=new_user(email,name,body.password)
    if not put("user:"+user["id"],user,nx=True):raise HTTPException(409,"Inscription impossible pour cette adresse.")
    return {"user":issue_session(user,request,response)}

@router.post("/auth/login")
def login(body:Login,request:Request,response:Response):
    email=validate_email(body.email);limit_auth(email,"login")
    key="user:"+uid(email);user=get(key)
    # First administrator is provisioned once on successful login using server-only credentials.
    admin_email=normalize(os.getenv("COAST_ADMIN_EMAIL",""))
    admin_password=os.getenv("COAST_ADMIN_PASSWORD","")
    if not user and email==admin_email and 12<=len(admin_password)<=128:
        if hmac.compare_digest(body.password.encode(),admin_password.encode()):
            candidate=new_user(email,os.getenv("COAST_ADMIN_NAME","Administrateur COAST-IA"),body.password,"admin")
            put(key,candidate,nx=True)
            user=get(key)
    valid=verify(body.password,user["password"] if user else DUMMY)
    if not user or not valid or not user["active"]:raise HTTPException(401,"Adresse ou mot de passe incorrect.")
    return {"user":issue_session(user,request,response)}

@router.post("/auth/logout")
def logout(request:Request,response:Response):
    token=request.cookies.get(COOKIE,"")
    if 30<=len(token)<=100:delete("session:"+digest(token))
    response.delete_cookie(COOKIE,path="/",httponly=True,secure=secure_cookie(request),samesite="strict")
    return {"ok":True}

@router.post("/auth/password")
def change_password(body:PasswordChange,request:Request,response:Response):
    user=require(request);limit_auth(user["email"],"password")
    validate_password(body.new_password)
    if not verify(body.current_password,user["password"]):raise HTTPException(403,"Mot de passe actuel incorrect.")
    updated=user|{"password":password_hash(body.new_password),"version":secrets.token_hex(16)}
    if not replace_if_current("user:"+user["id"],user,updated):raise HTTPException(409,"Le compte a changé. Reconnectez-vous.")
    return {"user":issue_session(updated,request,response)}

@router.get("/admin/users")
def users(request:Request):
    require(request,("admin",))
    return list_users()

@router.post("/admin/users/{ident}")
def update_user(ident:str,body:UpdateUser,request:Request):
    actor=require(request,("admin",))
    if not re.fullmatch("[0-9a-f]{64}",ident):raise HTTPException(404,"Compte introuvable.")
    target=get("user:"+ident)
    if not target:raise HTTPException(404,"Compte introuvable.")
    if actor["id"]==ident or target["email"]==normalize(os.getenv("COAST_ADMIN_EMAIL","")):
        raise HTTPException(403,"Impossible de modifier son propre rôle ou le compte administrateur initial.")
    updated=target|{"role":body.role,"active":body.active,"version":secrets.token_hex(16)}
    if not replace_if_current("user:"+ident,target,updated):raise HTTPException(409,"Le compte a changé. Actualisez la liste.")
    return {"user":public(updated)}
