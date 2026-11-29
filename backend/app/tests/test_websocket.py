from __future__ import annotations


def test_websocket_hello_and_ping(client):
    with client.websocket_connect("/api/v1/ws") as websocket:
        hello = websocket.receive_json()
        assert hello["type"] == "hello"
        assert hello["data"]["version"] == "1.0.0"
        websocket.send_text("ping")
        pong = websocket.receive_json()
        assert pong["type"] == "pong"
