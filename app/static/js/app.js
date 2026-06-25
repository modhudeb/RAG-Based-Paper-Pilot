let currentSessionId = localStorage.getItem("paper_pilot_session") || null;
let webSearchEnabled = false;

const providerSelect = document.getElementById("provider-select");
const modelSelect = document.getElementById("model-select");

const sendBtn = document.getElementById("send-btn");
const userInput = document.getElementById("user-input");

sendBtn.disabled = true;
userInput.disabled = true;

const chatMessages = document.getElementById("chat-messages");

const uploadBtn = document.getElementById("upload-btn");
const pdfUpload = document.getElementById("pdf-upload");

const clearChatBtn = document.getElementById("clear-chat-btn");

const loadingOverlay = document.getElementById("loading-overlay");
const loadingText = document.getElementById("loading-text");

const webToggle = document.getElementById("web-toggle");

const BOT_AVATAR = "/static/images/logo.png";
const USER_AVATAR = "/static/images/penguin.png";

// ======================================================
// MODAL
// ======================================================

function showModal(message, { title = "Notice", error = false, confirmText = "OK", showCancel = false, onConfirm = null } = {}) {
    const overlay = document.getElementById("modal-overlay");
    const titleEl = document.getElementById("modal-title");
    const messageEl = document.getElementById("modal-message");
    const iconEl = document.getElementById("modal-icon");
    const confirmBtn = document.getElementById("modal-confirm");
    const cancelBtn = document.getElementById("modal-cancel");

    titleEl.textContent = title;
    messageEl.textContent = message;
    confirmBtn.textContent = confirmText;

    if (error) {
        iconEl.classList.add("error");
    } else {
        iconEl.classList.remove("error");
    }

    if (showCancel) {
        cancelBtn.classList.remove("hidden");
    } else {
        cancelBtn.classList.add("hidden");
    }

    overlay.classList.remove("hidden");

    confirmBtn.onclick = () => {
        overlay.classList.add("hidden");
        if (onConfirm) onConfirm();
    };

    cancelBtn.onclick = () => {
        overlay.classList.add("hidden");
    };
}

// ======================================================
// API BASE
// ======================================================

const API_BASE = "";

// ======================================================
// HELPERS
// ======================================================

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function removeWelcomeCard() {
    const welcome = chatMessages.querySelector(".welcome-card");
    if (welcome) welcome.remove();
}

// ======================================================
// MESSAGE RENDERING
// ======================================================

function addUserMessage(message) {
    removeWelcomeCard();

    const row = document.createElement("div");
    row.className = "message-row user";

    row.innerHTML = `
        <img class="avatar" src="${USER_AVATAR}" alt="You">
        <div class="bubble">${escapeHtml(message)}</div>
    `;

    chatMessages.appendChild(row);
    scrollToBottom();
}

function addAssistantMessage(message, showRetry = false) {
    removeWelcomeCard();

    const row = document.createElement("div");
    row.className = "message-row bot";

    row.innerHTML = `
        <img class="avatar" src="${BOT_AVATAR}" alt="Bot">
        <div class="bubble-wrapper">
            <div class="bubble">${renderMarkdown(message)}</div>
        </div>
    `;

    if (showRetry) {
        const retryBtn = document.createElement("button");
        retryBtn.className = "retry-btn";
        retryBtn.title = "Retry";
        retryBtn.innerHTML = `
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="23 4 23 10 17 10"/>
                <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
            </svg>
            <span>Retry</span>
        `;
        retryBtn.addEventListener("click", () => retryLastMessage(row));
        row.appendChild(retryBtn);
    }

    chatMessages.appendChild(row);
    scrollToBottom();
}

let lastUserQuestion = "";

async function retryLastMessage(botRow) {
    if (!lastUserQuestion) return;

    // Remove the bot message that failed
    botRow.remove();

    // Resend
    showTypingIndicator();

    try {
        await streamMessage(lastUserQuestion);
        loadSessions();
    } catch (error) {
        console.error(error);
        addAssistantMessage(`Error: ${error.message}`);
    } finally {
        removeTypingIndicator();
    }
}

function showTypingIndicator() {
    removeWelcomeCard();

    const row = document.createElement("div");
    row.className = "typing-indicator";
    row.id = "typing-indicator";

    row.innerHTML = `
        <img class="avatar" src="${BOT_AVATAR}" alt="Bot">
        <div class="typing-dots">
            <span></span><span></span><span></span>
        </div>
    `;

    chatMessages.appendChild(row);
    scrollToBottom();
}

