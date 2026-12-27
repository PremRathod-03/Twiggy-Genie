from pathlib import Path
import sys,os,secrets
sys.argv=['accounts','accounts']
exec(Path("audit/browser_tests/journey.py").read_text().split('email=secrets')[0])
assert base.startswith("http://127.0.0.1:")
def check(name,condition):
    record(name,condition)
    assert condition,name
def get(path):
    return p.request.get(base+"/api/"+path)
def logout():
    if not p.is_visible('#settings'):click('#prefs')
    click('#logout')
    p.wait_for_selector('#demo')
    check("logout",get('cart').status==401)
profiles=[("Bengaluru","veg","peanut",1000),("Hyderabad","nonveg","shellfish",2000),("Mumbai","jain","gluten",700)]
email=secrets.token_hex(9)+"@example.org"
password=secrets.token_urlsafe()
p.wait_for_selector('#demo')
for user,pwd in [("",password),("abc",password),(email,""),(email,"small")]:
    p.fill("[name=email]",user)
    p.fill("[name=password]",pwd)
    click('[value=signup]')
    check("invalid field",p.locator("#account :invalid").count()>0)
for i,profile_data in enumerate(profiles):
    if i:p=fresh()
    account(str(i)+email,password,'signup')
    profile(*profile_data)
    p.reload()
    p.wait_for_selector('#location:not(:empty)')
    check("persistent profile",profile_data[0] in p.inner_text('#location'))
    check("fresh cart",get('cart').json()['items']==[])
    check("fresh orders",get('orders').json()==[])
    if i==0:
        a=p
        say('add dosa')
        check('basket created',len(get('cart').json()['items'])==1)
        click('#prefs')
        click('#token')
        p.wait_for_selector('#secret:not(:empty)')
        token=p.inner_text('#secret')
        def auth():
            return p.request.get(base+'/api/cart',headers={'Authorization':'Bearer '+token}).status
        check("bearer",auth()==200)
        click('#revoke')
        p.wait_for_timeout(250)
        check("revocation",auth()==401)
        p.fill("[name=name]","  Sam  ")
        p.fill("[name=address]","  Test lane  ")
        click('#profile .primary')
        p.wait_for_selector('#settings',state='hidden')
        check("trim",get("profile").json()["name"]=="Sam")
        check("compatible save",len(get('cart').json()['items'])==1)
        click('#prefs')
        p.select_option('[name=city]','Pune')
        p.once("dialog",lambda d:d.dismiss())
        click('#profile .primary')
        p.wait_for_timeout(250)
        check("decline clear",get('profile').json()['city']=='Bengaluru' and get('cart').json()['total']>0)
        logout()
        p.go_back()
        check("back unauthenticated",get("profile").status==401)
        p.goto(base)
        account("0"+email,password,'signup')
        check("duplicate","registered" in p.inner_text("#notice"))
        account("0"+email,password+"bad",'login')
        check("incorrect password","Invalid login" in p.inner_text("#notice"))
        account("0"+email,password,'login')
        check("login restores",get('cart').json()['total']>0)
    else:logout()
p=a
p.context.clear_cookies()
click("#orders")
p.wait_for_selector("#demo")
check('expired session',get('cart').status==401)
click('#demo')
p.wait_for_selector('#login',state='hidden')
say('add dosa')
logout()
click('#demo')
p.wait_for_selector('#login',state='hidden')
check("demo isolation",get('cart').json()['total']==0)
check("old transcript cleared","add dosa" not in p.inner_text("#feed"))
browser.close()
