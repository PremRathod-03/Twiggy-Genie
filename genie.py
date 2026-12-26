"""Conversation controller. Only a fresh, exact approval can spend a displayed preview."""
import asyncio, json, os, re
from weakref import WeakValueDictionary
import httpx
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field
import commerce as c

router=APIRouter()
URL="http://127.0.0.1:"+os.getenv("PORT","8765")+"/mcp"
YES={"yes","confirm","haan","haan confirm karo","yes please","place it"}
WORDS={"one":1,"two":2,"three":3,"four":4,"five":5,"ten":10,"ek":1,"do":2,"teen":3}
locks=WeakValueDictionary()
provider_slots=asyncio.Semaphore(3)

# Only forward recognized food vocabulary. Arbitrary user text stays local.
food_words=set(re.findall("[a-z]+", " ".join(
    [d["name"].lower() for d in c.D.values()]+[r["cuisine"].lower() for r in c.R.values()]
    +list(c.ALL)+list(c.ALIASES)+list(WORDS))))
food_words.update("get me order want a an some for with no without avoid allergic to and or under below within minutes spicy mild light meal snack lunch dinner breakfast vegetarian veg jain dessert something please less more hot sweet".split())

def food_prompt(text):
    if re.search(r"[@:=/]|[a-z0-9_-]{20,}|\b(password|token|secret|key|bearer|otp|pin)\b",text):
        return ""
    return " ".join(word for word in re.findall(r"[a-z]+|[0-9]+",text)
                    if word in food_words or (word.isdigit() and len(word)<=4))

class Message(BaseModel):
    text:str=Field(min_length=1,max_length=800)
    approval_ref:str|None=None

class Proposal(BaseModel,extra="forbid",strict=True):
    dish:str=""
    cuisine:str=""
    exclusions:list[str]=[]
    quantity:int=Field(default=1,ge=1,le=50)
    max_total:int|None=Field(None,ge=0)
    max_eta_minutes:int|None=Field(None,ge=0)

async def interpret(text):
    key=os.getenv("GROQ_API_KEY")
    model=os.getenv("GROQ_MODEL")
    if not key or not model: return None
    text=food_prompt(text)
    if not text or provider_slots.locked(): return None
    instruction=("Return a JSON object with explicit food filters only. Omit unknowns. "
                 "dish and cuisine are literal strings. exclusions is a list of allergens to avoid. "
                 "Never infer a dish from a generic meal. Return {} if unsure.")
    try:
        async with provider_slots, httpx.AsyncClient(timeout=6,trust_env=False) as h:
            res=await h.post("https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization":"Bearer "+key},json={"model":model,"temperature":0,"max_completion_tokens":800,
                **({"reasoning_effort":"low"} if model.startswith("openai/gpt-oss-") else {}),
                "messages":[{"role":"system","content":instruction},{"role":"user","content":text}],
                "response_format":{"type":"json_object"}})
            data=res.raise_for_status().json()
            proposal=Proposal.model_validate_json(data["choices"][0]["message"]["content"])
            proposal.exclusions=c.normalize(proposal.exclusions)
            return proposal
    except Exception:
        return None

def pending(value=None):
    with c.transaction() as db:
        u=c.user(db)
        db.execute("UPDATE users SET pending=? WHERE id=?",(json.dumps(value) if value else None,u["id"]))
        return json.loads(u["pending"]) if u["pending"] else None

