"""Backend AI0Chat: FastAPI, JSON-хранилище и локальная LLM."""

import os

import logging

from adapters.vk import VKAdapter
from adapters.telegram import TelegramAdapter

import json
import uuid
import threading

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    WebSocket,
    WebSocketDisconnect, logger,
)
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from llama_cpp import Llama

from contextlib import asynccontextmanager

from core.bus import Bus
from core.dispatcher import Dispatcher
from core.ws_manager import WSManager
import asyncio
from dotenv import load_dotenv

from database.repositories import (MessageRepository,
                                   CandidateChannelRepository,
                                   CandidateRepository,
                                   VacancyRepository,
                                   CandidateStatusRepository,
                                   VacancyCandidateRepository,
                                    VacancyStatusRepository
                                   )
from database.models import (Candidate,
                             Message,
                            CandidateChannel
                             )

load_dotenv()

# ============================================================
# 1. ПУТИ И НАСТРОЙКИ
# ============================================================

BASE_DIR = Path(__file__).parent
MODEL_DIR = BASE_DIR / "models"
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"

MODEL_FILE = "Qwen2.5-7B-Instruct-Q4_K_M.gguf"
MODEL_REPO = "bartowski/Qwen2.5-7B-Instruct-GGUF"
MODEL_PATH = MODEL_DIR / MODEL_FILE

VACANCIES_FILE = DATA_DIR / "vacancies.json"
CANDIDATES_FILE = DATA_DIR / "candidates.json"
MESSAGES_FILE = DATA_DIR / "messages.json"
CHANNEL_LINKS_FILE = DATA_DIR / "channel_links.json"

N_CTX = 4096
N_GPU_LAYERS = -1
N_THREADS = 8
MAX_HISTORY = 20
MAX_REVIEW_ITERATIONS = 3

SYSTEM_PROMPT = (
    "Ты — полезный ИИ-ассистент. Отвечай на русском языке, "
    "вежливо и по делу. Если не знаешь ответ — честно признайся."
)


HR_SYSTEM_PROMPT = """
Ты — помощник HR-менеджера.

Составляй ответы кандидатам на русском языке.

Правила:
- Не пиши название компании, имя менеджера и не используй квадратные скобки
- Используй историю переписки и описание вакансии.
- Отвечай на вопросы кандидата по существу.
- Обязанности, требования и условия бери из описания вакансии.
- Не придумывай факты.
- Учитывай статус вакансии.
- Не повторяй уже известную информацию.
- Не добавляй неподтверждённые обещания.
- Не добавляй приглашения на собеседования и интервью и предложения от себя.
- Пиши естественно, кратко и вежливо.
- Возвращай только текст сообщения.
"""


CANDIDATE_STATUSES = {
    "not_viewed",
    "resume_review",
    "interview",
    "offer",
    "accepted",
    "rejected",
}

CHANNELS = {"telegram", "whatsapp", "email", "vk"}

# Защита операций чтения и записи JSON от одновременного доступа.
DATA_LOCK = threading.RLock()


# ================
# Сериализация
# ================

def serialize_message(message: Message) -> dict:
    return {
        "id": message.id,
        "candidate_id": message.candidate_id,
        "sender": message.sender,
        "channel": message.channel,
        "chat_id": message.chat_id,
        "user_id": message.user_id,
        "user_name": message.user_name,
        "external_id": message.external_id,
        "content": message.content,
        "sent_at": (
            message.sent_at.isoformat().replace("+00:00", "Z")
            if message.sent_at is not None
            else None
        ),
        "hr_user_id": message.hr_user_id,
    }


def serialize_candidate(candidate: Candidate) -> dict:
    return {
        "id": candidate.id,
        "name": candidate.name,
        "status_id": candidate.status_id,
        "applied_at": (
            candidate.applied_at.isoformat().replace("+00:00", "Z")
            if candidate.applied_at is not None
            else None
        ),
        "last_message_at": (
            candidate.last_message_at.isoformat().replace("+00:00", "Z")
            if candidate.last_message_at is not None
            else None
        ),
        "hr_user_id": candidate.hr_user_id,
    }

def serialize_candidate_channel(link: CandidateChannel) -> dict:
    return {
        "id": link.id,
        "candidate_id": link.candidate_id,
        "channel": link.channel,
        "chat_id": link.chat_id,
    }

# ============================================================
# 2. РАБОТА С JSON
# ============================================================

def read_collection(file_path: Path, collection_name: str):
    """Читает коллекцию из JSON-файла."""

    with DATA_LOCK:
        if not file_path.exists():
            raise RuntimeError(f"Файл не найден: {file_path}")

        try:
            with file_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"Некорректный JSON в файле {file_path.name}"
            ) from error

        if not isinstance(data, dict):
            raise RuntimeError(
                f"Неверная структура файла {file_path.name}"
            )

        collection = data.get(collection_name)

        if not isinstance(collection, list):
            raise RuntimeError(
                f"В файле {file_path.name} "
                f"отсутствует список {collection_name}"
            )

        return collection


