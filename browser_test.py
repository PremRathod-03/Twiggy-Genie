from playwright.sync_api import sync_playwright
from smoke import base


with sync_playwright() as p:
    browser=p.chromium.launch()
    for w,h in [(1280,900),(390,844)]:
        page=browser.new_page(viewport={"width":w,"height":h})
        page.set_default_timeout(20000 if base.startswith('https://') else 6000)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(base)
        page.click("#demo")
        page.locator(".suggestions button").first.click()
        page.wait_for_selector("#basket .card")
        assert "₹272" in page.inner_text("#basket")
        yes=page.get_by_role("button",name="Yes",exact=True)
        yes.wait_for()
        page.wait_for_function("!busy")
        page.fill("#text","preview")
        page.press("#text","Enter")
        yes.nth(1).wait_for()
        page.wait_for_function("!busy")
        yes.first.click()
        page.get_by_text("That preview is out of date",exact=False).wait_for()
        assert page.request.get(base+"/api/orders").json()==[]
        page.wait_for_function("!busy")
        yes.click()
        page.wait_for_function("document.querySelector('#tracking').textContent.includes('PLACED')")
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.click("#orders")
        page.get_by_text("Cancel order",exact=True).click()
        page.wait_for_function("document.querySelector('#tracking').textContent.includes('CANCELLED')")
        assert not errors, errors
        print("Browser passed",w,"speech recognition",page.is_visible("#voice"))
        page.close()
    browser.close()
