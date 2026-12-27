"""Creates synthetic local test data. Requires a dedicated unused local PostgreSQL database."""
import os,sys,concurrent.futures,psycopg,tempfile,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import commerce as c
from migrate import migrate
from main import password
from psycopg.conninfo import conninfo_to_dict,make_conninfo

url=os.environ["TEST_POSTGRES"]
assert conninfo_to_dict(url)["host"]=="127.0.0.1"
name="test_"+uuid.uuid4().hex
with psycopg.connect(url,autocommit=True) as server:
    server.execute("CREATE DATABASE "+name)
url=make_conninfo(url,dbname=name)
folder=Path(tempfile.mkdtemp())
c.DATABASE_URL=None
source=folder/"source.db"
c.DB=str(source)
c.init()
profile=c.Profile(city="Bengaluru",diet="veg",budget=1200)
verifier=password("synthetic password","test")
a=c.create(profile,"example@test.invalid",verifier)
b=c.create(profile)
c.principal.set(c.identify(a))
c.add_to_cart("D0001")
order=c.place_order(c.preview_order().confirmation_id)
cart=c.add_to_cart("D0001",quantity=2)
quote=c.preview_order()
print(migrate(source,folder/"backup.db",url))
try:migrate(source,folder/"second.db",url)
except psycopg.errors.DuplicateTable:pass
else:raise AssertionError("nonempty destination accepted")
c.DATABASE_URL=url
c.init()
assert c.identify(a)==1 and c.identify(b)==2 and c.identify(c.create(profile))==3
assert c.view_cart()==cart and c.track_order(order.order_id).cart==order.cart
with c.transaction() as db:assert c.user(db)["password"]==verifier
c.principal.set(2)
assert not c.view_cart().items
try:c.track_order(order.order_id)
except c.Rule:pass
else:raise AssertionError("cross-account access")
def spend(i):
    c.principal.set(1)
    try:return c.place_order(quote.confirmation_id).order_id
    except c.Rule:return None
with concurrent.futures.ThreadPoolExecutor(8) as pool:
    assert sum(bool(x) for x in pool.map(spend,range(20)))==1
c.init()
assert c.identify(a)==1
print("Verifier, ownership, cart, order, restart initialization, new IDs, duplicate import and 20 concurrent approvals passed")


if "--serve" in sys.argv:
    import uvicorn
    from main import app
    uvicorn.run(app,host="127.0.0.1",port=int(os.environ["PORT"]),log_level="warning")
