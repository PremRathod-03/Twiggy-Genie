"""Conversation controller. Only a fresh, exact approval can spend a displayed preview."""
import asyncio, json, os, re
from typing import Literal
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
food_words.update("get me order want a an some for with no without avoid allergic to and or under below within minutes spicy mild light meal snack lunch dinner breakfast vegetarian veg jain dessert something please less more hot sweet show affordable cost saving money cheapest inexpensive cheap value wallet tight budget low price quick hurry fast soon ratings popular best gentle stomach avoid heat less spend little pocket friendly economical save".split())

def food_prompt(text):
    if re.search(r"[@:=/]|[a-z0-9_-]{20,}|\b(password|token|secret|key|bearer|otp|pin)\b",text):
        return ""
    return " ".join(word for word in re.findall(r"[a-z]+|[0-9]+",text)
                    if word in food_words or (word.isdigit() and len(word)<=4))

class Message(BaseModel):
    text:str=Field(min_length=1,max_length=800)
    approval_ref:str|None=None

class Proposal(BaseModel,extra="forbid",strict=True):
    rank:Literal["price","rating","speed","mild"]|None=None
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
                 "For a preference for economy, popularity, urgency or gentle food, use rank equal to price, rating, speed or mild respectively. "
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
    price=re.search(r"(under|below|less than|within(?!\s+\d+\s*min)|budget|at most|₹|rs\.?)\s*₹?\s*(\d+)",t) or re.search(r"()(\d+) ke andar",t)
    if price: args["max_total"]=int(price[2])-int(price[1] in ("under","below","less than"))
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
        if re.search(r"(?:without|no|avoid|allergic to|exclude)\s+"+word+r"\b|\b"+word+r"[- ](?:free|nahi|mat dalna|allergy)",t):
            excluded.append(name)
    for phrase in re.findall(r"(?:without|no|avoid|allergic to|exclude)\s+([a-z_ ]+)",t):
        for word in re.split(r"\s+(?:and|or)\s+",phrase):
            if not any(re.match(re.escape(k)+r"\b",word) for k in c.ALL|set(c.ALIASES)|{"nuts"}):
                raise c.Rule("UNKNOWN_ALLERGEN")
            excluded.extend(k for k in c.ALL|set(c.ALIASES)|{"nuts"} if re.match(re.escape(k)+r"\b",word))
    args["exclude_allergens"]=c.normalize(excluded)
    return args

def quantity(t):
    match=re.search(r"(?:make it|make the first item|for|quantity|add|order|get me|actually make it)\s+(\d+|one|two|three|four|five|ten)\b(?!\s*(?:min|rupee|rs))",t)
    if not match: match=re.search(r"\b(do|teen|ek) kar do",t)
    if not match: match=re.match(r"(\d+|two|three|four|five|ten)\s+(?!min|ke|rupee)",t)
    if match: return WORDS.get(match[1],match[1] if not match[1].isdigit() else int(match[1]))

def dish_terms(t):
    base={x["name"].lower().split(" (")[0] for x in c.D.values()}
    base.update(["chicken biryani","paneer","dosa","biryani","salad","chicken","rice","noodles","idli","prawn","egg","thali","vada","brownie"])
    hits=[n for n in base if n in t]
    return max(hits,key=lambda x:(len(x),x),default="")

