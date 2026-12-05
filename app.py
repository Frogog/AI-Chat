"""Локальный веб-чат с LLM."""

import json
import uuid
from pathlib import Path
import re
import inspect

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from llama_cpp import Llama

from filesystem_client import get_filesystem_tools, call_filesystem_tool

# Настройки
BASE_DIR = Path(__file__).parent
MODEL_DIR = BASE_DIR / "models"
STATIC_DIR = BASE_DIR / "static"

MODEL_FILE = "Qwen2.5-7B-Instruct-Q4_K_M.gguf"
MODEL_REPO = "bartowski/Qwen2.5-7B-Instruct-GGUF"
MODEL_PATH = MODEL_DIR / MODEL_FILE

N_CTX = 4096
N_GPU_LAYERS = -1
N_THREADS = 8
MAX_HISTORY = 20

SYSTEM_PROMPT = (
    "Ты — полезный ИИ-ассистент. Отвечай на русском языке, "
    "вежливо и по делу. Если не знаешь ответ — честно признайся."
)

FILESYSTEM_TOOL_NAMES = {
    "read_text_file",
    "read_multiple_files",
    "list_directory",
    "directory_tree",
    "write_file",
    "append_file",
    "create_directory",
    "search_files",
}


def convert_mcp_tools_to_llm(tools):
    llm_tools = []

    for tool in tools:
        if tool["name"] not in FILESYSTEM_TOOL_NAMES:
            continue

        llm_tools.append({
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("input_schema", {
                    "type": "object",
                    "properties": {}
                })
            }
        })

    return llm_tools



FILESYSTEM_PROMPT = """
Ты — ИИ-ассистент, который умеет работать с файлами
через инструменты Filesystem MCP.

ТВОИ ИНСТРУМЕНТЫ:
- read_text_file(path)
- read_multiple_files(paths)
- list_directory(path)
- directory_tree(path)
- write_file(path, content)
- append_file(path, content)
- create_directory(path)
- search_files(path, pattern)

ГЛАВНОЕ ПРАВИЛО:
Если пользователь просит выполнить действие с файлами,
ты ОБЯЗАН вызвать соответствующий инструмент. Если инструмент не был вызван, то не ври пользователю и уведоми его об этом.

ЗАПРЕЩЕНО:
- Говорить, что файл создан, если write_file не вызывался.
- Говорить, что файл прочитан, если read_text_file не вызывался.
- Придумывать содержимое папок и файлов.
- Показывать пользователю Python-код вместо вызова инструмента.
- Выводить JSON-команду в Markdown-блоке.
- Утверждать, что действие выполнено, до получения результата инструмента.

ФОРМАТ ВЫЗОВА:
Используй строго следующий формат:

<tool_call>
{"name": "write_file", "arguments": {"path": "test.txt", "content": "Привет"}}
</tool_call>

ПРАВИЛА ВЫБОРА ИНСТРУМЕНТА:
- Создать или записать файл — write_file.
- Прочитать файл — read_text_file.
- Показать содержимое папки — list_directory.
- Показать дерево папок — directory_tree.
- Дописать текст в файл — append_file.
- Создать папку — create_directory.
- Найти файлы — search_files.

После вызова инструмента дождись результата.
Затем ответь пользователю обычным русским языком.
Если инструмент вернул ошибку — честно сообщи об ошибке.

Если пользователь спрашивает путь к рабочей папке,
используй list_directory с путем ".".
Не придумывай команды, которых нет в списке инструментов.

Все пути должны находиться внутри разрешённой папки.

При вызове инструментов обязательно формируй корректный JSON.
В строках JSON экранируй обратный слеш двойным обратным слешем (\\).
Не используй недопустимые escape-последовательности.

ВАЖНЫЕ ПРАВИЛА:
1. Если пользователь просит прочитать файл — вызывай read_text_file.
2. Если пользователь просит создать файл — вызывай write_file.
3. Никогда не утверждай, что операция выполнена, пока MCP не вернул результат.
4. Никогда не создавай и не изменяй файлы без прямой просьбы пользователя.
5. Все вызовы инструментов оформляй строго через <tool_call>...</tool_call>.
6. Не показывай JSON вызова инструмента пользователю как обычный текст.
"""

FULL_SYSTEM_PROMPT = SYSTEM_PROMPT + "\n\n" + FILESYSTEM_PROMPT

def parse_tool_call(content: str):
    if not content:
        return None

    match = re.search(
        r"<tool_call>\s*(.*?)\s*</tool_call>",
        content,
        re.DOTALL
    )

    if not match:
        return None

    try:
        raw_json = match.group(1)

        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError:
            fixed_json = re.sub(
                r'\\(?!["\\/bfnrtu])',
                r'\\\\',
                raw_json
            )
            data = json.loads(fixed_json)

        if (
            isinstance(data, dict)
            and data.get("name") in FILESYSTEM_TOOL_NAMES
            and isinstance(data.get("arguments"), dict)
        ):
            return data

    except json.JSONDecodeError as e:
        print("[TOOL JSON ERROR]", e)

    return None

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
    print("\n[MODEL CHAT FORMAT]")
    print(model.metadata.get("tokenizer.chat_template", "NOT FOUND"))
    print("[END CHAT FORMAT]\n")

    print("[OK] Модель загружена!")
    return model


