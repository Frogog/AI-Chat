import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"

RESUMES_DIR = PROJECT_ROOT / "resumes"


def resolve_document_path(file_path: str) -> str:
    path = Path(file_path)

    if not path.is_absolute():
        path = RESUMES_DIR / path

    path = path.resolve()

    if not path.is_relative_to(RESUMES_DIR.resolve()):
        raise ValueError("Доступ разрешён только к файлам из папки resumes")

    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path.name}")

    return str(path)


def get_server_params():
    return StdioServerParameters(
        command=str(VENV_PYTHON),
        args=["-m", "src.server"],
        cwd=str(PROJECT_ROOT),
    )


async def get_document_tools():
    params = get_server_params()

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.list_tools()

            return [
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "inputSchema": tool.input_schema,
                }
                for tool in result.tools
            ]


async def call_document_tool(name: str, arguments: dict):
    params = get_server_params()

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            if "file_path" in arguments:
                arguments["file_path"] = resolve_document_path(
                    arguments["file_path"]
                )

            result = await session.call_tool(
                name=name,
                arguments=arguments,
            )

            return result.model_dump(mode="json")


def get_qwen_document_tools(tools):
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["inputSchema"],
            },
        }
        for tool in tools
    ]
