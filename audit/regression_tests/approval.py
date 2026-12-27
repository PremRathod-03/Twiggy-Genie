import httpx,secrets,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from evaluate import chat

for port in (18768,18775):
    base=f"http://127.0.0.1:{port}"
    with httpx.Client(base_url=base,timeout=45) as a,httpx.Client(base_url=base,timeout=45) as b:
        credentials=dict(email=secrets.token_hex()+"@example.org",password=secrets.token_urlsafe())
        a.post("/api/auth/signup",json=credentials).raise_for_status()
        b.post("/api/auth/login",json=credentials).raise_for_status()
        a.post("/api/cart/items",json=dict(dish_id="D0001")).raise_for_status()
        assert "preview_order" in chat(a,"preview")[1]
        answer,tools=chat(b,"yes")
        count=len(a.get("/api/orders").json())
        print(port,"expected zero, observed",count,tools,flush=True)
        if port==18775:assert not count and "place_order" not in tools