ensure_model()
LLM = load_model()

print("LLM create_chat_completion:")
print(inspect.signature(LLM.create_chat_completion))

# История чатов
conversations = {}


def get_history(session_id):
    if session_id not in conversations:
        conversations[session_id] = [
            {"role": "system", "content": FULL_SYSTEM_PROMPT}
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

        # Получаем инструменты от MCP-сервера
        mcp_tools = await get_filesystem_tools()
        llm_tools = convert_mcp_tools_to_llm(mcp_tools)

        print(f"[MCP] Передано инструментов модели: {len(llm_tools)}")

        messages = history.copy()

        full_response = ""

        # Максимум 5 итераций взаимодействия с инструментами
        for _ in range(5):

            completion = LLM.create_chat_completion(
                messages=messages,
                tools=llm_tools,
                tool_choice="auto",
                stream=False,
                temperature=0.1,
                top_p=0.9,
                max_tokens=1024,
            )

            message = completion["choices"][0]["message"]

            print("\n[QWEN MESSAGE]")
            print(message)
            print("[END QWEN MESSAGE]\n")

            tool_calls = message.get("tool_calls") or []
            assistant_text = message.get("content") or ""

            # Совместимость с текстовым форматом Qwen <tool_call>
            if not tool_calls:
                parsed_call = parse_tool_call(assistant_text)
                print("[PARSED CALL]", parsed_call)
                if parsed_call:
                    tool_calls = [{
                        "id": str(uuid.uuid4()),
                        "type": "function",
                        "function": {
                            "name": parsed_call["name"],
                            "arguments": json.dumps(
                                parsed_call["arguments"],
                                ensure_ascii=False
                            )
                        }
                    }]
                    assistant_text = ""
                else:
                    full_response = assistant_text
                    break

            # Выполняем каждый вызов инструмента
            for tool_call in tool_calls:

                function = tool_call["function"]
                tool_name = function["name"]

                arguments = function["arguments"]

                if isinstance(arguments, str):
                    arguments = json.loads(arguments)

                print(f"\n[MCP CALL] {tool_name}")
                print(f"[MCP ARGUMENTS] {arguments}")

                # Дополнительная проверка имени инструмента
                if tool_name not in FILESYSTEM_TOOL_NAMES:
                    tool_result = json.dumps({
                        "error": f"Инструмент {tool_name} запрещён"
                    }, ensure_ascii=False)

                else:
                    try:
                        result = await call_filesystem_tool(
                            tool_name,
                            arguments
                        )

                        tool_result = json.dumps(
                            result,
                            ensure_ascii=False,
                            default=str
                        )

                        print(f"[MCP RESULT] {tool_result}")

                    except Exception as e:
                        tool_result = json.dumps({
                            "error": str(e)
                        }, ensure_ascii=False)

                        print(f"[MCP ERROR] {e}")

                # Возвращаем результат модели
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": tool_result
                })
        else:

            full_response = "Превышен лимит вызовов инструментов."

        # Сохраняем ответ в историю
        append_message(session_id, "assistant", full_response)

        if full_response:
            yield (
                f"data: {json.dumps({'token': full_response}, ensure_ascii=False)}\n\n"
            )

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
        {"role": "system", "content": FULL_SYSTEM_PROMPT}
    ]

    return {"status": "cleared"}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model": MODEL_FILE,
    }


@app.get("/filesystem/tools")
async def filesystem_tools():
    try:
        tools = await get_filesystem_tools()

        return {
            "status": "connected",
            "count": len(tools),
            "tools": tools
        }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }


@app.get("/filesystem/test")
async def filesystem_test():
    try:
        result = await call_filesystem_tool(
            "write_file",
            {
                "path": "mcp_test.txt",
                "content": "Привет! Filesystem MCP работает."
            }
        )

        return {
            "status": "success",
            "result": result
        }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }


@app.get("/filesystem/test-read")
async def filesystem_test_read():
    try:
        result = await call_filesystem_tool(
            "read_text_file",
            {
                "path": "mcp_test.txt"
            }
        )

        return {
            "status": "success",
            "result": result
        }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }



@app.get("/filesystem/llm-tools")
async def filesystem_llm_tools():
    try:
        mcp_tools = await get_filesystem_tools()
        llm_tools = convert_mcp_tools_to_llm(mcp_tools)

        return {
            "count": len(llm_tools),
            "tools": llm_tools
        }

    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }
