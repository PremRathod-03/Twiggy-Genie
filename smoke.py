import asyncio, httpx, os
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
base=os.getenv("BASE","http://127.0.0.1:8765")
async def main():
    async with httpx.AsyncClient(base_url=base,trust_env=False,timeout=20) as h:
        p=dict(diet="veg",city="Bengaluru",allergens=["peanut"])
        t=(await h.post("/api/eval/token",json=p)).json()["token"]
        h.headers["Authorization"]="Bearer "+t
        async with streamable_http_client(base+"/mcp",http_client=h) as (r,w,_),ClientSession(r,w) as s:
            await s.initialize()
            tools=(await s.list_tools()).tools
            print([x.name for x in tools])
            assert len(tools)==8 and all(x.outputSchema for x in tools)
            async def call(name,**kwargs):
                res=await s.call_tool(name,kwargs)
                assert not res.isError,res.content
                return res.structuredContent
            assert len((await call("get_menu",restaurant_id="R001"))["dishes"])==25
            assert (await call("search_restaurants",min_spice=4,max_price=299,max_eta_minutes=30))["matches"][0]["id"]=="D2114"
            assert (await call("view_cart"))["total"]==0
            for d in ["D0002","D0010"]:
                assert (await s.call_tool("add_to_cart",{"dish_id":d})).isError
            assert (await call("add_to_cart",dish_id="D0001"))["total"]==343
            key=(await call("preview_order"))["confirmation_id"]
            oid=(await call("place_order",confirmation_id=key))["order_id"]
            assert (await call("track_order",order_id=oid))["status"]=="PLACED"
            assert (await call("cancel_order",order_id=oid))["status"]=="CANCELLED"
            print("MCP smoke passed")
if __name__=="__main__": asyncio.run(main())
