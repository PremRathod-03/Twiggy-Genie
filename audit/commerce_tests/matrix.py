import asyncio,os,secrets,sys,tempfile,httpx
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
import commerce as c
from smoke import base,ClientSession,streamable_http_client
assert base.startswith("http://127.0.0.1:")
def check(name,actual,expected):
    print(name,actual,expected,flush=True)
    assert actual==expected
def fixtures():
    with tempfile.TemporaryDirectory() as d:
        c.DB=d+"/audit.db"
        c.init()
        for price in [1999,2000,2001]:
            c.principal.set(c.identify(c.create(c.Profile(city="Bengaluru",diet="veg",budget=3000))))
            with patch.dict(c.D["D0001"],price=price):
                c.add_to_cart("D0001")
                check("stage "+str(price),c.preview_order().stage,"READY" if price<=2000 else "REVIEW_ONLY")
        for prices in [(300,250),(400,150)]:
            c.principal.set(c.identify(c.create(c.Profile(city="Bengaluru",diet="veg",budget=500))))
            with patch.dict(c.D["D0001"],price=prices[0]),patch.dict(c.D["D0004"],price=prices[1]):
                c.add_to_cart("D0001")
                try:c.add_to_cart("D0004")
                except c.Rule as e:check("over cap",str(e),"BUDGET_EXCEEDED")
                check("rollback",c.view_cart().total,prices[0])
def rest():
    h=httpx.Client(base_url=base,timeout=20)
    def login(**kw):
        token=h.post('/api/eval/token',json=dict(city='Bengaluru',diet='veg',budget=3000)|kw).json()['token']
        h.headers['Authorization']='Bearer '+token
    login()
    def cart():return h.get('/api/cart').json()
    def edit(d,op='add',q=1,**kw):
        return h.post('/api/cart/items',json=dict(dish_id=d,operation=op,quantity=q,**kw))
    menu=h.get('/api/restaurants/R001/menu').json()
    rows=[x for x in menu['dishes'] if x['eligible']][:3]
    for i,row in enumerate(rows):
        check('restaurant line',len(edit(row['id']).json()['items']),i+1)
    snapshot=cart()
    check('sum',snapshot['total'],sum(x['price'] for x in rows))
    check('remaining',snapshot['remaining'],3000-snapshot['total'])
    check('eta',snapshot['eta_minutes'],max(x['eta_minutes'] for x in rows))
    for value in [0,-1,2.5,51,True]:
        check('invalid '+str(value),edit('D0001',q=value).is_error,True)
    for d,op,kw in [('D2114','add',{}),('D0002','replace',dict(replace_dish_id='D0001')),('D0002','switch',dict(expected_cart_version=snapshot['version'])),('D2114','switch',dict(expected_cart_version=0)),('D0001','clear',{}),('D9999','add',{})]:
        check(op+d,edit(d,op,**kw).is_error,True)
        check("unchanged",cart()==snapshot,True)
    for i in [2,3]:check("repeat",edit("D0001").json()["items"][0]["quantity"],i)
    check("set",edit("D0001","set",1).status_code,200)
    check("cheaper",edit("D0009","replace",replace_dish_id="D0001").json()["total"],snapshot['total']-115)
    check("more expensive",edit("D0001","replace",replace_dish_id="D0009").json()["total"],snapshot['total'])
    check("remove",len(edit("D0001","remove").json()["items"]),2)
    key=h.post('/api/orders/preview',json={}).json()['confirmation_id']
    check("switch",edit("D2114","switch",expected_cart_version=cart()['version']).json()['total'],272)
    check("old quote",h.post('/api/orders',json=dict(confirmation_id=key)).status_code,409)
    check("clear",edit("D2114","clear",expected_cart_version=cart()['version']).json()['total'],0)
    login(city="Hyderabad",budget=400)
    check("high blocked",edit("D0087",q=10).status_code,409)
    login()
    for text in ["order mysore masala dosa from Chaat Hub 1","add idli sambar","add medu vada"]:
        h.post("/api/chat",json=dict(text=text)).raise_for_status()
    check("chat triple",len(cart()["items"]),3)
    check("chat restaurant",{x["restaurant_id"] for x in cart()["items"]},{"R001"})
    h.close()
async def mcp():
    async with httpx.AsyncClient(base_url=base,timeout=30) as h:
        token=(await h.post('/api/eval/token',json=dict(city='Bengaluru',diet='veg',budget=3000))).json()['token']
        h.headers['Authorization']='Bearer '+token
        async with streamable_http_client(base+'/mcp',http_client=h) as (r,w,_),ClientSession(r,w) as s:
            await s.initialize()
            async def call(name,fail=False,**kw):
                res=await s.call_tool(name,kw)
                check(name+str(list(kw.keys())),res.isError,fail)
                return res.structuredContent
            await call("preview_order",True)
            await call("place_order",True,confirmation_id="invalid")
            await call("get_menu",True,restaurant_id="unknown")
            await call("search_restaurants",True,quantity=0)
            await call("add_to_cart",True,dish_id='D0002')
            for d in ["D0001","D0004","D0005"]:await call("add_to_cart",dish_id=d)
            check("REST parity",await call("view_cart")== (await h.get("/api/cart")).json(),True)
            await call("add_to_cart",True,dish_id="D2114")
            await call("add_to_cart",True,dish_id="D0001",quantity=50)
            await call("add_to_cart",True,dish_id="D0001",expected_cart_version=0)
            key=(await call("preview_order"))['confirmation_id']
            await call("add_to_cart",dish_id="D0005",operation="remove")
            await call("place_order",True,confirmation_id=key)
            key=(await call("preview_order"))['confirmation_id']
            oid=(await call("place_order",confirmation_id=key))["order_id"]
            await call("place_order",True,confirmation_id=key)
            await call("track_order",order_id=oid)
            await call("cancel_order",order_id=oid)
            check("repeat cancel",(await call("cancel_order",order_id=oid))["status"],"CANCELLED")
fixtures()
rest()
asyncio.run(mcp())
