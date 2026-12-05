
import asyncio
from backend.document_mcp_client import call_document_tool


async def main():
    result = await call_document_tool(
        name="tool_extract_text_from_pdf",
        arguments={
            "file_path": "resumes/resume1.pdf",
            "max_pages": 50,
        },
    )

    print(result)


if __name__ == "__main__":
    asyncio.run(main())
