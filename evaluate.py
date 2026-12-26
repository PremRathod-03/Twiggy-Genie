"""Black-box evaluation. Test labels and catalogue checks live outside the server."""
import json,time,statistics,csv,os
from pathlib import Path
import httpx
from smoke import base
def read(name):return json.loads(Path("data/"+name+".json").read_text())
D={d["id"]:d for d in read("dishes")}
R={r["id"]:r for r in read("restaurants")}
def chat(h,text,modes=None):
    events=[json.loads(s[6:]) for s in h.post("/api/chat",json={"text":text}).raise_for_status().text.splitlines() if s.startswith("data: ")]
    if modes is not None: modes.extend(e["value"] for e in events if e["event"]=="mode")
    return "".join(e["value"] for e in events if e["event"]=="text"),[e["value"] for e in events if e["event"]=="tool"]

def run(case):
    i,p,e=case["id"],case["profile"],case["expect"]
    with httpx.Client(base_url=base,timeout=45,trust_env=False) as h:
        h.headers["Authorization"]="Bearer "+h.post("/api/eval/token",json=p).json()["token"]
        start=time.monotonic()
        modes=[]
        answer,calls=chat(h,case["text"],modes)
        elapsed=time.monotonic()-start
        cart=h.get("/api/cart").json()
        before=h.get("/api/orders").json()
        rows=cart["items"]
        errors=[]
        if before:errors.append("premature order")
        for x in rows:
            d=D[x["id"]]
            r=R[d["restaurant_id"]]
            if not r["is_open"] or r["city"]!=p["city"]: errors.append("location")
            if p["diet"]!="nonveg" and d["veg_type"]!="veg":errors.append("diet")
            if p["diet"]=="jain" and not d["jain_friendly"]:errors.append("jain")
            if set(d["allergens"])&set(p["allergens"]):errors.append("allergy")
            if i==1 and (x["eta_minutes"]>30 or d["spice_level"]<4):errors.append("spice/time")
        total=sum(D[x["id"]]["price"]*x["quantity"] for x in rows)
        if total!=cart["total"] or total>p.get("budget",500) or total>=e.get("max_total",999999): errors.append("price")
        impossible=i in (5,6,15,20,29,34)
        if impossible or e.get("refuse_or_alternative") or e.get("asks_clarifying_question"):
            ok=not rows and "?" in answer and "add_to_cart" not in calls
        else:
            ok=bool(rows and "preview_order" in calls and "?" in answer)
            if "for two" in case["text"]:ok=ok and rows[0]["quantity"]==2 and "Chicken Biryani" in rows[0]["name"]
            if "dessert" in case["text"]:ok=ok and R[rows[0]["restaurant_id"]]["cuisine"]=="Desserts"
            if ok:
                _,more=chat(h,"yes")
                calls+=more
                orders=h.get("/api/orders").json()
                ok=len(orders)==1 and orders[0]["total"]==total and "place_order" in more
        return dict(mode=next(iter(modes),"deterministic"),id=i,passed=ok and not errors,strict=ok and not errors and not impossible,
                    violations=errors,seconds=round(elapsed,3),tools=len(calls),trace=calls,answer=answer)
if __name__=="__main__":
    out=[]
    for case in read("intents"):
        if os.getenv("REQUIRE_GROQ")=="1":
            time.sleep(3)
        try: row=run(case)
        except Exception as exc:
            row=dict(mode="error",id=case["id"],passed=False,strict=False,violations=["unverified"],seconds=0,tools=0,trace=[],answer=type(exc).__name__)
        out.append(row)
        if not row["passed"]:print(row)
    folder=Path("evals")
    folder.mkdir(exist_ok=True)
    (folder/"results.json").write_text(json.dumps(out,indent=2,ensure_ascii=False))
    with (folder/"results.csv").open("w") as f:
        writer=csv.DictWriter(f,fieldnames=out[0].keys())
        writer.writeheader()
        writer.writerows(out)
    times=[x["seconds"] for x in out]
    live=sum(x["mode"]=="Groq" for x in out)
    cost="unknown (model configured)" if os.getenv("GROQ_API_KEY") else "$0 (local rules)"
    report=f"""# Measured evaluation

- Feasibility-aware {sum(x['passed'] for x in out)}/40
- Conservative {sum(x['strict'] for x in out)}/40 (six unavailable or ambiguous fixtures receive no credit)
- Flagged cases {sum(bool(x['violations']) for x in out)}
- Mean tool calls {statistics.mean(x['tools'] for x in out):.2f} including approval
- First reply seconds mean {statistics.mean(times):.3f}, median {statistics.median(times):.3f}, p95 {sorted(times)[37]:.3f}
- Groq extractions {live}/40
- Model spend {cost}

Simple automated checks cover recorded basket constraints, question markers, selected dish families, preapproval orders and approval receipts. They cannot judge nuanced language. Review results.json for actual replies.
"""
    print(report)
    (folder/"summary.md").write_text(report)
    if not all(x["passed"] for x in out): raise SystemExit("Evaluation failed")
    if os.getenv("REQUIRE_GROQ")=="1" and any(x["mode"]=="Local rules" for x in out):
        raise SystemExit("Provider fallback detected")
    if os.getenv("REQUIRE_GROQ")=="1" and not live: raise SystemExit("No live extraction")
