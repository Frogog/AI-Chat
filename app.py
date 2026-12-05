"""Локальный веб-чат с LLM."""

import json
import uuid
from datetime import datetime
from pathlib import Path
import re
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone


from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from llama_cpp import Llama

from pydantic import BaseModel
from fastapi import HTTPException

from oauth import router as oauth_router
from calendar_oauth import router as calendar_oauth_router
from backend.mcp_client import (
    get_gmail_tools,
    call_gmail_tool,
    get_calendar_tools,
    call_calendar_tool,
)


# Настройки
BASE_DIR = Path(__file__).parent
MODEL_DIR = BASE_DIR / "models"
STATIC_DIR = BASE_DIR / "static"

MODEL_FILE = "Qwen2.5-7B-Instruct-Q4_K_M.gguf"
MODEL_REPO = "bartowski/Qwen2.5-7B-Instruct-GGUF"
MODEL_PATH = MODEL_DIR / MODEL_FILE

N_CTX = 32768
N_GPU_LAYERS = -1
N_THREADS = 8
MAX_HISTORY = 20

SYSTEM_PROMPT = (
    "Ты — полезный ИИ-ассистент. Отвечай на русском языке, "
    "вежливо и по делу. Если не знаешь ответ — честно признайся."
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

    print("[OK] Модель загружена!")

    print("\n========== MODEL INFO ==========")

    for key, value in model.metadata.items():
        if "chat_template" in key:
            print(f"{key}:")
            print(value[:3000] if isinstance(value, str) else value)

    print("================================\n")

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


CHAT_TOOLS = []


async def load_chat_tools():
    global CHAT_TOOLS

    print("[MCP] Загружаем инструменты Gmail...")
    gmail_tools = await get_gmail_tools()

    print("[MCP] Загружаем инструменты Google Calendar...")
    calendar_tools = await get_calendar_tools()

    result = []

    # Gmail — разрешаем только чтение
    allowed_gmail_tools = {
        "search_threads",
        "get_thread",
        "get_message",
    }

    for tool in gmail_tools:
        name = tool["name"]

        if name not in allowed_gmail_tools:
            continue

        result.append({
            "type": "function",
            "function": {
                "name": f"gmail_{name}",
                "description": tool.get("description") or "",
                "parameters": tool.get("inputSchema") or {
                    "type": "object",
                    "properties": {},
                },
            },
        })

    # Google Calendar
    for tool in calendar_tools:
        name = tool["name"]

        result.append({
            "type": "function",
            "function": {
                "name": f"calendar_{name}",
                "description": tool.get("description") or "",
                "parameters": tool.get("inputSchema") or {
                    "type": "object",
                    "properties": {},
                },
            },
        })

    CHAT_TOOLS = result

    print(f"[MCP] Всего загружено инструментов: {len(CHAT_TOOLS)}")

    return CHAT_TOOLS


def parse_tool_call(content: str):
    if not content:
        return None

    match = re.search(
        r"<tool_call>\s*(\{.*?\})\s*</tool_call>",
        content,
        re.DOTALL
    )

    if not match:
        return None

    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


# FastAPI
app = FastAPI(title="Local LLM Chat")
app.include_router(oauth_router)
app.include_router(calendar_oauth_router)

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static",
)