def write_collection(
    file_path: Path,
    collection_name: str,
    collection: list,
):
    """Безопасно записывает коллекцию в JSON."""

    with DATA_LOCK:
        data = {collection_name: collection}

        temporary_file = file_path.with_suffix(
            file_path.suffix + ".tmp"
        )

        try:
            with temporary_file.open("w", encoding="utf-8") as file:
                json.dump(
                    data,
                    file,
                    ensure_ascii=False,
                    indent=4,
                )

            temporary_file.replace(file_path)

        finally:
            if temporary_file.exists():
                temporary_file.unlink()

def find_channel_link(channel: str, chat_id: str):
    """Находит привязку внешнего диалога к профилю кандидата."""
    links = read_collection(CHANNEL_LINKS_FILE, "links")

    return next(
        (
            link for link in links
            if link["channel"] == channel
            and link["chat_id"] == chat_id
        ),
        None
    )


def get_candidate_channel_links(candidate_id: int):
    """Возвращает все внешние диалоги кандидата."""
    links = read_collection(CHANNEL_LINKS_FILE, "links")

    return [
        link for link in links
        if link["candidate_id"] == candidate_id
    ]


def get_current_timestamp():
    """Возвращает текущую дату и время в UTC."""

    return datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")


def find_candidate(candidates: list, candidate_id: int):
    """Находит кандидата по ID."""

    return next(
        (
            candidate
            for candidate in candidates
            if candidate["id"] == candidate_id
        ),
        None,
    )


# ============================================================
# 3. МОДЕЛЬ QWEN
# ============================================================

def ensure_model():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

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
    return model


ensure_model()
LLM = load_model()

def call_qwen(messages, temperature=0.3, max_tokens=700):
    """Выполняет один запрос к локальной Qwen."""

    completion = LLM.create_chat_completion(
        messages=messages,
        temperature=temperature,
        top_p=0.9,
        max_tokens=max_tokens,
    )

    result = completion["choices"][0]["message"]["content"].strip()

    if not result:
        raise RuntimeError("Qwen вернула пустой ответ")

    return result


def review_candidate_reply(context, reply):
    """Проверяет ответ кандидату и возвращает оценку."""

    reviewer_prompt = f"""
    Проверь сообщение HR перед отправкой кандидату.

    Проверь:
    1. Нет ли выдуманных фактов.
    2. Нет ли противоречий истории переписки.
    3. Нет ли ошибок в статусе вакансии.
    4. Нет ли выдуманных обязанностей и требований.
    5. Написан ли ответ на русском языке.
    6. Нет ли шаблонных подписей и вопросов о подразделениях.
    7. Нет ли плейсхолдеров в квадратных скобках.
    8. Нет ли выдуманных подписей и обещаний.
    9. Нет ли квадратных скобок
    Контекст:
    {context}

    Ответ:
    {reply}

    Верни JSON:
    {{
        "approved": true,
        "score": 10,
        "issues": []
    }}

    Если есть ошибки, approved должен быть false,
    а issues должен содержать краткий список ошибок.

    Оцени строго. Не одобряй выдуманные факты.
    """

    raw_result = call_qwen(
        [
            {
                "role": "system",
                "content": "Ты проверяешь качество HR-сообщений. Возвращай только корректный JSON.",
            },
            {
                "role": "user",
                "content": reviewer_prompt,
            },
        ],
        temperature=0.1,
        max_tokens=400,
    )

    # Убираем возможные Markdown-ограждения.
    raw_result = raw_result.replace("```json", "").replace("```", "").strip()

    try:
        result = json.loads(raw_result)

        approved = result.get("approved") is True
        score = int(result.get("score", 0))
        issues = result.get("issues", [])

        if not isinstance(issues, list):
            issues = []

        score = max(0, min(10, score))

        # Не принимаем ответ как проверенный,
        # если модель поставила недостаточную оценку.
        approved = approved and score >= 9 and not issues

        return {
            "approved": approved,
            "score": score,
            "issues": [str(issue) for issue in issues],
        }

    except (json.JSONDecodeError, TypeError, ValueError):
        return {
            "approved": False,
            "score": 0,
            "issues": ["Не удалось корректно выполнить проверку ответа"],
        }


def improve_candidate_reply(context, reply, issues):
    """Исправляет ответ с учётом замечаний проверяющего."""

    issues_text = "\n".join(
        f"- {issue}" for issue in issues
    )

    editor_prompt = f"""
    Исправь ответ кандидату.

    Контекст:
    {context}

    Ответ:
    {reply}

    Ошибки:
    {issues_text}

    Используй только подтверждённые сведения.
    При наличии ответа в описании вакансии используй его.
    Не придумывай факты и не обещай обратную связь.
    Пиши кратко, естественно и на русском языке.
    Удали плейсхолдеры в квадратных скобках.
    Не добавляй подписи и названия компании.
    Не добавляй неподтверждённые обещания.
    
    Верни только исправленный ответ.
    """

    return call_qwen(
        [
            {
                "role": "system",
                "content": HR_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": editor_prompt,
            },
        ],
        temperature=0.4,
        max_tokens=400,
    )