def filters(t):
    args={}
    price=re.search(r"(under|below|within|budget|at most|₹|rs\.?)\s*₹?\s*(\d+)",t) or re.search(r"()(\d+) ke andar",t)
    if price: args["max_total"]=int(price[2])-int(price[1] in ("under","below"))
    eta=re.search(r"(\d+)\s*(?:min|minute)",t)
    if eta: args["max_eta_minutes"]=int(eta[1])
    if "jain" in t: args["diet"]="jain"
    elif "eggetarian" in t: args["diet"]="eggetarian"
    elif re.search(r"(?<!non )(?<!non-)\bveg(?:etarian)?\b",t): args["diet"]="veg"
    if re.search("mild|less spicy|kam spicy|not spicy",t): args["max_spice"]=2
    elif re.search("spicy|teekha|tikha",t): args["min_spice"]=4
    excluded=[]
    for name in sorted(c.ALL|set(c.ALIASES)|{"nuts"},key=len,reverse=True):
        word=re.escape(name)
        if re.search(r"(?:without|no|avoid|allergic to|exclude)\s+"+word+r"\b|\b"+word+r"[- ](?:free|nahi|allergy)",t):
            excluded.append(name)
    for phrase in re.findall(r"(?:without|no|avoid|allergic to|exclude)\s+([a-z_ ]+)",t):
        for word in re.split(r"\s+(?:and|or)\s+",phrase):
            if not any(re.match(re.escape(k)+r"\b",word) for k in c.ALL|set(c.ALIASES)|{"nuts"}):
                raise c.Rule("UNKNOWN_ALLERGEN")
            excluded.extend(k for k in c.ALL|set(c.ALIASES)|{"nuts"} if re.match(re.escape(k)+r"\b",word))
    args["exclude_allergens"]=c.normalize(excluded)
    return args

def quantity(t):
    match=re.search(r"(?:make it|for|quantity|order|get me|actually make it)\s+(\d+|one|two|three|four|five|ten)\b(?!\s*(?:min|rupee|rs))",t)
    if not match: match=re.search(r"\b(do|teen|ek) kar do",t)
    if not match: match=re.match(r"(\d+|two|three|four|five|ten)\s+(?!min|ke|rupee)",t)
    if match: return WORDS.get(match[1],match[1] if not match[1].isdigit() else int(match[1]))

def dish_terms(t):
    base={x["name"].lower().split(" (")[0] for x in c.D.values()}
    base.update(["chicken biryani","paneer","dosa","biryani","salad","chicken","rice","noodles","idli","prawn","egg","thali","vada","brownie"])
    hits=[n for n in base if n in t]
    return max(hits,key=lambda x:(len(x),x),default="")