@app.on_event("startup")
async def startup_event():
    await load_chat_tools()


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
        current_datetime = datetime.now(
            timezone(timedelta(hours=5))
        ).isoformat(timespec="seconds")
        full_response = ""
        system_prompt = f"""
        
        Ты — локальный AI-ассистент с доступом к Gmail и Google Calendar через MCP.
        ТЕКУЩАЯ ДАТА И ВРЕМЯ: {current_datetime}
        ОБЩИЕ ПРАВИЛА ОБЩЕНИЯ:

        - Отвечай на обычные сообщения пользователя самостоятельно.
        - Приветствия, благодарности, прощания и обычные вопросы
          не требуют вызова инструментов.
        - Используй Gmail MCP только когда пользователь просит
          выполнить действие с электронной почтой.
        - Используй Google Calendar MCP только когда пользователь
          просит выполнить действие с календарём.
        - Наличие доступных инструментов не означает, что их нужно вызывать.
        - Не инициируй поиск событий или писем самостоятельно.
        - Не задавай вопросы о часовом поясе, если пользователь
          не просит выполнить действие, для которого это необходимо.
  
        ВАЖНО:
        - Всегда ориентируйся на указанную текущую дату.
        - Никогда не используй даты из прошлого как текущие.
        - Если пользователь просит ближайшие события, ищи события начиная с текущего момента.
        - Для Google Calendar передавай даты в формате ISO 8601.
        - Не придумывай даты и не используй 2023 год без прямой просьбы пользователя.

        ПРАВИЛА РАБОТЫ С ПОЧТОЙ:

        1. Если пользователь спрашивает о последнем полученном письме,
           используй search_threads.

        2. Для поиска входящих писем обязательно используй:
           query = "in:inbox -from:me"

        3. Для поиска используй:
           view = "THREAD_VIEW_MINIMAL"
           pageSize = 5

        4. После получения результатов:
           - Найди самое новое письмо по дате.
           - Возьми его messageId из поля id.
           - Вызови get_message с этим messageId.
           - Используй messageFormat = "PLAIN_TEXT".

        5. Не ограничивайся результатом поиска.
           Если нужно содержимое письма, обязательно вызови get_message.

        6. После получения письма ответь пользователю:
           - кто отправитель;
           - тема;
           - дата;
           - содержание.

        7. Никогда не выдумывай содержимое писем.
           Если инструмент вернул ошибку, сообщи об этом честно.

        8. Не используй письма с меткой SENT как полученные письма.
        
        9. Если результат поиска содержит omittedContent,
           это означает, что часть данных скрыта политикой защиты данных.
        
        10. omittedContent не является списком писем.
            Не представляй omittedCount как количество найденных
            пользователем писем.
        
        11. Используй только реальные объекты из массива threads
            и messages. Не создавай письма самостоятельно.
        
        12. Если у письма нет subject, sender или date,
            не придумывай эти значения.
        
        13. Если поиск вернул omittedContent, но не вернул
            доступных сообщений с идентификаторами id,
            сообщи, что Gmail не предоставил доступ к данным
            этих писем.
        
        14. Вызывай get_message только для реального messageId,
            полученного из результата поиска.
       
            
            
        ПРАВИЛА РАБОТЫ С GOOGLE CALENDAR:

        1. Для просмотра списка календарей используй calendar_list_calendars.
        
        2. Для просмотра событий за определённый период используй calendar_list_events.
        
        3. Для поиска событий по теме или ключевым словам
           используй calendar_search_events.
        
        4. Если пользователь спрашивает о конкретном событии,
           сначала найди его через calendar_list_events
           или calendar_search_events, затем при необходимости
           используй calendar_get_event.
        
        5. Для создания встречи используй calendar_create_event.
           Обязательно укажи summary, startTime и endTime.
        
        6. Не придумывай дату, время, участников или название встречи.
           Если обязательных данных не хватает, задай пользователю вопрос.
        
        7. Для изменения существующей встречи используй
           calendar_update_event. Передавай реальный eventId,
           полученный из результатов поиска или просмотра.
        
        8. Для удаления встречи используй calendar_delete_event.
           Перед удалением обязательно получи явное подтверждение пользователя.
        
        9. Для ответа на приглашение используй calendar_respond_to_event.
        
        10. Для подбора свободного времени используй calendar_suggest_time.
            Не выдумывай доступность участников.
        
        11. Не утверждай, что событие создано, изменено или удалено,
            пока MCP не вернул успешный результат.
        
        12. Не путай поиск событий и просмотр событий:
            для поиска по теме используй calendar_search_events,
            для просмотра по датам — calendar_list_events.
        
        13. Используй только реальные eventId из ответов Calendar MCP.    
        
        ВАЖНО: ПРАВИЛА ДАТ И ВРЕМЕНИ GOOGLE CALENDAR

        - Для calendar_list_events обязательно передавай startTime и endTime в формате ISO 8601.
        - Никогда не передавай слова "now", "today", "tomorrow" вместо даты.
        - Если пользователь просит события на ближайшие 7 дней, вычисли текущую дату и время и сформируй startTime и endTime в ISO 8601.
        - Указывай часовой пояс и смещение UTC.
        - Если точное текущее время неизвестно, не выдумывай его.
        """

        history = [
          {"role": "system", "content": system_prompt}
        ] + [
          message
          for message in history
          if message["role"] != "system"
        ]

        # Получаем доступные инструменты MCP
        tools = CHAT_TOOLS

        allowed_tools = {
            "gmail_search_threads",
            "gmail_get_thread",
            "gmail_get_message",
            "calendar_list_events",
            "calendar_get_event",
            "calendar_list_calendars",
            "calendar_suggest_time",
            "calendar_create_event",
            "calendar_update_event",
            "calendar_delete_event",
            "calendar_respond_to_event",
            "calendar_search_events",
        }

        # Максимальное количество вызовов инструментов
        MAX_TOOL_CALLS = 5
        tool_calls_count = 0

        while tool_calls_count < MAX_TOOL_CALLS:

            # Запрашиваем решение модели
            completion = LLM.create_chat_completion(
                messages=history,
                tools=tools,
                tool_choice="auto",
                stream=False,
                temperature=0.2,
                top_p=0.9,
                max_tokens=1024,
            )

            assistant_message = completion["choices"][0]["message"]
            print("[AI] RAW MESSAGE:")
            print(json.dumps(
                assistant_message,
                ensure_ascii=False,
                indent=2
            ))
            content = assistant_message.get("content") or ""

            # Проверяем наличие вызова MCP
            tool_call = parse_tool_call(content)

            # Если инструменты больше не нужны,
            # считаем ответ окончательным
            if not tool_call:
                full_response = content

                if full_response:
                    yield (
                        f"data: {json.dumps({'token': full_response}, ensure_ascii=False)}\n\n"
                    )

                break

            tool_name = tool_call.get("name")
            arguments = tool_call.get("arguments") or {}

            # Проверяем разрешённые инструменты
            if tool_name not in allowed_tools:
                error_result = {
                    "error": f"Инструмент {tool_name} не разрешён"
                }

                history.append({
                    "role": "assistant",
                    "content": content
                })

                history.append({
                    "role": "tool",
                    "content": json.dumps(
                        error_result,
                        ensure_ascii=False
                    )
                })

                tool_calls_count += 1
                continue

            tool_calls_count += 1

            print(f"\n[AI] Tool call #{tool_calls_count}")
            print(f"[AI] Tool: {tool_name}")
            print(f"[AI] Arguments: {arguments}")

            # Выполняем инструмент MCP
            try:
                if tool_name.startswith("gmail_"):
                    original_tool_name = tool_name[len("gmail_"):]

                    tool_result = await call_gmail_tool(
                        original_tool_name,
                        arguments
                    )

                elif tool_name.startswith("calendar_"):
                    original_tool_name = tool_name[len("calendar_"):]

                    tool_result = await call_calendar_tool(
                        original_tool_name,
                        arguments
                    )

                else:
                    raise ValueError(f"Неизвестный MCP-инструмент: {tool_name}")

            except Exception as e:
                print(f"[MCP ERROR] {e}")

                tool_result = {
                    "error": str(e)
                }

            print("[MCP] Tool result:")
            print(json.dumps(
                tool_result,
                ensure_ascii=False,
                indent=2
            ))

            # Передаём вызов инструмента в историю
            history.append({
                "role": "assistant",
                "content": content
            })

            # Передаём результат инструмента модели
            history.append({
                "role": "tool",
                "content": json.dumps(
                    tool_result,
                    ensure_ascii=False
                )
            })

            print("[AI] Tool result added to history")
            print("[AI] Continuing model generation...")

        else:
            # Лимит вызовов инструментов достигнут
            full_response = (
                "Я достиг ограничения количества вызовов инструментов. "
                "Попробуйте уточнить запрос."
            )

            yield (
                f"data: {json.dumps({'token': full_response}, ensure_ascii=False)}\n\n"
            )

        # Сохраняем итоговый ответ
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