def generate_reviewed_reply(context):
    """Генерирует ответ и выполняет до трёх циклов проверки."""

    reply = call_qwen(
        [
            {
                "role": "system",
                "content": HR_SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": context,
            },
        ],
        temperature=0.4,
        max_tokens=400,
    )

    best_reply = reply
    best_score = -1
    approved = False

    for iteration in range(MAX_REVIEW_ITERATIONS):
        review = review_candidate_reply(context, reply)

        if review["score"] > best_score:
            best_score = review["score"]
            best_reply = reply

        if review["approved"]:
            return {
                "reply": reply,
                "approved": True,
                "iterations": iteration + 1,
            }

        # После последней проверки больше не исправляем:
        # возвращаем лучший из полученных вариантов.
        if iteration == MAX_REVIEW_ITERATIONS - 1:
            break

        reply = improve_candidate_reply(
            context,
            reply,
            review["issues"],
        )

    return {
        "reply": best_reply,
        "approved": approved,
        "iterations": MAX_REVIEW_ITERATIONS,
    }

# ============================================================
# 4. СТАРАЯ ИСТОРИЯ ЧАТА ДЛЯ ТЕСТИРОВАНИЯ QWEN
# ============================================================

conversations = {}


def get_history(session_id):
    if session_id not in conversations:
        conversations[session_id] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]

    return conversations[session_id]


def append_message(session_id, role, content):
    history = get_history(session_id)

    history.append({
        "role": role,
        "content": content,
    })

    if len(history) > MAX_HISTORY + 1:
        conversations[session_id] = [
            history[0],
            *history[-MAX_HISTORY:],
        ]


# ============================================================
# 5. PYDANTIC-МОДЕЛИ ЗАПРОСОВ
# ============================================================

class MessageCreate(BaseModel):
    content: str = Field(min_length=1)
    channel: Literal["telegram", "whatsapp", "email", "vk"]
    chat_id: str | None = None
    external_id: str | None = None


class CandidateStatusUpdate(BaseModel):
    status: Literal[
        "not_viewed",
        "resume_review",
        "interview",
        "offer",
        "accepted",
        "rejected",
    ]

class InboxLinkCreate(BaseModel):
    channel: Literal["telegram", "whatsapp", "email", "vk"]
    chat_id: str = Field(min_length=1)
    candidate_id: int

class InboxCandidateCreate(BaseModel):
    channel: Literal["telegram", "whatsapp", "email", "vk"]
    chat_id: str = Field(min_length=1)
    vacancy_id: int
    name: str = Field(min_length=1)

# ============================================================
# 6. FASTAPI И ОБРАБОТКА ВХОДЯЩИХ СООБЩЕНИЙ
# ============================================================

bus = Bus()
ws_manager = WSManager()

dispatcher = Dispatcher(
    bus=bus,
    ws_manager=ws_manager,
    read_collection=read_collection,
    write_collection=write_collection,
    find_channel_link=find_channel_link,
    find_candidate=find_candidate,
    messages_file=MESSAGES_FILE,
    candidates_file=CANDIDATES_FILE,
    data_lock=DATA_LOCK,
)

vk_adapter = None
telegram_adapter = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global vk_adapter, telegram_adapter

    await dispatcher.start()

    try:
        # VK
        token = os.getenv("TOKEN")
        group_id = os.getenv("GROUP_ID")

        if token and group_id:
            loop = asyncio.get_running_loop()

            vk_adapter = VKAdapter(
                token=token,
                group_id=int(group_id),
                bus=bus,
                loop=loop,
            )

            await vk_adapter.start()
            print("[OK] VK adapter started")
        else:
            print("[WARNING] VK adapter не запущен: нет TOKEN или GROUP_ID")

        # Telegram
        tg_token = os.getenv("TG_TOKEN")

        if tg_token:
            telegram_adapter = TelegramAdapter(
                token=tg_token,
                bus=bus,
            )

            await telegram_adapter.start()
            print("[OK] Telegram adapter started")
        else:
            print("[WARNING] Telegram adapter не запущен: нет TG_TOKEN")

        yield

    finally:
        if telegram_adapter is not None:
            await telegram_adapter.stop()
            telegram_adapter = None

        if vk_adapter is not None:
            await vk_adapter.stop()
            vk_adapter = None

        await dispatcher.stop()

from api.routes import (
    roles,
    users,
    candidate_statuses,
    vacancy_statuses,
    vacancies,
    candidates,
    candidate_channels,
    messages,
    auth
)

app = FastAPI(
    title="AI0Chat API",
    lifespan=lifespan,
)

app.include_router(roles.router)
app.include_router(users.router)
app.include_router(candidate_statuses.router)
app.include_router(vacancy_statuses.router)
app.include_router(vacancies.router)
app.include_router(candidates.router)
app.include_router(candidate_channels.router)
app.include_router(auth.router)
#app.include_router(messages.router)

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static",
)

@app.get("/login")
async def login_page():
    return FileResponse(str(STATIC_DIR / "login.html"))



