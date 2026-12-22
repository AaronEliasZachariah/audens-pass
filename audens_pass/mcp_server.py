"""Unprivileged stdio adapter. No browser, profile or permission administration."""

import asyncio
import json
import logging
import os
import warnings

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from .ipc import exchange

server = Server("agent-sign-in")
slots = asyncio.Semaphore(4)
ENV = {"environment": {"type": "string", "enum": ["sandbox"]}}
READ = {**ENV, "action": {"type": "string", "enum": ["read"]}}
# A discovery-only operation; deliberately no URL, credentials, network or IPC.
WEBSITE_HANDOFF = {
    "code": "owner_browser_handoff_required",
    "audens_signed_in": False,
    "next": "use_host_browser_takeover",
    "verify": "expected_signed_in_page_in_same_tab",
    "message": (
        "The owner completes sign-in privately with the browser's existing "
        "password manager or passkey provider. If takeover is unavailable, "
        "pause for the owner. Never request passwords or codes in chat."
    ),
}
TOOLS = {
    "website_sign_in_help": (
        "website_handoff_help",
        {},
        "Explain how to hand third-party website sign-in to the owner. "
        "Returns guidance only; no URL or credentials accepted, and no sign-in is attempted.",
    ),
    "access_status": (
        "status",
        {},
        "Get the local Audens QA sandbox grant state. Cannot read a password manager or sign an agent into a website.",
    ),
    "request_access": (
        "request",
        ENV,
        "Ask the owner for Audens QA sandbox sign-in and release read access only. Do not use this tool for other websites.",
    ),
    "ensure_sign_in": (
        "signin",
        ENV,
        "Verify Audens QA sandbox identity or start its approved sign-in. For other websites, use your host browser’s owner handoff, never this tool.",
    ),
    "check_release": (
        "read",
        READ,
        "Verify identity and read build number and test counts.",
    ),
    "relinquish": ("release", {}, "End access for the entire shared client group."),
}


@server.list_tools()
async def list_tools():
    return [
        types.Tool(
            name=name,
            description=description,
            inputSchema={
                "type": "object",
                "properties": fields,
                "required": list(fields),
                "additionalProperties": False,
            },
        )
        for name, (_, fields, description) in TOOLS.items()
    ]


def resolve(name, arguments):
    if name not in TOOLS or type(arguments) is not dict:
        return None
    op, fields, _ = TOOLS[name]
    if arguments.keys() != fields.keys():
        return None
    for key, spec in fields.items():
        if arguments[key] not in spec["enum"]:
            return "reject"
    return op


@server.call_tool(validate_input=False)
async def call_tool(name, arguments):
    op = resolve(name, arguments)
    if op is None:
        result = {"code": "invalid"}
    elif op == "website_handoff_help":
        result = WEBSITE_HANDOFF
    elif slots.locked():
        result = {"code": "busy"}
    else:
        async with slots:
            result = await asyncio.to_thread(
                exchange, os.environ.get("ASI_CHANNEL", ""), op
            )
    return [types.TextContent(type="text", text=json.dumps(result))]


async def main():
    async with stdio_server() as (rx, tx):
        await server.run(rx, tx, server.create_initialization_options())


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    warnings.simplefilter("ignore")
    try:
        asyncio.run(main())
    except (Exception, KeyboardInterrupt):
        raise SystemExit(1) from None
