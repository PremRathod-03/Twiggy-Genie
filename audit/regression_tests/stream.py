import os,httpx,time
base=os.environ['BASE']
assert base.startswith('http://127.0.0.1:')
with httpx.Client(base_url=base,timeout=15) as h:
    token=h.post('/api/eval/token',json=dict(city="Bengaluru",diet="veg")).json()['token']
    h.headers['Authorization']='Bearer '+token
    h.post('/api/cart/items',json=dict(dish_id='D0001')).raise_for_status()
    key=h.post('/api/orders/preview',json={}).json()['confirmation_id']
    oid=h.post('/api/orders',json=dict(confirmation_id=key)).json()['order_id']
    with h.stream('GET',f'/api/orders/{oid}/events') as r:
        lines=r.iter_lines()
        assert 'PLACED' in next(lines)
        h.post('/api/auth/logout').raise_for_status()
        start=time.monotonic()
        assert not any(x for x in lines)
        elapsed=time.monotonic()-start
        print("SSE closed after logout",round(elapsed,2),"seconds")
        assert elapsed<5
