import hmac
import json


class BearerAuthMiddleware:
    """Pure ASGI middleware; avoids interfering with streaming responses."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = dict(scope["headers"]).get(b"authorization", b"")
        prefix = b"Bearer "
        if (
            self.token
            and supplied.startswith(prefix)
            and hmac.compare_digest(supplied[len(prefix):], self.token)
        ):
            await self.app(scope, receive, send)
            return

        body = json.dumps({"error": "unauthorized"}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b"Bearer"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
