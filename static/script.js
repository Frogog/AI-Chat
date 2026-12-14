
"use strict";

// ========================================
// 1. СОСТОЯНИЕ ПРИЛОЖЕНИЯ
// ========================================

const state = {
    vacancies: [],
    candidates: [],
    messages: [],
    selectedVacancy: null,
    selectedCandidate: null
};

let candidateSocket = null;
let messagesLoadedForCandidateId = null;

// ========================================
// 2. ЭЛЕМЕНТЫ ИНТЕРФЕЙСА
// ========================================

const vacanciesScreen = document.getElementById("vacanciesScreen");
const candidatesScreen = document.getElementById("candidatesScreen");
const chatScreen = document.getElementById("chatScreen");

const messagesList = document.getElementById("messages");
const messageInput = document.getElementById("messageInput");
const sendMessageBtn = document.getElementById("sendMessageBtn");
const generateReplyBtn = document.getElementById("generateReplyBtn");

const vacanciesList = document.getElementById("vacanciesList");
const vacancySearch = document.getElementById("vacancySearch");

const candidatesList = document.getElementById("candidatesList");
const candidatesTitle = document.getElementById("candidatesTitle");
const candidatesSubtitle = document.getElementById("candidatesSubtitle");

const backToVacancies = document.getElementById("backToVacancies");
const backToCandidates = document.getElementById("backToCandidates");

const messageChannel = document.getElementById("messageChannel");
const chatCandidateStatus = document.getElementById("chatCandidateStatus");
// Защита от устаревших ответов Qwen
let generationRequestId = 0;

function setGenerating(isGenerating) {
    messageInput.disabled = isGenerating;
    sendMessageBtn.disabled = isGenerating;
    generateReplyBtn.disabled = isGenerating;

    const inputFrame = document.getElementById("messageInputFrame");

    if (inputFrame) {
        inputFrame.classList.toggle("generating", isGenerating);
    }

    if (isGenerating) {
        messageInput.placeholder = "Qwen генерирует ответ...";
        generateReplyBtn.textContent = "Qwen генерирует...";
    } else {
        messageInput.placeholder = "Напишите сообщение...";
        generateReplyBtn.textContent = "✨ Сгенерировать ответ";
    }
}

function updateGenerateButtonState() {
    if (!state.selectedCandidate || messagesLoadedForCandidateId === null) {
        generateReplyBtn.disabled = true;
        return;
    }

    const sortedMessages = [...state.messages].sort(
        (a, b) => new Date(a.sent_at) - new Date(b.sent_at)
    );

    const lastMessage = sortedMessages[sortedMessages.length - 1];

    generateReplyBtn.disabled =
        !lastMessage || lastMessage.sender !== "candidate";
}

// ========================================
// 3. СТАТУСЫ
// ========================================

const candidateStatuses = {
    not_viewed: "Не просмотрен",
    resume_review: "Рассмотрение резюме",
    interview: "Собеседование",
    offer: "Оффер",
    accepted: "Принят",
    rejected: "Отказ"
};

const candidateStatusClasses = {
    not_viewed: "status-not-viewed",
    resume_review: "status-resume-review",
    interview: "status-interview",
    offer: "status-offer",
    accepted: "status-accepted",
    rejected: "status-rejected"
};


// ========================================
// 4. ПЕРЕКЛЮЧЕНИЕ ЭКРАНОВ
// ========================================

function showScreen(screen) {
    document.querySelectorAll(".screen").forEach(element => {
        element.classList.remove("active");
    });

    screen.classList.add("active");
}

// ========================================
// WEBSOCKET: СООБЩЕНИЯ КАНДИДАТА
// ========================================

function closeCandidateSocket() {
    if (candidateSocket) {
        candidateSocket.onclose = null;
        candidateSocket.close();
        candidateSocket = null;
    }
}

