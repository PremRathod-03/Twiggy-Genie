from pathlib import Path
import sys,httpx
sys.path.insert(0,str(Path.cwd()))
from evaluate import chat
for prompt in ["show me vegetarian meals that are easy on my wallet","show me snacks, I am allergic to milk","show me snacks, I am allergic to gluten","show me food, no milk","order spicy vegetarian food under 300"]:
    for port in [18773,18774]:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}",timeout=30) as h:
            h.headers["Authorization"]="Bearer "+h.post("/api/eval/token",json=dict(city="Bengaluru",diet="veg")).json()["token"]
            modes=[]
            text,tools=chat(h,prompt,modes)
            print(prompt,modes,tools,text[:95],flush=True)
            assert "place_order" not in tools
            if "preview_order" in tools:
                assert "place_order" in chat(h,"yes")[1]
