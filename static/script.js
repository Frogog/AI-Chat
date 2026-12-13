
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


// ========================================
// 2. ЭЛЕМЕНТЫ ИНТЕРФЕЙСА
// ========================================

const vacanciesScreen = document.getElementById("vacanciesScreen");
const candidatesScreen = document.getElementById("candidatesScreen");
const chatScreen = document.getElementById("chatScreen");

const messagesList = document.getElementById("messages");

const vacanciesList = document.getElementById("vacanciesList");
const vacancySearch = document.getElementById("vacancySearch");

const candidatesList = document.getElementById("candidatesList");
const candidatesTitle = document.getElementById("candidatesTitle");
const candidatesSubtitle = document.getElementById("candidatesSubtitle");

const backToVacancies = document.getElementById("backToVacancies");
const backToCandidates = document.getElementById("backToCandidates");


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
    candidatesList.innerHTML = `
        <div class="loading-state">
            Загрузка кандидатов...
        </div>
    `;

    try {
        const response = await fetch(
            `/api/vacancies/${encodeURIComponent(vacancyId)}/candidates`
        );

        if (!response.ok) {
            throw new Error(`Ошибка сервера: ${response.status}`);
        }


        const data = await response.json();
        state.candidates = data.candidates || [];


        renderCandidates(state.candidates);

    } catch (error) {
        console.error("Ошибка загрузки кандидатов:", error);

        candidatesList.innerHTML = `
            <div class="error-state">
                Не удалось загрузить кандидатов.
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

        card.innerHTML = `
            <div>
                <div class="candidate-name">
                    ${escapeHTML(candidate.name)}
                </div>

                <div class="candidate-date">
                    Отклик: ${formatDate(candidate.applied_at)}
                </div>
            </div>

            <span class="candidate-status">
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
    state.selectedCandidate = candidate;

    const chatCandidateName =
        document.getElementById("chatCandidateName");

    const chatCandidateStatus =
        document.getElementById("chatCandidateStatus");

    chatCandidateName.textContent = candidate.name;

    chatCandidateStatus.textContent =
        candidateStatuses[candidate.status] || candidate.status;

    showScreen(chatScreen);

    await loadMessages(candidate.id);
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

        state.messages = data.messages || [];

        renderMessages(state.messages);

    } catch (error) {
        console.error("Ошибка загрузки сообщений:", error);

        messagesList.innerHTML = `
            <div class="error-state">
                Не удалось загрузить переписку.
            </div>
        `;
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
        email: "Email"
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
// 13. КНОПКИ НАЗАД
// ========================================

backToVacancies.addEventListener("click", () => {
    showScreen(vacanciesScreen);
});

backToCandidates.addEventListener("click", () => {
    showScreen(candidatesScreen);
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

initApp();