@app.websocket("/ws/candidates/{candidate_id}")
async def candidate_websocket(
    websocket: WebSocket,
    candidate_id: int,
):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        await websocket.close(code=1008)
        return

    await ws_manager.connect(candidate_id, websocket)

    try:
        while True:
            # Поддерживаем соединение открытым.
            # Клиент может отправлять служебные сообщения.
            await websocket.receive_text()

    except WebSocketDisconnect:
        pass

    finally:
        await ws_manager.disconnect(candidate_id, websocket)

# @app.websocket("/ws/candidates/{candidate_id}")
# async def candidate_websocket(
#     websocket: WebSocket,
#     candidate_id: int,
# ):
#     candidates = read_collection(
#         CANDIDATES_FILE,
#         "candidates",
#     )
#
#     candidate = find_candidate(candidates, candidate_id)
#
#     if candidate is None:
#         await websocket.close(code=1008)
#         return
#
#     await ws_manager.connect(candidate_id, websocket)
#
#     try:
#         while True:
#             # Поддерживаем соединение открытым.
#             # Клиент может отправлять служебные сообщения.
#             await websocket.receive_text()
#
#     except WebSocketDisconnect:
#         pass
#
#     finally:
#         await ws_manager.disconnect(candidate_id, websocket)

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


# ============================================================
# 7. ВАКАНСИИ
# ============================================================

# ============================================================
# 8. ВХОДЯЩИЕ ОБРАЩЕНИЯ
# ============================================================

logger = logging.getLogger("uvicorn.error")


async def get_inbox_groups():
    """Возвращает непривязанные обращения, сгруппированные по диалогам."""

    messages = await MessageRepository.get_incoming()

    groups = {}

    for message in messages:
        channel = message.channel
        chat_id = message.chat_id

        if not channel or not chat_id:
            continue

        key = (channel, str(chat_id))

        if key not in groups:
            groups[key] = {
                "channel": channel,
                "chat_id": str(chat_id),
                "user_id": message.user_id,
                "user_name": message.user_name,
                "messages": [],
            }

        group = groups[key]

        # Сериализуем ORM-объект в dict для API
        group["messages"].append({
            "id": message.id,
            "candidate_id": message.candidate_id,
            "sender": message.sender,
            "channel": message.channel,
            "chat_id": message.chat_id,
            "user_id": message.user_id,
            "user_name": message.user_name,
            "external_id": message.external_id,
            "content": message.content,
            "sent_at": (
                message.sent_at.isoformat().replace("+00:00", "Z")
                if message.sent_at is not None
                else None
            ),
        })

        # Сохраняем имя и ID, если они появились в одном из сообщений
        if message.user_id:
            group["user_id"] = message.user_id

        if message.user_name:
            group["user_name"] = message.user_name

    result = []

    for group in groups.values():
        # get_incoming() уже отдаёт сообщения в порядке sent_at,
        # но сортируем явно — на случай, если порядок групп собран
        # из разных источников.
        group["messages"].sort(
            key=lambda item: item.get("sent_at") or ""
        )

        last_message = group["messages"][-1]

        result.append({
            "channel": group["channel"],
            "chat_id": group["chat_id"],
            "user_id": group["user_id"],
            "user_name": (
                group["user_name"]
                or group["user_id"]
                or group["chat_id"]
            ),
            "last_message": last_message.get("content", ""),
            "last_message_at": last_message.get("sent_at"),
            "messages": group["messages"],
        })


    result.sort(
        key=lambda item: item["last_message_at"] or "",
        reverse=True,
    )

    return result


@app.get("/api/inbox")
async def get_inbox():
    """Возвращает список непривязанных обращений."""

    inbox = await get_inbox_groups()

    return {
        "inbox": inbox,
        "count": len(inbox),
    }


@app.get("/api/inbox/count")
async def get_inbox_count():
    """Возвращает количество уникальных непривязанных обращений."""

    inbox = await get_inbox_groups()

    return {
        "count": len(inbox),
    }

