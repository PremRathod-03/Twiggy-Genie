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
greetings="Hi|Hello|Hey|Hii|Hiii|Ho|Yo|Hey there|Good morning|Good afternoon|Good evening|Namaste|Hey Genie|How are you?|What's up?|Are you there?|Can you help me?|What can you do?|Who are you?|Thank you|Thanks|Okay|Bye|Good night|Hmm|Lol|Nice|Cool|I see|What is this?".split('|')
def greet(i):
    with closing(session({2:343,3:345}.get(i,3000))) as h:
        if i in range(1,7) or i==8:h.post('/api/cart/items',json=dict(dish_id='D0001')).raise_for_status()
        for t in greetings:
            if i==4:h.post('/api/chat',json=dict(text='preview'))
            if i==5:h.post('/api/cart/items',json=dict(dish_id='D0001',quantity=50))
            if i==6:h.post('/api/cart/items',json=dict(dish_id='D0010'))
            if i==7:h.post('/api/chat',json=dict(text='order from an unknown cafe'))
            if i==8 and t=='Hi':
                q=h.post('/api/orders/preview',json={}).json()
                h.post('/api/orders',json=dict(confirmation_id=q['confirmation_id'])).raise_for_status()
            turn(h,t,'greeting'+str(i),'quiet')
def sequence(case):
    group,steps=case
    with closing(session()) as h:
        for t,expect in steps:turn(h,t,group,expect)
cases=[]
for t in "asdfgh|xyz|123|0000|???|!!!|🦊|  |x|would you drive a truck|write an essay|I want|Ho there|could you help please|goodbye|is anyone listening|wait please|how's it going|maybe later|tell me about saturn|check my balance|what is in the cart|how much is remaining|my allergies please|check my diet|are my orders ready|don't buy the dosa|no thanks|never add rice|don't cancel my order|skip this|my budget please|how much left|who built you|what time is it|can I compare prices|is the shop open|what's the price of noodles|thank you so much|hey bhai".split('|')+['a'*800]:
    cases.append(('unseen',[(t,'read')]))
for t in "find dosa near me|show affordable breakfasts|list hot food|what snacks are available|which places have dosa|show me idli|compare spicy options|find meals within 45 minutes|show me jain options|recommend a vegetarian snack".split('|'):
    cases.append(('unseen',[(t,'list')]))
for i,steps in enumerate([
[('Show me vegetarian food', 'list'),('something spicy','list'),('Under 300','list'),('Show me three options','list'),('Add the second one',1),('what is my total','read'),('make it two','read'),('make it one',1),('show my basket','read'),("don't order yet",'quiet')],
[('I want something for dinner','list'),('Vegetarian','list'),('no dairy','list'),('less than 350','list'),('something else','read'),('show me a cheaper alternative','read'),('add that one',1)],
[('show food from Chaat Hub 1','list'),('add the first item',1),('show me Sweet Corner 85','list'),('add this dish','read'),('start new basket',1)],
[('make it two','read'),('a masala dosa',2)],
[('order a vegetarian meal',1),('yes, but add one more',2),('wait','quiet'),('remove the last item',0),('show me the final amount','read'),('confirm',0)],
[('show something spicy','list'),('actually forget that','quiet'),('hi','quiet'),('what can you do','quiet'),("what's in my basket",'read')],
[(s,'quiet') for s in ['hello','hi','how are you','okay','thanks']],
[('add a dosa',1),('what else does this restaurant have','list'),('add an eligible second dish',2),('add another eligible dish',3),('remove the second item',2),('make the first item two',3),("what's the final amount",'read')],
[('order something with peanuts',0),('okay, what can i have instead','list'),('show me two safe alternatives','list'),('add the first one',1),('hi','quiet')],
[('order idli',1),('make it three',3),('remove that',0)],
[('order dosa',1),('no',1),('yes',1)],
[('list dosa','list'),('add the third one',1)],
[('order idli',1),('add one more',2),('remove one',1)],
[('show me spicy food','list'),('is this vegetarian','read'),('add the first one',1)],
[('order dosa',1),('clear my basket',0),('preview',0)],
[('order dosa',1),("don't order",1),('confirm',1)],
[('order a dosa',1),('order 0 idli','read')],
[('show me idli','list'),('add both',2)],
[('add two dosa',2),('make it one instead',1)],
[('add a dosa',1),('preview',1),('maybe',1),('yes',1)],
[('order dosa',1),('change the restaurant','read')],
[('add dosa',1),('do kar do',2),('ek aur add karo',3),('ek hata do',2)],
[('order idli',1),('how long will this take','read')],
[('order dosa',1),('show my previous order','read')],
[('order dosa',1),('what is the total','read'),('thanks','quiet')]]):
    cases.append(('sequence'+str(i),steps))
for t in "Hi bhai|Kya available hai?|Kuch accha suggest karo|Mujhe veg khana chahiye|300 ke andar kuch spicy|Peanut nahi chahiye|Moongfali mat dalna|Do kar do|Ek aur add karo|Ek hata do|Thoda kam spicy|Kitna total hua?|Budget kitna bacha hai?|Abhi order mat karna|Haan lekin quantity change karo|Haan confirm karo|Nahi ruk jao|Order kahan hai?|Cancel kar do".split('|'):
    cases.append(('hinglish',[(t,1 if t.startswith('300') else 'read')]))
with concurrent.futures.ThreadPoolExecutor(10) as pool:
    list(pool.map(sequence,cases))
    if not os.getenv('SHORT'):list(pool.map(greet,range(10)))