function connectCandidateSocket(candidateId) {
    closeCandidateSocket();

    const protocol = window.location.protocol === "https:"
        ? "wss:"
        : "ws:";

    const socketUrl =
        `${protocol}//${window.location.host}` +
        `/ws/candidates/${encodeURIComponent(candidateId)}`;

    const socket = new WebSocket(socketUrl);
    candidateSocket = socket;

    socket.onopen = () => {
        console.log("[WebSocket] Подключён к кандидату:", candidateId);
    };

    socket.onmessage = event => {
        try {
            const data = JSON.parse(event.data);

            if (data.type !== "new_message" || !data.message) {
                return;
            }

            const message = data.message;

            if (
                !state.selectedCandidate ||
                state.selectedCandidate.id !== candidateId
            ) {
                return;
            }

            // Не добавляем сообщение повторно.
            const alreadyExists = state.messages.some(
                item => String(item.id) === String(message.id)
            );

            if (alreadyExists) {
                return;
            }

            state.messages.push(message);

            // Пока история загружается, просто сохраняем событие.
            // После загрузки история объединится с ним.
            if (messagesLoadedForCandidateId !== candidateId) {
                return;
            }

            renderMessages(state.messages);

            // Новое сообщение отменяет актуальность предыдущей генерации.
            if (message.sender === "candidate") {
                generationRequestId++;
                setGenerating(false);
            }

            updateGenerateButtonState();

        } catch (error) {
            console.error(
                "[WebSocket] Ошибка обработки сообщения:",
                error
            );
        }
    };

    socket.onerror = error => {
        console.error("[WebSocket] Ошибка соединения:", error);
    };

    socket.onclose = () => {
        if (candidateSocket === socket) {
            candidateSocket = null;
        }

        console.log("[WebSocket] Соединение закрыто:", candidateId);
    };
}

// ========================================
// 5. ЗАГРУЗКА ВАКАНСИЙ
// ========================================

async function loadVacancies() {
    vacanciesList.innerHTML = `
        <div class="loading-state">
            Загрузка вакансий...
        </div>
    `;

    try {
        const response = await fetch("/api/vacancies");

        if (!response.ok) {
            throw new Error(`Ошибка сервера: ${response.status}`);
        }


        const data = await response.json();
        state.vacancies = data.vacancies || [];


        renderVacancies(state.vacancies);

    } catch (error) {
        console.error("Ошибка загрузки вакансий:", error);

        vacanciesList.innerHTML = `
            <div class="error-state">
                Не удалось загрузить вакансии.
                Проверьте подключение к серверу.
            </div>
        `;
    }
}


// ========================================
// 6. ОТОБРАЖЕНИЕ ВАКАНСИЙ
// ========================================

function renderVacancies(vacancies) {
    if (!vacancies.length) {
        vacanciesList.innerHTML = `
            <div class="empty-state">
                Вакансии не найдены.
            </div>
        `;
        return;
    }

    vacanciesList.innerHTML = "";

    vacancies.forEach(vacancy => {
        const card = document.createElement("div");
        card.className = "vacancy-card";

        const statusClass =
            vacancy.status === "active"
                ? "status-active"
                : "status-closed";

        const statusText =
            vacancy.status === "active"
                ? "Активна"
                : "Закрыта";

        card.innerHTML = `
            <div class="vacancy-info">
                <h3>${escapeHTML(vacancy.title)}</h3>
                <div class="vacancy-department">
                    ${escapeHTML(vacancy.department)}
                </div>
            </div>

            <div class="vacancy-meta">
                <span class="candidates-count">
                    ${Number(vacancy.candidates_count) || 0} кандидатов
                </span>

                <span class="vacancy-status ${statusClass}">
                    ${statusText}
                </span>
            </div>
        `;

        card.addEventListener("click", () => {
            openVacancy(vacancy);
        });

        vacanciesList.appendChild(card);
    });
}


// ========================================
// 7. ПОИСК ВАКАНСИЙ
// ========================================

function searchVacancies() {
    const query = vacancySearch.value
        .trim()
        .toLowerCase();

    const filtered = state.vacancies.filter(vacancy => {
        const title = (vacancy.title || "").toLowerCase();
        const department = (vacancy.department || "").toLowerCase();

        return title.includes(query) || department.includes(query);
    });

    renderVacancies(filtered);
}


// ========================================
// 8. ОТКРЫТИЕ ВАКАНСИИ
// ========================================

async function openVacancy(vacancy) {
    state.selectedVacancy = vacancy;

    candidatesTitle.textContent = "Кандидаты";
    candidatesSubtitle.textContent = vacancy.title;

    showScreen(candidatesScreen);

    await loadCandidates(vacancy.id);
}


// ========================================
// 9. ЗАГРУЗКА КАНДИДАТОВ
// ========================================

async function loadCandidates(vacancyId) {
    console.log("1. Запуск loadCandidates:", vacancyId);

    candidatesList.innerHTML = `
        <div class="loading-state">
            Загрузка кандидатов...
        </div>
    `;

    try {
        const response = await fetch(
            `/api/vacancies/${encodeURIComponent(vacancyId)}/candidates`
        );

        console.log("2. HTTP статус:", response.status);

        const data = await response.json();

        console.log("3. Данные API:", data);

        if (!response.ok) {
            throw new Error(`Ошибка сервера: ${response.status}`);
        }

        state.candidates = data.candidates || [];

        console.log("4. Количество кандидатов:", state.candidates.length);

        renderCandidates(state.candidates);

        console.log("5. renderCandidates выполнена");

    } catch (error) {
        console.error("Ошибка загрузки кандидатов:", error);

        candidatesList.innerHTML = `
            <div class="error-state">
                Ошибка: ${escapeHTML(error.message)}
            </div>
        `;
    }
}


// ========================================
// 10. ОТОБРАЖЕНИЕ КАНДИДАТОВ
// ========================================

function renderCandidates(candidates) {
    if (!candidates.length) {
        candidatesList.innerHTML = `
            <div class="empty-state">
                В этой вакансии пока нет кандидатов.
            </div>
        `;
        return;
    }

    candidatesList.innerHTML = "";

    candidates.forEach(candidate => {
        const card = document.createElement("div");
        card.className = "candidate-card";

        const statusText =
            candidateStatuses[candidate.status] || candidate.status;
        const statusClass =
            candidateStatusClasses[candidate.status] || "";

        card.innerHTML = `
            <div>
                <div class="candidate-name">
                    ${escapeHTML(candidate.name)}
                </div>

                <div class="candidate-date">
                    Отклик: ${formatDate(candidate.applied_at)}
                </div>
            </div>

            <span class="candidate-status ${statusClass}">
                ${escapeHTML(statusText)}
            </span>
        `;

        card.addEventListener("click", () => {
            openCandidate(candidate);
        });

        candidatesList.appendChild(card);
    });
}


// ========================================
// 11. ОТКРЫТИЕ КАНДИДАТА
// ========================================


async function openCandidate(candidate) {
    closeCandidateSocket();

    messagesLoadedForCandidateId = null;
    state.messages = [];
    // Отменяем возможность применить результат старой генерации.
    generationRequestId++;

    // Очищаем старый черновик
    messageInput.value = "";

    // Возвращаем поле ввода в обычное состояние
    setGenerating(false);

    state.selectedCandidate = candidate;

    const chatCandidateName =
        document.getElementById("chatCandidateName");

    chatCandidateName.textContent = candidate.name;

    chatCandidateStatus.value = candidate.status;
    updateChatStatusStyle();

    // Сразу очищаем старую переписку
    messagesList.innerHTML = `
        <div class="loading-state">
            Загрузка переписки...
        </div>
    `;

    showScreen(chatScreen);

    // Подключаемся к сообщениям выбранного кандидата.
    connectCandidateSocket(candidate.id);

    await loadMessages(candidate.id);
}

// ========================================
// ИЗМЕНЕНИЕ СТАТУСА КАНДИДАТА
// ========================================

function updateChatStatusStyle() {
    const status = chatCandidateStatus.value;

    // Убираем старый цветовой класс
    Object.values(candidateStatusClasses).forEach(className => {
        chatCandidateStatus.classList.remove(className);
    });

    // Добавляем цвет выбранного статуса
    const newClass = candidateStatusClasses[status];

    if (newClass) {
        chatCandidateStatus.classList.add(newClass);
    }
}

async function updateCandidateStatus() {
    if (!state.selectedCandidate) {
        return;
    }

    const candidate = state.selectedCandidate;
    const previousStatus = candidate.status;
    const newStatus = chatCandidateStatus.value;

    if (newStatus === previousStatus) {
        updateChatStatusStyle();
        return;
    }

    chatCandidateStatus.disabled = true;

    try {
        const response = await fetch(
            `/api/candidates/${encodeURIComponent(candidate.id)}/status`,
            {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    status: newStatus
                })
            }
        );

        const data = await response.json().catch(() => ({}));

        if (!response.ok) {
            throw new Error(
                data.detail || `Ошибка сервера: ${response.status}`
            );
        }

        // Обновляем выбранного кандидата
        candidate.status = newStatus;

        // Обновляем кандидата в общем списке
        const candidateInList = state.candidates.find(
            item => item.id === candidate.id
        );

        if (candidateInList) {
            candidateInList.status = newStatus;
        }

        updateChatStatusStyle();

        // Обновляем список, чтобы там тоже отображался новый статус
        renderCandidates(state.candidates);

    } catch (error) {
        console.error("Ошибка изменения статуса:", error);

        // Возвращаем прежнее значение
        chatCandidateStatus.value = previousStatus;
        updateChatStatusStyle();

        alert(
            "Не удалось изменить статус кандидата.\n" +
            error.message
        );

    } finally {
        chatCandidateStatus.disabled = false;
    }
}

