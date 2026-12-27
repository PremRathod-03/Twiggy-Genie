import os,secrets,httpx,sqlite3,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from evaluate import chat
base=os.environ["BASE"]
assert base.startswith("http://127.0.0.1:")
with httpx.Client(base_url=base,timeout=30) as h:
    def get():return h.get('/api/cart').json()
    def reject(action,r,code):
        print(action,"expected",code,"observed",r.status_code,flush=True)
        assert r.status_code==code
    cred=dict(email=secrets.token_hex(8)+'@example.org',password=secrets.token_urlsafe())
    reject('invalid address',h.post('/api/auth/signup',json=cred|{'email':'bad email'}),422)
    h.post('/api/auth/signup',json=cred).raise_for_status()
    h.patch('/api/profile',json=dict(budget=3000)).raise_for_status()
    h.post('/api/cart/items',json=dict(dish_id='D0001')).raise_for_status()
    original=get()
    for changes in [dict(city='Pune'),dict(budget=1),dict(allergens=['unlisted']),dict(address='   '),dict(budget=-1)]:
        reject(str(changes),h.patch('/api/profile',json=changes),409 if changes.get('city') or changes.get('budget')==1 else 422)
        assert original==get()
    key=h.post('/api/orders/preview',json={}).json()['confirmation_id']
    h.patch('/api/profile',json={'address':'Second lane'}).raise_for_status()
    reject('old address',h.post('/api/orders',json=dict(confirmation_id=key)),409)
    old=get()['version']
    h.post('/api/cart/items',json=dict(dish_id='D0004')).raise_for_status()
    reject('old profile clear',h.patch('/api/profile',params={'clear_version':old},json={'budget':1}),409)
    assert len(get()['items'])==2
    chat(h,'preview')
    with httpx.Client(base_url=base,timeout=20) as other:
        other.post('/api/auth/login',json=cred).raise_for_status()
        assert 'place_order' not in chat(other,'yes')[1]
        assert not other.get('/api/orders').json()
        print("different session cannot approve")
        h.delete('/api/tokens').raise_for_status()
        reject('revoked session',other.get('/api/cart'),401)
    assert 'place_order' not in chat(h,'yes')[1]
    assert 'place_order' in chat(h,'yes')[1]
    reject('logout',h.post('/api/auth/logout'),200)
    reject('expired cookie',h.get('/api/orders'),401)
    h.post('/api/auth/login',json=cred).raise_for_status()
    assert len(h.get('/api/orders').json())==1
    print("receipt retained after login")
