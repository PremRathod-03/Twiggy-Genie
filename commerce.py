"""Synchronous commerce transactions shared by HTTP and MCP."""
import psycopg
import hashlib, json, math, os, secrets, sqlite3, time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

DB = os.getenv("DB", "twiggy.db")
principal = ContextVar("principal")
PINS = dict(Bengaluru=(12.9716,77.5946), Mumbai=(19.076,72.8777),
            Delhi=(28.6139,77.209), Hyderabad=(17.385,78.4867),
            Chennai=(13.0827,80.2707), Pune=(18.5204,73.8567))
Diet = Literal["veg","jain","eggetarian","nonveg"]
KINDS = dict(veg={"veg"}, jain={"veg"}, eggetarian={"veg","egg"},
             nonveg={"veg","egg","nonveg"})
ALIASES = {"peanuts":"peanut","groundnut":"peanut","moongfali":"peanut",
           "moongphali":"peanut","milk":"dairy","tree nuts":"tree_nut","tree nut":"tree_nut","eggs":"egg"}
ALL = {"peanut","dairy","gluten","soy","shellfish","tree_nut","egg"}

def catalogue(name):
    rows = json.loads(Path(f"data/{name}.json").read_text())
    return {r["id"]:{k:v for k,v in r.items() if k!="description"} for r in rows}

R,D = catalogue("restaurants"),catalogue("dishes")
assert len(R)==120 and len(D)==3000 and all(d["restaurant_id"] in R for d in D.values())

class Rule(ValueError): pass

def require(ok, reason):
    if not ok:
        raise Rule(reason)

def normalize(values):
    result=set()
    for v in values:
        v=v.lower().strip()
        if v=="nuts":
            result.update(["tree_nut","peanut"])
        else:
            result.add(ALIASES.get(v,v))
    require(result<=ALL,"UNKNOWN_ALLERGEN")
    return sorted(result)

class Limits(BaseModel):
    model_config=ConfigDict(extra="forbid")
    exclude_allergens:list[str]=[]
    diet:Diet|None=None
    max_total:int|None=Field(None,ge=0)
    max_eta_minutes:int|None=Field(None,ge=0)

class Profile(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:str=Field("Guest",min_length=1,max_length=80)
    city:str
    address:str=Field("City centre",min_length=1,max_length=250)
    @field_validator("name","address",mode="before")
    @classmethod
    def trim(cls,v):
        return v.strip() if isinstance(v,str) else v
    lat:float|None=Field(None,ge=-90,le=90)
    lng:float|None=Field(None,ge=-180,le=180)
    budget:StrictInt=Field(500,gt=0,le=1000000)
    diet:Diet
    allergens:list[str]=[]
    @field_validator("city")
    @classmethod
    def city_ok(cls,v):
        v=v.strip().title()
        require(v in PINS,"UNKNOWN_CITY")
        return v
    @field_validator("allergens")
    @classmethod
    def allergens_ok(cls,v):
        return normalize(v)

DATABASE_URL=os.getenv("DATABASE_URL")
SCHEMA="""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,
          password TEXT,profile TEXT NOT NULL,cart TEXT DEFAULT '{}',
          version INTEGER DEFAULT 0,limits TEXT DEFAULT '{}',pending TEXT);
        CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY,uid INTEGER REFERENCES users,expires REAL);
        CREATE TABLE IF NOT EXISTS quotes(hash TEXT PRIMARY KEY,uid INTEGER REFERENCES users,
          snapshot TEXT,stage TEXT,expires REAL);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,uid INTEGER REFERENCES users,
          quote TEXT UNIQUE,snapshot TEXT,created REAL,cancelled REAL);
        CREATE INDEX IF NOT EXISTS token_expiry ON tokens(expires);
        CREATE INDEX IF NOT EXISTS quote_expiry ON quotes(expires);
        CREATE INDEX IF NOT EXISTS history ON orders(uid,created);
        """

class Record(dict):
    def __getitem__(self,key):
        if isinstance(key,int):return tuple(self.values())[key]
        return super().__getitem__(key)

def record_factory(cursor):
    columns=[x.name for x in cursor.description or ()]
    return lambda values:Record(zip(columns,values))

class Postgres:
    def __init__(self,connection):
        self.connection=connection
    def execute(self,query,params=()):
        # All queries are internal static SQL. Bind values through the driver.
        return self.connection.execute(query.replace("?","%s"),params)

@contextmanager
def transaction():
    if DATABASE_URL:
        with psycopg.connect(DATABASE_URL,row_factory=record_factory,connect_timeout=8,prepare_threshold=None) as pg:
            # Match SQLite BEGIN IMMEDIATE for this single-worker simulator.
            pg.execute("SET LOCAL lock_timeout='10s'")
            pg.execute("SELECT pg_advisory_xact_lock(701926)")
            yield Postgres(pg)
        return
    db=sqlite3.connect(DB,timeout=10)
    db.row_factory=sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()

def init():
    with transaction() as db:
        if DATABASE_URL:
            require(db.execute("SELECT version FROM twiggy_migration").fetchone()[0]==1,"MIGRATION_REQUIRED")
        else:
            db.executescript(SCHEMA)

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def mint(db,uid):
    db.execute("DELETE FROM tokens WHERE expires<=?",(time.time(),))
    db.execute("DELETE FROM quotes WHERE expires<=?",(time.time(),))
    raw=secrets.token_urlsafe(32)
    db.execute("INSERT INTO tokens VALUES(?,?,?)",(digest(raw),uid,time.time()+86400))
    return raw

def create(profile,email=None,password=None):
    with transaction() as db:
        uid=db.execute("INSERT INTO users(profile,email,password) VALUES(?,?,?) RETURNING id",
                       (profile.model_dump_json(),email,password)).fetchone()[0]
        return mint(db,uid)

def identify(token):
    with transaction() as db:
        row=db.execute("SELECT uid FROM tokens WHERE hash=? AND expires>?",(digest(token),time.time())).fetchone()
        return row[0] if row else None

def user(db):
    u=dict(db.execute("SELECT * FROM users WHERE id=?",(principal.get(),)).fetchone())
    for k in ("profile","cart","limits"):
        u[k]=json.loads(u[k])
    return u

def invalidate(db):
    db.execute("DELETE FROM quotes WHERE uid=?",(principal.get(),))
    db.execute("UPDATE users SET pending=NULL WHERE id=?",(principal.get(),))

def eta(p,r,d):
    lat,lng=PINS[p["city"]]
    a,b,c,e=map(math.radians,(lat if p["lat"] is None else p["lat"],
                              lng if p["lng"] is None else p["lng"],r["lat"],r["lng"]))
    h=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((e-b)/2)**2
    return d["prep_minutes"]+math.ceil(12742*math.asin(math.sqrt(min(h,1)))*3)

def compatible(d,diet,allergens):
    if d["veg_type"] not in KINDS[diet] or (diet=="jain" and not d["jain_friendly"]):
        return "DIET_CONFLICT"
    if set(allergens).intersection(d["allergens"]) or ("egg" in allergens and d["veg_type"]=="egg"):
        return "ALLERGEN_CONFLICT"

def merge(old,extra):
    limits=dict(old)
    for k,v in extra.items():
        if v is None: continue
        if k=="diet":
            limits[k]=min(v,limits.get(k,"nonveg"),key=["jain","veg","eggetarian","nonveg"].index)
        elif k=="exclude_allergens":
            limits[k]=normalize(limits.get(k,[])+v)
        else:
            limits[k]=min(v,limits.get(k,v))
    return limits

def line(p,d,limits):
    r=R[d["restaurant_id"]]
    minutes=eta(p,r,d)
    reason=("RESTAURANT_CLOSED" if not r["is_open"] else
            "OUTSIDE_CITY" if p["city"]!=r["city"] else
            compatible(d,p["diet"],p["allergens"]) or
            compatible(d,limits.get("diet","nonveg"),limits.get("exclude_allergens",[])) or
            ("ETA_EXCEEDED" if minutes>limits.get("max_eta_minutes",99999) else None))
    return dict(d,dish_id=d["id"],restaurant=r["name"],eta_minutes=minutes,
                eligible=not reason,reason=reason)

def cap(u):
    return min(u["profile"]["budget"],u["limits"].get("max_total",10**9))

def view(u):
    items=[]
    for key,q in u["cart"].items():
        x=line(u["profile"],D[key],u["limits"])
        require(x["eligible"],x["reason"])
        require(not items or items[0]["restaurant_id"]==x["restaurant_id"],"MIXED_RESTAURANT_CART")
        items.append(dict(x,quantity=q,line_total=x["price"]*q))
    total=sum(x["line_total"] for x in items)
    require(total<=cap(u),"BUDGET_EXCEEDED")
    return dict(items=items,total=total,budget=cap(u),remaining=cap(u)-total,
                eta_minutes=max((x["eta_minutes"] for x in items),default=0),
                version=u["version"],address=u["profile"]["address"],city=u["profile"]["city"])

class Cart(BaseModel):
    items:list[dict]
    total:int
    budget:int
    remaining:int
    eta_minutes:int
    version:int
    address:str
    city:str

class Preview(Cart):
    confirmation_id:str
    stage:Literal["REVIEW_ONLY","READY"]
    expires_at:float

class Menu(BaseModel):
    restaurant:dict
    dishes:list[dict]

class Results(BaseModel):
    restaurants:list[dict]
    matches:list[dict]

def get_menu(restaurant_id:str,eligible_only:bool=False)->Menu:
    """Read menu with eligibility flags for the current profile."""
    require(restaurant_id in R,"RESTAURANT_NOT_FOUND")
    with transaction() as db: u=user(db)
    rows=[line(u["profile"],d,u["limits"]) for d in D.values() if d["restaurant_id"]==restaurant_id]
    return Menu(restaurant=R[restaurant_id],dishes=[x for x in rows if x["eligible"] or not eligible_only])

def search_restaurants(query:str="",city:str="",cuisine:str="",veg_only:bool=False,
                       diet:Diet|None=None,exclude_allergens:list[str]|None=None,
                       max_price:int|None=None,max_total:int|None=None,min_rating:float=0,
                       max_eta_minutes:int|None=None,min_spice:int=0,max_spice:int=5,
                       quantity:StrictInt=1,limit:int=20,restaurant_id:str="")->Results:
    """Find eligible local dishes sorted by ETA, rating and price. Prices are INR."""
    require(1<=quantity<=50,"INVALID_QUANTITY")
    with transaction() as db: u=user(db)
    p=u["profile"]
    limits=merge(u["limits"],dict(diet=diet,exclude_allergens=exclude_allergens or [],
                                 max_total=max_total,max_eta_minutes=max_eta_minutes))
    u["limits"]=limits
    matches=[]
    for d in D.values():
        r=R[d["restaurant_id"]]
        if r["city"]!=p["city"] or (city and city.title()!=p["city"]): continue
        if restaurant_id and r["id"]!=restaurant_id: continue
        if cuisine and cuisine.lower() not in r["cuisine"].lower(): continue
        if query and not all(w in (d["name"]+" "+r["name"]+" "+r["cuisine"]).lower() for w in query.lower().split()): continue
        if veg_only and d["veg_type"]!="veg": continue
        if max_price is not None and d["price"]>max_price: continue
        if d["price"]*quantity>cap(u) or r["rating"]<min_rating or not min_spice<=d["spice_level"]<=max_spice: continue
        x=line(p,d,limits)
        if x["eligible"]: matches.append(x)
    matches.sort(key=lambda x:(x["eta_minutes"],-x["rating"],x["price"],x["id"]))
    matches=matches[:max(1,min(500,limit))]
    return Results(matches=matches,restaurants=[dict(R[k],restaurant_id=k) for k in dict.fromkeys(x["restaurant_id"] for x in matches)])

def view_cart()->Cart:
    """Read the current user's basket."""
    with transaction() as db: return Cart(**view(user(db)))

def add_to_cart(dish_id:str,quantity:StrictInt=1,operation:Literal["add","set","replace","remove","switch","clear","pair"]="add",
                replace_dish_id:str="",expected_cart_version:int|None=None,constraints:Limits|None=None)->Cart:
    """Add, set, remove or atomically replace a line. A replacement specifies the old replace_dish_id."""
    require(dish_id in D,"DISH_NOT_FOUND")
    require(type(quantity)==int and 1<=quantity<=50,"INVALID_QUANTITY")
    with transaction() as db:
        u=user(db)
        require(expected_cart_version in (None,u["version"]),"STALE_CART")
        cart=u["cart"]
        if operation in ("switch","clear","pair"):
            require(expected_cart_version is not None,"STALE_CART")
        if operation in ("switch","clear"):
            cart.clear()
            u["limits"]={}
        if operation=="pair":
            require(replace_dish_id in D and dish_id!=replace_dish_id,"DISH_NOT_FOUND")
        if operation=="replace":
            require(replace_dish_id in cart,"LINE_NOT_FOUND")
            del cart[replace_dish_id]
        if operation=="clear":
            pass
        elif operation=="remove":
            require(dish_id in cart,"LINE_NOT_FOUND")
            del cart[dish_id]
        else:
            cart[dish_id]=(0 if operation=="set" else cart.get(dish_id,0))+quantity
            require(cart[dish_id]<=50,"INVALID_QUANTITY")
        if operation=="pair":
            cart[replace_dish_id]=cart.get(replace_dish_id,0)+quantity
            require(cart[replace_dish_id]<=50,"INVALID_QUANTITY")
        u["limits"]=merge(u["limits"],constraints.model_dump() if constraints else {}) if cart else {}
        u["version"]+=1
        result=Cart(**view(u))
        invalidate(db)
        db.execute("UPDATE users SET cart=?,version=?,limits=? WHERE id=?",
                   (json.dumps(cart),u["version"],json.dumps(u["limits"]),u["id"]))
        return result

def quote(db,u,raw,snapshot):
    q=db.execute("SELECT * FROM quotes WHERE uid=? AND hash=?",(u["id"],digest(raw))).fetchone()
    require(q,"INVALID_CONFIRMATION")
    require(time.time()<q["expires"],"EXPIRED_CONFIRMATION")
    require(json.loads(q["snapshot"])==snapshot,"STALE_CART")
    return q

def preview_order(prior_confirmation_id:str|None=None)->Preview:
    """Preview. Above ₹2000 ask once, call again with prior_confirmation_id and ask again before placing."""
    with transaction() as db:
        u=user(db)
        snapshot=view(u)
        require(snapshot["items"],"EMPTY_CART")
        if prior_confirmation_id:
            require(quote(db,u,prior_confirmation_id,snapshot)["stage"]=="REVIEW_ONLY","INVALID_STAGE")
        stage="REVIEW_ONLY" if snapshot["total"]>2000 and not prior_confirmation_id else "READY"
        invalidate(db)
        raw=secrets.token_urlsafe()
        expires=time.time()+300
        db.execute("INSERT INTO quotes VALUES(?,?,?,?,?)",
                   (digest(raw),u["id"],json.dumps(snapshot),stage,expires))
        return Preview(**snapshot,confirmation_id=raw,expires_at=expires,stage=stage)

class Order(BaseModel):
    order_id:str
    status:str
    total:int
    placed_at:float
    events:list[dict]
    cart:Cart

STEPS=[(0,"PLACED"),(10,"ACCEPTED"),(25,"PREPARING"),(50,"OUT_FOR_DELIVERY"),(80,"DELIVERED")]

def order(db,key):
    row=db.execute("SELECT * FROM orders WHERE uid=? AND id=?",(principal.get(),key)).fetchone()
    require(row,"ORDER_NOT_FOUND")
    start=row["created"]
    end=row["cancelled"] or time.time()
    events=[dict(status=s,at=start+t) for t,s in STEPS if start+t<=end]
    if row["cancelled"]: events.append(dict(status="CANCELLED",at=end))
    cart=json.loads(row["snapshot"])
    return Order(order_id=key,status=events[-1]["status"],placed_at=start,events=events,total=cart["total"],cart=cart)

def place_order(confirmation_id:str)->Order:
    """Spend a single READY confirmation only after explicit approval."""
    with transaction() as db:
        u=user(db)
        snapshot=view(u)
        q=quote(db,u,confirmation_id,snapshot)
        require(q["stage"]=="READY","HIGH_VALUE_CONFIRMATION_REQUIRED")
        key=secrets.token_hex(10)
        db.execute("INSERT INTO orders VALUES(?,?,?,?,?,NULL)",(key,u["id"],q["hash"],q["snapshot"],time.time()))
        invalidate(db)
        db.execute("UPDATE users SET cart='{}',limits='{}',version=version+1 WHERE id=?",(u["id"],))
        return order(db,key)

def track_order(order_id:str)->Order:
    """Read simulated delivery timeline."""
    with transaction() as db: return order(db,order_id)

def cancel_order(order_id:str)->Order:
    """Cancel before preparation starts."""
    with transaction() as db:
        current=order(db,order_id)
        if current.status=="CANCELLED": return current
        require(current.status in ("PLACED","ACCEPTED"),"CANCELLATION_NOT_ALLOWED")
        db.execute("UPDATE orders SET cancelled=? WHERE id=?",(time.time(),order_id))
        return order(db,order_id)
