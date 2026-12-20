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
TOOLS = {
    "access_status": (
        "status",
        {},
        "Get the local grant state. Does not check the vault.",
    ),
    "request_access": (
        "request",
        ENV,
        "Ask the owner for sandbox sign-in and release read access.",
    ),
    "ensure_sign_in": (
        "signin",
        ENV,
        "Verify sandbox identity or start the approved sign-in.",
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
