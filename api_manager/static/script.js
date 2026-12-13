"use strict";

// Элементы
const messagesEl = document.getElementById("messages");
const inputEl = document.getElementById("input");
const sendBtn = document.getElementById("sendBtn");
const clearBtn = document.getElementById("clearBtn");
const currentChatId = window.location.pathname.split("/").filter(Boolean)[1];    // "460450332"

// static/chat.js
const ws = new WebSocket(`ws://${location.host}/ws`);
console.log(ws)
console.log(currentChatId)



if (!messagesEl || !inputEl || !sendBtn || !clearBtn) {
    console.error("Не найдены элементы чата. Проверьте ID в index.html.");
} else {
    // Сессия
    const SESSION_ID = getSessionId();
    let isGenerating = false;

    function getSessionId() {
        let id = localStorage.getItem("chat_session_id");

        if (!id) {
            id = "sess_" + Math.random().toString(36).slice(2, 12);
            localStorage.setItem("chat_session_id", id);
        }

        return id;
    }

    // Утилиты
    function scrollToBottom() {
        messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function removeWelcome() {
        messagesEl.querySelector(".welcome")?.remove();
    }

    function addMessage(text, role) {
        removeWelcome();

        const message = document.createElement("div");
        if (role == 'in'){
            role = 'assistant'
        }
        else{
            role = 'user'
        }

        message.className = `message ${role}`;
        message.textContent = text;

        messagesEl.appendChild(message);
        scrollToBottom();

        return message;
    }

    function autoResize() {
        inputEl.style.height = "auto";
        inputEl.style.height = `${Math.min(inputEl.scrollHeight, 160)}px`;
    }

    function setLoading(loading) {
        isGenerating = loading;
        sendBtn.disabled = loading;
    }

    // Отправка сообщения
    async function sendMessage() {
        const text = inputEl.value.trim();

        if (!text || isGenerating) return;

        setLoading(true);
        inputEl.value = "";
        autoResize();

        addMessage(text, "user");

        const assistantMessage = addMessage("", "assistant");

        assistantMessage.innerHTML =
    '<div class="typing-indicator"><span></span><span></span><span></span></div>';

        let fullText = "";
        let isFirstToken = true;

        try {
            const response = await fetch("/chat", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    session_id: SESSION_ID,
                    message: text
                })
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let buffer = "";

            while (true) {
                const { done, value } = await reader.read();

                if (done) break;

                buffer += decoder.decode(value, { stream: true });

                const lines = buffer.split("\n");
                buffer = lines.pop();

                for (const line of lines) {
                    if (!line.startsWith("data: ")) continue;

                    const payload = line.slice(6);

                    if (payload === "[DONE]") continue;

                    try {
                        const { token } = JSON.parse(payload);

                        if (!token) continue;

                        if (isFirstToken) {
                            assistantMessage.innerHTML = "";
                            isFirstToken = false;
                        }

                        fullText += token;
                        assistantMessage.textContent = fullText;

                        scrollToBottom();

                    } catch {
                        // Пропускаем некорректный JSON
                    }
                }
            }

            if (isFirstToken) {
                assistantMessage.textContent = "(пустой ответ)";
            }

        } catch (error) {
            assistantMessage.textContent = `⚠ Ошибка: ${error.message}`;
            console.error(error);

        } finally {
            setLoading(false);
            inputEl.focus();
        }
    }

    // Очистка истории
    async function clearChat() {
        if (!confirm("Очистить историю чата?")) return;

        try {
            await fetch(`/history/${SESSION_ID}`, {
                method: "DELETE"
            });

        } catch (error) {
            console.warn("Не удалось очистить историю:", error);
        }

        messagesEl.innerHTML = `
            <div class="welcome">
                <h2>Привет! 👋</h2>
                <p>Я локальная модель Qwen2.5 7B.
                Задайте любой вопрос — я отвечу.</p>
            </div>
        `;
    }

    // Загрузка истории
    async function loadHistory() {
        try {
            const response = await fetch(`/chats/${currentChatId}/history`);
            const data = await response.json();
            console.log(data)

            if (!data.length) return;

            removeWelcome();

            data.forEach(message => {
                addMessage(message.text, message.direction);
            });

        } catch (error) {
            console.warn("Не удалось загрузить историю:", error);
        }
    }

    // Обработчики
    inputEl.addEventListener("input", autoResize);

    inputEl.addEventListener("keydown", event => {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            sendMessage();
        }
    });

    sendBtn.addEventListener("click", sendMessage);
    clearBtn.addEventListener("click", clearChat);

    // Запуск
    loadHistory();
    console.log("AAAA")
    inputEl.focus();

    console.log("[chat] Инициализация завершена, сессия:", SESSION_ID);

    ws.onmessage = (e) => {
    const { type, data } = JSON.parse(e.data);
    console.log("НВООЕК ССОЬЩЕИН")
    console.log(type)
    console.log(data)
    console.log("Ладно вот тру")
    console.log(data.chat_id)
    console.log(currentChatId)
    console.log(data.chat_id === currentChatId)
    console.log(data.chat_id !== currentChatId)

    if (type !== "message") return;
    if (data.chat_id.toString() !== currentChatId.toString()) return;  // фильтр по текущему чату
    console.log(data)
    console.log("ПРОШОЛАЫА")
    addMessage(data.text, data.direction);
    };

}



