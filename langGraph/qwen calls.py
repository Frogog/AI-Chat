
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
