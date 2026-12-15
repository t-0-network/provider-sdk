"""The sockets the provider server listens on."""

import asyncio
import socket

import uvicorn
from provider import main


def _free_port() -> int:
    with socket.create_server(("", 0)) as probe:
        return probe.getsockname()[1]


def _loopbacks() -> list[str]:
    """The loopback addresses of the host, found without listen()'s own check."""
    try:
        socket.create_server(("::1", 0), family=socket.AF_INET6).close()
    except OSError:
        return ["127.0.0.1"]
    return ["127.0.0.1", "::1"]


def test_listens_on_every_address_family_of_the_host():
    port = _free_port()
    listeners = main.listen(port)
    try:
        for host in _loopbacks():
            socket.create_connection((host, port), timeout=5).close()
    finally:
        for listener in listeners:
            listener.close()


def test_a_proxy_on_ipv4_is_trusted():
    """uvicorn trusts 127.0.0.1 by default, so the app sees the client that the proxy names."""
    seen = []

    async def app(scope, receive, send):
        seen.append((scope["client"][0], scope["scheme"]))
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def call_through_proxy():
        port = _free_port()
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off"))
        serving = asyncio.create_task(server.serve(sockets=main.listen(port)))
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(
            b"GET / HTTP/1.1\r\nHost: callback.example.org\r\nConnection: close\r\n"
            b"X-Forwarded-For: 192.0.2.1\r\nX-Forwarded-Proto: https\r\n\r\n"
        )
        await reader.read()
        writer.close()
        server.should_exit = True
        await serving

    asyncio.run(call_through_proxy())
    assert seen == [("192.0.2.1", "https")]
