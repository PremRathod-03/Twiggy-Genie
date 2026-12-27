"""Keyboard navigation, external changes and concurrent receipts on an isolated account."""
import os
from playwright.sync_api import sync_playwright
base=os.environ["BASE"]
assert base.startswith("http://127.0.0.1:")
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page(viewport={"width":390,"height":844})
    p.goto(base)
    p.locator("#demo").click()
    p.wait_for_selector("#login",state="hidden")
    p.locator("#explore").press("Enter")
    p.locator('[data-restaurant="R001"] button').press("Enter")
    field=p.get_by_placeholder("Search this menu")
    field.fill("idli")
    p.wait_for_selector("#results .card:visible")
    assert all("Idli" in name for name in p.locator("#results .card:visible strong").all_text_contents())
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.locator("#jump").press("Enter")
    assert p.locator("#cart").evaluate("e=>e===document.activeElement")
    print("Mobile menu search, keyboard and focus passed")
    def post(path,body):
        r=p.request.post(base+"/api/"+path,data=body)
        assert r.ok,r.status
        return r.json()
    def add():
        version=p.request.get(base+"/api/cart").json()["version"]
        post("cart/items",dict(dish_id="D0001",expected_cart_version=version))
    add()
    p.wait_for_function("document.querySelector('#count').textContent==='1'",timeout=9000)
    stale=p.request.post(base+"/api/cart/items",data=dict(dish_id="D0001",expected_cart_version=0))
    assert stale.status==409
    print("External update and stale write rejection passed")
    def place():
        key=post("orders/preview",{})["confirmation_id"]
        return post("orders",dict(confirmation_id=key))["order_id"]
    older=place()
    add()
    latest=place()
    p.locator("#orders").press("Enter")
    p.wait_for_function("document.querySelectorAll('#history article').length===2")
    post("orders/"+older+"/cancel",{})
    p.wait_for_function("document.querySelectorAll('#history article')[1].textContent.includes('CANCELLED')",timeout=9000)
    print("Older receipt reflected external cancellation")
    p.locator("#home").press("Enter")
    p.fill("#text","hello")
    p.press("#text","Enter")
    p.wait_for_function("!busy")
    print("Speech recognition exposed",p.locator("#voice").is_visible())
    if p.get_by_text("Read",exact=True).count():
        p.get_by_text("Read",exact=True).click()
        p.wait_for_timeout(300)
        print("Synthesis voices, speaking",p.evaluate("[speechSynthesis.getVoices().length,speechSynthesis.speaking]"))
        if p.get_by_text("Stop reading",exact=True).count():p.get_by_text("Stop reading",exact=True).click()
    browser.close()
