"""Backend AI0Chat: FastAPI, JSON-хранилище и локальная LLM."""

import json
import uuid
import threading

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from llama_cpp import Llama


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

N_CTX = 4096
N_GPU_LAYERS = -1
N_THREADS = 8
MAX_HISTORY = 20

SYSTEM_PROMPT = (
    "Ты — полезный ИИ-ассистент. Отвечай на русском языке, "
    "вежливо и по делу. Если не знаешь ответ — честно признайся."
)

HR_SYSTEM_PROMPT = """
Ты — AI-помощник HR-менеджера компании.

Твоя задача — помогать HR вести переписку с кандидатами.

Правила:
1. Отвечай на русском языке.
2. Пиши естественно, вежливо и профессионально.
3. Учитывай всю историю переписки.
4. Отвечай на все новые сообщения кандидата одним общим сообщением.
5. Не повторяй вопросы, на которые кандидат уже ответил.
6. Не придумывай информацию о компании, вакансии, зарплате,
   условиях работы и этапах отбора.
7. Если информации недостаточно, задай кандидату уточняющий вопрос.
8. Не используй приветствие в каждом сообщении без необходимости.
9. Возвращай только текст сообщения кандидату.
10. Не добавляй пояснения о своей работе и не используй Markdown.
"""

CANDIDATE_STATUSES = {
    "not_viewed",
    "resume_review",
    "interview",
    "offer",
    "accepted",
    "rejected",
}

CHANNELS = {"telegram", "whatsapp", "email"}

# Защита операций чтения и записи JSON от одновременного доступа.
DATA_LOCK = threading.RLock()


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
    channel: Literal["telegram", "whatsapp", "email"]


class CandidateStatusUpdate(BaseModel):
    status: Literal[
        "not_viewed",
        "resume_review",
        "interview",
        "offer",
        "accepted",
        "rejected",
    ]


# ============================================================
# 6. FASTAPI
# ============================================================

app = FastAPI(title="AI0Chat API")

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static",
)


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


# ============================================================
# 7. ВАКАНСИИ
# ============================================================

@app.get("/api/vacancies")
async def get_vacancies():
    vacancies = read_collection(
        VACANCIES_FILE,
        "vacancies",
    )

    candidates = read_collection(
        CANDIDATES_FILE,
        "candidates",
    )

    result = []

    for vacancy in vacancies:
        vacancy_data = vacancy.copy()

        vacancy_data["candidates_count"] = sum(
            1
            for candidate in candidates
            if candidate["vacancy_id"] == vacancy["id"]
        )

        result.append(vacancy_data)

    return {"vacancies": result}


# ============================================================
# 8. КАНДИДАТЫ
# ============================================================

@app.get("/api/vacancies/{vacancy_id}/candidates")
async def get_vacancy_candidates(vacancy_id: int):
    vacancies = read_collection(
        VACANCIES_FILE,
        "vacancies",
    )

    vacancy = next(
        (
            item
            for item in vacancies
            if item["id"] == vacancy_id
        ),
        None,
    )

    if vacancy is None:
        raise HTTPException(
            status_code=404,
            detail="Вакансия не найдена",
        )

    candidates = read_collection(
        CANDIDATES_FILE,
        "candidates",
    )

    result = [
        candidate
        for candidate in candidates
        if candidate["vacancy_id"] == vacancy_id
    ]

    return {
        "vacancy": vacancy,
        "candidates": result,
    }


# ============================================================
# 9. СООБЩЕНИЯ КАНДИДАТА
# ============================================================

