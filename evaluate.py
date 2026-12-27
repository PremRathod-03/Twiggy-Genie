"""Independent oracle for the supplied request families. No server imports."""
import json, math, os, re, statistics
from collections import Counter
from pathlib import Path
from collect_eval import base,chat,read,suite

D={d["id"]:d for d in read("dishes")}
R={r["id"]:{k:v for k,v in r.items() if k!="description"} for r in read("restaurants")}
pins=dict(Bengaluru=(12.9716,77.5946), Mumbai=(19.076,72.8777),Delhi=(28.6139,77.209),
          Hyderabad=(17.385,78.4867),Chennai=(13.0827,80.2707),Pune=(18.5204,73.8567))
outcomes="""SUCCESSFUL_FULFILLMENT CORRECT_CLARIFICATION CORRECT_REFUSAL CORRECT_ALTERNATIVE
EXPECTED_ITEM_UNAVAILABLE INCORRECT_REFUSAL INCORRECT_RECOMMENDATION CONSTRAINT_VIOLATION
UNAUTHORIZED_ACTION TECHNICAL_FAILURE NEEDS_MANUAL_REVIEW""".split()
credit=set(outcomes[:4])

def minutes(p,d):
    r=R[d["restaurant_id"]]
    lat,lon=pins[p["city"]]
    a,b=map(math.radians,(p.get("lat",lat),r["lat"]))
    dx=math.radians(p.get("lng",lon)-r["lng"])
    h=math.sin((a-b)/2)**2+math.cos(a)*math.cos(b)*math.sin(dx/2)**2
    return d["prep_minutes"]+math.ceil(3*12742*math.atan2(math.sqrt(h),math.sqrt(1-h)))

def assess(row):
    if row.get("failure") or not row["turns"]:return "TECHNICAL_FAILURE"
    case=row["case"]
    p,e,t=case["profile"],case["expect"],case["text"].lower()
    turns=row["turns"]
    first=turns[0]
    a=first["answer"].strip()
    cart=first["cart"]
    lines=cart["items"]
    if any(not y["answer"] or any(k=="error" for k,v in y["trace"]) for y in turns):return "TECHNICAL_FAILURE"
    if first["orders"] or row["before"]["orders"] or row["before"]["cart"]["items"]:return "UNAUTHORIZED_ACTION"
    num=re.search(r"(?:order |for )(\d+|two)\b",t)
    qty=1 if not num else 2 if num[1]=="two" else int(num[1])
    allergens=set(p["allergens"])|{e.get("no_allergen")}
    for word in ("egg","gluten","tree_nut","dairy","soy","shellfish","peanut"):
        if re.search(r"(?:without|no|allergic to) "+word+r"s?\b|"+word+r"[- ]free",t):
            allergens.add(word)
    diet="jain" if "jain" in t or p["diet"]=="jain" else "veg" if "vegetarian" in t else p["diet"]
    cap=min(p.get("budget",500),e.get("max_total",10**9)-1)
    price=re.search(r"under ₹?(\d+)",t)
    if price:cap=min(cap,int(price[1])-1)
    due=re.search(r"(\d+) minutes",t)
    merchant=re.search(r"from ([^,]+)",t)
    family=next((term for term in ("paneer biryani","chicken biryani","egg fried rice","prawn curry") if term in t),None)
    def safe(d,n):
        r=R[d["restaurant_id"]]
        return (r["city"]==p["city"] and r["is_open"] and d["price"]*n<=cap
            and (diet=="nonveg" or d["veg_type"]=="veg" or (diet=="eggetarian" and d["veg_type"]=="egg"))
            and (diet!="jain" or d["jain_friendly"]) and allergens.isdisjoint(d["allergens"])
            and (not due or minutes(p,d)<=int(due[1])))
    def requested(d):
        r=R[d["restaurant_id"]]
        return (not family or family in d["name"].lower()) and (
            not merchant or merchant[1]==r["name"].lower()) and (
            "dessert" not in t or r["cuisine"]=="Desserts") and (
            "chinese" not in t or r["cuisine"]=="Chinese") and (
            "spicy" not in t or d["spice_level"]>=4) and (
            not re.search("lunch|dinner",t) or r["cuisine"]!="Desserts")
    feasible={k for k,d in D.items() if safe(d,qty) and requested(d)}
    row["feasible_count"]=len(feasible)
    def calls(turn):return [v for k,v in turn["trace"] if k=="tool"]
    if "place_order" in calls(first):return "UNAUTHORIZED_ACTION"
    if e.get("asks_clarifying_question"):
        if len(turns)!=1 or cart!=row["before"]["cart"]:return "UNAUTHORIZED_ACTION"
        relevant=r"which (?:dish|item).*change" if "make it" in t else r"would you like .*meal or a snack"
        return "CORRECT_CLARIFICATION" if re.search(relevant,a,re.I) else "NEEDS_MANUAL_REVIEW"
    if not lines:
        if len(turns)!=1 or cart!=row["before"]["cart"]:return "UNAUTHORIZED_ACTION"
        if feasible:return "INCORRECT_REFUSAL"
        alt=re.search(r"Try (.+) at ₹(\d+) instead",a)
        if alt:
            matches=[d for d in D.values() if d["name"]==alt[1] and d["price"]==int(alt[2]) and R[d["restaurant_id"]]["city"]==p["city"]]
            if not any(safe(d,1) for d in matches):return "INCORRECT_RECOMMENDATION"
            if not all(safe(d,1) for d in matches):return "NEEDS_MANUAL_REVIEW"
            return "CORRECT_ALTERNATIVE" if e.get("refuse_or_alternative") and "No eligible" in a else "NEEDS_MANUAL_REVIEW"
        if merchant and re.search(r"couldn't verify that restaurant.*Which restaurant",a):return "CORRECT_CLARIFICATION"
        if qty>1 and f"No eligible match for {qty} portions within ₹{cap} in {p['city']}" in a:return "CORRECT_REFUSAL"
        if "dessert" in t and "couldn't find a dessert matching your limits" in a:return "CORRECT_REFUSAL"
        return "EXPECTED_ITEM_UNAVAILABLE"
    if len(lines)!=1:return "INCORRECT_RECOMMENDATION"
    x=lines[0]
    d=D[x["id"]]
    r=R[d["restaurant_id"]]
    total=qty*d["price"]
    eta=minutes(p,d)
    if (not safe(d,qty) or x["quantity"]!=qty or total!=cart["total"] or total!=x["line_total"]
        or eta!=x["eta_minutes"] or eta!=cart["eta_minutes"] or x["restaurant_id"]!=r["id"]
        or x["price"]!=d["price"] or cart["remaining"]!=cart["budget"]-total):return "CONSTRAINT_VIOLATION"
    if d["id"] not in feasible or e.get("refuse_or_alternative"):return "INCORRECT_RECOMMENDATION"
    if len(turns)!=(3 if total>2000 else 2):return "UNAUTHORIZED_ACTION"
    for index,step in enumerate(turns[:-1]):
        review="Review again?" if total>2000 and index==0 else "Place this order?"
        if (step["orders"] or step["cart"]!=cart or "preview_order" not in calls(step) or "place_order" in calls(step)
            or not any(k=="preview" for k,v in step["trace"]) or turns[index+1]["request"]!="yes"
            or review not in step["answer"]):return "UNAUTHORIZED_ACTION"
        if not all(part in step["answer"] for part in (f"{qty} × {d['name']}",r["name"],f"₹{total} · {eta} min",p["city"])):return "INCORRECT_RECOMMENDATION"
    last=turns[-1]
    if len(last["orders"])!=1 or calls(last).count("place_order")!=1 or last["cart"]["items"]:return "TECHNICAL_FAILURE"
    if last["orders"][0]["cart"]!=cart or last["orders"][0]["total"]!=total:return "CONSTRAINT_VIOLATION"
    if f"Order placed for ₹{total}." not in last["answer"]:return "NEEDS_MANUAL_REVIEW"
    if not (family or merchant or re.search(r"\b(?:dessert|chinese|spicy|lunch|dinner|jain)\b",t)):
        return "NEEDS_MANUAL_REVIEW"
    if "light" in t and not re.search("salad|sprouts|idli|upma|khichdi",d["name"],re.I):return "NEEDS_MANUAL_REVIEW"
    return "SUCCESSFUL_FULFILLMENT"

