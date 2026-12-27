"""Collect simulator evidence without persisting credentials or preview references."""
import json, os, time
from pathlib import Path
import httpx
from smoke import base

def read(name):
    return json.loads(Path("data/"+name+".json").read_text())

def turn(h,text):
    start=time.monotonic()
    raw=h.post("/api/chat",json={"text":text}).raise_for_status()
    events=[json.loads(s[6:]) for s in raw.text.splitlines() if s.startswith("data: ")]
    return dict(request=text,seconds=round(time.monotonic()-start,3),
                answer="".join(e["value"] for e in events if e["event"]=="text"),
                trace=[(e["event"],e["value"] if e["event"] in ("mode","provider","tool","options") else True)
                       for e in events if e["event"]!="text"])

def chat(h,text,modes=None):
    result=turn(h,text)
    if modes is not None:modes.extend(v for k,v in result["trace"] if k=="mode")
    return result["answer"],[v for k,v in result["trace"] if k=="tool"]

def state(h):
    orders=h.get("/api/orders").raise_for_status().json()
    return dict(cart=h.get("/api/cart").raise_for_status().json(),
                orders=[{k:o[k] for k in ("total","status","cart")} for o in orders])

def collect(case):
    result=dict(case=case,turns=[])
    try:
        with httpx.Client(base_url=base,timeout=45,trust_env=False) as h:
            h.headers["Authorization"]="Bearer "+h.post("/api/eval/token",json=case["profile"]).raise_for_status().json()["token"]
            result["before"]=state(h)
            for i in range(3):
                step=turn(h,"yes" if i else case["text"])
                step.update(state(h))
                result["turns"].append(step)
                if not any(k=="preview" for k,v in step["trace"]) or step["orders"]:break
    except Exception as exc:
        result["failure"]=type(exc).__name__
    return result

def suite(path):
    rows=[]
    for case in read("intents"):
        rows.append(collect(case))
        path.write_text(json.dumps(rows,ensure_ascii=False,indent=2))
        if os.getenv("REQUIRE_GROQ")=="1": time.sleep(float(os.getenv('EVAL_DELAY','6')))
    return rows

if __name__=="__main__":
    suite(Path(os.environ["OUT"]))