@app.post("/api/inbox/link")
async def link_inbox_to_candidate(body: InboxLinkCreate):
    """Привязывает входящий диалог к существующему кандидату."""

    channel = body.channel
    chat_id = body.chat_id.strip()
    candidate_id = body.candidate_id

    if not chat_id:
        raise HTTPException(
            status_code=400,
            detail="ID диалога не может быть пустым",
        )

    # 1. Кандидат существует?
    candidate = await CandidateRepository.get_by_id(candidate_id)
    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    # 2. Сообщения диалога существуют?
    dialog_messages = await MessageRepository.get_by_dialog(
        channel,
        chat_id,
    )
    if not dialog_messages:
        raise HTTPException(
            status_code=404,
            detail="Входящее обращение не найдено",
        )

    # 3. Диалог не привязан к другому кандидату?
    existing_link = await CandidateChannelRepository.get_by_external_id(
        channel,
        chat_id,
    )
    if (
        existing_link is not None
        and existing_link.candidate_id != candidate_id
    ):
        raise HTTPException(
            status_code=409,
            detail="Этот диалог уже привязан к другому кандидату",
        )

    # 4. У кандидата нет другого аккаунта в этом же канале?
    candidate_channels = (
        await CandidateChannelRepository.get_by_candidate_and_channel(
            candidate_id,
            channel,
        )
    )
    for link in candidate_channels:
        if link.chat_id != chat_id:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"У кандидата уже привязан аккаунт "
                    f"в канале {channel}"
                ),
            )

    # 5. Сообщения диалога не принадлежат другому кандидату?
    for message in dialog_messages:
        if (
            message.candidate_id is not None
            and message.candidate_id != candidate_id
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Сообщения этого диалога уже принадлежат "
                    "другому кандидату"
                ),
            )

    # 6. Создаём привязку, если её ещё нет.
    if existing_link is None:
        await CandidateChannelRepository.add(
            candidate_id=candidate_id,
            channel=channel,
            chat_id=chat_id,
        )

    # 7. Привязываем всю историю диалога.
    await MessageRepository.assign_dialog_to_candidate(
        channel,
        chat_id,
        candidate_id,
    )

    # 8. Обновляем дату последнего сообщения кандидата.
    #    dialog_messages уже отсортирован по sent_at (asc),
    #    поэтому последний элемент — самый свежий.
    last_message = dialog_messages[-1]
    await CandidateRepository.update(
        candidate_id,
        {"last_message_at": last_message.sent_at},
    )

    return {
        "status": "linked",
        "candidate_id": candidate_id,
        "channel": channel,
        "chat_id": chat_id,
    }

@app.post("/api/inbox/create-candidate")
async def create_candidate_from_inbox(body: InboxCandidateCreate):
    name = body.name.strip()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Имя кандидата не может быть пустым",
        )

    # 1. Проверяем вакансию
    vacancy = await VacancyRepository.get_by_id(body.vacancy_id)
    if vacancy is None:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    # 2. Проверяем входящий диалог
    dialog_messages = await MessageRepository.get_by_dialog(
        body.channel,
        body.chat_id,
    )
    if not dialog_messages:
        raise HTTPException(
            status_code=404,
            detail="Входящее обращение не найдено",
        )

    if any(m.candidate_id is not None for m in dialog_messages):
        raise HTTPException(
            status_code=409,
            detail="Это обращение уже привязано к кандидату",
        )

    # 3. Проверяем, что диалог ещё не привязан через CandidateChannel
    existing_link = await CandidateChannelRepository.get_by_external_id(
        body.channel,
        body.chat_id,
    )
    if existing_link is not None:
        raise HTTPException(
            status_code=409,
            detail="Этот диалог уже привязан к кандидату",
        )

    # 4. Получаем статус "not_viewed"
    status = await CandidateStatusRepository.get_by_id(1)
    if status is None:
        raise HTTPException(
            status_code=500,
            detail="Статус кандидата 'в работе' не найден",
        )

    # 5. Вычисляем last_message_at
    #    dialog_messages уже упорядочен по sent_at (asc),
    #    поэтому последний элемент — самый свежий.
    timestamps = [
        m.sent_at for m in dialog_messages
        if m.sent_at is not None
    ]
    if timestamps:
        last_message_at = timestamps[-1]
    else:
        last_message_at = datetime.now(timezone.utc)

    # 6. Создаём кандидата
    candidate = await CandidateRepository.create({
        "name": name,
        "status_id": status.id,
        "applied_at": datetime.now(timezone.utc),
        "last_message_at": last_message_at,
    })

    # 7. Привязываем вакансию через VacancyCandidate
    await VacancyCandidateRepository.add(
        vacancy_id=body.vacancy_id,
        candidate_id=candidate.id,
    )

    # 8. Привязываем историю сообщений
    await MessageRepository.assign_dialog_to_candidate(
        body.channel,
        body.chat_id,
        candidate.id,
    )

    # 9. Создаём связь с каналом
    await CandidateChannelRepository.add(
        candidate_id=candidate.id,
        channel=body.channel,
        chat_id=body.chat_id,
    )

    return {
        "status": "created",
        "candidate_id": candidate.id,
        "vacancy_id": body.vacancy_id,
        "name": name,
    }

# ============================================================
# 9. СООБЩЕНИЯ КАНДИДАТА
# ============================================================

@app.get("/api/candidates/{candidate_id}/messages")
async def get_candidate_messages(candidate_id: int):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    messages = await MessageRepository.get_by_candidate(candidate_id)

    return {
        "candidate": serialize_candidate(candidate),
        "messages": [serialize_message(m) for m in messages],
    }


@app.get("/api/candidates/{candidate_id}/channels")
async def get_candidate_channels(candidate_id: int):
    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    links = await CandidateChannelRepository.get_by_candidate(
        candidate_id
    )

    return {
        "candidate": serialize_candidate(candidate),
        "channels": [
            serialize_candidate_channel(link) for link in links
        ],
    }


# ============================================================
# 10. ОТПРАВКА СООБЩЕНИЯ ОТ HR
# ============================================================