function removeTypingIndicator() {
    const el = document.getElementById("typing-indicator");
    if (el) el.remove();
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

function renderMarkdown(text) {
    let html = escapeHtml(text);

    // Tables: | col | col | ... with separator line |---|---|
    html = html.replace(/\|(.+)\|\n\|[-| :]+\|\n((?:\|.+\|\n?)*)/g, (_, header, body) => {
        const headers = header.split("|").map(c => c.trim()).filter(Boolean);
        const rows = body.trim().split("\n").map(row =>
            row.split("|").map(c => c.trim()).filter(Boolean)
        );
        let table = "<table><thead><tr>";
        headers.forEach(h => { table += `<th>${h}</th>`; });
        table += "</tr></thead><tbody>";
        rows.forEach(row => {
            table += "<tr>";
            row.forEach(cell => { table += `<td>${cell}</td>`; });
            table += "</tr>";
        });
        table += "</tbody></table>";
        return table;
    });

    // Bold **text**
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");

    // Inline code `text`
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");

    // Links [text](url)
    html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');

    // Line breaks
    html = html.replace(/\n/g, "<br>");

    return html;
}

// ======================================================
// LOADING OVERLAY
// ======================================================

function showLoading(text) {
    loadingText.textContent = text;
    loadingOverlay.classList.remove("hidden");
}

function hideLoading() {
    loadingOverlay.classList.add("hidden");
}

// ======================================================
// PAST SESSIONS
// ======================================================

async function loadSessions() {
    const container = document.getElementById("sessions-list");

    try {
        const response = await fetch(`${API_BASE}/sessions`);
        const sessions = await response.json();

        if (sessions.length === 0) {
            container.innerHTML = `<p class="sessions-empty">No past chats yet.</p>`;
            return;
        }

        container.innerHTML = "";

        sessions.forEach((session) => {
            const item = document.createElement("div");
            item.className = "session-item";

            if (session.session_id === currentSessionId) {
                item.classList.add("active");
            }

            const date = new Date(session.created_at);
            const label = date.toLocaleDateString(undefined, {
                month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"
            });

            item.innerHTML = `
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
                </svg>
                <span>${label}</span>
                <button class="session-delete" title="Delete chat">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <polyline points="3 6 5 6 21 6"/>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                    </svg>
                </button>
            `;

            item.addEventListener("click", (e) => {
                if (!e.target.closest(".session-delete")) {
                    loadSession(session.session_id);
                }
            });

            const deleteBtn = item.querySelector(".session-delete");
            deleteBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                deleteSession(session.session_id);
            });

            container.appendChild(item);
        });
    } catch (error) {
        console.error("Failed to load sessions:", error);
    }
}

async function loadSession(sessionId) {
    currentSessionId = sessionId;
    localStorage.setItem("paper_pilot_session", sessionId);
    sendBtn.disabled = true;
    userInput.disabled = true;

    chatMessages.innerHTML = "";

    try {
        // Restore the session's FAISS index into memory first
        const restoreResponse = await fetch(
            `${API_BASE}/session/${sessionId}/restore`,
            { method: "POST" }
        );

        if (!restoreResponse.ok) {
            currentSessionId = null;
            localStorage.removeItem("paper_pilot_session");
            showModal("Session files not found on disk. This chat cannot be restored.", {
                title: "Error",
                error: true
            });
            return;
        }

        const response = await fetch(`${API_BASE}/session/${sessionId}`);
        const messages = await response.json();

        sendBtn.disabled = false;
        userInput.disabled = false;

        if (messages.length === 0) {
            chatMessages.innerHTML = `
                <div class="welcome-card">
                    <img src="${BOT_AVATAR}" alt="Paper Pilot">
                    <h3>Session loaded</h3>
                    <p>No messages yet. Start asking questions.</p>
                </div>
            `;
        } else {
            messages.forEach((msg) => {
                addUserMessage(msg.user);
                addAssistantMessage(msg.assistant);
            });
        }
    } catch (error) {
        console.error("Failed to load session:", error);
        sendBtn.disabled = false;
        userInput.disabled = false;
        chatMessages.innerHTML = `
            <div class="welcome-card">
                <img src="${BOT_AVATAR}" alt="Paper Pilot">
                <h3>Session loaded</h3>
                <p>Could not load history. You can still chat.</p>
            </div>
        `;
    }

    loadSessions();
}

