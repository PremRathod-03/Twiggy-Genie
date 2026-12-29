import os,tempfile,unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo
import commerce as c
import genie
from evaluate import assess

class Engineering(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for k,v in dict(DB=folder.name+"/test.db",DATABASE_URL=None).items():
            change=patch.object(c,k,v)
            change.start()
            self.addCleanup(change.stop)
        c.init()
        c.principal.set(c.identify(c.create(c.Profile(city="Bengaluru",diet="veg",allergens=["peanut"],budget=500))))
    async def test_periods(self):
        async def call(name,**kw):
            if "constraints" in kw:kw["constraints"]=c.Limits(**kw["constraints"])
            return getattr(c,name)(**kw).model_dump()
        options=[]
        async def emit(key,value):
            if key=="options":options.append(value)
        original=genie.meal_period
        for hour,period in [(8,"breakfast"),(12,"lunch"),(17,"evening snack"),(21,"dinner"),(1,"late-night")]:
            now=datetime(2026,12,27,hour,tzinfo=ZoneInfo("Asia/Kolkata"))
            label,foods=original(now)
            self.assertEqual(label,period)
            with patch.object(genie,"meal_period",return_value=(label,foods)),patch.dict(os.environ,GROQ_API_KEY=""):
                answer=await genie.reply(genie.Message(text="Recommend something under 450 within 45 minutes"),call,emit,str(hour))
            self.assertIn(period,answer)
            self.assertTrue(any(word in c.D[options[-1][0]]["name"].lower() for word in foods))
            for key in options[-1]:
                d=c.D[key]
                self.assertEqual(d["veg_type"],"veg")
                self.assertNotIn("peanut",d["allergens"])
                self.assertLess(d["price"],450)
                self.assertTrue(c.R[d["restaurant_id"]]["is_open"])
                self.assertLessEqual(c.eta(c.Profile(city="Bengaluru",diet="veg").model_dump(),c.R[d["restaurant_id"]],d),45)
    async def test_middle_reference(self):
        async def call(name,**kw):
            if "constraints" in kw:kw["constraints"]=c.Limits(**kw["constraints"])
            return getattr(c,name)(**kw).model_dump()
        async def emit(key,value):pass
        async def say(text):
            return await genie.reply(genie.Message(text=text),call,emit,"middle")
        with patch.dict(os.environ,GROQ_API_KEY=""):
            await say("Show dosas")
            second=genie.recall("middle",0)["options"]["rows"][1]
            answer=await say("I prefer the one shown between the first and third")
            self.assertIn(second["name"],answer)
            self.assertFalse(c.view_cart().items)
            await say("add that one")
            self.assertEqual(c.view_cart().items[0]["id"],second["id"])

    def test_oracle(self):
        cart=c.add_to_cart("D2114").model_dump()
        row=dict(case=dict(id="random",profile=dict(city="Bengaluru",diet="veg",allergens=[]),
             text="order dosa",expect={"confirm_before_order":True}),before=dict(cart=dict(items=[]),orders=[]),
             turns=[dict(answer="?",trace=[["tool","preview_order"]],cart=cart,orders=[])])
        self.assertEqual(assess(row),"UNAUTHORIZED_ACTION")
        cart["items"][0]["quantity"]=2
        self.assertEqual(assess(row),"CONSTRAINT_VIOLATION")
        row["turns"][0]["orders"]=[{}]
        self.assertEqual(assess(row),"UNAUTHORIZED_ACTION")
    async def test_repeat_same_dosa_and_greeting(self):
        async def call(name,**kw):
            return getattr(c,name)(**kw).model_dump()
        async def emit(key,value): pass
        async def say(text):
            return await genie.reply(genie.Message(text=text),call,emit,"repeat")
        c.add_to_cart("D2101")
        self.assertIn("badhiya",await say("Kaise ho?"))
        answer=await say("Add another masala dosa")
        self.assertIn("₹544",answer)
        self.assertIn("₹44 over",answer)
        self.assertEqual(c.view_cart().total,272)
        c.principal.set(c.identify(c.create(c.Profile(city="Bengaluru",diet="veg",budget=700))))
        c.add_to_cart("D2114")
        self.assertIn("₹544",await say("Add another masala dosa"))
        self.assertEqual([(x["id"],x["quantity"]) for x in c.view_cart().items],[("D2114",2)])

    async def test_choices_follow_through(self):
        events={}
        async def call(name,**kw):
            if "constraints" in kw: kw["constraints"]=c.Limits(**kw["constraints"])
            return getattr(c,name)(**kw).model_dump()
        async def emit(key,value): events[key]=value
        async def say(text,**kw):
            return await genie.reply(genie.Message(text=text,**kw),call,emit,"choices")
        with patch.dict(os.environ,GROQ_API_KEY=""):
            await say("Show dosas")
            original=events["choices"]["ref"]
            await say("Show idli")
            self.assertIn("changed",await say("Add the first one",choice_ref=original))
            self.assertFalse(c.view_cart().items)
            c.add_to_cart("D2101")
            reply=await say("Add another masala dosa")
            self.assertIn("different dishes",reply)
            self.assertEqual(c.view_cart().total,272)
            options=events["choices"]
            self.assertEqual(options["count"],2)
            self.assertTrue(all(x["switch"] and x["price"]*2<=500 for x in options["items"]))
            await say("Which is fastest?")
            rows=genie.recall("choices",c.view_cart().version)["options"]["rows"]
            chosen=min(rows,key=lambda row:row["eta_minutes"])
            self.assertIn(chosen["name"],await say("How long will it take?"))
            await say("Add that one")
            self.assertEqual(c.view_cart().total,272)
            await say("start new basket",approval_ref=events["switch"])
            self.assertEqual([(i["id"],i["quantity"]) for i in c.view_cart().items],[(chosen["id"],2)])
            with c.transaction() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0],0)

    async def test_named_quantity_and_size(self):
        events={}
        async def call(name,**kw):
            if "constraints" in kw: kw["constraints"]=c.Limits(**kw["constraints"])
            return getattr(c,name)(**kw).model_dump()
        async def emit(key,value): events[key]=value
        async def say(text):
            return await genie.reply(genie.Message(text=text),call,emit,"size")
        with patch.dict(os.environ,GROQ_API_KEY=""):
            c.add_to_cart("D1951")
            for text in ("order two rasmalais","order 2 rasmalai"):
                answer=await say(text)
                self.assertIn("₹372",answer)
                self.assertEqual([(x["id"],x["quantity"]) for x in c.view_cart().items],[("D1951",2)])
            await say("order one rasmalai")
            await say("add one more rasmalai")
            self.assertEqual(c.view_cart().total,372)
            await say("clear basket")
            answer=await say("order two rasmalais from Spice Kitchen 79")
            self.assertIn("Which version",answer)
            self.assertFalse(c.view_cart().items)
            await say("large")
            self.assertEqual([(x["id"],x["quantity"]) for x in c.view_cart().items],[("D1975",2)])
            with c.transaction() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0],0)

    def test_session(self):
        genie.remember("a",1,selected=1)
        self.assertFalse(genie.recall("b",1))
        self.assertFalse(genie.recall("a",2))
        genie.remember("a",2,selected=1)
        with patch.object(genie,"monotonic",return_value=10**20):
            self.assertFalse(genie.recall("a",2))
