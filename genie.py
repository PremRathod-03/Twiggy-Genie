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

# Bounded session-local discovery memory. Approval is always consumed separately.
from collections import OrderedDict
from datetime import datetime
from zoneinfo import ZoneInfo
from time import monotonic

contexts=OrderedDict()
def remember(session,version,**fields):
    contexts.pop(session,None)
    contexts[session]=dict(fields,version=version,until=monotonic()+900)
    if len(contexts)>2048:
        contexts.popitem(last=False)

def recall(session,version):
    state=contexts.get(session,{})
    if state.get("version")!=version or state.get("until",0)<monotonic():
        contexts.pop(session,None)
        return {}
    return state

def meal_period(now=None):
    zone=ZoneInfo("Asia/Kolkata")
    hour=(now or datetime.now(zone)).astimezone(zone).hour
    if 5<=hour<11: return "breakfast",("idli","dosa","upma","poha")
    if 11<=hour<16: return "lunch",("thali","rice","dal","biryani")
    if 16<=hour<19: return "evening snack",("chaat","vada","puri","samosa")
    if 19<=hour<23: return "dinner",("paneer","biryani","thali","dal")
    return "late-night",("khichdi","soup","idli","salad")

def option_state(rows,args,term,cuisine,version,rank=None):
    return dict(kind="options",version=version,rows=rows,args=args,term=term,cuisine=cuisine,rank=rank)

def select_pair(rows,limit):
    for index,left in enumerate(rows):
        for right in rows[index+1:]:
            if (left["restaurant_id"]==right["restaurant_id"] and
                left["name"].split(" (")[0]!=right["name"].split(" (")[0] and
                left["price"]+right["price"]<=limit):
                return left,right
    return None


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
food_words.update("get me order want a an some for with no without avoid allergic to and or under below within minutes spicy mild light meal snack lunch dinner breakfast vegetarian veg jain dessert something please less more hot sweet show affordable cost saving money cheapest inexpensive cheap value wallet tight budget low price quick hurry fast soon ratings popular best gentle stomach avoid heat less spend little pocket friendly economical save find suggest recommend compare options again shown previous earlier first second third last one those that this cheapest fastest better cheaper before looks good choose different another less more confused prefer middle center between shoestring easy on my in rush crowd favourite loved least expensive highly rated late quickest either dikhao jaldi sasta sasti kam teekha mujhe khana chahiye doosra dusra pehla teesra wahi kuch accha bina nahi karo bhai jaldi wala halki halka paise bachana".split())

def food_prompt(text):
    if re.search(r"[@:=/]|[a-z0-9_-]{20,}|\b(password|token|secret|key|bearer|otp|pin)\b",text):
        return ""
    return " ".join(word for word in re.findall(r"[a-z]+|[0-9]+",text)
                    if word in food_words or (word.isdigit() and len(word)<=4))

class Message(BaseModel):
    text:str=Field(min_length=1,max_length=800)
    approval_ref:str|None=None
    choice_ref:str|None=None

class Proposal(BaseModel,extra="forbid",strict=True):
    intent:Literal["discover","refine","reference","clarify"]|None=None
    reference:int|None=Field(None,ge=1,le=3)
    rank:Literal["price","rating","speed","mild"]|None=None
    dish:str=""
    cuisine:str=""
    exclusions:list[str]=[]
    quantity:int=Field(default=1,ge=1,le=50)
    max_total:int|None=Field(None,ge=0)
    max_eta_minutes:int|None=Field(None,ge=0)