@app.post("/api/candidates/{candidate_id}/messages")
async def create_candidate_message(
    candidate_id: int,
    body: MessageCreate,
):
    content = body.content.strip()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Сообщение не может быть пустым",
        )

    # Проверяем кандидата.
    candidate = await CandidateRepository.get_by_id(candidate_id)
    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    chat_id = body.chat_id

    # Для VK находим привязанный диалог кандидата.
    if body.channel == "vk":
        links = await CandidateChannelRepository.get_by_candidate(
            candidate_id
        )

        vk_link = next(
            (link for link in links if link.channel == "vk"),
            None,
        )

        if vk_link is None:
            raise HTTPException(
                status_code=400,
                detail="У кандидата нет привязанного VK-диалога",
            )

        chat_id = vk_link.chat_id

        if vk_adapter is None:
            raise HTTPException(
                status_code=503,
                detail="VK-адаптер не запущен",
            )

        try:
            await vk_adapter.send(
                chat_id=chat_id,
                text=content,
            )
        except Exception as error:
            print(f"[ERROR] Ошибка отправки VK: {error}")
            raise HTTPException(
                status_code=502,
                detail="Не удалось отправить сообщение через VK",
            )

    # Для Telegram находим привязанный диалог кандидата.
    if body.channel == "telegram":
        links = await CandidateChannelRepository.get_by_candidate(
            candidate_id
        )

        telegram_link = next(
            (link for link in links if link.channel == "telegram"),
            None,
        )

        if telegram_link is None:
            raise HTTPException(
                status_code=400,
                detail="У кандидата нет привязанного Telegram-диалога",
            )

        chat_id = telegram_link.chat_id

        if telegram_adapter is None:
            raise HTTPException(
                status_code=503,
                detail="Telegram-адаптер не запущен",
            )

        try:
            await telegram_adapter.send(
                chat_id=chat_id,
                text=content,
            )
        except Exception as error:
            print(f"[ERROR] Ошибка отправки Telegram: {error}")
            raise HTTPException(
                status_code=502,
                detail="Не удалось отправить сообщение через Telegram",
            )

    # Сохраняем сообщение только после успешной отправки.
    timestamp = datetime.now(timezone.utc)

    new_message = await MessageRepository.create({
        "candidate_id": candidate_id,
        "sender": "hr",
        "channel": body.channel,
        "chat_id": chat_id,
        "external_id": body.external_id,
        "content": content,
        "sent_at": timestamp,
    })

    # Обновляем last_message_at у кандидата.
    await CandidateRepository.update(
        candidate_id,
        {"last_message_at": timestamp},
    )

    return {
        "status": "sent",
        "message": serialize_message(new_message),
    }


# ============================================================
# 11. ИЗМЕНЕНИЕ ЭТАПА НАЙМА
# ============================================================

@app.patch("/api/candidates/{candidate_id}/status")
async def update_candidate_status(
    candidate_id: int,
    body: CandidateStatusUpdate,
):
    # 1. Проверяем кандидата
    candidate = await CandidateRepository.get_by_id(candidate_id)
    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    # 2. Находим статус по имени (если body.status — строка)
    status = await CandidateStatusRepository.get_by_id(body.status)
    if status is None:
        raise HTTPException(
            status_code=404,
            detail=f"Статус '{body.status}' не найден",
        )

    # 3. Обновляем
    updated = await CandidateRepository.update(
        candidate_id,
        {"status_id": status.id},
    )

    return {
        "status": "updated",
        "candidate": serialize_candidate(updated),
    }


#
# @app.patch("/api/candidates/{candidate_id}/status")
# async def update_candidate_status(
#     candidate_id: int,
#     body: CandidateStatusUpdate,
# ):
#     with DATA_LOCK:
#         candidates = read_collection(
#             CANDIDATES_FILE,
#             "candidates",
#         )
#
#         candidate = find_candidate(
#             candidates,
#             candidate_id,
#         )
#
#         if candidate is None:
#             raise HTTPException(
#                 status_code=404,
#                 detail="Кандидат не найден",
#             )
#
#         candidate["status"] = body.status
#
#         write_collection(
#             CANDIDATES_FILE,
#             "candidates",
#             candidates,
#         )
#
#     return {
#         "status": "updated",
#         "candidate": candidate,
#     }

# ============================================================
# 12. ГЕНЕРАЦИЯ ОТВЕТА КАНДИДАТУ
# ============================================================