async def reply(msg,call,emit):
    t=msg.text.casefold().strip().rstrip("!. ")
    last=pending()
    if msg.approval_ref and (not last or msg.approval_ref!=last.get("ref")):
        pending(last)
        return "That preview is out of date. Please use the latest preview."
    async def show(prior=None):
        q=await call("preview_order",**({"prior_confirmation_id":prior} if prior else {}))
        ref=c.secrets.token_hex(12)
        pending(dict(key=q["confirmation_id"],stage=q["stage"],ref=ref))
        await emit("preview",ref)
        lines=", ".join(f"{x['quantity']} × {x['name']}" for x in q["items"])
        question="Above ₹2,000. Review again?" if q["stage"]=="REVIEW_ONLY" else "Place this order?"
        return f"{lines} from {q['items'][0]['restaurant']} · ₹{q['total']} · {q['eta_minutes']} min to {q['address']}, {q['city']}. {question}"
    if last and last.get("kind")=="question":
        if t in YES: return await show()
        if t in {"no","nahi"}: return "Checkout stopped."
    if t in YES and last and last.get("kind")=="alternative":
        if msg.approval_ref: return "Please review the suggested dish first."
        await call("add_to_cart",**last["edit"])
        return await show()
    if t in YES:
        if not last or "stage" not in last:
            pending(dict(kind="question"))
            return "Please review your cart first. Shall I show the preview?"
        if last["stage"]=="REVIEW_ONLY": return await show(last["key"])
        o=await call("place_order",confirmation_id=last["key"])
        await emit("order",o["order_id"])
        return f"Order placed for ₹{o['total']}. Follow delivery below."
    if t in {"no","no wait","nahi","nahi ruk jao","no, wait","cancel","stop"} or re.search("do not order|don't order|not yet",t):
        return "Checkout stopped. Your basket is unchanged."
    if re.search(r"\b(?:do not|don't|dont|never|not|mat)\s+(?:please |ever )?(?:cancel|place|add|buy|remove|swap|replace|confirm|order|send|mangwa)\b",t):
        return "I paused checkout. Your cart and orders are unchanged."
    if re.search("where is|track|cancel (my |the )?order|kahan pahucha",t):
        with c.transaction() as db:
            row=db.execute("SELECT id FROM orders WHERE uid=? ORDER BY created DESC LIMIT 1",(c.principal.get(),)).fetchone()
        if not row: return "There are no orders yet."
        o=await call("cancel_order" if "cancel" in t else "track_order",order_id=row[0])
        return "Latest order · "+o["status"].replace("_"," ").title()
    if t in {"checkout","preview","review","preview order"}: return await show()
    if last and last.get("kind")=="clarify":
        t=last["context"]+" "+t
    cart=await call("view_cart")
    items=cart["items"]
    q=quantity(t)
    swap=bool(re.search("swap|replace|cheaper|less spicy|kam spicy",t))
    remove="remove" in t
    edit=bool(re.search("make it|kar do|quantity",t)) or swap or remove
    args=filters(t)
    if re.search(r"\ballerg|\bwithout\b|\bno \w+|[- ]free\b",t) and not args["exclude_allergens"]:
        return "Which ingredient should I exclude? I can only check listed allergens."
    old=None
    if edit:
        source=t.split(" for ")[0]
        lines=[x for x in items if any(w in source for w in x["name"].lower().split() if len(w)>3)]
        if len(items)==1: old=items[0]
        elif "second" in t and len(items)>=2: old=items[1]
        elif len(lines)==1: old=lines[0]
        if not old:
            if q and not items: pending(dict(kind="clarify",context=f"order {q}"))
            return "Which dish should I change?"
        if not swap:
            if not q and not remove: return "How many would you like?"
            await call("add_to_cart",dish_id=old["id"],operation="remove" if remove else "set",
                       quantity=q or 1,expected_cart_version=cart["version"],constraints=c.Limits(**args_subset(args)).model_dump())
            return "Removed. Your cart is empty." if remove and len(items)==1 else await show()
        args["restaurant_id"]=old["restaurant_id"]
        if "spicy" in t: args["max_spice"]=old["spice_level"]-1
        if "cheaper" in t: args["max_price"]=old["price"]-1
    merchant=next((r for r in c.R.values() if re.search(r"\b"+re.escape(r["name"].lower())+r"\b",t)),None)
    prompt=t.replace(merchant["name"].lower(),"") if merchant else t
    proposal=await interpret(prompt)
    await emit("mode","Groq" if proposal else "Local rules")
    if "usual" in t or "last time" in t:
        with c.transaction() as db:
            rows=db.execute("SELECT id FROM orders WHERE uid=? ORDER BY created DESC",(c.principal.get(),))
            previous=next((o for o in (c.order(db,x[0]) for x in rows) if o.status=="DELIVERED"),None)
        if not previous: return "No delivered orders yet. What would you like?"
        if len(previous.cart.items)!=1 or items: return "Which past dish would you like to add?"
        x=previous.cart.items[0]
        await call("add_to_cart",dish_id=x["id"],quantity=q or x["quantity"],
                   constraints=args_subset(args),expected_cart_version=cart["version"])
        return await show()
    if proposal:
        args["exclude_allergens"]=c.normalize(args["exclude_allergens"]+proposal.exclusions)
        for k in ("max_total","max_eta_minutes"):
            v=getattr(proposal,k)
            if v is not None and k in args: args[k]=min(args[k],v)
    target=t.split(" for ")[-1] if swap else t
    if merchant: args["restaurant_id"]=merchant["id"]
    elif "from " in t: return "I couldn't verify that restaurant. Which restaurant did you mean?"
    if items and not merchant: args["restaurant_id"]=items[0]["restaurant_id"]
    term=dish_terms(target)
    if term and "regular" in target: term+=" regular"
    cuisine=next((v for v in sorted({r["cuisine"] for r in c.R.values()}) if v.lower() in t),"")
    if "dessert" in t: cuisine="Desserts"
    if proposal:
        if not term and not cuisine and not merchant and proposal.dish and proposal.dish.lower() in prompt and proposal.dish.lower() in {x["name"].lower().split(" (")[0] for x in c.D.values()}:
            term=proposal.dish
        if not term and proposal.cuisine in {r["cuisine"] for r in c.R.values()} and proposal.cuisine.lower() in prompt:
            cuisine=cuisine or proposal.cuisine
    if t.strip() in {"snack","a snack"}: cuisine="Street Food"
    if not (term or cuisine or merchant or swap or len(args)>1 or re.search("meal|lunch|dinner|snack|breakfast",t)):
        pending(dict(kind="clarify",context=""))
        return "Would you like a full meal or a snack?"
    q=q or (old["quantity"] if old else 1)
    rows=(await call("search_restaurants",query=term,cuisine=cuisine,quantity=q,limit=50,**args))["matches"]
    if old:
        rows=[x for x in rows if x["id"]!=old["id"] and not ("swap the paneer" in t and "paneer" in x["name"].lower())]
    if re.search("meal|lunch|dinner|light|snack|breakfast",t):
        rows.sort(key=lambda x:(c.R[x["restaurant_id"]]["cuisine"]=="Desserts",
                  not bool(re.search("salad|idli|khichdi|upma|sprouts",x["name"],re.I)) if "light" in t else False))
    if not rows:
        if q>1:
            return f"No eligible match for {q} portions within ₹{min(cart['budget'],args.get('max_total',cart['budget']))} in {cart['city']}. Would you like to try a different dish?"
        if cuisine=="Desserts":
            return "I couldn't find a dessert matching your limits. Would you like a savoury snack instead?"
        alt=(await call("search_restaurants",limit=1,**args))["matches"]
        if alt and not old:
            pending(dict(kind="alternative",edit=dict(dish_id=alt[0]["id"],quantity=1,
                    expected_cart_version=cart["version"],constraints=args_subset(args))))
        if old: return "I couldn't find a qualifying replacement. Your original dish is still in the basket."
        tip=f" Try {alt[0]['name']} at ₹{alt[0]['price']} instead?" if alt else " Would you like another option?"
        if "prawn" in term or "egg" in term:
            return f"No eligible match for {term} with your current restrictions."+tip
        return f"No eligible local match within ₹{min(cart['budget'],args.get('max_total',cart['budget']))} and your dietary limits."+tip
    if re.search("show|browse|suggest|compare|recommendations",t):
        return " · ".join(x["name"]+" ₹"+str(x["price"]) for x in rows[:3])
    await call("add_to_cart",dish_id=rows[0]["id"],quantity=q,operation="replace" if old else "add",
               replace_dish_id=old["id"] if old else "",expected_cart_version=cart["version"],constraints=args_subset(args))
    return await show()