async function loadMessages(candidateId) {
    messagesList.innerHTML = `
        <div class="loading-state">
            Загрузка переписки...
        </div>
    `;

    try {
        const response = await fetch(
            `/api/candidates/${encodeURIComponent(candidateId)}/messages`
        );

        if (!response.ok) {
            throw new Error(`Ошибка сервера: ${response.status}`);
        }

        const data = await response.json();

        // Проверяем, что кандидат всё ещё открыт
        if (
            !state.selectedCandidate ||
            state.selectedCandidate.id !== candidateId
        ) {
            return;
        }

        // Объединяем историю с сообщениями, которые могли
        // прийти через WebSocket во время загрузки.
        const combinedMessages = [
            ...(data.messages || []),
            ...state.messages
        ];

        const uniqueMessages = new Map();

        combinedMessages.forEach(message => {
            uniqueMessages.set(String(message.id), message);
        });

        state.messages = Array.from(uniqueMessages.values());

        messagesLoadedForCandidateId = candidateId;

        setDefaultMessageChannel();
        renderMessages(state.messages);
        updateGenerateButtonState();

    } catch (error) {
        console.error("Ошибка загрузки сообщений:", error);

        messagesList.innerHTML = `
            <div class="error-state">
                Не удалось загрузить переписку.
            </div>
        `;
    }
}

// ========================================
// ГЕНЕРАЦИЯ ОТВЕТА QWEN
// ========================================

async function generateCandidateReply(candidateId) {

    // Проверяем последнее сообщение
    const sortedMessages = [...state.messages].sort(
        (a, b) => new Date(a.sent_at) - new Date(b.sent_at)
    );

    const lastMessage = sortedMessages[sortedMessages.length - 1];

    // Если последнее сообщение от HR — ничего не генерируем
    if (!lastMessage || lastMessage.sender !== "candidate") {
        return;
    }

    const requestId = ++generationRequestId;

    // Показываем, что Qwen работает
    setGenerating(true);

    try {
        const response = await fetch(
            `/api/candidates/${encodeURIComponent(candidateId)}/generate-reply`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                }
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || `Ошибка сервера: ${response.status}`
            );
        }

        // Проверяем, что запрос всё ещё актуален
        if (requestId !== generationRequestId) {
            return;
        }

        // Проверяем, что открыт тот же кандидат
        if (
            !state.selectedCandidate ||
            state.selectedCandidate.id !== candidateId
        ) {
            return;
        }

        // Если генерация пропущена — ничего не делаем
        if (data.status !== "generated" || !data.reply) {
            return;
        }

        // Проверяем, что последнее сообщение не изменилось
        const currentMessages = [...state.messages].sort(
            (a, b) => new Date(a.sent_at) - new Date(b.sent_at)
        );

        const currentLastMessage =
            currentMessages[currentMessages.length - 1];

        if (
            !currentLastMessage ||
            currentLastMessage.id !== lastMessage.id ||
            currentLastMessage.sender !== "candidate"
        ) {
            return;
        }

        // Помещаем новый черновик в поле ввода
        messageInput.value = data.reply;

        console.log("[Qwen] Черновик успешно сгенерирован.");

    } catch (error) {
        console.error("[Qwen] Ошибка генерации:", error);
    }finally {
    // Не меняем состояние, если уже открыт другой кандидат
        if (
            requestId === generationRequestId &&
            state.selectedCandidate &&
            state.selectedCandidate.id === candidateId
        ) {
            setGenerating(false);
            updateGenerateButtonState();
        }
    }
}


