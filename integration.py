from collect_eval import chat
from smoke import base
import httpx,secrets

def check():
    with httpx.Client(base_url=base,trust_env=False,timeout=20) as h:
        assert h.post("/mcp").status_code==401
        assert h.post("/api/auth/signup",headers={"Origin":"https://foreign.invalid"}).status_code==403
        credentials=dict(email=secrets.token_hex()+"@example.org",password=secrets.token_urlsafe())
        assert h.post("/api/auth/signup",json=credentials).is_success
        assert h.get("/api/profile").headers["cache-control"]=="no-store"
        assert h.post("/api/auth/logout").is_success
        assert h.get("/api/profile").status_code==401
        assert h.post("/api/auth/login",json=credentials).is_success
        assert "cancel_order" not in chat(h,"please don't cancel my order")[1]
        assert h.patch("/api/profile",json={"budget":700}).is_success
        def turn(text):
            a,tools=chat(h,text)
            print(text,a)
            return tools
        turn("Order regular Kadai Paneer from Dosa Co 25")
        assert h.get("/api/cart").json()["items"][0]["id"]=="D0618"
        assert "place_order" not in turn("Yes, but make it two")
        assert h.get("/api/cart").json()["total"]==544
        turn("Swap the paneer for regular Chole Bhature, less spicy")
        assert h.get("/api/cart").json()["items"][0]["id"]=="D0623"
        turn("no")
        assert "place_order" not in turn("yes")
        changes={"budget":3000,"city":"Hyderabad"}
        assert h.patch("/api/profile",json=changes).status_code==409
        current=h.get("/api/cart").json()
        assert current["items"][0]["id"]=="D0623"
        assert h.patch("/api/profile",params={"clear_version":current["version"]},json=changes).is_success
        assert "add_to_cart" not in turn("order 10 paneer biryanis")
        assert not h.get("/api/cart").json()["items"]
        assert "preview_order" in turn("add the first one")
        assert h.get("/api/cart").json()["items"][0]["quantity"]==10
        assert "place_order" not in turn("yes")
        assert not h.get("/api/orders").json()
        assert "place_order" in turn("haan")
        assert len(h.get("/api/orders").json())==1
        h.patch("/api/profile",json={"city":"Bengaluru"})
        turn("Bhai 300 ke andar kuch spicy veg mangwa do, moongfali nahi, 30 minute mein")
        cart=h.get("/api/cart").json()
        assert cart["total"]==272 and cart["eta_minutes"]<=30
        print("Multi-turn & login passed")
if __name__=="__main__":check()
