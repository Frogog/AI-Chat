import json
from pathlib import Path

import httpx2

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


GMAIL_URL = "https://gmailmcp.googleapis.com/mcp/v1"
TOKEN_FILE = Path(__file__).resolve().parent.parent / "token.json"

CALENDAR_URL = "https://calendarmcp.googleapis.com/mcp/v1"
CALENDAR_TOKEN_FILE = Path(__file__).resolve().parent.parent / "calendar_token.json"


async def get_gmail_tools():

    print("[MCP] Connecting to Gmail...")

    async with streamable_http_client(
        GMAIL_URL
    ) as (read_stream, write_stream):

        print("[MCP] Transport connected")

        async with ClientSession(
            read_stream,
            write_stream
        ) as session:

            print("[MCP] Initializing...")
            await session.initialize()

            print("[MCP] Requesting tools...")
            result = await session.list_tools()

            tools = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "inputSchema": tool.input_schema
                }
                for tool in result.tools
            ]

            print(f"[MCP] Found {len(tools)} tools")

            return tools



async def call_gmail_tool(name: str, arguments: dict):
    print(f"[MCP] Calling tool: {name}")

    access_token = get_access_token()

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    timeout = httpx2.Timeout(30.0, read=300.0)

    async with httpx2.AsyncClient(
        headers=headers,
        timeout=timeout
    ) as http_client:

        async with streamable_http_client(
            GMAIL_URL,
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream,
                write_stream
            ) as session:

                await session.initialize()

                result = await session.call_tool(
                    name=name,
                    arguments=arguments
                )

                return result.model_dump(mode="json")



async def get_calendar_tools():
    access_token = get_calendar_access_token()
    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    timeout = httpx2.Timeout(30.0, read=300.0)

    async with httpx2.AsyncClient(
        headers=headers,
        timeout=timeout
    ) as http_client:

        async with streamable_http_client(
            CALENDAR_URL,
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream,
                write_stream
            ) as session:

                await session.initialize()
                result = await session.list_tools()

                return [
                    {
                        "name": t.name,
                        "description": t.description,
                        "inputSchema": t.input_schema
                    }
                    for t in result.tools
                ]



async def call_calendar_tool(name, arguments):
    access_token = get_calendar_access_token()

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    timeout = httpx2.Timeout(30.0, read=300.0)

    async with httpx2.AsyncClient(
        headers=headers,
        timeout=timeout
    ) as http_client:

        async with streamable_http_client(
            CALENDAR_URL,
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream,
                write_stream
            ) as session:

                await session.initialize()

                result = await session.call_tool(
                    name=name,
                    arguments=arguments
                )

                return result.model_dump(mode="json")


def get_access_token():
    if not TOKEN_FILE.exists():
        raise RuntimeError("token.json не найден. Пройди Google OAuth.")

    credentials = Credentials.from_authorized_user_file(
        str(TOKEN_FILE)
    )

    if credentials.expired:
        if not credentials.refresh_token:
            raise RuntimeError("Нет refresh token. Пройди OAuth заново.")

        credentials.refresh(Request())

        TOKEN_FILE.write_text(
            credentials.to_json(),
            encoding="utf-8"
        )

    if not credentials.token:
        raise RuntimeError("Не удалось получить access token.")

    return credentials.token


def get_calendar_access_token():
    if not CALENDAR_TOKEN_FILE.exists():
        raise RuntimeError(
            "calendar_token.json не найден. Пройди Google Calendar OAuth."
        )

    credentials = Credentials.from_authorized_user_file(
        str(CALENDAR_TOKEN_FILE)
    )

    if credentials.expired:
        if not credentials.refresh_token:
            raise RuntimeError(
                "У Calendar нет refresh_token. Пройди OAuth заново."
            )

        credentials.refresh(Request())

        CALENDAR_TOKEN_FILE.write_text(
            credentials.to_json(),
            encoding="utf-8"
        )

    if not credentials.token:
        raise RuntimeError("Не удалось получить Calendar access token.")

    return credentials.token


def print_exception_details(exc, level=0):
    indent = "  " * level

    print(f"\n{indent}TYPE: {type(exc).__name__}")
    print(f"{indent}STR: {exc}")
    print(f"{indent}REPR: {repr(exc)}")

    # Показываем дополнительные поля ошибки
    try:
        print(f"{indent}ATTRS: {vars(exc)}")
    except TypeError:
        print(f"{indent}ATTRS: unavailable")

    # Ищем вложенные ошибки
    if isinstance(exc, BaseExceptionGroup):
        for sub_exc in exc.exceptions:
            print_exception_details(sub_exc, level + 1)

    # Причина возникновения ошибки
    if exc.__cause__:
        print(f"{indent}CAUSE:")
        print_exception_details(exc.__cause__, level + 1)

    if exc.__context__ and exc.__context__ is not exc.__cause__:
        print(f"{indent}CONTEXT:")
        print_exception_details(exc.__context__, level + 1)