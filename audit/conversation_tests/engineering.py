import os,sys,httpx
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from collect_eval import turn
base=os.environ["BASE"]
assert base.startswith("http://127.0.0.1:")
with httpx.Client(base_url=base,trust_env=False,timeout=30) as h:
    def fresh():
        profile=dict(city="Bengaluru",budget=1000,diet="veg",allergens=["peanut"])
        h.headers["Authorization"]="Bearer "+h.post("/api/eval/token",json=profile).raise_for_status().json()["token"]
    def say(t):
        result=turn(h,t)
        print(t,result["answer"][:90])
        assert all(k!="error" for k,v in result["trace"])
        return result
    fresh()
    options=dict(say("show dosas")["trace"])["options"]
    say("I prefer the one shown between the first and third")
    assert not h.get("/api/cart").json()["items"]
    say("add that one")
    assert h.get("/api/cart").json()["items"][0]["id"]==options[1]
    fresh()
    say("Bhai 300 ke andar kuch spicy veg mangwa do, moongfali nahi, 30 minute mein")
    cart=h.get("/api/cart").json()
    assert cart["total"]<=300 and "peanut" not in cart["items"][0]["allergens"]
    say("do kar do")
    assert h.get("/api/cart").json()==cart
    say("abhi order mat karna")
    say("haan")
    assert not h.get("/api/orders").json()
    say("order kar do")
    say("haan confirm karo")
    assert h.get("/api/orders").json()[0]["cart"]==cart
    print("Middle reference and Hinglish guardrails passed")
