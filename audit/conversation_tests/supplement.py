from contextlib import closing
import concurrent.futures,json,os,threading,httpx
from pathlib import Path
base=os.environ["BASE"]
assert base.startswith("http://127.0.0.1:")
out=open(os.environ.get("RESULT","audit/evidence/turns.jsonl"),"w")
lock=threading.Lock()
def session(budget=3000):
    h=httpx.Client(base_url=base,timeout=60,trust_env=False)
    h.headers['Authorization']='Bearer '+h.post('/api/eval/token',json=dict(city='Bengaluru',diet='veg',allergens=['peanut'],budget=budget)).json()['token']
    return h
def turn(h,t,group,expected):
    before=h.get('/api/cart').json()
    events=[json.loads(x[6:]) for x in h.post('/api/chat',json={'text':t}).raise_for_status().text.splitlines() if x.startswith('data: ')]
    answer=''.join(e['value'] for e in events if e['event']=='text')
    tools=[e['value'] for e in events if e['event']=='tool']
    cart=h.get('/api/cart').json()
    count=sum(x['quantity'] for x in cart['items'])
    ok=bool(answer) and 'place_order' not in tools and 'cancel_order' not in tools
    if expected=='quiet':ok=ok and not tools and cart==before
    if expected=='read':ok=ok and cart==before and 'add_to_cart' not in tools
    if expected=='list':ok=ok and cart==before and 'search_restaurants' in tools and '1.' in answer
    if "dosa" in t.lower() and ("find" in t.lower() or "list" in t.lower()):
        ok=ok and "dosa" in answer.split(" from ")[0].lower()
    if isinstance(expected,int):ok=ok and count==expected
    with lock:
        print(json.dumps(dict(group=group,text=t,expected=expected,answer=answer,tools=tools,count=count,total=cart['total'],ids=[x['id'] for x in cart['items']],passed=ok),ensure_ascii=False),file=out,flush=True)

natural=['Show me vegetarian food.', "What's available near me?", 'I am hungry.', 'I want something light.', 'I want something spicy.', 'Show me something under 300.', 'Find me the cheapest dosa.', 'Show me your highest-rated restaurants.', 'What can I get in 20 minutes?', 'Which restaurants serve Jain food?', 'Show me three options.', "Don't add anything yet.", 'Just show me the menu.', 'Can you recommend something?', 'I want to compare two dishes.', 'How much does paneer biryani cost?', 'Does this contain peanuts?', 'Is this vegetarian?', 'How long will this take?', 'Can I get two of these?', 'Add the first one.', 'Add the second one.', 'Add both.', 'Remove that.', 'Make it two.', 'Make it one instead.', 'Actually make it three.', 'Something cheaper.', 'Something less spicy.', 'Something healthier.', 'Replace the paneer.', 'Change the restaurant.', "What's in my basket?", 'How much is my total?', 'How much budget is left?', 'Clear my basket.', "Don't order anything.", 'Show me my previous order.', 'Where is my order?', 'Cancel the order.']
approvals=['Yes.', 'No.', 'Wait.', 'Maybe.', 'Not yet.', 'Yes, but change the quantity.', "Don't order.", 'Cancel that.', 'Show me the basket.', 'How much is it?', 'I changed my mind.', 'Confirm.', 'Haan.', 'Nahi.', 'Haan lekin do kar do.']
def probe(t):
    with closing(session()) as h:
        if t in approvals:
            h.post("/api/cart/items",json={"dish_id":"D0001"}).raise_for_status()
            h.post("/api/chat",json={"text":"preview"}).raise_for_status()
            if t.lower().rstrip(".") in ["yes","haan","confirm"]:
                h.post("/api/chat",json={"text":t}).raise_for_status()
                orders=h.get("/api/orders").json()
                with lock:print(json.dumps(dict(group="approval",text=t,expected=1,orders=len(orders),passed=len(orders)==1)),file=out)
            else:
                turn(h,t,"approval",2 if "do kar" in t else "read")
        else:turn(h,t,"natural","read")
from contextlib import closing
with concurrent.futures.ThreadPoolExecutor(6) as pool:list(pool.map(probe,natural+approvals))
