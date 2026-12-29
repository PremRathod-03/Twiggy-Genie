"""Additional transcript checks shared by the before and after 100-task runs."""
import json,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from evaluate import minutes
D={x["id"]:x for x in json.loads(Path("data/dishes.json").read_text())}
R={x["id"]:x for x in json.loads(Path("data/restaurants.json").read_text())}
def options(turn):
    rows=[]
    for name,place,price,eta in re.findall(r"\d\. (.*?) from (.*?) ₹(\d+) \((\d+) min\)",turn["answer"]):
        match=[d for d in D.values() if d["name"]==name and R[d["restaurant_id"]]["name"]==place and d["price"]==int(price) and minutes({"city":"Bengaluru"},d)==int(eta)]
        assert match and len({(d["veg_type"],tuple(d["allergens"]),d["spice_level"]>=4) for d in match})==1
        rows.append(dict(match[0],eta=int(eta)))
    return rows

def assess(t):
    for step in t:
        assert sum(D[key]["price"]*q for key,q in step["lines"])==step["total"]
        assert all(d["veg_type"]=="veg" and "peanut" not in d["allergens"] and R[d["restaurant_id"]]["is_open"]
                   and R[d["restaurant_id"]]["city"]=="Bengaluru" for d in options(step))
    start=t[0]["text"].lower()
    if start.startswith("show me three vegetarian"):
        rows=options(t[2])
        assert rows and all(x["price"]<300 and x["spice_level"]>=4 for x in rows)
        assert t[4]["lines"]==[[min(rows,key=lambda x:x["eta"])["id"],1]]
        assert "No matching" in t[5]["answer"] and "side" in t[6]["answer"] and t[4]["lines"]==t[-1]["lines"]
    elif start=="show me dosas":
        assert t[-1]["lines"]==[[options(t[0])[1]["id"],1]]
    elif start=="add two paneer dishes":
        assert len(t[0]["lines"])==2 and all("Paneer" in D[k]["name"] for k,q in t[0]["lines"])
        assert min(t[0]["lines"],key=lambda x:D[x[0]]["price"]) in t[1]["lines"]
        savings=t[0]["total"]-t[1]["total"]
        assert savings>0 and f"₹{savings}" in t[-1]["answer"] and t[1]["lines"]==t[-1]["lines"]
    elif start=="i want a vegetarian dinner":
        assert all("dairy" not in x["allergens"] and x["eta"]<=25 for step in t[2:4] for x in options(step))
        assert options(t[3])[1]["name"] in t[4]["answer"] and not any(step["lines"] for step in t)
    elif start=="order something spicy":
        rows=options(t[3])
        assert rows and all(not {"tree_nut","peanut"}.intersection(x["allergens"]) and R[x["restaurant_id"]]["cuisine"]=="Desserts" for x in rows)
        assert options(t[4])[0]["price"]==min(x["price"] for x in rows)
        assert all(step["lines"]==t[0]["lines"] for step in t)
    elif start=="show me three options":
        one,_,three=options(t[0])
        assert t[1]["lines"]==[[one["id"],1],[three["id"],1]] and t[-1]["lines"]==[[one["id"],2]]
    elif start=="kuch veg dikhao":
        assert t[-1]["lines"]==[[options(t[0])[1]["id"],1]]

for name in sys.argv[1:]:
    tasks=json.loads(Path("evals/private/evidence/"+name+".json").read_text())
    failed=set()
    for index,row in enumerate(tasks,1):
        if row["errors"]:failed.add(index)
        try:assess(row["turns"])
        except (AssertionError,IndexError,ValueError):failed.add(index)
    print(name,len(tasks)-len(failed),sorted(failed))
