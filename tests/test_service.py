import unittest,concurrent.futures,tempfile,time
from unittest.mock import patch
import commerce as c

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c.DB=tmp.name+"/test.db"
        c.init()
        self.login()
    def login(self,**kwargs):
        profile={"city":"Bengaluru","diet":"veg","budget":700}|kwargs
        c.principal.set(c.identify(c.create(c.Profile(**profile))))
    def test_race(self):
        c.add_to_cart("D0001")
        key=c.preview_order().confirmation_id
        uid=c.principal.get()
        def submit(_):
            c.principal.set(uid)
            try:return c.place_order(key).order_id
            except c.Rule:return None
        with concurrent.futures.ThreadPoolExecutor(20) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(submit,range(20))),1)
    def test_policy(self):
        for d in c.D.values():
            for diet in c.KINDS:
                for allergen in [None,*c.ALL]:
                    allowed=(diet=="nonveg" or d["veg_type"]=="veg" or (diet=="eggetarian" and d["veg_type"]=="egg"))
                    if diet=="jain":allowed=allowed and d["jain_friendly"]
                    expected=allowed and allergen not in d["allergens"] and not(allergen=="egg" and d["veg_type"]=="egg")
                    self.assertEqual(not c.compatible(d,diet,[allergen]),expected)
    def test_lifecycle(self):
        c.add_to_cart("D0001")
        o=c.place_order(c.preview_order().confirmation_id)
        for t,s in c.STEPS:
            with patch("commerce.time.time",return_value=o.placed_at+t):
                self.assertEqual(c.track_order(o.order_id).status,s)
                if t>=25:self.assertRaises(c.Rule,c.cancel_order,o.order_id)
    def test_high(self):
        self.login(city="Hyderabad",budget=3000)
        self.assertEqual(c.add_to_cart("D0087",10).total,2280)
        first=c.preview_order().confirmation_id
        self.assertRaises(c.Rule,c.place_order,first)
        final=c.preview_order(first).confirmation_id
        self.assertEqual(c.place_order(final).total,2280)
        self.assertRaises(c.Rule,c.place_order,final)
    def test_isolation(self):
        c.add_to_cart("D0001")
        uid=c.principal.get()
        key=c.preview_order().confirmation_id
        self.login()
        other=c.principal.get()
        self.assertEqual(c.view_cart().total,0)
        self.assertRaises(c.Rule,c.place_order,key)
        c.principal.set(uid)
        o=c.place_order(key)
        c.principal.set(other)
        self.assertRaises(c.Rule,c.track_order,o.order_id)
        self.assertRaises(c.Rule,c.cancel_order,o.order_id)
    def test_expiry_and_changes(self):
        c.add_to_cart("D0001")
        q=c.preview_order()
        with patch("commerce.time.time",return_value=q.expires_at):
            self.assertRaises(c.Rule,c.place_order,q.confirmation_id)
        key=c.preview_order().confirmation_id
        with patch.dict(c.R["R001"],is_open=False):
            self.assertRaises(c.Rule,c.place_order,key)
        c.add_to_cart("D0001")
        self.assertRaises(c.Rule,c.place_order,key)
    def test_replacement(self):
        prev=c.add_to_cart("D0001")
        self.assertRaises(c.Rule,c.add_to_cart,"D0002",1,"replace","D0001")
        self.assertRaises(c.Rule,c.add_to_cart,"D0001",2)
        self.assertEqual(c.view_cart(),prev)
    def test_injections(self):
        for k in ["R007","R023","R041","R058","R077","R096","R111","R118"]:
            self.assertNotIn("description",c.get_menu(k).restaurant)
