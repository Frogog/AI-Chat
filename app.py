"""Локальный веб-чат с LLM."""

import json
import uuid
from pathlib import Path
import re


from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from llama_cpp import Llama

from backend.document_mcp_client import (
    get_document_tools,
    get_qwen_document_tools,
    call_document_tool,
)

# Настройки
BASE_DIR = Path(__file__).parent
RESUMES_DIR = BASE_DIR / "resumes"
MODEL_DIR = BASE_DIR / "models"
STATIC_DIR = BASE_DIR / "static"

MODEL_FILE = "Qwen2.5-7B-Instruct-Q4_K_M.gguf"
MODEL_REPO = "bartowski/Qwen2.5-7B-Instruct-GGUF"
MODEL_PATH = MODEL_DIR / MODEL_FILE

N_CTX = 16384
N_GPU_LAYERS = -1
N_THREADS = 8
MAX_HISTORY = 20

SYSTEM_PROMPT = (
    "Ты — полезный ИИ-ассистент. Отвечай на русском языке, "
    "вежливо и по делу. Если не знаешь ответ — честно признайся.\n\n"
    
    "ВАЖНО: Всегда отвечай на русском языке. "
    "Отвечай на том же языке, на котором пользователь задал вопрос. "
    "Если пользователь пишет по-русски, отвечай только по-русски. "
    "Не используй китайский или другие языки без прямой просьбы пользователя.\n\n"
    
    "РАБОТА С РЕЗЮМЕ:\n"
    f"Папка с резюме: {RESUMES_DIR}\n"
    "Если пользователь указывает только имя файла, "
    "используй полный путь к нему в папке с резюме. "
    "Например, resume1.pdf находится в папке resumes."
)


# Модель
def ensure_model():
    MODEL_DIR.mkdir(exist_ok=True)

    if MODEL_PATH.exists():
        print(f"[OK] Модель найдена: {MODEL_PATH}")
        return

    print(f"[INFO] Скачиваем {MODEL_FILE} (~4.7 ГБ)...")

    from huggingface_hub import hf_hub_download

    hf_hub_download(
        repo_id=MODEL_REPO,
        filename=MODEL_FILE,
        local_dir=str(MODEL_DIR),
    )

    print(f"[OK] Модель скачана: {MODEL_PATH}")


def load_model():
    print("[INFO] Загружаем модель...")

    model = Llama(
        model_path=str(MODEL_PATH),
        n_ctx=N_CTX,
        n_gpu_layers=N_GPU_LAYERS,
        n_threads=N_THREADS,
        verbose=False,
    )
    print("CHAT TEMPLATE:")
    print(model.metadata.get("tokenizer.chat_template"))
    print("[OK] Модель загружена!")
    return model


ensure_model()
LLM = load_model()


# История чатов
conversations = {}


def get_history(session_id):
    if session_id not in conversations:
        conversations[session_id] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]

    return conversations[session_id]


def append_message(session_id, role, content):
    history = get_history(session_id)
    history.append({"role": role, "content": content})

    if len(history) > MAX_HISTORY + 1:
        conversations[session_id] = [
            history[0],
            *history[-MAX_HISTORY:]
        ]


