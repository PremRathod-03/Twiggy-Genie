import asyncio, json, os, sqlite3, hmac, hashlib, secrets
from contextlib import asynccontextmanager
from collections import OrderedDict
from time import monotonic
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field, field_validator
import commerce as c

origin=os.getenv("PUBLIC_ORIGIN","").rstrip("/")
if not origin and os.getenv("RENDER_EXTERNAL_URL"):
    origin=os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
allowed=["http://localhost:*","http://127.0.0.1:*"]+([origin] if origin else [])
sdk=FastMCP("Twiggy",stateless_http=True,json_response=True,streamable_http_path="/mcp",
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
            allowed_hosts=["localhost:*","127.0.0.1:*"]+([origin.split("//")[-1]] if origin else []),
            allowed_origins=allowed))
for fn in (c.search_restaurants,c.get_menu,c.view_cart,c.add_to_cart,c.preview_order,c.place_order,c.track_order,c.cancel_order):
    sdk.add_tool(fn)
transport=sdk.streamable_http_app()

@asynccontextmanager
async def lifespan(app):
    c.init()
    async with sdk.session_manager.run(): yield

app=FastAPI(lifespan=lifespan)

# Single-worker public deployment. Use only the server-resolved peer address.
buckets=OrderedDict()
limits={"/api/auth/signup":10,"/api/auth/login":20,"/api/eval/token":120,
        "/api/tokens":10,"/api/chat":60}

def throttled(path,identity):
    now=monotonic()
    key=(path,identity)
    start,count=buckets.pop(key,(now,0))
    if now-start>=60:
        start,count=now,0
    buckets[key]=(start,count+1)
    if len(buckets)>10000:
        buckets.popitem(last=False)
    return count>=limits[path]

@app.middleware("http")
async def auth(request:Request,next_call):
    path=request.url.path
    if path.startswith("/api/") or path.startswith("/mcp"):
        src=request.headers.get("origin")
        if src and src not in {origin,str(request.base_url).rstrip("/")}:
            return JSONResponse({"error":"ORIGIN"},403)
        if path not in ("/api/auth/signup","/api/auth/login","/api/eval/token"):
            header=request.headers.get("authorization","")
            raw=header[7:] if header.lower().startswith("bearer ") else ("" if path.startswith("/mcp") else request.cookies.get("session",""))
            uid=c.identify(raw) if raw else None
            if not uid: return JSONResponse({"error":"UNAUTHORIZED"},401,headers={"WWW-Authenticate":"Bearer"})
            c.principal.set(uid)
            request.state.token=raw
        if origin and request.method=="POST" and path in limits:
            identity=c.principal.get() if path in ("/api/chat","/api/tokens") else request.client.host
            if throttled(path,identity):
                return JSONResponse({"error":"RATE_LIMIT"},429,headers={"Retry-After":"60"})
    response=await next_call(request)
    if path.startswith("/api/") or path.startswith("/mcp"):
        response.headers["Cache-Control"]="no-store"
    return response

@app.exception_handler(c.Rule)
async def error(request,exc):
    return JSONResponse({"error":str(exc)},409)

@app.get("/health")
@app.get("/ready")
def health():
    with c.transaction() as db: db.execute("SELECT id FROM users LIMIT 1")
    return {"restaurants":len(c.R),"dishes":len(c.D)}

@app.post("/api/eval/token")
def fresh(p:c.Profile):
    return {"token":c.create(p)}

class Account(BaseModel):
    email:str=Field(min_length=4,max_length=180)
    @field_validator("email")
    @classmethod
    def valid_email(cls,value):
        import re
        value=value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+",value):
            raise ValueError("Enter a valid email")
        return value
    password:str=Field(min_length=10,max_length=200)
    profile:c.Profile|None=None

def password(value,salt):
    return salt+":"+hashlib.scrypt(value.encode(),salt=salt.encode(),n=2**15,r=8,p=3,maxmem=67108864).hex()

def cookie(response,token):
    response.set_cookie("session",token,httponly=True,samesite="strict",secure=origin.startswith("https"),max_age=86400)
    return {"ok":True}

@app.post("/api/auth/signup")
def signup(a:Account,response:Response):
    try:
        return cookie(response,c.create(a.profile or c.Profile(city="Bengaluru",diet="veg"),
            a.email.strip().lower(),password(a.password,secrets.token_hex(16))))
    except (sqlite3.IntegrityError,c.psycopg.errors.UniqueViolation): raise HTTPException(409,"Account already registered")

