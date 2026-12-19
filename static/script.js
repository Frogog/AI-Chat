
"use strict";

// ========================================
// ТЕКУЩИЙ АВТОРИЗОВАННЫЙ ПОЛЬЗОВАТЕЛЬ
// ========================================

const currentUser = JSON.parse(
    localStorage.getItem("auth_user") || "null"
);

const currentUserName = document.getElementById("currentUserName");
const currentUserRole = document.getElementById("currentUserRole");

if (currentUser) {
    currentUserName.textContent = currentUser.username;

    const roleNames = {
        HR_specialist: "HR-специалист",
        HR_director: "HR-директор"
    };

    currentUserRole.textContent =
        roleNames[currentUser.role] || currentUser.role;
}

// ========================================
// 1. СОСТОЯНИЕ ПРИЛОЖЕНИЯ
// ========================================

const state = {
    vacancies: [],
    candidates: [],
    messages: [],
    inbox: [],
    selectedVacancy: null,
    selectedCandidate: null,
    selectedInboxIndex: null
};

let hrSocket = null;
let messagesLoadedForCandidateId = null;

let wsReconnectTimer = null;
let wsReconnectDelay = 1000;
let wsHeartbeatTimer = null;

// ========================================
// 2. ЭЛЕМЕНТЫ ИНТЕРФЕЙСА
// ========================================

const vacanciesScreen = document.getElementById("vacanciesScreen");
const candidatesScreen = document.getElementById("candidatesScreen");
const chatScreen = document.getElementById("chatScreen");

const inboxScreen = document.getElementById("inboxScreen");
const inboxList = document.getElementById("inboxList");

const openInboxBtn = document.getElementById("openInboxBtn");
const inboxCount = document.getElementById("inboxCount");
const backFromInbox = document.getElementById("backFromInbox");

const logoutBtn = document.getElementById("logoutBtn");

const messagesList = document.getElementById("messages");
const messageInput = document.getElementById("messageInput");
const sendMessageBtn = document.getElementById("sendMessageBtn");
const generateReplyBtn = document.getElementById("generateReplyBtn");

const vacanciesList = document.getElementById("vacanciesList");
const vacancySearch = document.getElementById("vacancySearch");

const candidatesList = document.getElementById("candidatesList");
const candidatesTitle = document.getElementById("candidatesTitle");
const candidateSearch = document.getElementById("candidateSearch");
const candidatesSubtitle = document.getElementById("candidatesSubtitle");

const backToVacancies = document.getElementById("backToVacancies");
const backToCandidates = document.getElementById("backToCandidates");

const messageChannel = document.getElementById("messageChannel");
const chatCandidateStatus = document.getElementById("chatCandidateStatus");

const createInboxCandidateModal = document.getElementById("createInboxCandidateModal");

const inboxCandidateVacancy = document.getElementById("inboxCandidateVacancy");

const inboxCandidateName = document.getElementById("inboxCandidateName");

const createInboxCandidateBtn = document.getElementById("createInboxCandidate");

const closeCreateInboxCandidate = document.getElementById("closeCreateInboxCandidate");

const cancelCreateInboxCandidate = document.getElementById("cancelCreateInboxCandidate");

const confirmCreateInboxCandidate = document.getElementById("confirmCreateInboxCandidate");

// Элементы окна привязки к существующему кандидату

const linkInboxCandidateModal = document.getElementById("linkInboxCandidateModal");

const linkInboxCandidateSearch = document.getElementById("linkInboxCandidateSearch");

const linkInboxCandidateSelect = document.getElementById("linkInboxCandidateSelect");

// Все кандидаты для окна привязки входящего обращения
let linkInboxCandidates = [];

const closeLinkInboxCandidate = document.getElementById("closeLinkInboxCandidate");

const cancelLinkInboxCandidate = document.getElementById("cancelLinkInboxCandidate");

const confirmLinkInboxCandidate = document.getElementById("confirmLinkInboxCandidate");

// Добавление отклика
const addCandidateApplicationModal = document.getElementById("addCandidateApplicationModal");
const candidateApplicationVacancy = document.getElementById("candidateApplicationVacancy");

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
        generateReplyBtn.textContent = "Сгенерировать ответ";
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

