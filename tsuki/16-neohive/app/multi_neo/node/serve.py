"""Run the three node HTTP surfaces inside one process."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import ssl
from collections.abc import Iterator

import uvicorn

from multi_neo.config import Settings
from multi_neo.node.apps import build_apps
from multi_neo.node.runtime import NodeRuntime

LOGGER = logging.getLogger(__name__)


class QuietServer(uvicorn.Server):
    """Uvicorn server that leaves signal handling to the process supervisor."""

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


async def serve(settings: Settings) -> None:
    runtime = NodeRuntime(settings)
    await runtime.startup()
    apps = build_apps(runtime)

    peer = QuietServer(
        uvicorn.Config(
            apps["peer"],
            host=settings.peer_host,
            port=settings.peer_port,
            ssl_certfile=str(settings.cert_path),
            ssl_keyfile=str(settings.key_path),
            ssl_cert_reqs=ssl.CERT_NONE,
            log_level="info",
            access_log=False,
            server_header=False,
            timeout_graceful_shutdown=10,
        )
    )
    admin = QuietServer(
        uvicorn.Config(
            apps["admin"],
            host=settings.admin_host,
            port=settings.admin_port,
            log_level="warning",
            access_log=False,
            server_header=False,
            timeout_graceful_shutdown=5,
        )
    )
    local = QuietServer(
        uvicorn.Config(
            apps["local"],
            host=settings.local_host,
            port=settings.local_port,
            log_level="warning",
            access_log=False,
            server_header=False,
            timeout_graceful_shutdown=5,
        )
    )
    servers = [admin, local]
    if os.environ.get("NEOHIVE_GATEWAY") == "1":
        # nginx terminates TLS and forwards the original peer address.
        apps["local"].include_router(apps["peer"].router)
    else:
        servers.append(peer)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(signum, stop.set)
        except (NotImplementedError, RuntimeError):
            pass

    tasks = [asyncio.create_task(server.serve()) for server in servers]
    stop_task = asyncio.create_task(stop.wait())
    try:
        done, _pending = await asyncio.wait(
            [*tasks, stop_task], return_when=asyncio.FIRST_COMPLETED
        )
        for server in servers:
            server.should_exit = True
        failures = [
            task.exception()
            for task in done
            if task is not stop_task and task.exception() is not None
        ]
        await asyncio.gather(*tasks, return_exceptions=True)
        if failures:
            raise failures[0]  # type: ignore[misc]
    finally:
        stop_task.cancel()
        for server in servers:
            server.should_exit = True
        await asyncio.gather(*tasks, return_exceptions=True)
        await runtime.shutdown()
        LOGGER.info("neohive node stopped")
