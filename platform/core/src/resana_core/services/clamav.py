import asyncio

CHUNK = 64 * 1024


class ScannerUnavailable(Exception):
    pass


class ClamAV:
    def __init__(self, host: str | None, port: int) -> None:
        self.host = host
        self.port = port

    @property
    def configured(self) -> bool:
        return bool(self.host)

    async def _session(self, payload: bytes, command: bytes) -> bytes:
        if not self.host:
            raise ScannerUnavailable("no ClamAV daemon is configured")
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), timeout=5
            )
        except (OSError, TimeoutError) as exc:
            raise ScannerUnavailable(str(exc)) from exc
        try:
            writer.write(command)
            if payload or command == b"zINSTREAM\0":
                for start in range(0, len(payload), CHUNK):
                    part = payload[start : start + CHUNK]
                    writer.write(len(part).to_bytes(4, "big") + part)
                writer.write(b"\0\0\0\0")
            await writer.drain()
            data = await asyncio.wait_for(reader.read(4096), timeout=60)
        except (OSError, TimeoutError) as exc:
            raise ScannerUnavailable(str(exc)) from exc
        finally:
            writer.close()
        return data.rstrip(b"\0\n")

    async def ping(self) -> None:
        if await self._session(b"", b"zPING\0") != b"PONG":
            raise ScannerUnavailable("unexpected PING reply")

    async def scan(self, content: bytes) -> tuple[str, str | None]:
        reply = (await self._session(content, b"zINSTREAM\0")).decode(errors="ignore")
        if reply.endswith("OK"):
            return "clean", None
        if reply.endswith("FOUND"):
            return "infected", reply.removeprefix("stream: ").removesuffix(" FOUND")
        if "size limit" in reply.lower():
            return "too_large", None
        raise ScannerUnavailable(reply)