@app.post("/api/auth/login")
def login(a:Account,response:Response):
    with c.transaction() as db:
        row=db.execute("SELECT * FROM users WHERE email=?",(a.email.strip().lower(),)).fetchone()
    if not row or not hmac.compare_digest(password(a.password,row["password"].split(":")[0]),row["password"]):
        raise HTTPException(401,"Invalid login")
    with c.transaction() as db: return cookie(response,c.mint(db,row["id"]))

@app.post("/api/auth/logout")
def logout(request:Request,response:Response):
    with c.transaction() as db: db.execute("DELETE FROM tokens WHERE hash=?",(c.digest(request.state.token),))
    response.delete_cookie("session")
    return {"ok":True}

@app.post("/api/tokens")
def token():
    with c.transaction() as db: return {"token":c.mint(db,c.principal.get())}

@app.delete("/api/tokens")
def revoke(request:Request):
    with c.transaction() as db:
        db.execute("DELETE FROM tokens WHERE uid=? AND hash!=?",(c.principal.get(),c.digest(request.state.token)))
    return {"ok":True}

@app.get("/api/profile")
def profile():
    with c.transaction() as db:
        u=c.user(db)
        return dict(u["profile"],email=u["email"])

@app.patch("/api/profile")
def update(changes:dict,clear_version:int|None=None):
    with c.transaction() as db:
        u=c.user(db)
        changes.pop("email",None)
        if changes.get("city",u["profile"]["city"])!=u["profile"]["city"]:
            changes.setdefault("lat",None)
            changes.setdefault("lng",None)
        try: p=c.Profile(**(u["profile"]|changes))
        except ValueError: raise HTTPException(422,"Check profile fields")
        if p.model_dump()==u["profile"]: return p
        u["profile"]=p.model_dump()
        try:
            c.view(u)
        except c.Rule:
            c.require(clear_version is not None,"PROFILE_CONFLICT")
            c.require(clear_version==u["version"],"STALE_CART")
            u["cart"]={}
            u["limits"]={}
        c.invalidate(db)
        db.execute("UPDATE users SET profile=?,cart=?,limits=?,version=version+1 WHERE id=?",
                   (p.model_dump_json(),json.dumps(u["cart"]),json.dumps(u["limits"]),u["id"]))
        return p

@app.get("/api/orders")
def history():
    with c.transaction() as db:
        return [c.order(db,r[0]) for r in db.execute("SELECT id FROM orders WHERE uid=? ORDER BY created DESC LIMIT 30",(c.principal.get(),))]

@app.get("/api/orders/{order_id}/events")
async def events(order_id:str,request:Request):
    c.track_order(order_id)
    async def stream():
        last=None
        while c.identify(request.state.token)==c.principal.get():
            o=c.track_order(order_id)
            if o.status!=last:
                yield f"data: {o.model_dump_json()}\n\n"
                last=o.status
            if last in ("CANCELLED","DELIVERED"): break
            await asyncio.sleep(1)
    return StreamingResponse(stream(),media_type="text/event-stream")

app.get("/api/restaurants")(c.search_restaurants)
app.get("/api/restaurants/{restaurant_id}/menu")(c.get_menu)
app.get("/api/cart")(c.view_cart)
app.get("/api/orders/{order_id}")(c.track_order)
app.post("/api/orders/{order_id}/cancel")(c.cancel_order)

class Edit(BaseModel):
    dish_id:str
    quantity:c.StrictInt=1
    operation:c.Literal["add","set","replace","remove","switch","clear"]="add"
    replace_dish_id:str=""
    expected_cart_version:int|None=None

@app.post("/api/cart/items")
def edit(e:Edit):
    return c.add_to_cart(**e.model_dump())

@app.post("/api/orders/preview")
def preview(data:dict={}):
    return c.preview_order(data.get("prior_confirmation_id"))

class Approval(BaseModel):
    confirmation_id:str

@app.post("/api/orders")
def place(a:Approval):
    return c.place_order(a.confirmation_id)

from genie import router
app.include_router(router)
app.router.routes.extend(transport.routes)
app.mount("/",StaticFiles(directory="web",html=True))
