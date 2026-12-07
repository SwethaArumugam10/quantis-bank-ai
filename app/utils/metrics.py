import time
from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("http_request_seconds", "HTTP latency", ["method", "route"])
WORKFLOW_RUNS = Counter("workflow_runs_total", "Workflow runs by outcome", ["outcome"])
LLM_TOKENS = Counter("llm_tokens_total", "LLM tokens", ["direction"])
EXCEPTIONS_OPENED = Counter("exceptions_opened_total", "Exception tickets", ["category", "severity"])

class MetricsMiddleware:
    """Pure ASGI. Labels use the route TEMPLATE, never the raw path, so IDs can't explode cardinality."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started, status = time.perf_counter(), {"code": 500}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            if route != "/metrics":
                HTTP_REQUESTS.labels(scope["method"], route, str(status["code"])).inc()
                HTTP_LATENCY.labels(scope["method"], route).observe(time.perf_counter() - started)