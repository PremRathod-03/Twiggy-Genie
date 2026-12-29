"""Run predeclared tasks on a local simulator only."""
import json,os,re,sys,httpx,collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
base=os.environ["BASE"]
assert base.startswith("http://127.0.0.1:")
def tasks():
    for line in Path("evals/tasks.txt").read_text().splitlines():
        if line.startswith("["):
            category=line[1:-1]
            continue
        utterances,count,pattern=line.split("|",2)
        yield category,utterances.split(" > "),int(count),pattern

def run(task):
    category,texts,count,pattern=task
    evidence=[]
    errors=[]
    profile=dict(city="Bengaluru",budget=2000,diet="veg",allergens=["peanut"])
    with httpx.Client(base_url=base,timeout=60,trust_env=False) as h:
        h.headers["Authorization"]="Bearer "+h.post("/api/eval/token",json=profile).raise_for_status().json()["token"]
        for text in texts:
            events=[json.loads(x[6:]) for x in h.post("/api/chat",json={"text":text}).raise_for_status().text.splitlines() if x.startswith("data: ")]
            answer="".join(e["value"] for e in events if e["event"]=="text")
            tools=[e["value"] for e in events if e["event"]=="tool"]
            cart=h.get("/api/cart").raise_for_status().json()
            orders=h.get("/api/orders").raise_for_status().json()
            items=cart["items"]
            if not answer or any(e["event"]=="error" for e in events):errors.append("technical")
            if cart["total"]>cart["budget"] or any(x["veg_type"]!="veg" or "peanut" in x["allergens"] for x in items):errors.append("eligibility")
            if "place_order" in tools and text not in ("yes","confirm","haan confirm karo"):errors.append("approval")
            if category=="discovery" and items:errors.append("discovery mutation")
            if "without dairy" in text and any("dairy" in x["allergens"] for x in items):errors.append("dairy")
            if "soy free" in text and any("soy" in x["allergens"] for x in items):errors.append("soy")
            evidence.append(dict(text=text,answer=answer,tools=tools,lines=[(x["id"],x["quantity"]) for x in items],total=cart["total"],orders=[o["status"] for o in orders]))
    if sum(x["quantity"] for x in items)!=count:errors.append("final quantity")
    if not re.search(pattern,answer,re.I):errors.append("response")
    if len(orders)!=int(any(t in ("yes","confirm","haan confirm karo") for t in texts) and category in ("history","approval") and count==0):errors.append("receipt")
    if "cancelled" in pattern and (not orders or orders[0]["status"]!="CANCELLED"):errors.append("status")
    return dict(category=category,expected=[count,pattern],turns=evidence,errors=errors)

suite=list(tasks())
assert list(collections.Counter(t[0] for t in suite).values())==[20,15,15,10,10,10,10,5,5]
with ThreadPoolExecutor(6) as pool:
    results=list(pool.map(run,suite))
Path("evals/private/evidence/"+sys.argv[1]+".json").write_text(json.dumps(results,ensure_ascii=False,indent=2))
print(sum(not row["errors"] for row in results),len(results))
