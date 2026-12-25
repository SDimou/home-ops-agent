from mcp.server.transport_security import TransportSecuritySettings

from .config import Settings
from .policy import Policy
from .server import build_server
from .sources import Source
from .sources.fake import FakeSource
from .sources.live import LiveSource


def main() -> None:
    settings = Settings()
    source: Source = LiveSource(settings) if settings.mode == "live" else FakeSource()
    server = build_server(source, Policy(settings.deny_entities))
    if settings.transport == "stdio":
        server.run("stdio")
        return
    names = ("127.0.0.1", "localhost", "mcp-server")
    server.run(
        "streamable-http",
        host=settings.host,
        port=settings.port,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[f"{name}:{settings.port}" for name in names]
        ),
    )


if __name__ == "__main__":
    main()
