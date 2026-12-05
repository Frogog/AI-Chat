from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters


FILESYSTEM_PATH = r"D:\Works\Python\AI-Chat\workfiles"

NODE_PATH = r"C:\Program Files\nodejs\node.exe"

NPX_SCRIPT = (
    r"C:\Program Files\nodejs"
    r"\node_modules\npm\bin\npx-cli.js"
)


def get_filesystem_params():
    return StdioServerParameters(
        command=NODE_PATH,
        args=[
            NPX_SCRIPT,
            "-y",
            "@modelcontextprotocol/server-filesystem",
            FILESYSTEM_PATH
        ],
        env={
            "PATH": r"C:\Program Files\nodejs;C:\Windows\System32",
            "SystemRoot": r"C:\Windows",
        },
    )


async def get_filesystem_tools():
    params = get_filesystem_params()

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.list_tools()

            allowed_tools = {
                "read_text_file",
                "read_multiple_files",
                "list_directory",
                "directory_tree",
                "write_file",
                "append_file",
                "create_directory",
                "search_files",
            }

            return [
                tool.model_dump(mode="json")
                for tool in result.tools
                if tool.name in allowed_tools
            ]


async def call_filesystem_tool(name, arguments):
    params = get_filesystem_params()

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(
                name,
                arguments
            )

            return result.model_dump(mode="json")
