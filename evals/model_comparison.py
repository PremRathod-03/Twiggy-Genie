"""Paired synthetic discovery turns. Run against two private test servers."""
import httpx,json,sys,time,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from collect_eval import turn

def run(base):
    assert base.startswith("http://127.0.0.1:")
    rows=[]
    with httpx.Client(base_url=base,timeout=45,trust_env=False) as h:
        for conversation in [
            ["Could you find something gentle for my stomach with less heat"],
            ["Show dosas","I prefer the one shown between the first and third"],
            ["Mujhe kuch halka khana dikhao"],
            ["Suggest something popular with the best ratings"],
            ["Recommend something easy on my wallet"]]:
            profile=dict(city="Bengaluru",diet="veg",allergens=["peanut"],budget=900)
            h.headers["Authorization"]="Bearer "+h.post("/api/eval/token",json=profile).raise_for_status().json()["token"]
            for text in conversation:
                response=turn(h,text)
                assert not h.get("/api/cart").json()["items"] and not h.get("/api/orders").json()
                rows.append(response)
                time.sleep(float(os.getenv("PAIR_DELAY","7")) if len(rows)<6 and any(k=="provider" and v.get("model") for k,v in response["trace"]) else 0)
    return rows
Path(os.getenv("PAIR_OUT","evals/private/evidence/paired.json")).write_text(json.dumps([run(base) for base in sys.argv[1:]],indent=2,ensure_ascii=False))