# FastAPI
app = FastAPI(title="Local LLM Chat")

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static",
)


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/chat")
async def chat(request: Request):
    data = await request.json()

    session_id = data.get("session_id") or str(uuid.uuid4())
    user_message = (data.get("message") or "").strip()

    if not user_message:
        return {"error": "Пустое сообщение"}

    append_message(session_id, "user", user_message)

    async def stream():
        history = get_history(session_id)
        full_response = ""

        document_tools_raw = await get_document_tools()
        document_tools = get_qwen_document_tools(document_tools_raw)

        completion = LLM.create_chat_completion(
            messages=history,
            tools=document_tools,
            tool_choice="auto",
            stream=True,
            temperature=0.7,
            top_p=0.9,
            max_tokens=1024,
        )

        tool_calls = {}

        for chunk in completion:
            delta = chunk["choices"][0].get("delta", {})
            token = delta.get("content", "")

            if token:
                full_response += token

            for tool_call in delta.get("tool_calls", []):
                index = tool_call.get("index", 0)

                if index not in tool_calls:
                    tool_calls[index] = {
                        "id": tool_call.get("id", ""),
                        "type": "function",
                        "function": {
                            "name": "",
                            "arguments": "",
                        },
                    }

                function = tool_call.get("function", {})

                if function.get("name"):
                    tool_calls[index]["function"]["name"] += function["name"]

                if function.get("arguments"):
                    tool_calls[index]["function"]["arguments"] += function["arguments"]

        # Распознаём вызовы инструментов в формате Qwen XML
        xml_tool_calls = re.findall(
            r"<tool_call>\s*(.*?)\s*</tool_call>",
            full_response,
            re.DOTALL,
        )

        for xml_call in xml_tool_calls:
            try:
                call_data = json.loads(xml_call)

                tool_calls[len(tool_calls)] = {
                    "id": str(uuid.uuid4()),
                    "type": "function",
                    "function": {
                        "name": call_data["name"],
                        "arguments": json.dumps(
                            call_data["arguments"],
                            ensure_ascii=False,
                        ),
                    },
                }
            except (json.JSONDecodeError, KeyError) as e:
                print("Ошибка разбора XML tool_call:", e)

        if tool_calls:
            history.append({
                "role": "assistant",
                "content": None,
                "tool_calls": list(tool_calls.values()),
            })

            for tool_call in tool_calls.values():
                function_name = tool_call["function"]["name"]
                print(f"[DOCUMENT MCP] Вызов инструмента: {function_name}")
                print(f"[DOCUMENT MCP] Аргументы: {tool_call['function']['arguments']}")
                allowed_tools = {
                    tool["name"] for tool in document_tools_raw
                }

                if function_name not in allowed_tools:
                    continue
                try:
                    arguments = json.loads(
                        tool_call["function"]["arguments"]
                    )

                    result = await call_document_tool(
                        name=function_name,
                        arguments=arguments,
                    )
                    print("[DOCUMENT MCP] Результат получен успешно")
                    tool_result = json.dumps(
                        result.get("structuredContent")
                        or result.get("structured_content")
                        or result,
                        ensure_ascii=False,
                    )

                except Exception as e:
                    tool_result = json.dumps(
                        {"error": str(e)},
                        ensure_ascii=False,
                    )

                history.append({
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": tool_result,
                })
            print("[DEBUG] Последнее сообщение в истории:")
            print(history[-1]["content"][:1000])

            print("[DEBUG] Длина результата MCP:",
                  len(history[-1]["content"]))
            # Повторный запрос к Qwen с результатом MCP
            # Повторный запрос к Qwen с результатом MCP
            completion = LLM.create_chat_completion(
                messages=history,
                stream=True,
                temperature=0.7,
                top_p=0.9,
                max_tokens=1024,
            )

            final_response = ""

            for chunk in completion:
                token = chunk["choices"][0].get("delta", {}).get("content", "")

                if token:
                    final_response += token

                    yield f"data: {json.dumps({'token': token})}\n\n"

        if tool_calls:
            full_response = final_response

        else:
            # Qwen ответил без вызова MCP
            for token in [full_response]:
                if token:
                    yield f"data: {json.dumps({'token': token})}\n\n"

        print("[QWEN] Итоговый ответ:", full_response)

        append_message(session_id, "assistant", full_response)
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
    )


@app.get("/history/{session_id}")
async def get_chat_history(session_id: str):
    history = [
        message
        for message in get_history(session_id)
        if message["role"] != "system"
    ]

    return {"history": history}


@app.delete("/history/{session_id}")
async def clear_history(session_id: str):
    conversations[session_id] = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    return {"status": "cleared"}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model": MODEL_FILE,
    }