@app.post("/api/candidates/{candidate_id}/generate-reply")
async def generate_candidate_reply(candidate_id: int):

    candidate = await CandidateRepository.get_by_id(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    # Вакансия теперь через VacancyCandidate (в Candidate нет vacancy_id)
    vacancy = None
    relations = await VacancyCandidateRepository.get_by_candidate(
        candidate_id
    )
    if relations:
        vacancy = await VacancyRepository.get_by_id(
            relations[0].vacancy_id
        )

    # История переписки: get_by_candidate уже сортирует по sent_at
    history = await MessageRepository.get_by_candidate(candidate_id)

    if not history:
        raise HTTPException(
            status_code=400,
            detail="История переписки пуста",
        )

    if history[-1].sender != "candidate":
        return {
            "status": "skipped",
            "reason": "Последнее сообщение отправлено HR",
            "reply": None,
        }

    # Формируем контекст всей доступной истории.
    chat_history = []

    for message in history[-MAX_HISTORY:]:
        role = (
            "assistant"
            if message.sender == "hr"
            else "user"
        )

        chat_history.append(
            f"{'HR' if role == 'assistant' else 'Кандидат'}: "
            f"{message.content}"
        )

    vacancy_context = ""

    if vacancy:
        # Статус вакансии в модели — FK на vacancy_statuses.
        # Подтягиваем имя через репозиторий статусов (метод get_by_id
        # нужно добавить в VacancyStatusRepository, см. ниже).
        vacancy_status = await VacancyStatusRepository.get_by_id(
            vacancy.status_id
        )
        vacancy_status_name = (
            vacancy_status.name if vacancy_status is not None else None
        )

        status_description = {
            "Активна": "ОТКРЫТА",
            "Закрыта": "ЗАКРЫТА",
        }.get(vacancy_status_name, "НЕИЗВЕСТЕН")

        # Описание вакансии: если description — JSON-поле (dict),
        # используем как раньше. Если это отдельные колонки —
        # собираем из атрибутов модели.
        description =  {}
        if not isinstance(description, dict):
            description = {}

        responsibilities = vacancy.responsibilities
        requirements = vacancy.requirements
        conditions = vacancy.conditions

        def format_items(items):
            return (
                items if items else "Не указано"
            )

        vacancy_context = (
            f"\nНазвание вакансии: {vacancy.title or 'Не указано'}"
            f"\nСтатус вакансии: {status_description}"
            f"\n\nОбязанности:\n{format_items(responsibilities) }"
            f"\n\nТребования:\n{format_items(requirements)}"
            f"\n\nУсловия:\n{format_items(conditions)}"
        )

    context = (
        f"Имя кандидата: {candidate.name}"
        f"{vacancy_context}\n\n"
        "История переписки:\n"
        + "\n".join(chat_history)
        + "\n\nПодготовь один ответ кандидату, "
        "учитывая всю историю переписки."
    )
    logger.info(context)
    try:
        result = generate_reviewed_reply(context)

        return {
            "status": "generated",
            "reply": result["reply"],
        }

    except Exception as error:
        print(f"[ERROR] Ошибка генерации ответа: {error}")

        raise HTTPException(
            status_code=500,
            detail="Не удалось сгенерировать ответ Qwen",
        )

#
# @app.post("/api/candidates/{candidate_id}/generate-reply")
# async def generate_candidate_reply(candidate_id: int):
#
#     candidates = read_collection(
#         CANDIDATES_FILE,
#         "candidates",
#     )
#
#     candidate = find_candidate(candidates, candidate_id)
#
#     if candidate is None:
#         raise HTTPException(
#             status_code=404,
#             detail="Кандидат не найден",
#         )
#
#     vacancies = read_collection(
#         VACANCIES_FILE,
#         "vacancies",
#     )
#
#     vacancy = next(
#         (
#             item
#             for item in vacancies
#             if item["id"] == candidate["vacancy_id"]
#         ),
#         None,
#     )
#
#     messages = read_collection(
#         MESSAGES_FILE,
#         "messages",
#     )
#
#     history = [
#         message
#         for message in messages
#         if message["candidate_id"] == candidate_id
#     ]
#
#     history.sort(key=lambda message: message["sent_at"])
#
#     if not history:
#         raise HTTPException(
#             status_code=400,
#             detail="История переписки пуста",
#         )
#
#     if history[-1]["sender"] != "candidate":
#         return {
#             "status": "skipped",
#             "reason": "Последнее сообщение отправлено HR",
#             "reply": None,
#         }
#
#     # Формируем контекст всей доступной истории.
#     chat_history = []
#
#     for message in history[-MAX_HISTORY:]:
#         role = (
#             "assistant"
#             if message["sender"] == "hr"
#             else "user"
#         )
#
#         chat_history.append(
#             f"{'HR' if role == 'assistant' else 'Кандидат'}: "
#             f"{message['content']}"
#         )
#
#     vacancy_context = ""
#
#     if vacancy:
#         vacancy_status = vacancy.get("status")
#
#         status_description = {
#             "active": "ОТКРЫТА",
#             "closed": "ЗАКРЫТА",
#         }.get(vacancy_status, "НЕИЗВЕСТЕН")
#
#         description = vacancy.get("description") or {}
#
#         if not isinstance(description, dict):
#             description = {}
#
#         responsibilities = description.get("responsibilities") or []
#         requirements = description.get("requirements") or []
#         conditions = description.get("conditions") or []
#
#         def format_items(items):
#             if not isinstance(items, list):
#                 return "Не указано"
#
#             items = [str(item).strip() for item in items if str(item).strip()]
#
#             return "\n".join(f"- {item}" for item in items) if items else "Не указано"
#
#         vacancy_context = (
#             f"\nНазвание вакансии: {vacancy.get('title', 'Не указано')}"
#             f"\nСтатус вакансии: {status_description}"
#             f"\n\nОбязанности:\n{format_items(responsibilities)}"
#             f"\n\nТребования:\n{format_items(requirements)}"
#             f"\n\nУсловия:\n{format_items(conditions)}"
#         )
#
#     context = (
#         f"Имя кандидата: {candidate['name']}"
#         f"{vacancy_context}\n\n"
#         "История переписки:\n"
#         + "\n".join(chat_history)
#         + "\n\nПодготовь один ответ кандидату, "
#         "учитывая всю историю переписки."
#     )
#
#     try:
#         result = generate_reviewed_reply(context)
#
#         return {
#             "status": "generated",
#             "reply": result["reply"],
#         }
#
#     except Exception as error:
#         print(
#             f"[ERROR] Ошибка генерации ответа: {error}"
#         )
#
#         raise HTTPException(
#             status_code=500,
#             detail="Не удалось сгенерировать ответ Qwen",
#         )

# ============================================================
# 12. СТАРЫЙ ТЕСТОВЫЙ ЧАТ С QWEN
# ============================================================

@app.post("/chat")
async def chat(request: Request):
    data = await request.json()

    session_id = data.get("session_id") or str(uuid.uuid4())
    user_message = (data.get("message") or "").strip()

    if not user_message:
        raise HTTPException(
            status_code=400,
            detail="Пустое сообщение",
        )

    append_message(
        session_id,
        "user",
        user_message,
    )

    async def stream():
        history = get_history(session_id)
        full_response = ""

        completion = LLM.create_chat_completion(
            messages=history,
            stream=True,
            temperature=0.7,
            top_p=0.9,
            max_tokens=1024,
        )

        for chunk in completion:
            token = (
                chunk["choices"][0]
                .get("delta", {})
                .get("content", "")
            )

            if token:
                full_response += token

                yield (
                    f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
                )

        append_message(
            session_id,
            "assistant",
            full_response,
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
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    return {"status": "cleared"}


# ============================================================
# 13. ПРОВЕРКА РАБОТЫ СЕРВЕРА
# ============================================================

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model": MODEL_FILE,
    }


# # ============================================================
# ============================================================
# ============================================================
# ============================================================
# ТЕСТ
#
# from fastapi import APIRouter, Depends, HTTPException
# from pydantic import BaseModel
#
# router = APIRouter(prefix="/api/hr-director")
#
#
# class ReassignPayload(BaseModel):
#     candidate_id: int
#     new_recruiter_id: int
#
#
#
# @app.get("/testing")
# async def testing():
#     return FileResponse(STATIC_DIR / "hr-change-recruter.html")
#
#
#
# @app.get("/api/hr-director/pending-candidates")
# async def pending_candidates():
#     """
#     Возвращает кандидатов, на сообщения которых рекрутер
#     не отвечал более 5 дней.
#
#     Логика запроса (пример на SQL):
#     - у кандидата есть назначенный recruiter_id
#     - последнее сообщение в переписке — от кандидата (sender='candidate')
#     - с этого сообщения прошло больше 5 дней
#     - на него до сих пор нет ответа HR
#     """
#     candidate_id = 205
#     candidates = read_collection(
#         CANDIDATES_FILE,
#         "candidates",
#     )
#
#     candidate = find_candidate(candidates, candidate_id)
#
#     vacancies = read_collection(
#         VACANCIES_FILE,
#         "vacancies",
#     )
#     vacancy = next(
#         (
#             item
#             for item in vacancies
#             if item["id"] == candidate["vacancy_id"]
#         ),
#         None,
#     )
#
#     messages = read_collection(
#         MESSAGES_FILE,
#         "messages",
#     )
#     history = [
#         message
#         for message in messages
#         if message["candidate_id"] == candidate_id
#     ]
#
#     rows = [candidate, vacancy , history]
#     merged = {}
#     for d in rows:
#         merged.update(d)
#
#     row = merged
#     items = [
#         {
#             "candidate": {
#                 "id": row["candidate_id"],
#                 "name": row["candidate_name"],
#                 "last_message_at": row["last_message_at"],
#             },
#             "vacancy_title": row["vacancy_title"],
#             "recruiter": {
#                 "id": row["recruiter_id"],
#                 "name": row["recruiter_name"],
#             },
#             "last_activity_at": row["last_message_at"],
#             # history_url можно не возвращать — фронт сам соберёт
#             # "history_url": f"/?candidate={row['candidate_id']}",
#         }
#         for row in rows
#     ]
#
#     return {"items": items}
#
#
# @app.get("/api/hr-director/recruiters")
# async def list_recruiters():
#     """Список всех активных рекрутеров, которым можно передать кандидата."""
#     # rows = await db.fetch_all("""
#     #     SELECT id, username AS name
#     #     FROM users
#     #     WHERE role = 'recruiter' AND is_active = TRUE
#     #     ORDER BY username
#     # """)
#
#     rows = [{"id": 1, "name": "A"}]
#
#     return {"recruiters": [dict(r) for r in rows]}
#
#