def args_subset(args):
    return {k:v for k,v in args.items() if k in c.Limits.model_fields}

@router.post("/api/chat")
async def chat(msg:Message,request:Request):
    queue=asyncio.Queue()
    async def emit(event,value): await queue.put(dict(event=event,value=value))
    async def work():
        try:
            async with locks.setdefault(c.principal.get(),asyncio.Lock()):
                headers={"Authorization":"Bearer "+request.state.token}
                async with httpx.AsyncClient(headers=headers,trust_env=False) as h:
                    async with streamable_http_client(URL,http_client=h) as (r,w,_),ClientSession(r,w) as session:
                        await session.initialize()
                        async def call(name,**kwargs):
                            await emit("tool",name)
                            result=await session.call_tool(name,kwargs)
                            if result.isError:
                                detail=result.content[0].text.split(":")[-1].strip()
                                raise c.Rule(detail if re.fullmatch("[A-Z_]+",detail) else "TOOL_ERROR")
                            return result.structuredContent
                        try: answer=await reply(msg,call,emit)
                        except c.Rule as e: answer=str(e).replace("_"," ").capitalize()+". Please review your basket."
                        for word in answer.split():
                            await emit("text",word+" ")
                            await asyncio.sleep(.012)
        except Exception:
            await emit("error","Could not complete this turn. Check your cart and orders before retrying.")
        finally: await queue.put(None)
    async def stream():
        task=asyncio.create_task(work())
        try:
            while (event:=await queue.get()) is not None:
                yield "data: "+json.dumps(event)+"\n\n"
        finally:
            task.cancel()
    return StreamingResponse(stream(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})
