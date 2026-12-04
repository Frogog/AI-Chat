
import asyncio
from mcp import Client

GMAIL_URL = "https://gmailmcp.googleapis.com/mcp/v1"

async def main():
    print("Connecting to Google Gmail MCP...")

    async with Client(GMAIL_URL) as client:
        result = await client.list_tools()

        print("\nAvailable Gmail tools:")
        for tool in result.tools:
            print(f"- {tool.name}: {tool.description}")

        print(f"\nTotal tools: {len(result.tools)}")

if __name__ == "__main__":
    asyncio.run(main())