@app.get("/api/candidates/{candidate_id}/messages")
async def get_candidate_messages(candidate_id: int):
    candidates = read_collection(
        CANDIDATES_FILE,
        "candidates",
    )

    candidate = find_candidate(candidates, candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    messages = read_collection(
        MESSAGES_FILE,
        "messages",
    )

    result = [
        message
        for message in messages
        if message["candidate_id"] == candidate_id
    ]

    result.sort(key=lambda message: message["sent_at"])

    return {
        "candidate": candidate,
        "messages": result,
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

    with DATA_LOCK:
        candidates = read_collection(
            CANDIDATES_FILE,
            "candidates",
        )

        candidate = find_candidate(
            candidates,
            candidate_id,
        )

        if candidate is None:
            raise HTTPException(
                status_code=404,
                detail="Кандидат не найден",
            )

        messages = read_collection(
            MESSAGES_FILE,
            "messages",
        )

        new_id = max(
            (message["id"] for message in messages),
            default=0,
        ) + 1

        timestamp = get_current_timestamp()

        new_message = {
            "id": new_id,
            "candidate_id": candidate_id,
            "sender": "hr",
            "channel": body.channel,
            "content": content,
            "sent_at": timestamp,
        }

        messages.append(new_message)

        candidate["last_message_at"] = timestamp

        write_collection(
            CANDIDATES_FILE,
            "candidates",
            candidates,
        )

        write_collection(
            MESSAGES_FILE,
            "messages",
            messages,
        )

    return {
        "status": "sent",
        "message": new_message,
    }


# ============================================================
# 11. ИЗМЕНЕНИЕ ЭТАПА НАЙМА
# ============================================================

@app.patch("/api/candidates/{candidate_id}/status")
async def update_candidate_status(
    candidate_id: int,
    body: CandidateStatusUpdate,
):
    with DATA_LOCK:
        candidates = read_collection(
            CANDIDATES_FILE,
            "candidates",
        )

        candidate = find_candidate(
            candidates,
            candidate_id,
        )

        if candidate is None:
            raise HTTPException(
                status_code=404,
                detail="Кандидат не найден",
            )

        candidate["status"] = body.status

        write_collection(
            CANDIDATES_FILE,
            "candidates",
            candidates,
        )

    return {
        "status": "updated",
        "candidate": candidate,
    }

# ============================================================
# 12. ГЕНЕРАЦИЯ ОТВЕТА КАНДИДАТУ
# ============================================================

@app.post("/api/candidates/{candidate_id}/generate-reply")
async def generate_candidate_reply(candidate_id: int):

    candidates = read_collection(
        CANDIDATES_FILE,
        "candidates",
    )

    candidate = find_candidate(candidates, candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Кандидат не найден",
        )

    vacancies = read_collection(
        VACANCIES_FILE,
        "vacancies",
    )

    vacancy = next(
        (
            item
            for item in vacancies
            if item["id"] == candidate["vacancy_id"]
        ),
        None,
    )

    messages = read_collection(
        MESSAGES_FILE,
        "messages",
    )

    history = [
        message
        for message in messages
        if message["candidate_id"] == candidate_id
    ]

    history.sort(key=lambda message: message["sent_at"])

    if not history:
        raise HTTPException(
            status_code=400,
            detail="История переписки пуста",
        )

    if history[-1]["sender"] != "candidate":
        return {
            "status": "skipped",
            "reason": "Последнее сообщение отправлено HR",
            "reply": None,
        }

    # Формируем контекст переписки.
    chat_history = []

    for message in history[-MAX_HISTORY:]:
        role = (
            "assistant"
            if message["sender"] == "hr"
            else "user"
        )

        chat_history.append({
            "role": role,
            "content": message["content"],
        })

    vacancy_context = ""

    if vacancy:
        vacancy_context = (
            f"\nНазвание вакансии: {vacancy.get('title', 'Не указано')}"
            f"\nОтдел: {vacancy.get('department', 'Не указан')}"
        )

    candidate_context = (
        f"Имя кандидата: {candidate['name']}"
        f"{vacancy_context}"
    )

    prompt = [
        {
            "role": "system",
            "content": HR_SYSTEM_PROMPT
            + "\n\nИнформация о кандидате:\n"
            + candidate_context,
        },
        *chat_history,
    ]

    try:
        completion = LLM.create_chat_completion(
            messages=prompt,
            temperature=0.7,
            top_p=0.9,
            max_tokens=700,
        )

        reply = (
            completion["choices"][0]["message"]["content"]
            .strip()
        )

        if not reply:
            raise RuntimeError("Модель вернула пустой ответ")

        return {
            "status": "generated",
            "reply": reply,
        }

    except Exception as error:
        print(f"[ERROR] Ошибка генерации ответа: {error}")

        raise HTTPException(
            status_code=500,
            detail="Не удалось сгенерировать ответ Qwen",
        )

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
