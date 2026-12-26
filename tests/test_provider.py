import json
import os
import unittest
from unittest.mock import patch
import httpx
import genie


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def extract(self, text, arguments):
        requests=[]
        def respond(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200,json={"choices":[{"message":{"content":json.dumps(arguments)}}]})

        client=httpx.AsyncClient(transport=httpx.MockTransport(respond))
        with patch.dict(os.environ,GROQ_API_KEY="test-only",GROQ_MODEL="fixture"), patch.object(httpx,"AsyncClient",return_value=client):
            result=await genie.interpret(text)
        return result,requests

    async def test_extraction(self):
        result,requests=await self.extract("please get me dosa without milk",{"dish":"dosa","exclusions":["milk"]})
        self.assertEqual(result.exclusions,["dairy"])
        self.assertEqual(requests[0]["messages"][-1:],[{"role":"user","content":"please get me dosa without milk"}])
        self.assertNotIn("test-only",json.dumps(requests))

    async def test_private_input(self):
        result,requests=await self.extract("dosa password banana",{})
        self.assertIsNone(result)
        self.assertFalse(requests)

    async def test_invalid_provider_result(self):
        for args in [{"quantity":0},{"exclusions":["unknown"]},{"confirmation_id":"invalid"}]:
            result,_=await self.extract("dosa",args)
            self.assertIsNone(result)