async def interpret(text,context=None,metrics=None):
    key=os.getenv("GROQ_API_KEY")
    model=os.getenv("GROQ_MODEL")
    if metrics is None: metrics={}
    metrics.update(status="disabled")
    if not key or not model: return None
    text=food_prompt(text)
    if not text or provider_slots.locked():
        metrics.update(status="filtered" if not text else "busy")
        return None
    metrics.update(status="request",model=model)
    instruction=("Return a JSON object with explicit food filters only. Omit unknowns. "
                 "dish and cuisine are literal strings. exclusions is a list of allergens to avoid. "
                 "For a preference for economy, popularity, urgency or gentle food, use rank equal to price, rating, speed or mild respectively. "
                 "English or Hinglish. Use intent discover, refine, reference, or clarify. "
                 "For a referenced displayed option use reference (one-based integer). "
                 "If unclear use clarify. Jaldi means speed, sasta means price, halka means mild. "
                 "Never infer a dish from a generic meal. Use only keys intent, reference, dish, cuisine, exclusions and rank. Omit nulls. "
                 "Previous options in order: "+json.dumps(context or [],ensure_ascii=False))
    instruction+=(" Map the meaning, even when no dish is named. Examples of JSON responses: "
        'gentle for stomach -> {"intent":"discover","rank":"mild"}; '
        'on a shoestring -> {"intent":"discover","rank":"price"}; '
        'which is highest rated -> {"intent":"refine","rank":"rating"}; '
        'the middle of three -> {"intent":"reference","reference":2}. '
        "A choice between options is a reference even without the word option. "
        "For mild or light Hinglish food requests use rank mild. Never emit an order action.")
    try:
        async with provider_slots, httpx.AsyncClient(timeout=6,trust_env=False) as h:
            res=await h.post("https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization":"Bearer "+key},json={"model":model,"temperature":0,"max_completion_tokens":800,
                **({"reasoning_effort":"low"} if model.startswith("openai/gpt-oss-") else {}),
                "messages":[{"role":"system","content":instruction},{"role":"user","content":text}],
                "response_format":{"type":"json_object"}})
            if res.is_error:
                metrics.update(status="http_"+str(res.status_code))
                return None
            data=res.json()
            usage=data.get("usage") or {}
            metrics.update(input_tokens=usage.get("prompt_tokens"),output_tokens=usage.get("completion_tokens"),status="invalid")
            proposal=Proposal.model_validate_json(data["choices"][0]["message"]["content"])
            proposal.exclusions=c.normalize(proposal.exclusions)
            metrics.update(status="success")
            return proposal
    except httpx.HTTPError:
        metrics.update(status="network")
    except (ValueError,KeyError,IndexError,TypeError,AttributeError):
        metrics.update(status="invalid")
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
    if re.search(r"\b(?:forget|changed my mind|start over|new topic|reset filters|instead)\b",t):
        contexts.pop(session_id,None)
    last=pending()
    def save(value):
        pending(dict(value,session=session_id))
    if last and last.get("kind")=="options":
        last=None
    if last and last.get("session")!=session_id:
        last=None
    if msg.approval_ref and (not last or msg.approval_ref!=last.get("ref")):
        pending(last)
        return "That preview is out of date. Please use the latest preview."
    async def show(prior=None):
        q=await call("preview_order",**({"prior_confirmation_id":prior} if prior else {}))
        ref=c.secrets.token_hex(12)
        save(dict(key=q["confirmation_id"],stage=q["stage"],ref=ref,session=session_id))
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
            save(dict(kind="question"))
            return "Please review your cart first. Shall I show the preview?"
        if last["stage"]=="REVIEW_ONLY": return await show(last["key"])
        o=await call("place_order",confirmation_id=last["key"])
        await emit("order",o["order_id"])
        return f"Order placed for ₹{o['total']}. Follow delivery below."
    if t in {"what is your name","what's your name","your name"}:
        return "I’m Genie. You can still choose from your recent suggestions."
    if t in {"no","no wait","nahi","nahi ruk jao","no, wait","cancel","stop"} or re.search("do not order|don't order|not yet",t):
        return "Checkout stopped. Your basket is unchanged."
    if re.search(r"\b(?:do not|don't|dont|never|not|mat)\s+(?:please |ever )?(?:cancel|place|add|buy|remove|swap|replace|confirm|order|send|mangwa)\b",t):
        return "I paused checkout. Your cart and orders are unchanged."
    if re.fullmatch(r"(?:(?:hi|hey|hello|namaste|bhai|genie)[, ]+)?(?:kais[aei] (?:ho|hai|hain)|kya haal (?:hai|chaal hai)|sab badhiya)(?:[, ]+(?:aap|tum|bhai|genie))?",t):
        return "Main badhiya hoon, shukriya! Aap kaise ho? Aaj kya khane ka mann hai?"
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
    if t.startswith("make the remaining one "): t=t.replace("the remaining one","it")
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
    state=recall(session_id,cart["version"])
    options=state.get("options")
    if msg.choice_ref and (not options or options.get("ref")!=msg.choice_ref):
        return "Those choices have changed. Ask me to show the latest options."

    async def present(choices,args,term="",cuisine="",rank=None,count=1,operation="add"):
        selected=option_state(choices,args,term,cuisine,cart["version"],rank)
        selected.update(ref=c.secrets.token_hex(12),count=count,operation=operation)
        remember(session_id,cart["version"],options=selected)
        await emit("options",[x["id"] for x in choices])
        await emit("choices",dict(ref=selected["ref"],count=count,operation=operation,items=[
            dict(name=x["name"],price=x["price"],merchant=x["restaurant"],
                 switch=bool(items and x["restaurant_id"]!=items[0]["restaurant_id"]))
            for x in choices]))
        return " · ".join(f"{i}. {x['name']} from {x['restaurant']} ₹{count*x['price']} ({x['eta_minutes']} min)"
                          for i,x in enumerate(choices,1))

    async def affordable(row,count):
        merchant=row["restaurant_id"]
        remaining=cart["remaining"]
        args=dict(restaurant_id=merchant,max_price=remaining)
        matches=(await call("search_restaurants",**args,limit=500))["matches"]
        if matches:
            choices=sorted(matches,key=lambda x:x["price"])[:3]
            return f"With ₹{remaining} left, you can add one of these: "+await present(choices,args)
        reason=f"No eligible add-on at {row['restaurant']} fits the remaining ₹{remaining}."
        if len(items)!=1: return reason
        # Look for a full replacement without silently dropping the requested quantity.
        args=dict(max_total=cart["budget"])
        term=row["name"].split(" (")[0]
        for query in (term,""):
            rows=(await call("search_restaurants",query=query,quantity=count,limit=500,**args))["matches"]
            rows=[x for x in rows if x["restaurant_id"]!=merchant and
                  (not query or x["name"].split(" (")[0].casefold()==query.casefold())]
            if rows:
                choices=sorted(rows,key=lambda x:(x["price"],x["eta_minutes"]))[:3]
                change="the same dish" if query else "different dishes"
                return (reason+f" If you switch restaurants, here are options for {change}. "
                        f"Each price covers {count} portions. "+await present(choices,args,query,count=count))
        return reason+f" I couldn't find {count} affordable portions elsewhere either."

    # Resolve repeats against the basket before catalogue ranking can change the variant.
    repeat=re.fullmatch(r"(?:please )?(?:add |get me |i want )?(?:another|one more)(?: (.+?))?(?: please)?",t)
    if repeat and items:
        name=repeat[1] or "one"
        if name in ("one","of those","of the same","same"):
            matches=items
        else:
            matches=[x for x in items if re.search(r"\b"+re.escape(name)+r"(?!\w)",x["name"].casefold())]
        if len(matches)>1:
            return "Which dish should I repeat? Use + beside the exact item in your basket."
        if matches:
            row=matches[0]
            count=row["quantity"]+1
            total=cart["total"]+row["price"]
            if count>50: return "You can have up to 50 portions of one dish."
            if total>cart["budget"]:
                return (f"{count} × {row['name']} at ₹{row['price']} each would bring your basket to "
                        f"₹{total}, ₹{total-cart['budget']} over your ₹{cart['budget']} limit. "
                        "Your basket is unchanged. "+await affordable(row,count))
            await call("add_to_cart",dish_id=row["id"],quantity=1,expected_cart_version=cart["version"])
            return await show()
    if "saved" in state and re.search(r"\b(?:save|saved|saving|unchanged|same quantity)\b",t):
        return f"I kept the quantity at {state['quantity']}. You saved ₹{state['saved']}. Your total is ₹{cart['total']}."
    if re.search(r"\b(?:save|saved|saving)\b",t) and "how much" in t:
        return "I don’t have a recent price change to compare. Which dish do you mean?"
    if t=="double it":
        if len(items)!=1: return "Which dish would you like to double?"
        t=f"make it {items[0]['quantity']*2}"
    if re.fullmatch(r"(?:i need|i want|add) (?:\d+|one|two|three) portions?",t):
        save(dict(kind="clarify",context="order "+t.split()[-2]))
        return "Which dish should I add?"
    if re.search(r"\b(?:dikhao|dikha do)\b",t): t="show "+t
    if t.startswith("add the cheapest") and "side" in t and not items: return "Which restaurant should I use for the side?"
    if "from this restaurant" in t and items:
        t=t.replace("from this restaurant","")
    if "from this restaurant" in t and not items:
        return "Which restaurant would you like to browse?"
    if "cheapest" in t and "side" in t and items:
        if cart["remaining"]<=0:return "You have no remaining budget. Keep your basket or remove a dish first."
        t="add cheapest eligible side"
    if options and options["rows"]:
        rows=options["rows"]
        count=options.get("count",1)
        compare=re.fullmatch(r"(?:which|what)(?: one)?(?: is|'s)?(?: the)? (cheapest|fastest|mildest|highest rated)(?: one| option)?",t)
        if compare:
            key={"cheapest":"price","fastest":"eta_minutes","mildest":"spice_level","highest rated":"rating"}[compare[1]]
            pick=max if key=="rating" else min
            index=pick(range(len(rows)),key=lambda i:rows[i][key])
            state["selected"]=index
            row=rows[index]
            return (f"Option {index+1} is {compare[1]} among those shown. {row['name']} from {row['restaurant']} "
                    f"₹{row['price']*count} for {count}, {row['eta_minutes']} min, rating {row['rating']}, "
                    f"spice {row['spice_level']}/5. Say “add that one” to choose it.")
        if t in {"why","why this","why that one","why did you recommend this","compare them","compare these"}:
            return " · ".join(f"{i}. {x['name']} at {x['restaurant']} costs ₹{count*x['price']} for {count}, "
                              f"{x['eta_minutes']} min, rating {x['rating']}, spice {x['spice_level']}/5"
                              for i,x in enumerate(rows,1))
    if options and ("between the first and third" in t or "middle one" in t):
        if len(options["rows"])!=3:
            return "Which displayed option did you mean?"
        remember(session_id,cart["version"],options=options,selected=1)
        return f"The middle option is {options['rows'][1]['name']}. Say “add that one” to select it."
    if options and re.search(r"\b(?:looks good|i like|prefer that)\b",t):
        chosen=next((i for i,w in enumerate(("first","second","third")) if w in t),None)
        if chosen is None or chosen>=len(options["rows"]):return "Which option did you mean?"
        remember(session_id,cart["version"],options=options,selected=chosen)
        return f"{options['rows'][chosen]['name']} is selected. Say “add that one” to put it in your basket."
    if re.fullmatch(r"(?:pehla|doosra|dusra|teesra) add karo",t):
        t="add "+dict(pehla="first",doosra="second",dusra="second",teesra="third")[t.split()[0]]
    async def add_selected(row,count,limits,second=""):
        edit=dict(dish_id=row["id"],quantity=count,expected_cart_version=cart["version"],constraints=args_subset(limits))
        if items and row["restaurant_id"]!=items[0]["restaurant_id"]:
            if second: return "Switch restaurants with one dish first. Your basket is unchanged."
            ref=c.secrets.token_hex(12)
            save(dict(kind="switch",edit=dict(edit,operation="switch"),ref=ref))
            await emit("switch",ref)
            return f"Replace your basket from {items[0]['restaurant']} with {count} × {row['name']} from {row['restaurant']} for ₹{count*row['price']}? Say “start new basket” or “keep current basket”."
        cost=count*(row["price"]+(c.D[second]["price"] if second else 0))
        if cost>cart["remaining"]:
            return f"Adding ₹{cost} to ₹{cart['total']} exceeds ₹{cart['budget']} by ₹{cost-cart['remaining']}. Your basket is unchanged. Try an item up to ₹{cart['remaining']}."
        if second: edit.update(operation="pair",replace_dish_id=second)
        await call("add_to_cart",**edit)
        return await show()

    # A named order states a target quantity. Only explicit additions increment it.
    async def choose(row,count,limits,operation):
        if operation=="set":
            await call("add_to_cart",dish_id=row["id"],quantity=count,operation="set",
                       expected_cart_version=cart["version"],constraints=args_subset(limits))
            return await show()
        return await add_selected(row,count,limits)

    if options and options.get("operation")=="set" and re.fullmatch(r"add (?:the )?(first|second|third) one",t):
        index=("first","second","third").index(t.split()[-2])
        if index>=len(options["rows"]):return "Which displayed item did you mean?"
        return await choose(options["rows"][index],options["count"],options["args"],"set")
    if options and re.fullmatch(r"(?:the )?(?:large|regular|small|combo|special)(?: one)?(?: please)?",t):
        variant=next(word for word in t.split() if word in {"large","regular","small","combo","special"})
        matching=[x for x in options["rows"] if f"({variant})" in x["name"].casefold()]
        if len(matching)!=1:return "Please choose the exact item from the displayed options."
        return await choose(matching[0],options.get("count",1),options["args"],options.get("operation","add"))

    named=re.fullmatch(r"(?:please )?(order|add|get me) (\d+|one|two|three|four|five|ten) (more )?(.+?)(?: in total| total| please)?",t)
    if named:
        verb,number,more,requested=named.groups()
        count=int(number) if number.isdigit() else WORDS[number]
        if not 1<=count<=50:return "Choose between 1 and 50 portions."
        request,_,place=requested.partition(" from ")
        sizes={"large","regular","special","combo","small"}
        size=next((w for w in request.split() if w in sizes),None)
        family=" ".join(w for w in request.split() if w!=size)
        def matches_dish(row):
            name=row["name"].casefold()
            base=name.split(" (")[0]
            return (family in (base,base+"s",base+"es") and
                    (not place or place==row["restaurant"].casefold()) and
                    (not size or f"({size})" in name))
        existing=[row for row in items if matches_dish(row)]
        if existing:
            op="add" if more or (verb=="add" and not t.endswith(" total")) else "set"
            if len(existing)==1:
                return await choose(existing[0],count,{},op)
            summary=await present(existing[:3],{},count=count,operation=op)
            return "Which basket item do you mean? "+summary

    if re.search(r"\badd (?:the )?(?:first|second|third|fourth)\b",t):
        if not options:return "Which list should I use? Ask me to show options first."
        ordinals=[w for w in t.split() if w in ("first","second","third","fourth")]
        indices=[("first","second","third","fourth").index(w) for w in ordinals]
        if not indices or len(set(indices))!=len(indices) or len(indices)>2 or max(indices)>=len(options["rows"]):
            return "Please choose one or two available options."
        requested=dish_terms(t)
        selected=[options["rows"][i] for i in indices]
        if requested and any(requested not in x["name"].lower() for x in selected):
            return "That option doesn't match the requested dish. Which item did you mean?"
        if len(selected)==2 and options.get("count",1)>1:
            return "Choose one replacement for the whole basket."
        if len(selected)==2 and selected[0]["restaurant_id"]!=selected[1]["restaurant_id"]:
            return "Those choices are from different restaurants. Which one should I add?"
        return await add_selected(selected[0],options.get("count",1),options["args"],selected[1]["id"] if len(selected)==2 else "")

    if re.search(r"\b(?:contains?|allergens?|is this|how long|delivery time|what.*ingredients)\b",t):
        rows=options["rows"] if options and options["rows"] else items
        ordinal=next((i for i,w in enumerate(("first","second","third","fourth")) if re.search(r"\b"+w+r"\b",t)),None)
        index=ordinal if ordinal is not None else state.get("selected",0 if len(rows)==1 else None)
        if index is None or index>=len(rows): return "Which dish should I check?"
        row=rows[index]
        if options and options["rows"]: state["selected"]=index
        return f"{row['name']} · {row['veg_type']} · {row['eta_minutes']} min · Listed allergens: {', '.join(row['allergens']) or 'none'}. Check with the restaurant for other ingredients."
    if re.fullmatch(r"(?:please )?(?:add|choose|take|i'll take|can i get|give me) (?:the )?(?:(?:first|second|third|that|this|both|two of these|1st|2nd|3rd|option [123])(?: one| dish| item| options| of them)?)(?: please)?",t):
        if not options: return "Please show me the dishes first. Which food should I look for?"
        rows=options["rows"]
        index=2 if re.search("third|3rd|option 3",t) else 1 if re.search("second|2nd|option 2",t) else state.get("selected",0)
        if index>=len(rows) or ("both" in t and len(rows)<2): return "Please choose an available option."
        if options.get("operation")=="set":
            if "both" in t:return "Choose one basket item to update."
            return await choose(rows[index],options["count"],options["args"],"set")
        if "both" in t and rows[0]["restaurant_id"]!=rows[1]["restaurant_id"]:
            return "Those options come from different restaurants. Choose one to start a basket."
        if "both" in t and options.get("count",1)>1: return "Choose one replacement for the whole basket."
        if "both" in t or re.search(r"\b(?:first|1st|option 1)\b",t): index=0
        return await add_selected(rows[index],2 if "two of" in t else options.get("count",1),options["args"],rows[1]["id"] if "both" in t else "")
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
    if t=="something nice":
        save(dict(kind="clarify",context=""))
        return "Would you like a full meal or a snack?"
    if t.startswith("order from "): browse=False
    if t.startswith(("i want a ","i want an ")) and not dish_terms(t): browse=True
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
        if "cheaper" in t and options["rows"]: args["max_price"]=options["rows"][0]["price"]-1
    if q is not None and not 1<=q<=50: return "Please choose 1 to 50 portions."
    if re.search(r"\ballerg|\bwithout\b|\bno \w+|[- ]free\b",t) and not args["exclude_allergens"]:
        return "Which ingredient should I exclude? I can only check listed allergens."
    old=None
    if edit:
        source=t.split(" for ")[0]
        lines=[x for x in items if any(w in source for w in x["name"].lower().split() if len(w)>3)]
        if "expensive" in t and items:
            old=max(items,key=lambda x:x["price"])
            if sum(x["price"]==old["price"] for x in items)>1:return "Those dishes cost the same. Which one should I replace?"
        elif len(items)==1: old=items[0]
        elif "last" in t and items: old=items[-1]
        elif "first" in t and items: old=items[0]
        elif "second" in t and len(items)>=2: old=items[1]
        elif len(lines)==1: old=lines[0]
        if not old:
            if q and not items: save(dict(kind="clarify",context=f"order {q}"))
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
    if "from " in t and not merchant and not edit and not re.search(r"from (?:the |my )?(?:cart|basket|menu|list)",t):
        return "I couldn't verify that restaurant. Which restaurant did you mean?"
    if not browse and not edit and not merchant and not dish_terms(t) and not re.search(r"\b(?:order|get me|add|mangwa|meal|dinner|lunch|food|snack|breakfast|dessert|chinese|spicy|under|usual|repeat|last time|eligible|another)\b",t):
        if len(food_prompt(t).split())>=2: browse=True
        else:return "Would you like to browse dishes with those preferences?"
    if not browse and not edit and not merchant and not dish_terms(t) and len(args)==1 and not re.search(r"\b(?:usual|last time|repeat|meal|snack|food|lunch|dinner|breakfast|dessert|mangwa|eligible|another)\b",t):
        return "I can help find food, edit your basket or track an order. What would you like?"
    proposal=None
    if not merchant and not edit and "usual" not in t:
        metrics={}
        context=[dict(name=x["name"],price=x["price"],minutes=x["eta_minutes"]) for x in options["rows"]] if options else []
        proposal=await interpret(prompt,context,metrics)
        await emit("provider",metrics)
        await emit("mode","Groq" if proposal else "Local rules")
        if proposal and proposal.intent=="reference" and not options:
            return "Which dishes should I show first? I don’t have a current list."
        if proposal and options and (proposal.intent=="reference" or proposal.reference is not None):
            if not proposal.reference or proposal.reference>len(context):
                return "Which displayed option did you mean?"
            index=proposal.reference-1
            remember(session_id,cart["version"],options=options,selected=index)
            return f"Do you mean {context[index]['name']} at ₹{context[index]['price']}? Say “add that one” to select it."
        if proposal and proposal.intent=="clarify" and not dish_terms(t) and len(args)==1 and not browse:
            return "Would you like a meal or a snack?"
        if proposal and proposal.intent in ("discover","refine") and not re.search(r"\b(?:add|order|get me|mangwa|please)\b",t) and not dish_terms(t) and not re.search(r"\b(?:food|meal|dinner|lunch|dessert|spicy)\b",t):
            browse=True
    else:
        await emit("mode","Deterministic")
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
    target=re.split(r" (?:for|with) ",prompt)[-1] if swap else prompt
    if merchant: args["restaurant_id"]=merchant["id"]
    elif "from " in t: return "I couldn't verify that restaurant. Which restaurant did you mean?"
    if items and not merchant and not (browse and ("instead" in t or (options and "restaurant_id" not in options["args"]))): args.setdefault("restaurant_id",items[0]["restaurant_id"])
    term=dish_terms(target)
    variant=next((w for w in target.split() if w in {"regular","large","small","combo","special"}),None)
    if term and variant: term+=" "+variant
    cuisine=next((v for v in sorted({r["cuisine"] for r in c.R.values()}) if v.lower() in t),"")
    if "dessert" in t: cuisine="Desserts"
    if proposal:
        if not term and not cuisine and not merchant and proposal.dish and proposal.dish.lower() in prompt and proposal.dish.lower() in {x["name"].lower().split(" (")[0] for x in c.D.values()}:
            term=proposal.dish
        if not term and proposal.cuisine in {r["cuisine"] for r in c.R.values()} and proposal.cuisine.lower() in prompt:
            cuisine=cuisine or proposal.cuisine
    if t.strip() in {"snack","a snack"}: cuisine="Street Food"
    if browse and options and ("instead" in t or (term and term!=options["term"])):
        options=None
    if options and browse and not merchant and not term and not cuisine:
        term,cuisine=options["term"],options["cuisine"]
    if not (browse or term or cuisine or merchant or swap or len(args)>1 or re.search("meal|lunch|dinner|snack|breakfast|another|eligible",t)):
        save(dict(kind="clarify",context=""))
        return "Would you like a full meal or a snack?"
    q=q or (old["quantity"] if old else 1)
    rows=(await call("search_restaurants",query=term,cuisine=cuisine,quantity=q,limit=500,**args))["matches"]
    if term:
        rows=[x for x in rows if all(word in x["name"].casefold() for word in term.casefold().split())]
    if variant and term:
        rows=[x for x in rows if f"({variant})" in x["name"].casefold()]
    if not browse and not old and term and not variant and re.match(r"^(?:please )?(order|add|get me) ",t):
        exact=[x for x in rows if x["name"].split(" (")[0].casefold()==term]
        if exact:
            rows=exact
            variants={}
            for x in rows:
                variants.setdefault(x["name"],x)
            if len(variants)>1 or " (" in rows[0]["name"]:
                summary=await present(list(variants.values())[:3],args,term,cuisine,count=q)
                return f"Which version would you like? Quantity: {q}. "+summary
    if old:
        rows=[x for x in rows if x["id"]!=old["id"] and not ("swap the paneer" in t and "paneer" in x["name"].lower())]
    if re.search("meal|lunch|dinner|light|snack|breakfast",t):
        rows.sort(key=lambda x:(c.R[x["restaurant_id"]]["cuisine"]=="Desserts",
                  not bool(re.search("salad|idli|khichdi|upma|sprouts",x["name"],re.I)) if "light" in t else False))
    explanation=""
    rank=proposal.rank if proposal else None
    if "fastest" in t or "jaldi" in t: rank="speed"
    if "sasta" in t or "cheapest" in t or "affordable" in t: rank="price"
    if not rank and options: rank=options.get("rank")
    if options and options["rows"] and rank and re.search(r"which (?:one|is)",t):
        displayed={x["id"] for x in options["rows"]}
        rows=[x for x in rows if x["id"] in displayed]
    if browse and rank:
        ranking={
            "price":lambda x:x["price"],
            "rating":lambda x:-x["rating"],
            "speed":lambda x:x["eta_minutes"],
            "mild":lambda x:x["spice_level"]
        }
        rows.sort(key=ranking[rank])
        await emit("mode","Sorted by "+rank)
        explanation={"price":"Lowest prices first. ","speed":"Fastest arrivals first. ",
                     "rating":"Highest rated first. ","mild":"Lower spice first. "}[rank]
    if re.search("cheapest|least expensive|lowest price|affordable|cheap food|tight budget",t): rows.sort(key=lambda x:x["price"])
    if "rated" in t: rows.sort(key=lambda x:-c.R[x["restaurant_id"]]["rating"])
    if browse and items and not merchant:
        rows=[row for row in rows if row["price"]*q<=cart["remaining"]]
    if "side" in t.split():
        rows=[row for row in rows if row["price"]<=cart["remaining"] and
              re.search(r"raita|naan|roti|papad|fries|salad|soup|bread",row["name"],re.I)]
        if not rows: return f"No eligible side within ₹{cart['remaining']} at this restaurant. Your basket is unchanged."
    if "alternatives" in t and options:
        seen={row["id"] for row in options["rows"]}
        rows=[row for row in rows if row["id"] not in seen]
    if "else" in t or "another" in t or "eligible" in t:
        omitted={x["id"] for x in items}
        if options and "else" in t: omitted.update(x["id"] for x in options["rows"])
        rows=[x for x in rows if x["id"] not in omitted]
    if browse and not rank and not term and not cuisine and not merchant and not re.search("rated|cheap|light|spicy|teekha|tikha|snack|breakfast|lunch|dinner",t):
        period,foods=meal_period()
        def suitable(row):
            return any(food in row["name"].lower() for food in foods)
        if any(map(suitable,rows)):
            rows.sort(key=lambda x:not suitable(x))
            explanation=f"At this hour in India, I’ve highlighted {period} choices. "
    if browse and rows:
        if "restaurants" in t:
            unique={}
            for row in rows:
                unique.setdefault(row["restaurant_id"],row)
            rows=list(unique.values())
        choices=rows[:3]
        if re.search(r"\b(?:three|3) (?:options|choices|dishes)\b",t) and choices and not rank:
            compatible=[r for r in rows if r["restaurant_id"]==choices[0]["restaurant_id"]]
            if len(compatible)>=3: choices=compatible[:3]
        summary=await present(choices,args,term,cuisine,rank)
        return explanation+summary+". Say “add the first one” to choose."
    if not rows:
        if browse:
            remember(session_id,cart["version"],options=option_state([],args,term,cuisine,cart["version"],rank))
            return f"No matching options with these filters in {cart['city']}. Try another dish or clear the filters in Explore."
        if q>1:
            return f"No eligible match for {q} portions within ₹{min(cart['budget'],args.get('max_total',cart['budget']))} in {cart['city']}. Would you like to try a different dish?"
        if cuisine=="Desserts":
            return "I couldn't find a dessert matching your limits. Would you like a savoury snack instead?"
        alt=(await call("search_restaurants",limit=1,**args))["matches"]
        if alt and not old:
            save(dict(kind="alternative",edit=dict(dish_id=alt[0]["id"],quantity=1,
                    expected_cart_version=cart["version"],constraints=args_subset(args))))
        if old: return "I couldn't find a qualifying replacement. Your original dish is still in the basket."
        tip=f" Try {alt[0]['name']} at ₹{alt[0]['price']} instead?" if alt else " Would you like another option?"
        if "prawn" in term or "egg" in term:
            return f"No eligible match for {term} with your current restrictions."+tip
        return f"No eligible local match within ₹{min(cart['budget'],args.get('max_total',cart['budget']))} and your dietary limits."+tip
    if not old and q==2 and re.search(r"\b(?:dishes|different|distinct)\b",t):
        pair=select_pair(rows,cart["remaining"])
        if not pair:return "I couldn't find two different dishes at one restaurant within your budget. Would two portions work?"
        return await add_selected(pair[0],1,args,pair[1]["id"])
    if not old: return await add_selected(rows[0],q,args)
    changed=await call("add_to_cart",dish_id=rows[0]["id"],quantity=q,operation="replace" if old else "add",
               replace_dish_id=old["id"] if old else "",expected_cart_version=cart["version"],constraints=args_subset(args))
    if cart["total"]>=changed["total"]:
        remember(session_id,changed["version"],saved=cart["total"]-changed["total"],quantity=q)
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
