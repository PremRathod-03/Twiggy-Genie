import sys
from pathlib import Path
sys.argv=['recovery','recovery']
exec(Path("audit/browser_tests/journey.py").read_text().split('email=secrets')[0])
assert base.startswith("http://127.0.0.1:")
click('#demo')
p.wait_for_selector('#login',state='hidden')
profile("Bengaluru","veg","",3000)
click("#explore")
click('[data-restaurant="R001"] button')
for i in range(3):
    click('#results .card button.primary')
    p.wait_for_function(f"document.querySelector('#count').textContent=='{i+1}'")
def cart():return p.request.get(base+'/api/cart').json()
snapshot=cart()
assert len(snapshot["items"])==3
assert all(x['restaurant_id']=='R001' for x in snapshot['items'])
record("triple",snapshot["total"],snapshot['remaining'],snapshot['eta_minutes'])
p.reload()
p.wait_for_selector('[data-restaurant="R001"] button')
assert cart()==snapshot
click('[data-restaurant]:not([data-restaurant="R001"]) button')
click('#results .card button.primary')
p.wait_for_selector('#switch')
click('#replace')
p.wait_for_function("document.querySelector('#count').textContent=='1'")
assert cart()['items'][0]['restaurant_id']!='R001'
record("switch accepted")
p.once('dialog',lambda d:d.accept())
click('#basket button:has-text("Clear basket")')
p.wait_for_function("document.querySelector('#count').textContent=='0'")
click("#home")
p.route("**/api/chat",lambda route:route.abort(),times=1)
say("order dosa")
assert 'interrupted' in p.inner_text("#feed") and cart()['total']==0
say("order dosa")
assert cart()['total']>0
p.reload()
p.wait_for_selector('#basket .card')
p.locator('#basket button:has-text("+")').first.dblclick()
p.wait_for_timeout(500)
record("double click",cart()['items'][0]['quantity'])
assert cart()['items'][0]['quantity']==2
click('#prefs')
p.fill('[name=allergens]','unlisted')
click('#profile .primary')
p.wait_for_timeout(250)
assert p.is_visible('#settings') and p.inner_text('#notice')
p.fill('[name=allergens]',' Peanut, DAIRY ')
p.fill('[name=budget]','-1')
assert p.locator('#profile :invalid').count()>0
p.fill('[name=budget]','1000')
p.once('dialog',lambda d:d.accept())
click('#profile .primary')
p.wait_for_selector('#settings',state='hidden')
assert p.request.get(base+'/api/profile').json()['allergens']==['dairy','peanut']
record("voice API",p.is_visible("#voice"),"TTS API",p.evaluate("'speechSynthesis' in window"))
if p.is_visible("#voice"):
    click("#voice")
    p.wait_for_timeout(1000)
    record("speech recognition result",p.inner_text("#notice") or "no transcript confirmed")
if p.get_by_text("Read",exact=True).count():
    click("text=Read")
    record("speech synthesis speaking",p.evaluate("speechSynthesis.speaking"))
record("recovery passed")
browser.close()
