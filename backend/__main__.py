"""CLI entry point for running the Ferry backend."""

from __future__ import annotations

import argparse
import asyncio
import os
import socket
from collections.abc import Sequence
from contextlib import suppress

import uvicorn

from backend.config import DEFAULT_PORT, RuntimeConfig, load_runtime_config


async def serve_managed(config: RuntimeConfig, event_name: str | None) -> None:
    from backend.app import create_app
    from service.windows import ShutdownEvent

    application = create_app(config)

    class Server(uvicorn.Server):
        async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
            application.state.shutting_down = True
            application.state.ready = False
            await super().shutdown(sockets)

    server = Server(uvicorn.Config(application, host=config.host, port=config.port))
    event = ShutdownEvent(event_name) if event_name else None

    async def watch_shutdown() -> None:
        while event is not None and not event.requested():
            await asyncio.sleep(0.1)
        if event is not None:
            application.state.shutting_down = True
            application.state.ready = False
            server.should_exit = True

    watcher = asyncio.create_task(watch_shutdown()) if event else None
    try:
        await server.serve()
    finally:
        if watcher:
            watcher.cancel()
            with suppress(asyncio.CancelledError):
                await watcher
        if event:
            event.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m backend", description="Ferry backend CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve", help="Run the Ferry HTTP server")
    serve_parser.add_argument("--host", default=None, help="Bind host (default: 127.0.0.1)")
    serve_parser.add_argument(
        "--port", type=int, default=None, help=f"Bind port (default: {DEFAULT_PORT})"
    )
    serve_parser.add_argument("--data-dir", default=None, help="Data directory path")
    serve_parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    serve_parser.add_argument("--shutdown-event", help=argparse.SUPPRESS)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command != "serve":
        return 1

    config = load_runtime_config(host=args.host, port=args.port, data_dir=args.data_dir)
    os.environ["FERRY_HOST"] = config.host
    os.environ["FERRY_PORT"] = str(config.port)
    os.environ["FERRY_DATA_DIR"] = str(config.data_dir)
    if args.reload:
        if args.shutdown_event:
            raise ValueError("Managed background services cannot use --reload.")
        uvicorn.run("backend.app:app", host=config.host, port=config.port, reload=True)
    else:
        asyncio.run(serve_managed(config, args.shutdown_event))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