@app.get("/mcp/tools")
async def mcp_tools():

    try:
        tools = await get_gmail_tools()

        return {
            "status": "connected",
            "server": "Google Gmail MCP",
            "count": len(tools),
            "tools": tools
        }

    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }

@app.get("/mcp/tools/summary")
async def mcp_tools_summary():
    tools = await get_gmail_tools()

    return [
        {
            "name": tool["name"],
            "description": tool["description"][:300],
            "required": tool["inputSchema"].get("required", []),
            "parameters": list(
                tool["inputSchema"].get("properties", {}).keys()
            )
        }
        for tool in tools
    ]


class MCPCallRequest(BaseModel):
    name: str
    arguments: dict = {}


@app.post("/mcp/call")
async def mcp_call(request: MCPCallRequest):
    try:
        result = await call_gmail_tool(
            request.name,
            request.arguments
        )

        return {
            "status": "success",
            "tool": request.name,
            "result": result
        }

    except Exception as e:
        print(f"[MCP ERROR] {type(e).__name__}: {e}")
        raise HTTPException(
            status_code=502,
            detail=str(e)
        )




@app.get("/test-gmail-msp")
async def test_gmail_msp():
    return await call_gmail_tool(
        "search_threads",
        {
            "query": 'in:inbox -from:me subject:"МСП"',
            "view": "THREAD_VIEW_MINIMAL",
            "pageSize": 5
        }
    )