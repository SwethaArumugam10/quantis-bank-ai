from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import unhandled_error_handler


def test_unhandled_error_returns_generic_json_without_details():
    test_app = FastAPI()
    test_app.add_exception_handler(Exception, unhandled_error_handler)

    @test_app.get("/failure")
    def fail():
        raise RuntimeError("sensitive implementation detail")

    response = TestClient(test_app, raise_server_exceptions=False).get("/failure")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Internal server error",
        }
    }
    assert "sensitive implementation detail" not in response.text