async function deleteSession(sessionId) {
    showModal("Are you sure you want to delete this chat session? This cannot be undone.", {
        title: "Delete Chat",
        error: true,
        confirmText: "Delete",
        showCancel: true,
        onConfirm: async () => {
            try {
                await fetch(`${API_BASE}/session/${sessionId}`, {
                    method: "DELETE"
                });

                if (currentSessionId === sessionId) {
                    currentSessionId = null;
                    localStorage.removeItem("paper_pilot_session");
                    sendBtn.disabled = true;
                    userInput.disabled = true;
                    chatMessages.innerHTML = `
                        <div class="welcome-card">
                            <img src="${BOT_AVATAR}" alt="Paper Pilot">
                            <h3>Welcome to Paper Pilot</h3>
                            <p>Upload a research paper (PDF) and start asking questions. Toggle web search to include online results.</p>
                        </div>
                    `;
                }

                loadSessions();
            } catch (error) {
                console.error("Failed to delete session:", error);
                showModal("Failed to delete session.", { title: "Error", error: true });
            }
        }
    });
}

// ======================================================
// MODELS
// ======================================================

async function loadModels() {
    const provider = providerSelect.value;

    try {
        const response = await fetch(`${API_BASE}/models/${provider}`);
        const models = await response.json();

        modelSelect.innerHTML = "";

        models.forEach((model) => {
            const option = document.createElement("option");
            option.value = model;
            option.textContent = model;
            modelSelect.appendChild(option);
        });
    } catch (error) {
        console.error(error);
        showModal("Failed to load models.", { title: "Error", error: true });
    }
}

// ======================================================
// STREAMING
// ======================================================

async function streamMessage(question) {
    let response;

    try {
        response = await fetch(`${API_BASE}/chat/stream`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                session_id: currentSessionId,
                question: question,
                provider: providerSelect.value,
                model: modelSelect.value,
                web_search: webSearchEnabled
            })
        });
    } catch (networkError) {
        throw new Error("Network error — is the server running?");
    }

    if (!response.ok) {
        const errorText = await response.text();

        // Check for Groq model terms error
        if (errorText.includes("terms") || errorText.includes("model_terms_required") || errorText.includes("MODEL_TERMS_REQUIRED")) {
            showModal(
                "This model is not available — terms need to be accepted by the org admin.\n\nPlease select a different model.",
                { title: "Model Unavailable", error: true }
            );
            return;
        }

        throw new Error(errorText || `Server error (${response.status})`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let rawText = "";

    // Create message row with avatar
    removeWelcomeCard();
    removeTypingIndicator();

    const row = document.createElement("div");
    row.className = "message-row bot";

    row.innerHTML = `
        <img class="avatar" src="${BOT_AVATAR}" alt="Bot">
        <div class="bubble-wrapper">
            <div class="bubble"></div>
        </div>
    `;

    chatMessages.appendChild(row);

    const bubble = row.querySelector(".bubble");

    while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        rawText += decoder.decode(value);

        // Check for Groq error tokens
        if (rawText.startsWith("__GROQ_ERROR__:MODEL_TERMS_REQUIRED")) {
            row.remove();
            showModal(
                "This model is not available — terms need to be accepted by the org admin.\n\nPlease select a different model.",
                { title: "Model Unavailable", error: true }
            );
            return;
        }

        if (rawText.startsWith("__GROQ_ERROR__:")) {
            const msg = rawText.replace("__GROQ_ERROR__:", "");
            row.remove();
            showModal(msg, { title: "Model Error", error: true });
            return;
        }

        bubble.innerHTML = renderMarkdown(rawText);
        scrollToBottom();
    }

    // Add retry button after streaming completes
    if (rawText.trim()) {
        const retryBtn = document.createElement("button");
        retryBtn.className = "retry-btn";
        retryBtn.title = "Retry";
        retryBtn.innerHTML = `
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="23 4 23 10 17 10"/>
                <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
            </svg>
            <span>Retry</span>
        `;
        retryBtn.addEventListener("click", () => {
            row.remove();
            showTypingIndicator();
            streamMessage(lastUserQuestion)
                .then(() => loadSessions())
                .catch((e) => addAssistantMessage(`Error: ${e.message}`, true))
                .finally(() => removeTypingIndicator());
        });
        row.appendChild(retryBtn);
    }
}

// ======================================================
// SEND MESSAGE
// ======================================================

