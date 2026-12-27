"""Exercise an isolated local image with a new named volume, preserving generated data."""
from contextlib import closing
import httpx,subprocess,time,secrets
suffix=secrets.token_hex(5)
def docker(*args):
    return subprocess.check_output(["docker",*args],text=True).strip()
name="twiggy-verify-"+suffix
image="twiggy-engineering:local"
docker("run","-d","--name",name,"-p","127.0.0.1::8765","-v",name+":/store",image)
def connect():
    for i in range(50):
        try:
            port=docker("port",name,"8765").split(":")[-1]
            h=httpx.Client(base_url="http://127.0.0.1:"+port,trust_env=False,timeout=10)
            if h.get("/ready").is_success:return h
        except httpx.HTTPError:pass
        time.sleep(.5)
    raise RuntimeError("readiness failed")
try:
    with closing(connect()) as h:
        token=h.post("/api/eval/token",json=dict(city="Bengaluru",diet="veg")).raise_for_status().json()["token"]
        auth={"Authorization":"Bearer "+token}
        h.headers.update(auth)
        h.post("/api/cart/items",json={"dish_id":"D0001"}).raise_for_status()
        key=h.post("/api/orders/preview",json={}).raise_for_status().json()["confirmation_id"]
        receipt=h.post("/api/orders",json={"confirmation_id":key}).raise_for_status().json()
        cart=h.post("/api/cart/items",json={"dish_id":"D0001"}).raise_for_status().json()
    docker("restart",name)
    with closing(connect()) as h:
        h.headers.update(auth)
        assert h.get("/api/cart").raise_for_status().json()==cart
        assert h.get("/api/orders").raise_for_status().json()[0]["order_id"]==receipt["order_id"]
        print("Local restart preserved token, cart and receipt",name)
finally:
    docker("stop",name)