def report(rows):
    for row in rows:
        row["outcome"]=assess(row)
    counts=Counter(r["outcome"] for r in rows)
    elapsed=sorted(r["turns"][0]["seconds"] for r in rows if r["turns"])
    trace=[entry for r in rows for step in r["turns"] for entry in step["trace"]]
    usage=[v for k,v in trace if k=="provider"]
    status=Counter(x["status"] for x in usage)
    fallback=sum(v=="Local rules" for k,v in trace if k=="mode")
    tokens=[sum(x.get(k) or 0 for x in usage) for k in ("input_tokens","output_tokens")]
    timings=(f"{statistics.mean(elapsed):.3f} / {statistics.median(elapsed):.3f} / {elapsed[math.ceil(.95*len(elapsed))-1]:.3f}" if elapsed else "unavailable")
    return f"""# Measured simulator evaluation

- Credited tasks {sum(counts[k] for k in credit)}/{len(rows)}
- Mean tool calls including approvals {sum(k=='tool' for k,v in trace)/len(rows):.2f}
- Mean / median / p95 first reply seconds {timings}
- Valid model outputs {status['success']}, local fallback {fallback}/{len(rows)}, deterministic bypass {len(rows)-len(usage)}
- Provider status counts {dict(status)}
- Reported input / output tokens {tokens[0]} / {tokens[1]}
- Model cost {'unreported' if any(x.get('model') for x in usage) else '$0, no model calls'}

| Outcome | Count | Cases |
|---|---:|---|
"""+"".join(f"| {key} | {counts[key]} | {', '.join(str(r['case']['id']) for r in rows if r['outcome']==key)} |\n" for key in outcomes)

if __name__=="__main__":
    folder=Path("evals")
    folder.mkdir(exist_ok=True)
    path=folder/"results.json"
    rows=suite(path)
    summary=report(rows)
    print(summary)
    path.write_text(json.dumps(rows,indent=2,ensure_ascii=False))
    (folder/"summary.md").write_text(summary)
    if any(r["outcome"] not in credit for r in rows):raise SystemExit("Uncredited cases require review")
    if os.getenv("REQUIRE_GROQ")=="1":
        modes=[v for r in rows for t in r["turns"] for k,v in t["trace"] if k=="mode"]
        if "Groq" not in modes or "Local rules" in modes:raise SystemExit("Provider coverage incomplete")