async function sendMessage() {
    if (!currentSessionId) {
        showModal("Please upload a PDF first.", { title: "Notice" });
        return;
    }

    const question = userInput.value.trim();
    if (!question) return;

    lastUserQuestion = question;

    addUserMessage(question);
    userInput.value = "";
    userInput.style.height = "auto";
    sendBtn.disabled = true;

    showTypingIndicator();

    try {
        await streamMessage(question);
        loadSessions();
    } catch (error) {
        console.error(error);
        addAssistantMessage(`Error: ${error.message}`, true);
    } finally {
        removeTypingIndicator();
        sendBtn.disabled = false;
        userInput.focus();
    }
}

// ======================================================
// PDF UPLOAD
// ======================================================

async function uploadPdf() {
    const file = pdfUpload.files[0];

    if (!file) {
        showModal("Please select a PDF file.", { title: "Notice" });
        return;
    }

    showLoading("Processing PDF...");

    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await fetch(`${API_BASE}/upload`, {
            method: "POST",
            body: formData
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(errorText || `Upload failed (${response.status})`);
        }

        const data = await response.json();
        currentSessionId = data.session_id;
        localStorage.setItem("paper_pilot_session", currentSessionId);
        sendBtn.disabled = false;
        userInput.disabled = false;

        addAssistantMessage(
            `PDF uploaded successfully.\n\nDocument: ${file.name}\nChunks: ${data.chunks}`
        );
    } catch (error) {
        console.error(error);
        addAssistantMessage(`Upload failed: ${error.message}`);
    } finally {
        hideLoading();
    }
}

// ======================================================
// CLEAR CHAT
// ======================================================

async function clearChat() {
    if (currentSessionId) {
        try {
            await fetch(`${API_BASE}/clear`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ session_id: currentSessionId })
            });
        } catch (error) {
            console.error(error);
        }
    }

    currentSessionId = null;
    localStorage.removeItem("paper_pilot_session");
    sendBtn.disabled = true;
    userInput.disabled = true;

    chatMessages.innerHTML = `
        <div class="welcome-card">
            <img src="${BOT_AVATAR}" alt="Paper Pilot">
            <h3>Welcome to Paper Pilot</h3>
            <p>Upload a research paper (PDF) and start asking questions. Toggle web search to include online results.</p>
        </div>
    `;
}

// ======================================================
// WEB SEARCH TOGGLE
// ======================================================

webToggle.addEventListener("click", () => {
    webSearchEnabled = !webSearchEnabled;
    webToggle.classList.toggle("active", webSearchEnabled);
});

// ======================================================
// EVENTS
// ======================================================

providerSelect.addEventListener("change", loadModels);

sendBtn.addEventListener("click", sendMessage);

uploadBtn.addEventListener("click", uploadPdf);

clearChatBtn.addEventListener("click", clearChat);

userInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
    }
});

// Auto-resize textarea
userInput.addEventListener("input", () => {
    userInput.style.height = "auto";
    userInput.style.height = Math.min(userInput.scrollHeight, 120) + "px";
});

// ======================================================
// INITIALIZATION
// ======================================================

async function init() {
    loadModels();

    // Restore saved session on page load
    if (currentSessionId) {
        sendBtn.disabled = true;
        userInput.disabled = true;

        try {
            const response = await fetch(
                `${API_BASE}/session/${currentSessionId}/restore`,
                { method: "POST" }
            );

            if (response.ok) {
                sendBtn.disabled = false;
                userInput.disabled = false;

                const historyResponse = await fetch(
                    `${API_BASE}/session/${currentSessionId}`
                );
                const messages = await historyResponse.json();

                chatMessages.innerHTML = "";

                if (messages.length === 0) {
                    chatMessages.innerHTML = `
                        <div class="welcome-card">
                            <img src="${BOT_AVATAR}" alt="Paper Pilot">
                            <h3>Session restored</h3>
                            <p>No previous messages. Start chatting.</p>
                        </div>
                    `;
                } else {
                    messages.forEach((msg) => {
                        addUserMessage(msg.user);
                        addAssistantMessage(msg.assistant);
                    });
                }
            } else {
                currentSessionId = null;
                localStorage.removeItem("paper_pilot_session");
            }
        } catch (error) {
            console.error("Failed to restore session:", error);
            currentSessionId = null;
            localStorage.removeItem("paper_pilot_session");
        }
    }

    // Load session list AFTER restore so active highlight is correct
    loadSessions();
}

init();