const candidateStatusClasses = {
    1: "status-in-progress",
    2: "status-resume-review",
    3: "status-interview",
    4: "status-offer",
    5: "status-accepted",
    6: "status-rejected"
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
// WEBSOCKET: ПОСТОЯННОЕ СОЕДИНЕНИЕ HR
// ========================================

function stopHRSocket() {
    clearTimeout(wsReconnectTimer);
    clearInterval(wsHeartbeatTimer);

    wsReconnectTimer = null;
    wsHeartbeatTimer = null;

    if (hrSocket) {
        const socket = hrSocket;
        hrSocket = null;

        socket.onclose = null;
        socket.close();
    }
}


function scheduleHRReconnect() {
    if (wsReconnectTimer !== null) {
        return;
    }

    const delay = wsReconnectDelay;

    wsReconnectDelay = Math.min(
        wsReconnectDelay * 2,
        15000
    );

    wsReconnectTimer = setTimeout(() => {
        wsReconnectTimer = null;
        connectHRSocket();
    }, delay);
}


function connectHRSocket() {
    if (
        hrSocket &&
        (
            hrSocket.readyState === WebSocket.CONNECTING ||
            hrSocket.readyState === WebSocket.OPEN
        )
    ) {
        return;
    }

    const token = localStorage.getItem("auth_token");

    if (!token) {
        return;
    }

    const protocol = window.location.protocol === "https:"
        ? "wss:"
        : "ws:";

    const socket = new WebSocket(
        `${protocol}//${window.location.host}/ws`
    );

    hrSocket = socket;

    socket.onopen = () => {
        socket.send(JSON.stringify({
            type: "auth",
            token: token
        }));
    };

    socket.onmessage = event => {
        try {
            const data = JSON.parse(event.data);

            // Сервер подтвердил авторизацию.
            if (data.type === "auth_ok") {
                wsReconnectDelay = 1000;

                clearInterval(wsHeartbeatTimer);

                wsHeartbeatTimer = setInterval(() => {
                    if (socket.readyState === WebSocket.OPEN) {
                        socket.send(JSON.stringify({
                            type: "ping"
                        }));
                    }
                }, 25000);

                // Восстанавливаем данные после подключения.
                updateInboxCount();

                if (inboxScreen.classList.contains("active")) {
                    loadInbox();
                }

                if (
                    chatScreen.classList.contains("active") &&
                    state.selectedCandidate
                ) {
                    loadMessages(state.selectedCandidate.id);
                }

                console.log("[WebSocket] HR подключён.");

                return;
            }

            if (data.type === "pong") {
                return;
            }

            // Новое сообщение кандидата.
            if (data.type === "new_message" && data.message) {
                const message = data.message;
                const candidateId = message.candidate_id;

                const isCurrentChatOpen =
                    chatScreen.classList.contains("active") &&
                    state.selectedCandidate &&
                    String(state.selectedCandidate.id) === String(candidateId);

                if (!isCurrentChatOpen) {
                    // Увеличиваем счётчик непрочитанных сообщений.
                    const candidate = state.candidates.find(
                        item => String(item.id) === String(candidateId)
                    );

                    if (candidate) {
                        candidate.unread_count = (candidate.unread_count || 0) + 1;
                        renderCandidates(state.candidates);
                    }

                    return;
                }

                // Диалог уже открыт — обновляем историю.
                // GET-запрос автоматически отметит сообщение прочитанным.
                loadMessages(candidateId);
                return;

                const alreadyExists = state.messages.some(
                    item => String(item.id) === String(message.id)
                );

                if (alreadyExists) {
                    return;
                }

                state.messages.push(message);

                // Если история ещё загружается,
                // loadMessages объединит её с этим сообщением.
                if (
                    String(messagesLoadedForCandidateId) !==
                    String(candidateId)
                ) {
                    return;
                }

                renderMessages(state.messages);

                if (message.sender === "candidate") {
                    generationRequestId++;
                    setGenerating(false);
                }

                updateGenerateButtonState();

                return;
            }

            // Изменились входящие обращения.
            if (data.type === "inbox_updated") {
                updateInboxCount();

                if (inboxScreen.classList.contains("active")) {
                    loadInbox();
                }
            }
            // Qwen начал автоматическую генерацию.
            if (data.type === "reply_generation_started") {
                if (
                    chatScreen.classList.contains("active") &&
                    state.selectedCandidate &&
                    String(state.selectedCandidate.id) === String(data.candidate_id)
                ) {
                    generationRequestId++;
                    setGenerating(true);
                }

                return;
            }

            // Qwen успешно завершил генерацию.
            if (data.type === "new_reply_draft") {
                if (
                    chatScreen.classList.contains("active") &&
                    state.selectedCandidate &&
                    String(state.selectedCandidate.id) === String(data.candidate_id)
                ) {
                    messageInput.value = data.reply;
                    setGenerating(false);
                }

                return;
            }

            // Ошибка автоматической генерации.
            if (data.type === "reply_generation_failed") {
                if (
                    chatScreen.classList.contains("active") &&
                    state.selectedCandidate &&
                    String(state.selectedCandidate.id) === String(data.candidate_id)
                ) {
                    setGenerating(false);
                }

                return;
            }
        } catch (error) {
            console.error(
                "[WebSocket] Ошибка обработки события:",
                error
            );
        }
    };

    socket.onerror = error => {
        console.error("[WebSocket] Ошибка соединения:", error);
        socket.close();
    };

    socket.onclose = () => {
        if (hrSocket === socket) {
            hrSocket = null;
        }

        clearInterval(wsHeartbeatTimer);
        wsHeartbeatTimer = null;

        console.log("[WebSocket] Соединение закрыто.");

        scheduleHRReconnect();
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
        state.vacancies = Array.isArray(data) ? data : data.vacancies || [];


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
// ЗАГРУЗКА ВХОДЯЩИХ ОБРАЩЕНИЙ
// ========================================

async function loadInbox() {
    inboxList.innerHTML = `
        <div class="loading-state">
            Загрузка входящих обращений...
        </div>
    `;

    try {
        const response = await fetch("/api/inbox");

        if (!response.ok) {
            throw new Error(`Ошибка сервера: ${response.status}`);
        }

        const data = await response.json();

        state.inbox = data.inbox || [];

        renderInbox(state.inbox);
        updateInboxCount(data.count);

    } catch (error) {
        console.error("Ошибка загрузки входящих:", error);

        inboxList.innerHTML = `
            <div class="error-state">
                Не удалось загрузить входящие обращения.
            </div>
        `;
    }
}


// ========================================
// ОБНОВЛЕНИЕ СЧЁТЧИКА ВХОДЯЩИХ
// ========================================

async function updateInboxCount(count = null) {
    try {
        if (count === null) {
            const response = await fetch("/api/inbox/count");

            if (!response.ok) {
                throw new Error("Не удалось получить счётчик");
            }

            const data = await response.json();
            count = data.count;
        }

        inboxCount.textContent = Number(count) || 0;

    } catch (error) {
        console.error("Ошибка обновления счётчика:", error);
    }
}


// ========================================
// ОТОБРАЖЕНИЕ СПИСКА ВХОДЯЩИХ
// ========================================

function renderInbox(inbox) {
    if (!inbox.length) {
        inboxList.innerHTML = `
            <div class="empty-state">
                Новых обращений пока нет.
            </div>
        `;
        return;
    }

    inboxList.innerHTML = inbox.map((item, index) => `
        <div
            class="inbox-card"
            data-inbox-index="${index}"
        >
            <div class="inbox-card-top">
                <strong>
                    ${escapeInboxHTML(item.user_name || item.user_id || "Неизвестный пользователь")}
                </strong>

                <span class="inbox-card-channel">
                    ${escapeInboxHTML(item.channel)}
                </span>
            </div>

            <div class="inbox-card-time">
                ${formatInboxDate(item.last_message_at)}
            </div>

            <div class="inbox-card-message">
                ${escapeInboxHTML(item.last_message || "")}
            </div>
        </div>
    `).join("");

    inboxList.querySelectorAll(".inbox-card").forEach(card => {
        card.addEventListener("click", () => {
            const index = Number(card.dataset.inboxIndex);
            openInboxConversation(index);
        });
    });
}


// ========================================
// ЗАЩИТА ТЕКСТА ОТ HTML-ВСТАВОК
// ========================================

function escapeInboxHTML(value) {
    return String(value).replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}


// ========================================
// ФОРМАТИРОВАНИЕ ДАТЫ
// ========================================

function formatInboxDate(value) {
    if (!value) return "";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "";

    return date.toLocaleString("ru-RU", {
        day: "2-digit",
        month: "2-digit",
        hour: "2-digit",
        minute: "2-digit"
    });
}


// ========================================
// ОТКРЫТИЕ ПЕРЕПИСКИ ВХОДЯЩЕГО
// ========================================

function openInboxConversation(index) {
    const item = state.inbox[index];

    if (!item) return;
    state.selectedInboxIndex = index;

    inboxList.querySelectorAll(".inbox-card").forEach(card => {
        card.classList.remove("active");
    });

    const selectedCard = inboxList.querySelector(
        `[data-inbox-index="${index}"]`
    );

    if (selectedCard) {
        selectedCard.classList.add("active");
    }

    const messages = item.messages || [];

    const messagesHTML = messages.map(message => `
        <div class="inbox-message inbox-message-in">
            <div class="inbox-message-content">
                ${escapeInboxHTML(message.content || "")}
            </div>

            <div class="inbox-message-time">
                ${formatInboxDate(message.sent_at)}
            </div>
        </div>
    `).join("");

    document.getElementById("inboxChat").innerHTML = `
        <div class="inbox-chat-header">
            <div class="inbox-chat-user">
                <h2>
                    ${escapeInboxHTML(item.user_name || item.user_id || "Неизвестный пользователь")}
                </h2>
                <span>${escapeInboxHTML(item.channel)}</span>
            </div>
        
            <div class="inbox-chat-actions">
                <button class="inbox-action-button" id="createInboxCandidate">
                    Создать кандидата
                </button>
        
                <button class="inbox-action-button secondary" id="linkInboxCandidate">
                    Привязать к кандидату
                </button>
            </div>
        </div>

        <div class="inbox-chat-messages">
            ${messagesHTML || `
                <div class="empty-state">
                    Сообщений пока нет.
                </div>
            `}
        </div>
    `;
        document.getElementById("createInboxCandidate").addEventListener(
        "click",
        openCreateInboxCandidateModal
    );

    document.getElementById("linkInboxCandidate").addEventListener(
        "click",
        openLinkInboxCandidateModal
    );
}

// ========================================
// ОКНО СОЗДАНИЯ КАНДИДАТА ИЗ ВХОДЯЩИХ
// ========================================

async function openCreateInboxCandidateModal() {
    createInboxCandidateModal.classList.remove("hidden");

    const cand_name = document
  .querySelector('#inboxChat .inbox-chat-user h2')
  ?.textContent
  .trim();
    inboxCandidateName.value = cand_name;

    inboxCandidateVacancy.innerHTML = `
        <option value="">Загрузка вакансий...</option>
    `;

    try {
        const response = await fetch("/api/vacancies");

        if (!response.ok) {
            throw new Error("Не удалось загрузить вакансии");
        }

        const data = await response.json();

        // API возвращает объект с массивом vacancies
        const vacancies = Array.isArray(data) ? data : data.vacancies || [];

        inboxCandidateVacancy.innerHTML = `
            <option value="">Выберите вакансию</option>
            ${vacancies.map(vacancy => `
                <option value="${vacancy.id}">
                    ${escapeInboxHTML(vacancy.title)}
                </option>
            `).join("")}
        `;

    } catch (error) {
        console.error("Ошибка загрузки вакансий:", error);

        inboxCandidateVacancy.innerHTML = `
            <option value="">Ошибка загрузки вакансий</option>
        `;
    }
}

function closeCreateInboxCandidateModal() {
    createInboxCandidateModal.classList.add("hidden");
}

async function createCandidateFromInbox() {
    // Получаем выбранное входящее обращение
    const inboxIndex = state.selectedInboxIndex;
    const item = state.inbox[inboxIndex];

    if (inboxIndex === null || !item) {
        alert("Сначала выберите входящее обращение.");
        return;
    }

    if (!item) {
        alert("Не удалось определить входящее обращение.");
        return;
    }

    // Получаем данные из окна
    const vacancyId = inboxCandidateVacancy.value;
    const name = inboxCandidateName.value.trim();

    if (!vacancyId) {
        alert("Выберите вакансию.");
        return;
    }

    if (!name) {
        alert("Введите имя кандидата.");
        return;
    }

    confirmCreateInboxCandidate.disabled = true;
    confirmCreateInboxCandidate.textContent = "Создание...";

    try {
        const response = await apiFetch("/api/inbox/create-candidate", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                channel: item.channel,
                chat_id: item.chat_id,
                vacancy_id: Number(vacancyId),
                name: name
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || `Ошибка сервера: ${response.status}`
            );
        }

        // Закрываем окно
        // Запоминаем, что обращение успешно обработано
        state.selectedInboxIndex = null;

        // Закрываем окно
        closeCreateInboxCandidateModal();

        // Обновляем список входящих и счётчик
        await loadInbox();

        // Обновляем вакансии и количество кандидатов
        await loadVacancies();

        // Очищаем область переписки
        document.getElementById("inboxChat").innerHTML = `
            <div class="inbox-chat-empty">
                <div class="inbox-chat-empty-icon">✉</div>
                <h3>Выберите обращение</h3>
                <p>Здесь появится переписка с выбранным человеком</p>
            </div>
        `;

        alert("Кандидат успешно создан и переписка привязана!");

    } catch (error) {
        console.error("Ошибка создания кандидата:", error);

        alert(
            "Не удалось создать кандидата.\n" +
            error.message
        );

    } finally {
        confirmCreateInboxCandidate.disabled = false;
        confirmCreateInboxCandidate.textContent = "Создать и привязать";
    }
}

closeCreateInboxCandidate.addEventListener(
    "click",
    closeCreateInboxCandidateModal
);

confirmCreateInboxCandidate.addEventListener(
    "click",
    createCandidateFromInbox
);

cancelCreateInboxCandidate.addEventListener(
    "click",
    closeCreateInboxCandidateModal
);

async function openLinkInboxCandidateModal() {
    linkInboxCandidateModal.classList.remove("hidden");

    linkInboxCandidateSearch.value = "";
    linkInboxCandidates = [];

    linkInboxCandidateSelect.innerHTML = `
        <option value="">Загрузка кандидатов...</option>
    `;

    linkInboxCandidateSelect.disabled = true;
    confirmLinkInboxCandidate.disabled = true;

    try {
        const response = await fetch("/api/candidates/");

        if (!response.ok) {
            throw new Error("Не удалось загрузить кандидатов");
        }

        const data = await response.json();
        linkInboxCandidates = Array.isArray(data) ? data : [];

        renderLinkInboxCandidates();

    } catch (error) {
        console.error("Ошибка загрузки кандидатов:", error);

        linkInboxCandidateSelect.innerHTML = `
            <option value="">Ошибка загрузки кандидатов</option>
        `;
    }
}

function renderLinkInboxCandidates() {
    const query = linkInboxCandidateSearch.value
        .trim()
        .toLowerCase();

    const filtered = linkInboxCandidates.filter(candidate =>
        (candidate.name || "").toLowerCase().includes(query)
    );

    if (linkInboxCandidates.length === 0) {
        linkInboxCandidateSelect.innerHTML = `
            <option value="">Кандидатов пока нет</option>
        `;
        linkInboxCandidateSelect.disabled = true;
        confirmLinkInboxCandidate.disabled = true;
        return;
    }

    if (filtered.length === 0) {
        linkInboxCandidateSelect.innerHTML = `
            <option value="">Кандидаты не найдены</option>
        `;
        linkInboxCandidateSelect.disabled = true;
        confirmLinkInboxCandidate.disabled = true;
        return;
    }

    linkInboxCandidateSelect.innerHTML = `
        <option value="">Выберите кандидата</option>

        ${filtered.map(candidate => `
            <option value="${candidate.id}">
                ${escapeInboxHTML(candidate.name)}
            </option>
        `).join("")}
    `;

    linkInboxCandidateSelect.disabled = false;
    confirmLinkInboxCandidate.disabled = true;
}

function closeLinkInboxCandidateModal() {
    linkInboxCandidateModal.classList.add("hidden");
}

async function linkInboxToCandidate() {
    const inboxIndex = state.selectedInboxIndex;
    const item = state.inbox[inboxIndex];
    const candidateId = Number(linkInboxCandidateSelect.value);

    if (inboxIndex === null || !item) {
        alert("Сначала выберите входящее обращение");
        return;
    }

    if (!candidateId) {
        alert("Выберите кандидата");
        return;
    }

    confirmLinkInboxCandidate.disabled = true;
    confirmLinkInboxCandidate.textContent = "Привязка...";

    try {
        const response = await fetch("/api/inbox/link", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                channel: item.channel,
                chat_id: item.chat_id,
                candidate_id: candidateId
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Не удалось привязать переписку"
            );
        }

        state.selectedInboxIndex = null;

        closeLinkInboxCandidateModal();

        await loadInbox();
        await loadVacancies();

        document.getElementById("inboxChat").innerHTML = `
            <div class="inbox-chat-empty">
                <div class="inbox-chat-empty-icon">✉</div>
                <h3>Выберите обращение</h3>
                <p>Здесь появится переписка с выбранным человеком</p>
            </div>
        `;

        alert("Переписка успешно привязана к кандидату!");

    } catch (error) {
        console.error("Ошибка привязки:", error);
        alert(error.message);

    } finally {
        confirmLinkInboxCandidate.disabled = false;
        confirmLinkInboxCandidate.textContent = "Привязать";
    }
}

closeLinkInboxCandidate.addEventListener(
    "click",
    closeLinkInboxCandidateModal
);

cancelLinkInboxCandidate.addEventListener(
    "click",
    closeLinkInboxCandidateModal
);

confirmLinkInboxCandidate.addEventListener(
    "click",
    linkInboxToCandidate
);

linkInboxCandidateSearch.addEventListener("input", renderLinkInboxCandidates);

linkInboxCandidateSelect.addEventListener("change", () => {
    confirmLinkInboxCandidate.disabled =
        !linkInboxCandidateSelect.value;
});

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

        const vacancyStatus = vacancyStatuses.find(
            status => status.id === vacancy.status_id
        );

        const statusText = vacancyStatus
            ? vacancyStatus.name
            : "Неизвестный статус";

        const statusClass = statusText === "Активна"
            ? "status-active"
            : statusText === "Закрыта"
                ? "status-closed"
                : "";

        card.innerHTML = `
            <div class="vacancy-info">
                <h3>${escapeHTML(vacancy.title)}</h3>
                <div class="vacancy-department">
                    Создана: ${new Date(vacancy.created_at).toLocaleDateString("ru-RU")}
                </div>
            </div>

            <div class="vacancy-meta">
                <span class="candidates-count">
                    Всего кандидатов: ${Number(vacancy.candidates_count) || 0} 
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

function searchCandidates() {
    const query = candidateSearch.value.trim().toLowerCase();

    const filtered = state.candidates.filter(candidate =>
        (candidate.name || "").toLowerCase().includes(query)
    );

    renderCandidates(filtered);
}

// ========================================
// 8. ОТКРЫТИЕ ВАКАНСИИ
// ========================================

async function openVacancy(vacancy) {
    state.selectedVacancy = vacancy;

    candidatesTitle.textContent = vacancy.title;
    candidatesSubtitle.textContent = "Кандидаты";

        // Сначала рисуем панель вакансии
    renderVacancyInfo(vacancy);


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
        const response = await apiFetch(
            `/api/vacancies/${encodeURIComponent(vacancyId)}/candidates_hr`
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
                В этой вакансии нет ваших кандидатов.
            </div>
        `;
        return;
    }

    candidatesList.innerHTML = "";

    candidates.forEach(candidate => {
        const card = document.createElement("div");
        card.className = "candidate-card";

        const status = candidateStatuses.find(
            item => item.id === candidate.status_id
        );

        const statusText = status
            ? status.name
            : "Неизвестный статус";

        const statusClass =
            candidateStatusClasses[candidate.status_id] || "";

        card.innerHTML = `
            <div>
                <div class="candidate-name">
                    ${escapeHTML(candidate.name)}
                
                    ${
                        candidate.unread_count > 0
                            ? `<span class="unread-count">${candidate.unread_count}</span>`
                            : ""
                    }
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

    messagesLoadedForCandidateId = null;
    state.messages = [];

    // Очищаем старый черновик
    messageInput.value = "";

    // Возвращаем поле ввода в обычное состояние
    setGenerating(false);

    state.selectedCandidate = candidate;

    const chatCandidateName =
        document.getElementById("chatCandidateName");

    chatCandidateName.textContent = candidate.name;

    chatCandidateStatus.value = String(candidate.status_id);
    updateChatStatusStyle();

    // Для HR-директора показываем, какой HR-специалист
    // работает с кандидатом.
    await renderCandidateRecruiter(candidate);

        // ← НОВОЕ: рисуем панель кандидата слева
    renderCandidateInfo(candidate);

    // Сразу очищаем старую переписку
    messagesList.innerHTML = `
        <div class="loading-state">
            Загрузка переписки...
        </div>
    `;

    showScreen(chatScreen);

    await loadMessages(candidate.id);

    // Сбрасываем локальный счётчик непрочитанных сообщений.
    candidate.unread_count = 0;
    renderCandidates(state.candidates);

    // Черновик и статус генерации доступны рекрутеру,
    // закреплённому за кандидатом, а также HR-директору.
    const isCandidateOwner =
        candidate.hr_user_id != null &&
        currentUser != null &&
        Number(candidate.hr_user_id) === Number(currentUser.id);

    const isHrDirector =
        currentUser != null &&
        Number(currentUser.role_id) === HR_DIRECTOR_ROLE_ID;

    if (isCandidateOwner || isHrDirector) {
        await loadCandidateReplyDraft(candidate.id);

        // Восстанавливаем анимацию, если генерация всё ещё идёт.
        await restoreGenerationState(candidate.id);
    }
}

// Кэш пользователей для отображения имени HR-специалиста.
let usersCache = null;

async function getUsersCache() {
    if (usersCache !== null) {
        return usersCache;
    }

    try {
        const response = await fetch("/api/users/");

        if (!response.ok) {
            return [];
        }

        const data = await response.json();
        usersCache = Array.isArray(data) ? data : [];

        return usersCache;
    } catch (error) {
        console.error("[Users] Ошибка загрузки пользователей:", error);
        return [];
    }
}

async function renderCandidateRecruiter(candidate) {
    const recruiterElement =
        document.getElementById("chatCandidateRecruiter");

    if (!recruiterElement) {
        return;
    }

    // Надпись показываем только HR-директору.
    if (
        !currentUser ||
        Number(currentUser.role_id) !== HR_DIRECTOR_ROLE_ID
    ) {
        recruiterElement.textContent = "";
        recruiterElement.classList.add("hidden");
        return;
    }

    recruiterElement.classList.remove("hidden");

    if (candidate.hr_user_id == null) {
        recruiterElement.textContent = "HR-специалист: не назначен";
        return;
    }

    const users = await getUsersCache();

    const recruiter = users.find(
        user => Number(user.id) === Number(candidate.hr_user_id)
    );

    const recruiterName = recruiter
        ? recruiter.username
        : `ID ${candidate.hr_user_id}`;

    recruiterElement.textContent = `HR-специалист: ${recruiterName}`;
}

async function restoreGenerationState(candidateId) {
    try {
        const response = await apiFetch(
            `/api/candidates/${encodeURIComponent(candidateId)}/generation-status`
        );

        if (!response.ok) {
            return;
        }

        const data = await response.json();

        // Проверяем, что всё ещё открыт тот же кандидат.
        if (
            !state.selectedCandidate ||
            String(state.selectedCandidate.id) !== String(candidateId)
        ) {
            return;
        }

        if (data && data.generating) {
            setGenerating(true);
        }
    } catch (error) {
        console.error(
            "[Qwen] Ошибка проверки статуса генерации:",
            error
        );
    }
}


async function loadCandidateReplyDraft(candidateId) {
    try {
        const response = await apiFetch(
        `/api/candidates/${encodeURIComponent(candidateId)}/reply-draft/`
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || `Ошибка сервера: ${response.status}`
            );
        }

        // Проверяем, что всё ещё открыт тот же кандидат.
        if (
            !state.selectedCandidate ||
            String(state.selectedCandidate.id) !== String(candidateId)
        ) {
            return;
        }

        // Роутер черновика отдаёт объект черновика напрямую,
        // а дублирующий эндпоинт в app.py — в обёртке { draft }.
        const draftContent = data?.draft?.content ?? data?.content;

        if (draftContent) {
            messageInput.value = draftContent;
            console.log("[Qwen] Черновик загружен.");
        }

    } catch (error) {
        console.error("[Qwen] Ошибка загрузки черновика:", error);
    }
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
    const previousStatus = String(candidate.status_id);
    const newStatus = chatCandidateStatus.value;
    const vacancyId = candidate.vacancy_id ?? state.selectedVacancy?.id;

    if (newStatus === previousStatus) {
        updateChatStatusStyle();
        return;
    }

    if (!vacancyId) {
        alert("Не удалось определить вакансию для смены статуса.");
        return;
    }

    chatCandidateStatus.disabled = true;

    try {
        const response = await fetch(
            `/api/candidates/${encodeURIComponent(candidate.id)}`,
            {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    status_id: Number(newStatus),
                    vacancy_id: Number(vacancyId)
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
        candidate.status_id = Number(newStatus);

        // Обновляем кандидата в общем списке
        const candidateInList = state.candidates.find(
            item => item.id === candidate.id
        );

        if (candidateInList) {
            candidateInList.status_id = Number(newStatus);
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
        const response = await apiFetch(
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
        const response = await apiFetch(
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
        // Удаляем черновик после успешной отправки сообщения.
        try {
            const draftResponse = await apiFetch(
                `/api/candidates/${encodeURIComponent(candidateId)}/reply-draft/`,
                {
                    method: "DELETE"
                }
            );

            if (!draftResponse.ok) {
                console.error(
                    "[Draft] Не удалось удалить черновик:",
                    draftResponse.status
                );
            }
        } catch (error) {
            console.error("[Draft] Ошибка удаления черновика:", error);
        }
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
// ВЫХОД ИЗ АККАУНТА
// ========================================

logoutBtn.addEventListener("click", () => {
    stopHRSocket();

    localStorage.removeItem("auth_token");
    localStorage.removeItem("auth_user");

    window.location.href = "/login";
});

// ========================================
// 13. КНОПКИ НАЗАД
// ========================================

backToVacancies.addEventListener("click", () => {
    messagesLoadedForCandidateId = null;
    showScreen(vacanciesScreen);
});

backToCandidates.addEventListener("click", async () => {
    // HR-директору кнопка «Назад» возвращает к списку вакансий,
    // рекрутеру — к списку кандидатов выбранной вакансии.
    const isHrDirector =
        currentUser != null &&
        Number(currentUser.role_id) === HR_DIRECTOR_ROLE_ID;

    const backScreen = isHrDirector ? vacanciesScreen : candidatesScreen;

    if (!state.selectedCandidate) {
        showScreen(backScreen);
        return;
    }

    const candidateId = state.selectedCandidate.id;
    const content = messageInput.value.trim();

    // Черновик может сохранять рекрутер, закреплённый за
    // кандидатом, а также HR-директор. Остальные пользователи
    // без закрепления просто возвращаются назад без сохранения.
    const isCandidateOwner =
        state.selectedCandidate.hr_user_id != null &&
        currentUser != null &&
        Number(state.selectedCandidate.hr_user_id) === Number(currentUser.id);

    if (!isCandidateOwner && !isHrDirector) {
        messagesLoadedForCandidateId = null;
        showScreen(backScreen);
        return;
    }

    try {
        const response = await apiFetch(
            `/api/candidates/${encodeURIComponent(candidateId)}/reply-draft/`,
            {
                method: content ? "PUT" : "DELETE",
                headers: content
                    ? { "Content-Type": "application/json" }
                    : {},
                ...(content
                    ? {
                        body: JSON.stringify({ content: content })
                    }
                    : {})
            }
        );

        if (!response.ok) {
            const data = await response.json();
            throw new Error(
                data.detail || `Ошибка сервера: ${response.status}`
            );
        }

        messagesLoadedForCandidateId = null;
        showScreen(backScreen);

    } catch (error) {
        console.error("[Draft] Ошибка сохранения:", error);
        alert("Не удалось сохранить черновик: " + error.message);
    }
});

generateReplyBtn.addEventListener("click", () => {
    if (state.selectedCandidate) {
        generateCandidateReply(state.selectedCandidate.id);
    }
});

// ========================================
// ПЕРЕХОД ВО ВХОДЯЩИЕ
// ========================================

openInboxBtn.addEventListener("click", async () => {
    messagesLoadedForCandidateId = null;

    showScreen(inboxScreen);

    await loadInbox();
});

backFromInbox.addEventListener("click", () => {
    showScreen(vacanciesScreen);
});

// ========================================
// 14. ПОИСК
// ========================================

vacancySearch.addEventListener("input", searchVacancies);

candidateSearch.addEventListener("input", searchCandidates);

// ========================================
// 15. ЗАПУСК ПРИЛОЖЕНИЯ
// ========================================

let candidateStatuses = [];

async function loadCandidateStatuses() {
    try {
        const response = await fetch("/api/candidate-statuses/");

        if (!response.ok) {
            throw new Error("Не удалось загрузить статусы кандидатов");
        }

        candidateStatuses = await response.json();

        chatCandidateStatus.innerHTML = "";

        candidateStatuses.forEach(status => {
            const option = document.createElement("option");
            option.value = status.id;
            option.textContent = status.name;

            chatCandidateStatus.appendChild(option);
        });

        console.log("Статусы загружены из БД:", candidateStatuses);

    } catch (error) {
        console.error("Ошибка загрузки статусов:", error);
        throw error;
    }
}

let vacancyStatuses = [];

async function loadVacancyStatuses() {
    try {
        const response = await fetch("/api/vacancy-statuses/");

        if (!response.ok) {
            throw new Error("Не удалось загрузить статусы вакансий");
        }

        vacancyStatuses = await response.json();

        console.log("Статусы вакансий загружены из БД:", vacancyStatuses);

    } catch (error) {
        console.error("Ошибка загрузки статусов вакансий:", error);
        throw error;
    }
}


// ========================================
// КНОПКА "ЗАМЕНИТЬ РЕКРУТЕРА" (только HR-директор)
// ========================================

const HR_DIRECTOR_ROLE_ID = 2;

function renderChangeHrButton() {
    const headerActions = document.querySelector(".header-actions");
    if (!headerActions) return;

    // Убираем старую кнопку, если она уже была
    const existing = document.getElementById("changeHrBtn");
    if (existing) existing.remove();

    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "changeHrBtn";
    btn.className = "change-hr-button";
    btn.innerHTML = `<span>⇄</span><span>Заменить рекрутера</span>`;

    btn.addEventListener("click", () => {
        window.location.href = "/change-hr";
    });

    // Вставляем перед кнопкой "Выйти"
    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
        headerActions.insertBefore(btn, logoutBtn);
    } else {
        headerActions.appendChild(btn);
    }
}


async function initApp() {
    (function requireAuth() {
    const token = localStorage.getItem("auth_token");
    if (!token) {
        window.location.href = "/login";
        return;
    }
    // Опционально: можно передавать токен в fetch-запросах:
    // window.__authHeaders = { Authorization: `Bearer ${token}` };
})();

    showScreen(vacanciesScreen);
    await Promise.all([
        loadCandidateStatuses(),
        loadVacancyStatuses(),
        loadVacancies(),
        updateInboxCount()
    ]);

    connectHRSocket();


    if (Number(currentUser.role_id == HR_DIRECTOR_ROLE_ID)) {
        renderChangeHrButton();
    }

    // Открываем чат кандидата, если в URL передан ?candidate=<id>.
    await openCandidateFromUrl();

    console.log("[AI0Chat] Приложение запущено.");

}

async function openCandidateFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const candidateId = Number(params.get("candidate"));

    if (!candidateId) {
        return;
    }

    try {
        const [candidateResponse, vacanciesResponse] = await Promise.all([
            apiFetch(`/api/candidates/${encodeURIComponent(candidateId)}`),
            apiFetch(
                `/api/candidates/${encodeURIComponent(candidateId)}/vacancies/`
            ),
        ]);

        if (!candidateResponse.ok) {
            throw new Error(
                `Не удалось загрузить кандидата: ${candidateResponse.status}`
            );
        }

        const candidateData = await candidateResponse.json();

        let vacancies = [];
        if (vacanciesResponse.ok) {
            const vacanciesData = await vacanciesResponse.json();
            vacancies = Array.isArray(vacanciesData)
                ? vacanciesData
                : vacanciesData.vacancies || [];
        }

        // Статус кандидата хранится в связи с вакансией,
        // поэтому берём его из первой привязки.
        const relation = vacancies[0] || null;

        const candidate = {
            ...candidateData,
            status_id: relation ? relation.status_id : "",
            vacancy_id: relation ? relation.vacancy_id : null,
            unread_count: 0,
        };

        await openCandidate(candidate);

    } catch (error) {
        console.error("[URL] Ошибка открытия кандидата:", error);
    }
}

function setDefaultMessageChannel() {
    const sortedMessages = [...state.messages].sort(
        (a, b) => new Date(a.sent_at) - new Date(b.sent_at)
    );

    const lastMessage = sortedMessages[sortedMessages.length - 1];

    const availableChannels = [
        "telegram",
        // "whatsapp",
        // "email",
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



// ========================================
// ОТОБРАЖЕНИЕ ИНФОРМАЦИИ О ВАКАНСИИ
// ========================================

function renderVacancyInfo(vacancy) {
    const panel = document.getElementById("vacancyInfoPanel");

    if (!panel) return;

    const responsibilities = (vacancy.responsibilities || "")
        .split(",")
        .map(item => item.trim())
        .filter(Boolean);

    const requirements = (vacancy.requirements || "")
        .split(",")
        .map(item => item.trim())
        .filter(Boolean);

    const conditions = (vacancy.conditions || "")
        .split(",")
        .map(item => item.trim())
        .filter(Boolean);

    const status = vacancyStatuses.find(
    item => item.id === vacancy.status_id
    );

        const statusText = status
        ? status.name
        : "Неизвестный статус";

    const statusClass = statusText === "Активна"
        ? "status-active"
        : statusText === "Закрыта"
            ? "status-closed"
            : "";

    const statusOptionsHTML = vacancyStatuses.map(item => `
        <option
            value="${item.id}"
            ${item.id === vacancy.status_id ? "selected" : ""}
        >
            ${escapeHTML(item.name)}
        </option>
    `).join("");

    const sectionHTML = (title, items) => {
        if (!Array.isArray(items) || items.length === 0) return "";

        return `
            <div class="vacancy-info-section">
                <h3>${escapeHTML(title)}</h3>
                <ul>
                    ${items.map(item =>
                        `<li>${escapeHTML(item)}</li>`
                    ).join("")}
                </ul>
            </div>
        `;
    };

    panel.innerHTML = `
        <div class="vacancy-info-meta">
            <select
                id="vacancyStatusSelect"
                class="vacancy-status ${statusClass}"
            >
                ${statusOptionsHTML}
            </select>

            ${vacancy.created_at
                ? `<span>Создана: ${escapeHTML(formatDate(vacancy.created_at))}</span>`
                : ""}
            <span>Кандидатов: ${Number(vacancy.candidates_count) || 0}</span>
        </div>

        ${sectionHTML("Обязанности", responsibilities)}
        ${sectionHTML("Требования", requirements)}
        ${sectionHTML("Условия", conditions)}
    `;
    const vacancyStatusSelect = document.getElementById("vacancyStatusSelect");

    if (vacancyStatusSelect) {
        vacancyStatusSelect.addEventListener("change", updateVacancyStatus);
    }
}

async function updateVacancyStatus() {
    if (!state.selectedVacancy) {
        return;
    }

    const vacancy = state.selectedVacancy;
    const select = document.getElementById("vacancyStatusSelect");

    if (!select) {
        return;
    }

    const previousStatus = String(vacancy.status_id);
    const newStatus = select.value;

    if (newStatus === previousStatus) {
        return;
    }

    select.disabled = true;

    try {
        const response = await apiFetch(
            `/api/vacancies/${encodeURIComponent(vacancy.id)}`,
            {
                method: "PATCH",
                body: JSON.stringify({
                    status_id: Number(newStatus)
                })
            }
        );

        const data = await response.json().catch(() => ({}));

        if (!response.ok) {
            throw new Error(
                data.detail || `Ошибка сервера: ${response.status}`
            );
        }

        vacancy.status_id = Number(newStatus);

        const vacancyInList = state.vacancies.find(
            item => item.id === vacancy.id
        );

        if (vacancyInList) {
            vacancyInList.status_id = Number(newStatus);
        }

        renderVacancyInfo(vacancy);
        searchVacancies();

    } catch (error) {
        console.error("Ошибка изменения статуса вакансии:", error);

        select.value = previousStatus;

        alert(
            "Не удалось изменить статус вакансии.\n" +
            error.message
        );
    } finally {
        const currentSelect = document.getElementById("vacancyStatusSelect");

        if (currentSelect) {
            currentSelect.disabled = false;
        }
    }
}

// ========================================
// ОТОБРАЖЕНИЕ ИНФОРМАЦИИ О КАНДИДАТЕ
// ========================================

const SOCIAL_CHANNEL_NAMES = {
    vk: "ВКонтакте",
    telegram: "Telegram",
    // whatsapp: "WhatsApp",
    // email: "Email"
};

let currentCandidateForPanel = null;
async function renderCandidateInfo(candidate) {
    const panel = document.getElementById("candidateInfoPanel");

    if (!panel) return;
    currentCandidateForPanel = candidate;
    const status = candidateStatuses.find(
        item => item.id === candidate.status_id
    );

    const statusText = status
        ? status.name
        : "Неизвестный статус";

    const statusClass =
        candidateStatusClasses[candidate.status_id] || "";


   // Вакансии / отклики кандидата
    let vacancies = [];

    if (vacancies.length === 0) {
        try {
            const response = await fetch(
                `/api/candidates/${encodeURIComponent(candidate.id)}/vacancies/`
            );


            if (response.ok) {
                const data = await response.json();
                console.log("Ваканчии")
                console.log(data)

                // Поддержка разных форматов ответа
                if (Array.isArray(data)) {
                    vacancies = data;
                } else {
                    vacancies =
                        data.vacancies ||
                        data.items ||
                        data.results ||
                        data.applications ||
                        [];
                }
            }
        } catch (error) {
            console.warn(
                "[CandidateInfo] Не удалось загрузить вакансии:",
                error
            );
        }
    }

    const vacanciesHTML = vacancies.length
        ? `
            <table class="candidate-vacancies-table">
                <thead>
                    <tr>
                        <th>Вакансия</th>
                        <th>Дата отклика</th>
                    </tr>
                </thead>
                <tbody>
                    ${vacancies
                        .map(item => {
                            const vacancyName =
                                item.title ||
                                "—";

                            const appliedAt =
                                item.applied_at ||
                                null;

                            return `
                                <tr>
                                    <td>${escapeHTML(String(vacancyName))}</td>
                                    <td>${
                                        appliedAt
                                            ? escapeHTML(formatDate(appliedAt))
                                            : "—"
                                    }</td>
                                </tr>
                            `;
                        })
                        .join("")}
                </tbody>
            </table>
          `
        : `<div class="candidate-info-empty">Откликов нет</div>`;


    // Соцсети: сначала пробуем взять из самого объекта,
    // иначе — тянем с бэкенда.
    let socials = Array.isArray(candidate.socials)
        ? candidate.socials
        : [];

    if (socials.length === 0) {
        try {
            const response = await fetch(
                `/api/candidates/${encodeURIComponent(candidate.id)}/channels`
            );

            if (response.ok) {
                const data = await response.json();
                socials =
                    data.socials ||
                    data.links ||
                    data.channels ||
                    [];
            }
        } catch (error) {
            console.warn(
                "[CandidateInfo] Не удалось загрузить соцсети:",
                error
            );
        }
    }

    const socialsHTML = socials.length
        ? socials
              .map(social => `
                  <div class="candidate-social-row">
                      <span class="candidate-social-channel">
                          ${escapeHTML(
                              SOCIAL_CHANNEL_NAMES[social.channel] ||
                              social.channel
                          )}
                      </span>
                      <span class="candidate-social-id"
                            title="${escapeHTML(social.chat_id || "")}">
                          ${escapeHTML(social.chat_id || "—")}
                      </span>
                  </div>
              `)
              .join("")
        : `<div class="candidate-info-empty">Соцсети не привязаны</div>`;

    // История статусов (в контексте текущей вакансии)
    let statusHistory = []
    try {
        const vacancyId = candidate.vacancy_id ?? state.selectedVacancy?.id;
        const historyUrl = vacancyId
            ? `/api/candidate-statuses/history/${encodeURIComponent(candidate.id)}?vacancy_id=${encodeURIComponent(vacancyId)}`
            : `/api/candidate-statuses/history/${encodeURIComponent(candidate.id)}`;

        const response = await fetch(historyUrl);

        if (response.ok) {
            const data = await response.json();
            console.log("История статусов")
            console.log(statusHistory)
            statusHistory = data
        }
    } catch (error) {
        console.warn(
            "[CandidateInfo] Не удалось загрузить историю статусов:",
            error
        );
    }

    const historyHTML = statusHistory.length
? statusHistory
      .map(item => {
          const status = candidateStatuses.find(
              s => s.id === item.status_id
          );
          const statusName = status?.name || item.status_id;

          return `
              <div class="candidate-history-row">
                  <span class="candidate-history-status">
                      ${escapeHTML(String(statusName))}
                  </span>
                  <span class="candidate-history-time"
                        title="${escapeHTML(item.time || "")}">
                      ${escapeHTML(
    item.time
        ? new Date(item.time).toLocaleString("ru-RU", {
              day: "2-digit",
              month: "2-digit",
              year: "numeric",
              hour: "2-digit",
              minute: "2-digit",
          })
        : "—"
)}
                  </span>
              </div>
          `;
      })
      .join("")
: `<div class="candidate-info-empty">История статусов отсутствует</div>`;


    panel.innerHTML = `
        <div class="candidate-info-header">
            <div class="candidate-info-name">
            Информация по кандидату
            </div>
            <!-- 
             <span class="candidate-status ${statusClass}">
                 ${escapeHTML(statusText)}
             </span>
            -->
        </div>
        <div class="candidate-info-section">
            <h3>Имя</h3>
            <div class="candidate-info-value">
                ${escapeHTML(candidate.name)}
            </div>
        </div>

        <div class="candidate-info-section">
            <h3>Отклики</h3>
                            <button
                    type="button"
                    class="inbox-action-button secondary"
                    id="addCandidateApplicationBtn"
                >
                    Добавить отклик
                </button>
            
            <div class="candidate-vacancies">
                ${vacanciesHTML}
            </div>
        </div>

        <div class="candidate-info-section">
            <h3>Соцсети</h3>
            <div class="candidate-socials">
                ${socialsHTML}
            </div>
        </div>
        
        <div class="candidate-info-section">
            <h3>История измененеия статусов</h3>
            <div class="candidate-socials">
                ${historyHTML}
            </div>
        </div>
    `;

    document
        .getElementById("addCandidateApplicationBtn")
        ?.addEventListener("click", () => {
            openAddCandidateApplicationModal(candidate.id);
        });
}

// Добавление отклика кандидата
let addApplicationCandidateId = null;

function closeAddCandidateApplicationModal() {
    addCandidateApplicationModal.classList.add("hidden");
    addApplicationCandidateId = null;
}



async function openAddCandidateApplicationModal(candidateId) {
    addApplicationCandidateId = candidateId;
    addCandidateApplicationModal.classList.remove("hidden");

    candidateApplicationVacancy.innerHTML = `<option value="">Загрузка вакансий...</option>`;

    try {
        const [allVacanciesRes, candidateVacanciesRes] = await Promise.all([
            fetch("/api/vacancies"),
            fetch(`/api/candidates/${encodeURIComponent(candidateId)}/vacancies/`),
        ]);

        if (!allVacanciesRes.ok) {
            throw new Error("Не удалось загрузить вакансии");
        }

        const allVacanciesData = await allVacanciesRes.json();
        const allVacancies = Array.isArray(allVacanciesData)
            ? allVacanciesData
            : allVacanciesData.vacancies || [];

        // Уже привязанные к кандидату вакансии
        let candidateVacancies = [];
        if (candidateVacanciesRes.ok) {
            const candidateData = await candidateVacanciesRes.json();
            candidateVacancies = Array.isArray(candidateData)
                ? candidateData
                : candidateData.vacancies ||
                  candidateData.items ||
                  candidateData.results ||
                  candidateData.applications ||
                  [];
        } else {
            console.warn(
                "[AddApplication] Не удалось загрузить отклики кандидата:",
                candidateVacanciesRes.status
            );
        }

        // Собираем id уже занятых вакансий
        const takenVacancyIds = new Set(
            candidateVacancies
                .map(item => item.vacancy_id ?? item.vacancy?.id ?? item.id)
                .filter(id => id !== undefined && id !== null)
                .map(id => String(id))
        );
        console.log(allVacancies)

        console.log(candidateVacancies)
        console.log(takenVacancyIds)

        const availableVacancies = allVacancies.filter(
            vacancy => !takenVacancyIds.has(String(vacancy.id))
        );

        if (availableVacancies.length === 0) {
            candidateApplicationVacancy.innerHTML = `
                <option value="">Все вакансии уже привязаны</option>
            `;
            return;
        }

        candidateApplicationVacancy.innerHTML = `
            <option value="">Выберите вакансию</option>
            ${availableVacancies
                .map(vacancy => `
                    <option value="${vacancy.id}">
                        ${escapeInboxHTML(vacancy.title)}
                    </option>
                `)
                .join("")}
        `;
    } catch (error) {
        console.error("Ошибка загрузки вакансий:", error);
        candidateApplicationVacancy.innerHTML = `<option value="">Ошибка загрузки вакансий</option>`;
    }
}

// async function openAddCandidateApplicationModal(candidateId) {
//     addApplicationCandidateId = candidateId;
//     addCandidateApplicationModal.classList.remove("hidden");
//
//     candidateApplicationVacancy.innerHTML = `<option value="">Загрузка вакансий...</option>`;
//
//     try {
//         const response = await fetch("/api/vacancies");
//
//         if (!response.ok) {
//             throw new Error("Не удалось загрузить вакансии");
//         }
//
//         const data = await response.json();
//         const vacancies = Array.isArray(data) ? data : data.vacancies || [];
//
//         candidateApplicationVacancy.innerHTML = `
//             <option value="">Выберите вакансию</option>
//             ${vacancies.map(vacancy => `
//                 <option value="${vacancy.id}">
//                     ${escapeInboxHTML(vacancy.title)}
//                 </option>
//             `).join("")}
//         `;
//     } catch (error) {
//         console.error("Ошибка загрузки вакансий:", error);
//         candidateApplicationVacancy.innerHTML = `<option value="">Ошибка загрузки вакансий</option>`;
//     }
// }

async function confirmAddCandidateApplication() {
    const vacancyId = candidateApplicationVacancy.value;

    if (!vacancyId) {
        alert("Выберите вакансию");
        return;
    }

    if (!addApplicationCandidateId) {
        console.warn("[AddApplication] Не задан кандидат");
        return;
    }

    try {
        const response = await fetch(
            `/api/candidates/${encodeURIComponent(addApplicationCandidateId)}/vacancies/`,
            {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ vacancy_id: vacancyId }),
            }
        );

        if (!response.ok) {
            throw new Error("Не удалось добавить отклик");
        }

        closeAddCandidateApplicationModal();

        // Перерисовать панель кандидата, чтобы новый отклик появился в таблице
        if (currentCandidateForPanel) {
            await renderCandidateInfo(currentCandidateForPanel);
        }
    } catch (error) {
        console.error("Ошибка добавления отклика:", error);
        alert("Не удалось добавить отклик");
    }
}

// слушатели для createInboxCandidateModal
document
    .getElementById("closeAddCandidateApplication")
    .addEventListener("click", closeAddCandidateApplicationModal);

document
    .getElementById("cancelAddCandidateApplication")
    .addEventListener("click", closeAddCandidateApplicationModal);

document
    .getElementById("confirmAddCandidateApplication")
    .addEventListener("click", confirmAddCandidateApplication);



async function apiFetch(url, options = {}) {
    const token = localStorage.getItem("auth_token");
    const res = await fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            ...(options.headers || {}),
        },
    });
    if (res.status === 401) {
        localStorage.removeItem("auth_token");
        window.location.href = "/login";
        throw new Error("Unauthorized");
    }
    return res;
}

initApp();
