"""Interactive smoke test for the Taiga MCP server."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os

from fastmcp import Client
from fastmcp.client.auth import OAuth
from mcp.shared.exceptions import MCPError

logger = logging.getLogger("taiga-mcp-smoke")


def print_json(label: str, data: object) -> None:
    """Print structured diagnostic information."""
    print(f"\n=== {label} ===")
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


async def main(
    url: str,
    use_bearer: bool = False,
    write: bool = False,
) -> None:
    """Connect to the MCP server and verify its main capabilities."""

    scopes = [
        "openid",
        "profile",
        "email",
        "taiga:read",
    ]

    if write:
        scopes.append("taiga:write")

    if use_bearer:
        token = os.environ.get("MCP_ACCESS_TOKEN")

        if not token:
            raise RuntimeError("MCP_ACCESS_TOKEN environment variable is required.")

        auth = token
    else:
        auth = OAuth(
            mcp_url=url,
            client_id=os.environ.get("MCP_CLIENT_ID", "taiga-mcp"),
            client_secret=os.environ.get("MCP_CLIENT_SECRET"),
            callback_port=50219,
            scopes=scopes,
        )

    phase = "MCP initialization"

    try:
        logger.info("Connecting to %s", url)

        async with Client(
            url,
            auth=auth,
            timeout=60,
        ) as client:
            logger.info("MCP initialization completed")

            phase = "Tool discovery"
            tools = await client.list_tools()

            print_json(
                "AVAILABLE TOOLS",
                [tool.name for tool in tools],
            )

            phase = "Prompt discovery"
            prompts = await client.list_prompts()

            phase = "Resource discovery"
            resources = await client.list_resources()

            print_json(
                "SERVER CAPABILITIES",
                {
                    "tools": len(tools),
                    "prompts": len(prompts),
                    "resources": len(resources),
                },
            )

            phase = "Identity verification"
            identity = await client.call_tool("get_current_user")

            print_json("CURRENT USER", identity.data)

            phase = "Taiga connection verification"
            connection = await client.call_tool("get_taiga_connection_status")

            print_json("TAIGA CONNECTION", connection.data)

            if not (connection.data or {}).get("connected", False):
                phase = "Account linking"

                instructions = await client.call_tool("get_account_linking_instructions")

                print_json(
                    "ACCOUNT LINKING",
                    instructions.data,
                )

                await asyncio.to_thread(
                    input,
                    "\nComplete account linking and press ENTER...",
                )

                connection = await client.call_tool("get_taiga_connection_status")

                print_json(
                    "UPDATED CONNECTION",
                    connection.data,
                )

                if not (connection.data or {}).get("connected", False):
                    logger.error("Taiga account is still not linked")
                    return

            phase = "Project listing"

            result = await client.call_tool(
                "list_projects",
                {},
                raise_on_error=False,
            )

            if result.is_error:
                print_json("TAIGA ERROR", result.content)
                return

            print_json("PROJECTS", result.data)

            logger.info("Smoke test completed successfully")

    except MCPError as exc:
        logger.error("MCP failure during phase: %s", phase)

        error = getattr(exc, "error", None)

        if error is not None:
            print_json(
                "MCP PROTOCOL ERROR",
                {
                    "code": getattr(error, "code", None),
                    "message": getattr(error, "message", str(exc)),
                    "data": getattr(error, "data", None),
                },
            )
        else:
            print_json(
                "MCP ERROR",
                {
                    "type": type(exc).__name__,
                    "message": str(exc),
                },
            )

        raise

    except Exception:
        logger.exception("Unexpected failure during phase: %s", phase)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Taiga MCP interactive smoke test")

    parser.add_argument(
        "--url",
        default="http://localhost:8000/mcp",
    )

    parser.add_argument(
        "--debug",
        action="store_true",
    )

    parser.add_argument(
        "--bearer",
        action="store_true",
        help="Use MCP_ACCESS_TOKEN instead of interactive OAuth",
    )

    parser.add_argument(
        "--write",
        action="store_true",
        help="Request the additional taiga:write scope",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    asyncio.run(
        main(
            url=args.url,
            use_bearer=args.bearer,
            write=args.write,
        )
    )
