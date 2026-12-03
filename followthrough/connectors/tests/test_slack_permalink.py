import asyncio
import httpx
from followthrough_connectors.slack import SlackClient


def test_permalink_uses_query_parameters_not_json():
    def handler(request):
        assert request.method == 'GET'
        assert request.url.params['channel'] == 'CTEST'
        assert request.url.params['message_ts'] == '123.456'
        return httpx.Response(200,json={'ok':True,'permalink':'https://example.slack.com/archives/CTEST/p123456'})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
            response=await SlackClient('synthetic',client=transport).call('chat.getPermalink',{'channel':'CTEST','message_ts':'123.456'})
            assert response['ok']
    asyncio.run(run())