async def reply(msg,call,emit,session_id):
    t=" ".join(msg.text.casefold().replace("’","\x27").split()).rstrip("!?. ")
    last=pending()
    if last and last.get("stage") and last.get("session")!=session_id:
        last=None
    if msg.approval_ref and (not last or msg.approval_ref!=last.get("ref")):
        pending(last)
        return "That preview is out of date. Please use the latest preview."
    async def show(prior=None):
        q=await call("preview_order",**({"prior_confirmation_id":prior} if prior else {}))
        ref=c.secrets.token_hex(12)
        pending(dict(key=q["confirmation_id"],stage=q["stage"],ref=ref,session=session_id))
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
    if re.fullmatch(r"(?:hi+|ho|hey+|hello+|yo|namaste|good (?:morning|afternoon|evening))(?: there| genie| bhai)?",t):
        return "Hello! What are you craving? I can show dishes near you."
    if re.fullmatch(r"(?:thanks.*|thank you.*|bye|good night|cool|nice|okay|ok|hmm+|lol|i see)",t):
        return "Anytime! Your basket is here when you need it."
    if re.fullmatch(r"(?:how are you|what's up|are you there|.*help.*|what can you do|who are you|what is this)",t):
        return "I’m Genie. I can find a meal, edit your basket or track an order. Try “show me dosas”."
    if t in {"keep current basket","keep basket","cancel kar do"}:
        return "Basket kept. To cancel an existing order, open Orders."
    if re.search(r"\b(?:don\x27t|never|do not|not now|skip|avoid) (?:please )?(?:buy|add|cancel|order|remove|place|confirm|change|replace)\b",t):
        return "Paused. Your basket and orders are unchanged."
    if re.search(r"\b(?:wait|maybe|forget that|changed my mind|cancel that|not now|mat karna|hold on|stop|ruk jao|never mind|nevermind)\b",t):
        return "Paused. Your basket and orders are unchanged."
    if re.search(r"\b(?:don't|do not|dont|never|not|mat)\b(?! spicy| dalna)",t):
        return "I paused checkout. Your basket and orders are unchanged."
    if re.search(r"\b(?:previous|last|past|history)\b",t) and "order" in t and "repeat" not in t:
        with c.transaction() as db:
            row=db.execute("SELECT id FROM orders WHERE uid=? ORDER BY created DESC LIMIT 1",(c.principal.get(),)).fetchone()
        if not row: return "There are no orders yet."
        o=await call("track_order",order_id=row[0])
        return ", ".join(f"{x['quantity']} × {x['name']}" for x in o["cart"]["items"])+f" · ₹{o['total']} · {o['status']}"
    if re.fullmatch(r"(?:clear|empty)(?: my| the)? (?:basket|cart)",t):
        current=await call("view_cart")
        if current["items"]:
            await call("add_to_cart",dish_id=current["items"][0]["id"],operation="clear",expected_cart_version=current["version"])
        return "Your basket is empty."
    if re.search(r"\b(?:total|subtotal|remaining|left|bacha|final amount|how much is it|what.*(?:basket|cart)|show.*(?:basket|cart))\b",t) or t in {"basket","cart","my basket","my cart"}:
        current=await call("view_cart")
        lines=", ".join(f"{x['quantity']} × {x['name']}" for x in current["items"])
        return (lines or "Empty basket")+f" · Total ₹{current['total']} · ₹{current['remaining']} remaining."
    if re.search(r"\b(?:profile|my allergies|my diet|preferences|my budget|change (?:(?:the|my) )?restaurant)\b",t) and not re.search(r"\b(?:show|find|recommend|suggest|browse)\b",t):
        return "Open Preferences to review your diet, allergies and budget. To switch restaurants, pick a dish in Explore and confirm the change."
    if t=="start new basket" and last and last.get("kind")=="switch":
        await call("add_to_cart",**last["edit"])
        return await show()

    if re.search(r"\b(?:where is (?:my |the )?order|track|cancel (?:my |the )?order|kahan pahucha|order kahan hai|cancel kar do)\b",t):
        with c.transaction() as db:
            row=db.execute("SELECT id FROM orders WHERE uid=? ORDER BY created DESC LIMIT 1",(c.principal.get(),)).fetchone()
        if not row: return "There are no orders yet."
        o=await call("cancel_order" if re.fullmatch(r"(?:please )?cancel (?:(?:my |the )?order|kar do)(?: please)?",t) else "track_order",order_id=row[0])
        return "Latest order · "+o["status"].replace("_"," ").title()
    if t in {"checkout","preview","review","preview order","order kar do","review order","place order","place my order","show me the final preview"}: return await show()
    if last and last.get("kind")=="clarify" and dish_terms(t):
        t=last["context"]+" "+t
    cart=await call("view_cart")
    items=cart["items"]
    options=last if last and last.get("kind")=="options" and last["version"]==cart["version"] else None
    async def add_selected(row,count,limits,second=""):
        edit=dict(dish_id=row["id"],quantity=count,expected_cart_version=cart["version"],constraints=args_subset(limits))
        if items and row["restaurant_id"]!=items[0]["restaurant_id"]:
            if second: return "Switch restaurants with one dish first. Your basket is unchanged."
            pending(dict(kind="switch",edit=dict(edit,operation="switch")))
            return f"Replace your basket from {items[0]['restaurant']} with {count} × {row['name']} from {row['restaurant']} for ₹{count*row['price']}? Say “start new basket” or “keep current basket”."
        cost=count*(row["price"]+(c.D[second]["price"] if second else 0))
        if cost>cart["remaining"]:
            return f"Adding ₹{cost} to ₹{cart['total']} exceeds ₹{cart['budget']} by ₹{cost-cart['remaining']}. Your basket is unchanged. Try an item up to ₹{cart['remaining']}."
        if second: edit.update(operation="pair",replace_dish_id=second)
        await call("add_to_cart",**edit)
        return await show()

    if re.search(r"\b(?:contain|allergens?|is this|how long|delivery time|what.*ingredients)\b",t):
        row=options["rows"][0] if options else items[-1] if items else None
        if not row: return "Which dish should I check?"
        if options: pending(options)
        return f"{row['name']} · {row['veg_type']} · {row['eta_minutes']} min · Listed allergens: {', '.join(row['allergens']) or 'none'}. Check with the restaurant for other ingredients."
    if re.fullmatch(r"(?:please )?(?:add|choose|take|i'll take|can i get|give me) (?:the )?(?:(?:first|second|third|that|this|both|two of these|1st|2nd|3rd|option [123])(?: one| dish| item| options| of them)?)(?: please)?",t):
        if not options: return "Please show me the dishes first. Which food should I look for?"
        rows=options["rows"]
        index=2 if re.search("third|3rd|option 3",t) else 1 if re.search("second|2nd|option 2",t) else 0
        if index>=len(rows) or ("both" in t and len(rows)<2): return "Please choose an available option."
        if "both" in t and rows[0]["restaurant_id"]!=rows[1]["restaurant_id"]:
            return "Those options come from different restaurants. Choose one to start a basket."
        return await add_selected(rows[index],2 if "two of" in t else 1,options["args"],rows[1]["id"] if "both" in t else "")
    if re.fullmatch(r"(?:yes,? but )?(?:add (?:one more|another)|one more|ek aur add karo|ek hata do|remove one)",t):
        if not items: return "Which dish should I change?"
        row=items[-1]
        delta=-1 if "hata" in t or "remove" in t else 1
        count=row["quantity"]+delta
        await call("add_to_cart",dish_id=row["id"],quantity=max(1,count),operation="set" if count else "remove",expected_cart_version=cart["version"])
        return "Your basket is empty." if not count and len(items)==1 else await show()
    browse=bool(re.search(r"\b(?:show|browse|find|suggest|compare|recommend\w*|available|options?|menu|how much|how about|which|what|what's|can i|cost|price|hungry|nearby|i want something|healthier|something else|instead|alternatives?|khana|kya|i'm looking|any|list)\b",t))
    if re.fullmatch(r"(?:no |without )?[a-z_ ]+ (?:mat dalna|nahi chahiye)",t):
        if not filters(t)["exclude_allergens"]: return "Which listed allergen should I exclude?"
        browse=True
    if re.search(r"\b(?:could you|tell me|explain|do you|is there|how many|what about|looking for|interested in|do you have|are there|may i|can you|have you got)\b",t) and not re.search(r"\b(?:add|order|bring|remove|replace)\b",t):
        browse=True
    if options and not re.search(r"\b(?:add|order|get me|replace|remove|make it)\b",t): browse=True
    if re.search(r"\b(?:add|order|get me|make it|quantity)\s+(?:-|zero\b|0\b|\d+\.\d+)",t):
        return "Choose a whole number from 1 to 50. Your basket is unchanged."
    if re.search(r"\bwith (?:peanuts?|shellfish|eggs?|dairy|gluten|soy)\b",t):
        return "I can filter out listed allergens. Which alternative would you like?"

    q=quantity(t)
    swap=not browse and bool(re.search("swap|replace|cheaper|less spicy|kam spicy",t))
    remove=not browse and "remove" in t
    edit=bool(re.search("make it|make the first item|kar do|quantity",t)) or swap or remove
    args=filters(t)
    if options and (browse or re.search(r"\badd\b",t)):
        previous=options["args"].copy()
        if "max_spice" in args: previous.pop("min_spice",None)
        if "min_spice" in args: previous.pop("max_spice",None)
        args=c.merge(args_subset(previous),args_subset(args)) | {k:v for k,v in (previous|args).items() if k not in c.Limits.model_fields}
        if "cheaper" in t: args["max_price"]=options["rows"][0]["price"]-1
    if q is not None and not 1<=q<=50: return "Please choose 1 to 50 portions."
    if re.search(r"\ballerg|\bwithout\b|\bno \w+|[- ]free\b",t) and not args["exclude_allergens"]:
        return "Which ingredient should I exclude? I can only check listed allergens."
    old=None
    if edit:
        source=t.split(" for ")[0]
        lines=[x for x in items if any(w in source for w in x["name"].lower().split() if len(w)>3)]
        if len(items)==1: old=items[0]
        elif "last" in t and items: old=items[-1]
        elif "first" in t and items: old=items[0]
        elif "second" in t and len(items)>=2: old=items[1]
        elif len(lines)==1: old=lines[0]
        if not old:
            if q and not items: pending(dict(kind="clarify",context=f"order {q}"))
            return "Which dish should I change?"
        if not swap:
            if not q and not remove: return "How many would you like?"
            if q and not remove and (q-old["quantity"])*old["price"]>cart["remaining"]:
                extra=(q-old["quantity"])*old["price"]
                return f"Adding ₹{extra} to ₹{cart['total']} exceeds ₹{cart['budget']} by ₹{extra-cart['remaining']}. You have ₹{cart['remaining']} left. Try fewer portions."
            await call("add_to_cart",dish_id=old["id"],operation="remove" if remove else "set",
                       quantity=q or 1,expected_cart_version=cart["version"],constraints=c.Limits(**args_subset(args)).model_dump())
            return "Removed. Your cart is empty." if remove and len(items)==1 else await show()
        args["restaurant_id"]=old["restaurant_id"]
        if "spicy" in t: args["max_spice"]=old["spice_level"]-1
        if "cheaper" in t: args["max_price"]=old["price"]-1
    merchant=next((r for r in c.R.values() if re.search(r"\b"+re.escape(r["name"].lower())+r"\b",t)),None)
    prompt=t.replace(merchant["name"].lower(),"") if merchant else t
    if not browse and not edit and not merchant and not dish_terms(t) and not re.search(r"\b(?:order|get me|add|mangwa|meal|dinner|lunch|food|snack|breakfast|dessert|chinese|spicy|under|usual|repeat|last time|eligible|another)\b",t):
        return "Would you like to browse dishes with those preferences?"
    if not browse and not edit and not merchant and not dish_terms(t) and len(args)==1 and not re.search(r"\b(?:usual|last time|repeat|meal|snack|food|lunch|dinner|breakfast|dessert|mangwa|eligible|another)\b",t):
        return "I can help find food, edit your basket or track an order. What would you like?"
    proposal=await interpret(prompt) if not merchant and not edit and "usual" not in t else None
    await emit("mode","Groq" if proposal else "Local rules")
    if not browse and ("usual" in t or "last time" in t or "repeat my last order" in t):
        with c.transaction() as db:
            rows=db.execute("SELECT id FROM orders WHERE uid=? ORDER BY created DESC",(c.principal.get(),)).fetchall()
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
    target=prompt.split(" for ")[-1] if swap else prompt
    if merchant: args["restaurant_id"]=merchant["id"]
    elif "from " in t: return "I couldn't verify that restaurant. Which restaurant did you mean?"
    if items and not merchant: args.setdefault("restaurant_id",items[0]["restaurant_id"])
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
    if options and browse and not merchant and not term and not cuisine:
        term,cuisine=options["term"],options["cuisine"]
    if not (browse or term or cuisine or merchant or swap or len(args)>1 or re.search("meal|lunch|dinner|snack|breakfast|another|eligible",t)):
        pending(dict(kind="clarify",context=""))
        return "Would you like a full meal or a snack?"
    q=q or (old["quantity"] if old else 1)
    rows=(await call("search_restaurants",query=term,cuisine=cuisine,quantity=q,limit=500,**args))["matches"]
    if term:
        rows=[x for x in rows if all(word in x["name"].casefold() for word in term.casefold().split())]
    if old:
        rows=[x for x in rows if x["id"]!=old["id"] and not ("swap the paneer" in t and "paneer" in x["name"].lower())]
    if re.search("meal|lunch|dinner|light|snack|breakfast",t):
        rows.sort(key=lambda x:(c.R[x["restaurant_id"]]["cuisine"]=="Desserts",
                  not bool(re.search("salad|idli|khichdi|upma|sprouts",x["name"],re.I)) if "light" in t else False))
    if browse and proposal and proposal.rank:
        ranking={
            "price":lambda x:x["price"],
            "rating":lambda x:-x["rating"],
            "speed":lambda x:x["eta_minutes"],
            "mild":lambda x:x["spice_level"]
        }
        rows.sort(key=ranking[proposal.rank])
        await emit("mode","Sorted by "+proposal.rank)
    if re.search("cheapest|least expensive|lowest price|affordable|cheap food|tight budget",t): rows.sort(key=lambda x:x["price"])
    if "rated" in t: rows.sort(key=lambda x:-c.R[x["restaurant_id"]]["rating"])
    if browse and items and not merchant:
        rows=[row for row in rows if row["price"]*q<=cart["remaining"]]
    if "else" in t or "another" in t or "eligible" in t:
        omitted={x["id"] for x in items}
        if options: omitted.update(x["id"] for x in options["rows"])
        rows=[x for x in rows if x["id"] not in omitted]
    if browse and rows:
        if "restaurants" in t:
            unique={}
            for row in rows:
                unique.setdefault(row["restaurant_id"],row)
            rows=list(unique.values())
        choices=rows[:3]
        pending(dict(kind="options",version=cart["version"],rows=choices,args=args,term=term,cuisine=cuisine))
        return " · ".join(f"{i}. {x['name']} from {x['restaurant']} ₹{x['price']} ({x['eta_minutes']} min)" for i,x in enumerate(choices,1))+". Say “add the first one” to choose."
    if not rows:
        if browse:
            if options: pending(options)
            return f"No matching options with these filters in {cart['city']}. Try another dish or clear the filters in Explore."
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
    if not old: return await add_selected(rows[0],q,args)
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
                        try: answer=await reply(msg,call,emit,c.digest(request.state.token))
                        except c.Rule as e:
                            answer={
                                "EMPTY_CART":"Your basket is empty. Choose a dish in Explore first.",
                                "BUDGET_EXCEEDED":"That quantity exceeds your budget. Your basket is unchanged. Try fewer portions.",
                                "UNKNOWN_ALLERGEN":"I can only check listed allergens. Which ingredient should I exclude?",
                                "CANCELLATION_NOT_ALLOWED":"Preparation has started. You can still track the order.",
                                "INVALID_CONFIRMATION":"That preview is out of date. Review your basket again.",
                                "EXPIRED_CONFIRMATION":"That preview expired. Ask for a fresh preview before confirming.",
                                "STALE_CART":"Your basket changed. Check the updated quantities and try again.",
                                "ALLERGEN_CONFLICT":"That conflicts with your exclusions. Check the menu for alternatives."
                            }.get(str(e),"I couldn't complete that request. Check your basket and orders before trying again.")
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