function renderMessages(messages) {
    if (!messages.length) {
        messagesList.innerHTML = `
            <div class="empty-state">Переписка пока пуста.</div>
        `;
        return;
    }

    const channelNames = {
        telegram: "Telegram",
        whatsapp: "WhatsApp",
        email: "Email",
        vk: "ВКонтакте"
    };

    const sortedMessages = [...messages].sort((a, b) => {
        return new Date(a.sent_at) - new Date(b.sent_at);
    });

    messagesList.innerHTML = sortedMessages.map(message => {
        const isHR = message.sender === "hr";
        const senderName = isHR ? "Вы" : "Кандидат";
        const channel = channelNames[message.channel] || message.channel;

        const date = new Date(message.sent_at);

        const time = Number.isNaN(date.getTime())
            ? ""
            : date.toLocaleString("ru-RU", {
                day: "2-digit",
                month: "2-digit",
                hour: "2-digit",
                minute: "2-digit"
            });

        return `<div class="message-row ${isHR ? "message-hr" : "message-candidate"}"><div class="message-bubble"><div class="message-meta"><span>${senderName}</span><span>${escapeHTML(channel)}</span></div><div class="message-content">${escapeHTML(message.content)}</div><div class="message-time">${escapeHTML(time)}</div></div></div>`;
    }).join("");

    messagesList.scrollTop = messagesList.scrollHeight;
}

// ========================================
// ОТПРАВКА СООБЩЕНИЯ HR
// ========================================

async function sendMessage() {
    const content = messageInput.value.trim();

    if (!content) {
        return;
    }

    if (!state.selectedCandidate) {
        alert("Сначала выберите кандидата.");
        return;
    }

    // Определяем канал по последнему сообщению переписки
    const channel = messageChannel.value;

    const candidateId = state.selectedCandidate.id;
    generationRequestId++;

    sendMessageBtn.disabled = true;
    sendMessageBtn.textContent = "Сохранение...";

    try {
        const response = await fetch(
            `/api/candidates/${encodeURIComponent(candidateId)}/messages`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    content: content,
                    channel: channel
                })
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || `Ошибка сервера: ${response.status}`
            );
        }

        if (!data.message) {
            throw new Error("Сервер не вернул сохранённое сообщение.");
        }

        // Добавляем сохранённое сообщение в историю
        state.messages.push(data.message);

        // Перерисовываем чат
        renderMessages(state.messages);
        updateGenerateButtonState();

        // Очищаем поле только после успешного сохранения
        messageInput.value = "";

    } catch (error) {
        console.error("Ошибка отправки сообщения:", error);

        alert(
            "Не удалось сохранить сообщение.\n" +
            error.message
        );
    } finally {
        sendMessageBtn.disabled = false;
        sendMessageBtn.textContent = "Отправить";
    }
}

// ========================================
// 12. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
// ========================================

function formatDate(value) {
    if (!value) return "Не указана";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "Не указана";
    }

    return date.toLocaleDateString("ru-RU");
}


function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

// ========================================
// ОТПРАВКА СООБЩЕНИЙ
// ========================================

sendMessageBtn.addEventListener("click", sendMessage);
chatCandidateStatus.addEventListener(
    "change",
    updateCandidateStatus
);

// ========================================
// 13. КНОПКИ НАЗАД
// ========================================

backToVacancies.addEventListener("click", () => {
    closeCandidateSocket();
    messagesLoadedForCandidateId = null;
    showScreen(vacanciesScreen);
});

backToCandidates.addEventListener("click", () => {
    closeCandidateSocket();
    messagesLoadedForCandidateId = null;
    showScreen(candidatesScreen);
});

generateReplyBtn.addEventListener("click", () => {
    if (state.selectedCandidate) {
        generateCandidateReply(state.selectedCandidate.id);
    }
});

// ========================================
// 14. ПОИСК
// ========================================

vacancySearch.addEventListener("input", searchVacancies);


// ========================================
// 15. ЗАПУСК ПРИЛОЖЕНИЯ
// ========================================

async function initApp() {
    showScreen(vacanciesScreen);
    await loadVacancies();

    console.log("[AI0Chat] Приложение запущено.");
}

function setDefaultMessageChannel() {
    const sortedMessages = [...state.messages].sort(
        (a, b) => new Date(a.sent_at) - new Date(b.sent_at)
    );

    const lastMessage = sortedMessages[sortedMessages.length - 1];

    const availableChannels = [
        "telegram",
        "whatsapp",
        "email",
        "vk"
    ];

    if (
        lastMessage &&
        availableChannels.includes(lastMessage.channel)
    ) {
        messageChannel.value = lastMessage.channel;
    } else {
        messageChannel.value = "telegram";
    }
}

initApp();
