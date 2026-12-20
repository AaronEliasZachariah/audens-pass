"""Audens Pass developer preview. Only the owner terminal can authorize."""

import asyncio
import json
import logging
import os
from pathlib import Path
import signal
import sys
import threading
import warnings

from .broker import Broker
from .connected import ConnectedReader, ORIGIN
from .contract import safe_reply
from .ipc import Listener

_SCOPE = "Shared QA sandbox | read one release | all attached clients | up to 5 minutes"
_COMMANDS = ("status", "unlock", "approve", "deny", "lock", "revoke", "quit")
_STEPS = {
    "status": ("access_status", {}),
    "request": ("request_access", {"environment": "sandbox"}),
    "signin": ("ensure_sign_in", {"environment": "sandbox"}),
    "read": ("check_release", {"environment": "sandbox", "action": "read"}),
    "release": ("relinquish", {}),
}


def _quiet():
    warnings.simplefilter("ignore")
    logging.disable(logging.CRITICAL)
    os.environ.setdefault("ASI_CHANNEL", "qa")


def _show_code(code):
    if not sys.stderr.isatty():
        raise RuntimeError
    print(
        "\nIn your own browser, open",
        ORIGIN,
        "\nSign in or create a temporary QA passkey. Verify the domain."
        "\nEnter this private code only there and review the read request.",
        "\nPairing code",
        code,
        "\nNever send it to a client. After approval, retry signin in the client.",
        file=sys.stderr,
        flush=True,
    )


def _watch(broker, stop):
    last = None
    while not stop.wait(0.2):
        with broker.mu:
            state = broker.owner("status")
            version = broker.epoch
        if last == version:
            continue
        last = version
        if state == "approval_required":
            print(
                "\nRequest pending.",
                _SCOPE,
                "\nType approve only for your own request, or deny.",
                flush=True,
            )
        elif state in ("revoked", "expired"):
            print("\nAccess ended.", state, flush=True)


def _interrupt(*_):
    raise KeyboardInterrupt


def owner():
    _quiet()
    if len(sys.argv) > 1:
        print("Run audens-pass in a private terminal. Commands:", ", ".join(_COMMANDS))
        return
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        sys.exit(
            "A private interactive terminal is required. Do not redirect the owner console."
        )
    if any(os.environ.get(k) for k in ("DEBUG", "SSLKEYLOGFILE", "PYTHONHTTPSVERIFY")):
        sys.exit("Disable tracing and use normal HTTPS certificate verification.")
    signal.signal(signal.SIGTERM, _interrupt)
    broker = Broker(ConnectedReader(_show_code))
    stop = threading.Event()
    listener = watcher = None
    try:
        listener = Listener(os.environ["ASI_CHANNEL"], broker)
        watcher = threading.Thread(target=_watch, args=(broker, stop))
        watcher.start()
        print("Audens Pass 0.2.0 | Audens Labs\n", _SCOPE, sep="")
        print("Portal", ORIGIN)
        print("Broker locked. Commands:", ", ".join(_COMMANDS), flush=True)
        for line in sys.stdin:
            command = line.strip()
            if command == "quit":
                break
            if command in _COMMANDS:
                print("Grant", broker.owner(command), flush=True)
            else:
                print("Commands:", ", ".join(_COMMANDS), flush=True)
    except KeyboardInterrupt:
        pass
    except Exception:
        sys.exit(
            "Owner startup failed. Check the channel and whether a broker is already running."
        )
    finally:
        stop.set()
        broker.owner("lock")
        try:
            if watcher:
                watcher.join()
            if listener:
                listener.close()
        finally:
            broker.close()
        if broker.quarantined:
            sys.exit(
                "Remote revocation unconfirmed. Revoke in the portal and sign out."
            )
        print("Broker closed.", flush=True)


def adapter():
    _quiet()
    from .mcp_server import main

    try:
        asyncio.run(main())
    except (KeyboardInterrupt, Exception):
        raise SystemExit(1) from None


async def _probe(steps):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    scripts = Path(sys.executable).parent
    exe = "audens-pass-mcp.exe" if os.name == "nt" else "audens-pass-mcp"
    server = StdioServerParameters(
        command=str(scripts / exe),
        args=[],
        env={"ASI_CHANNEL": os.environ["ASI_CHANNEL"]},
    )
    with open(os.devnull, "w") as sink:
        async with stdio_client(server, errlog=sink) as (rx, tx):
            async with ClientSession(rx, tx) as client:
                await client.initialize()
                listing = await client.list_tools()
                if listing.nextCursor or sorted(
                    t.name for t in listing.tools
                ) != sorted(name for name, _ in _STEPS.values()):
                    raise ValueError
                for step in steps:
                    name, args = _STEPS[step]
                    result = await client.call_tool(name, args)
                    if (
                        result.isError
                        or len(result.content) != 1
                        or result.content[0].type != "text"
                    ):
                        raise ValueError
                    reply = safe_reply(json.loads(result.content[0].text))
                    code = reply["code"]
                    if code in ("ready", "blocked"):
                        if step != "read":
                            raise ValueError
                        print(
                            step,
                            code,
                            f"build={reply['build']} passed={reply['passed']} total={reply['total']}",
                        )
                    else:
                        print(step, code, flush=True)


def check():
    _quiet()
    steps = sys.argv[1:] or ["status"]
    if any(step not in _STEPS for step in steps):
        sys.exit("Usage: audens-pass-check [status request signin read release]")
    try:
        asyncio.run(asyncio.wait_for(_probe(steps), timeout=90))
    except (KeyboardInterrupt, Exception):
        sys.exit(
            "Check failed. Reinstall in a virtual environment and check the local broker."
        )
