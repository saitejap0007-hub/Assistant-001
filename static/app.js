/**
 * Smart Assistant - Version 0001
 * Frontend Controller & Real-Time Streaming Handler
 */

let currentChatId = null;
let currentPersona = "general";
let currentModel = "Built-in Offline Engine (v0001)";
let isGenerating = false;

// Voice Controller State
let isVoiceActive = false;
let voiceState = "OFF"; // "OFF" | "STANDBY" | "COMMAND"
let isVoiceSpeakingEnabled = true;
let recognition = null;
let commandTimer = null;

// DOM Elements
const chatListEl = document.getElementById("chatList");
const messagesContainerEl = document.getElementById("messagesContainer");
const chatInputEl = document.getElementById("chatInput");
const btnSendEl = document.getElementById("btnSend");
const btnNewChatEl = document.getElementById("btnNewChat");
const personaSelectorEl = document.getElementById("personaSelector");
const modelSelectorEl = document.getElementById("modelSelector");
const statusBadgeEl = document.getElementById("statusBadge");
const statusDotEl = document.getElementById("statusDot");
const statusTextEl = document.getElementById("statusText");
const btnExportEl = document.getElementById("btnExport");

// Voice Elements
const btnVoiceToggleEl = document.getElementById("btnVoiceToggle");
const voiceToggleLabelEl = document.getElementById("voiceToggleLabel");
const btnVoiceMuteEl = document.getElementById("btnVoiceMute");
const iconSpeakerOnEl = document.getElementById("iconSpeakerOn");
const iconSpeakerOffEl = document.getElementById("iconSpeakerOff");
const voiceActiveBannerEl = document.getElementById("voiceActiveBanner");
const voiceIndicatorDotEl = document.getElementById("voiceIndicatorDot");
const voiceBannerTextEl = document.getElementById("voiceBannerText");
const btnMicInputEl = document.getElementById("btnMicInput");

// Modals
const docsModalEl = document.getElementById("docsModal");
const btnOpenDocsEl = document.getElementById("btnOpenDocs");
const btnCloseDocsModalEl = document.getElementById("btnCloseDocsModal");
const dropzoneEl = document.getElementById("dropzone");
const docListContainerEl = document.getElementById("docListContainer");
const fileUploadInputEl = document.getElementById("fileUploadInput");
const attachedDocNotificationEl = document.getElementById("attachedDocNotification");

const settingsModalEl = document.getElementById("settingsModal");
const btnOpenSettingsEl = document.getElementById("btnOpenSettings");
const btnCloseSettingsModalEl = document.getElementById("btnCloseSettingsModal");
const dbPathDisplayEl = document.getElementById("dbPathDisplay");
const ollamaStatusDetailEl = document.getElementById("ollamaStatusDetail");

// --- Initialization ---
document.addEventListener("DOMContentLoaded", async () => {
  setupEventListeners();
  await checkStatus();
  await loadChats();

  // Auto-detect Ollama status every 5 seconds
  setInterval(checkStatus, 5000);
});

// --- System & Status Check ---
async function checkStatus() {
  try {
    const res = await fetch("/api/status");
    if (!res.ok) throw new Error("Status check failed");
    const data = await res.json();

    // Update status pill
    if (data.ollama && data.ollama.running) {
      statusDotEl.className = "status-dot";
      statusTextEl.innerText = `Ollama (${data.ollama.models.length} Models)`;
      
      // Update model dropdown
      modelSelectorEl.innerHTML = "";
      data.ollama.models.forEach(m => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.innerText = m;
        modelSelectorEl.appendChild(opt);
      });
      // Add fallback engine too
      const fallbackOpt = document.createElement("option");
      fallbackOpt.value = "Built-in Offline Engine (v0001)";
      fallbackOpt.innerText = "Built-in Offline Engine (v0001)";
      modelSelectorEl.appendChild(fallbackOpt);
      currentModel = data.ollama.default_model;
      modelSelectorEl.value = currentModel;
    } else {
      statusDotEl.className = "status-dot offline";
      statusTextEl.innerText = "Built-in Offline Engine (v0001)";
    }

    if (dbPathDisplayEl) dbPathDisplayEl.innerText = data.database;
    if (ollamaStatusDetailEl) {
      ollamaStatusDetailEl.innerHTML = data.ollama.running 
        ? `<span style="color: var(--success); font-weight: 600;">Connected</span> (${data.ollama.models.join(', ') || 'No models pulled yet'})`
        : `<span style="color: #38bdf8; font-weight: 600;">Built-in Offline Engine Active</span> (Ollama not running on port 11434)`;
    }
  } catch (err) {
    console.warn("Could not fetch server status:", err);
    statusTextEl.innerText = "Offline Mode";
  }
}

// --- Conversations List & Management ---
async function loadChats() {
  try {
    const res = await fetch("/api/chats");
    const data = await res.json();
    chatListEl.innerHTML = "";

    if (!data.chats || data.chats.length === 0) {
      // Only create an initial chat if the database has ZERO chats
      await startNewChat();
      return;
    }

    data.chats.forEach(chat => {
      const item = document.createElement("div");
      item.className = `chat-item ${chat.id === currentChatId ? 'active' : ''}`;
      item.onclick = () => selectChat(chat.id);

      const titleSpan = document.createElement("span");
      titleSpan.className = "chat-item-title";
      titleSpan.innerText = chat.title || "Untitled Conversation";

      const delBtn = document.createElement("button");
      delBtn.className = "chat-item-delete";
      delBtn.innerHTML = "&times;";
      delBtn.title = "Delete Chat";
      delBtn.onclick = (e) => {
        e.stopPropagation();
        deleteChat(chat.id);
      };

      item.appendChild(titleSpan);
      item.appendChild(delBtn);
      chatListEl.appendChild(item);
    });

    // If no chat is active, restore last active chat or select the top one
    if (!currentChatId) {
      const savedChatId = localStorage.getItem("activeChatId");
      const target = data.chats.find(c => c.id === savedChatId) || data.chats[0];
      if (target) {
        await selectChat(target.id);
      }
    }
  } catch (err) {
    console.error("Failed to load chat list:", err);
  }
}

async function startNewChat() {
  try {
    const res = await fetch("/api/chats", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "New Conversation", persona: currentPersona })
    });
    const newChat = await res.json();
    currentChatId = newChat.id;
    localStorage.setItem("activeChatId", newChat.id);
    await loadChats();
    renderEmptyState();
    chatInputEl.focus();
  } catch (err) {
    console.error("Error creating new chat:", err);
  }
}

async function selectChat(chatId) {
  if (isGenerating) return;
  currentChatId = chatId;
  localStorage.setItem("activeChatId", chatId);
  await loadChats(); // updates active highlight

  try {
    const res = await fetch(`/api/chats/${chatId}`);
    if (!res.ok) throw new Error("Chat not found");
    const data = await res.json();

    if (data.chat && data.chat.persona) {
      currentPersona = data.chat.persona;
      personaSelectorEl.value = currentPersona;
    }

    if (!data.messages || data.messages.length === 0) {
      renderEmptyState();
    } else {
      messagesContainerEl.innerHTML = "";
      data.messages.forEach(m => {
        appendMessageRow(m.role, m.content, false);
      });
      scrollToBottom();
    }
  } catch (err) {
    console.error("Failed to select chat:", err);
  }
}

async function deleteChat(chatId) {
  if (!confirm("Are you sure you want to delete this conversation?")) return;
  try {
    await fetch(`/api/chats/${chatId}`, { method: "DELETE" });
    if (currentChatId === chatId) {
      currentChatId = null;
      await startNewChat();
    } else {
      await loadChats();
    }
  } catch (err) {
    console.error("Error deleting chat:", err);
  }
}

// --- Empty State View ---
function renderEmptyState() {
  messagesContainerEl.innerHTML = `
    <div class="empty-state">
      <div class="empty-icon">01</div>
      <h2 class="empty-title">Smart Assistant (v0001)</h2>
      <p class="empty-subtitle">
        Your private, on-device companion. Conversations and documents stay 100% on this computer with zero internet transmission.
      </p>

      <div class="quick-prompts-grid">
        <div class="prompt-card" onclick="useQuickPrompt('What can you do for me completely offline?')">
          <div class="prompt-card-title">🛡️ Offline Capabilities</div>
          <div class="prompt-card-desc">Learn how this assistant safeguards your privacy.</div>
        </div>
        <div class="prompt-card" onclick="useQuickPrompt('Write a clean Python script to parse and summarize local files.')">
          <div class="prompt-card-title">💻 Code Architecture</div>
          <div class="prompt-card-desc">Generate robust, production-grade code.</div>
        </div>
        <div class="prompt-card" onclick="useQuickPrompt('How do I pull and run Llama 3.2 or Qwen 2.5 with Ollama?')">
          <div class="prompt-card-title">🦙 Connect Local LLMs</div>
          <div class="prompt-card-desc">Add open-source models for uncensored power.</div>
        </div>
        <div class="prompt-card" onclick="useQuickPrompt('Help me outline a strategy for organizing my personal notes and tasks.')">
          <div class="prompt-card-title">🧠 Brainstorm & Plan</div>
          <div class="prompt-card-desc">Structure your thoughts and priorities.</div>
        </div>
      </div>
    </div>
  `;
}

function useQuickPrompt(text) {
  chatInputEl.value = text;
  handleSendMessage();
}

// --- Markdown & Code Formatting ---
function parseMarkdown(text) {
  if (typeof marked !== "undefined" && marked.parse) {
    try {
      return marked.parse(text);
    } catch (e) {
      console.warn("Marked failed:", e);
    }
  }
  // Simple fallback converter if marked CDN is unreachable offline
  let escaped = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  // Code blocks
  escaped = escaped.replace(/```([a-zA-Z0-9]*)\n([\s\S]*?)```/g, (match, lang, code) => {
    return `<div class="code-block"><div class="code-header"><span>${lang || 'code'}</span><button class="btn-copy-code" onclick="copyCode(this)">Copy</button></div><pre><code>${code}</code></pre></div>`;
  });

  // Inline code
  escaped = escaped.replace(/`([^`]+)`/g, "<code>$1</code>");
  // Bold
  escaped = escaped.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  // Line breaks
  escaped = escaped.replace(/\n/g, "<br>");
  return escaped;
}

// Enhance code blocks with copy buttons after marked parsing
function enhanceCodeBlocks(container) {
  const pres = container.querySelectorAll("pre");
  pres.forEach(pre => {
    if (pre.parentElement.classList.contains("code-block")) return;
    const code = pre.querySelector("code");
    const lang = code ? (code.className.replace("language-", "") || "code") : "code";
    
    const wrapper = document.createElement("div");
    wrapper.className = "code-block";
    wrapper.innerHTML = `
      <div class="code-header">
        <span>${lang}</span>
        <button class="btn-copy-code" onclick="copyCode(this)">Copy</button>
      </div>
    `;
    pre.parentNode.insertBefore(wrapper, pre);
    wrapper.appendChild(pre);
  });
}

window.copyCode = function(button) {
  const codeBlock = button.closest(".code-block");
  const codeEl = codeBlock.querySelector("code");
  if (!codeEl) return;
  navigator.clipboard.writeText(codeEl.innerText).then(() => {
    button.innerText = "Copied!";
    setTimeout(() => { button.innerText = "Copy"; }, 2000);
  });
};

// --- Render Message Row ---
function appendMessageRow(role, initialContent = "", isStreaming = false) {
  // Clear empty state if present
  const emptyState = messagesContainerEl.querySelector(".empty-state");
  if (emptyState) emptyState.remove();

  const row = document.createElement("div");
  row.className = `message-row ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.innerText = role === "user" ? "U" : "01";

  const contentCol = document.createElement("div");
  contentCol.className = "message-content";

  const header = document.createElement("div");
  header.className = "message-header";
  header.innerHTML = `
    <span class="message-author">${role === "user" ? "You" : "Smart Assistant (v0001)"}</span>
    <span>&bull;</span>
    <span>${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
  `;

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  bubble.innerHTML = parseMarkdown(initialContent);

  contentCol.appendChild(header);
  contentCol.appendChild(bubble);
  row.appendChild(avatar);
  row.appendChild(contentCol);

  messagesContainerEl.appendChild(row);
  enhanceCodeBlocks(bubble);
  scrollToBottom();

  return { row, bubble };
}

function scrollToBottom() {
  messagesContainerEl.scrollTop = messagesContainerEl.scrollHeight;
}

// --- Send Message & Real-time Streaming ---
async function handleSendMessage() {
  const text = chatInputEl.value.trim();
  if (!text || isGenerating) return;

  if (!currentChatId) {
    await startNewChat();
  }

  // Clear input
  chatInputEl.value = "";
  chatInputEl.style.height = "auto";

  // Append User Message
  appendMessageRow("user", text);
  isGenerating = true;
  btnSendEl.disabled = true;

  // Append empty assistant placeholder row
  const { bubble } = appendMessageRow("assistant", "", true);

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chat_id: currentChatId,
        message: text,
        model: currentModel,
        persona: currentPersona
      })
    });

    if (!response.ok) throw new Error("Network response was not ok");

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let accumulatedText = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const chunk = decoder.decode(value, { stream: true });
      const lines = chunk.split("\n");

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const raw = line.slice(6).trim();
          if (!raw) continue;
          try {
            const parsed = JSON.parse(raw);
            if (parsed.token) {
              accumulatedText += parsed.token;
              bubble.innerHTML = parseMarkdown(accumulatedText);
              enhanceCodeBlocks(bubble);
              scrollToBottom();
            }
          } catch (e) {
            // Ignore parse errors on partial chunks
          }
        }
      }
    }

    // Refresh chat list to update title if it changed
    await loadChats();
  } catch (err) {
    bubble.innerHTML = `<span style="color: var(--danger);">Error generating response: ${err.message}</span>`;
  } finally {
    isGenerating = false;
    btnSendEl.disabled = false;
    chatInputEl.focus();
  }
}

// --- Knowledge Base (Offline RAG) Management ---
async function loadDocuments() {
  try {
    const res = await fetch("/api/documents");
    const data = await res.json();
    docListContainerEl.innerHTML = "";

    if (!data.documents || data.documents.length === 0) {
      docListContainerEl.innerHTML = `<div style="font-size: 12px; color: var(--text-muted); text-align: center; padding: 10px;">No files indexed yet.</div>`;
      return;
    }

    data.documents.forEach(doc => {
      const item = document.createElement("div");
      item.className = "doc-item";
      item.innerHTML = `
        <div>
          <div style="font-weight: 500; color: var(--text-primary);">${doc.filename}</div>
          <div style="font-size: 11px; color: var(--text-muted);">${doc.char_count.toLocaleString()} characters &bull; ${doc.created_at}</div>
        </div>
        <button class="chat-item-delete" style="opacity: 1;" onclick="deleteDocument(${doc.id})">&times;</button>
      `;
      docListContainerEl.appendChild(item);
    });
  } catch (err) {
    console.error("Failed to load documents:", err);
  }
}

async function uploadFile(file) {
  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/api/documents", {
      method: "POST",
      body: formData
    });
    if (!res.ok) throw new Error("Upload failed");
    const data = await res.json();
    
    // Show notification
    if (attachedDocNotificationEl) {
      attachedDocNotificationEl.style.display = "inline";
      attachedDocNotificationEl.innerText = `✓ Indexed ${file.name}`;
      setTimeout(() => {
        attachedDocNotificationEl.style.display = "none";
      }, 4000);
    }

    await loadDocuments();
  } catch (err) {
    alert("Could not index file: " + err.message);
  }
}

window.deleteDocument = async function(docId) {
  if (!confirm("Remove this document from local knowledge base?")) return;
  try {
    await fetch(`/api/documents/${docId}`, { method: "DELETE" });
    await loadDocuments();
  } catch (err) {
    console.error("Error deleting document:", err);
  }
};

// --- Export Conversation ---
async function exportCurrentChat() {
  if (!currentChatId) return;
  try {
    const res = await fetch(`/api/chats/${currentChatId}`);
    const data = await res.json();
    let md = `# ${data.chat.title || "Smart Assistant Conversation"}\n`;
    md += `*Exported from Smart Assistant Version 0001 on ${new Date().toLocaleString()}*\n\n---\n\n`;

    data.messages.forEach(m => {
      const author = m.role === "user" ? "### 👤 User" : "### 🤖 Smart Assistant (v0001)";
      md += `${author}\n*${m.timestamp}*\n\n${m.content}\n\n---\n\n`;
    });

    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(data.chat.title || "chat").replace(/[^a-z0-9]/gi, "_").toLowerCase()}_export.md`;
    a.click();
    URL.revokeObjectURL(a);
  } catch (err) {
    alert("Export failed: " + err.message);
  }
}

// --- Voice Controller (Wake word: "gum gum") ---
function playChime(freq1 = 587.33, freq2 = 880) {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(freq1, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(freq2, ctx.currentTime + 0.12);
    gain.gain.setValueAtTime(0.12, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.3);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.3);
  } catch (e) {}
}

function speakText(text) {
  if (!isVoiceSpeakingEnabled || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const clean = text.replace(/[*_#`>]/g, "").trim();
  if (!clean) return;
  const utterance = new SpeechSynthesisUtterance(clean);
  utterance.rate = 1.05;
  utterance.pitch = 1.0;
  window.speechSynthesis.speak(utterance);
}

let isRecognizing = false;

function safeStartRecognition() {
  if (!recognition || isRecognizing) return;
  try {
    recognition.start();
    isRecognizing = true;
  } catch (e) {
    console.warn("Recognition already active or failed to start:", e);
  }
}

function safeStopRecognition() {
  if (!recognition) return;
  try {
    recognition.stop();
  } catch (e) {}
  isRecognizing = false;
}

// --- Direct Mic Dictation Controller (Mic Button in Chat Input) ---
let isDirectMicActive = false;
let directRecognition = null;
let directSilenceTimer = null;

function toggleDirectMicInput() {
  if (isDirectMicActive) {
    stopDirectMicInput(true);
  } else {
    startDirectMicInput();
  }
}

function startDirectMicInput() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    alert("Speech recognition is not natively supported in this browser. Please open in Google Chrome or Microsoft Edge.");
    return;
  }

  // If background hands-free voice was active, pause it temporarily
  if (isVoiceActive && recognition) {
    safeStopRecognition();
  }

  isDirectMicActive = true;
  if (btnMicInputEl) btnMicInputEl.classList.add("recording");
  if (voiceActiveBannerEl) {
    voiceActiveBannerEl.style.display = "flex";
    voiceBannerTextEl.innerText = "🎙️ Listening... Speak your prompt or command!";
    voiceIndicatorDotEl.className = "voice-indicator-dot active";
  }

  playChime(659.25, 880);

  directRecognition = new SpeechRecognition();
  directRecognition.continuous = true;
  directRecognition.interimResults = true;
  directRecognition.lang = "en-US";

  directRecognition.onstart = () => {
    isDirectMicActive = true;
    if (btnMicInputEl) btnMicInputEl.classList.add("recording");
  };

  directRecognition.onresult = (event) => {
    let interim = "";
    let final = "";

    for (let i = 0; i < event.results.length; ++i) {
      if (event.results[i].isFinal) {
        final += event.results[i][0].transcript;
      } else {
        interim += event.results[i][0].transcript;
      }
    }

    const currentText = (final || interim).trim();
    if (currentText) {
      chatInputEl.value = currentText;
      if (voiceBannerTextEl) {
        voiceBannerTextEl.innerText = `🎙️ Hearing: "${currentText}"...`;
      }

      // Automatically submit after 1.2s silence when something has been spoken
      clearTimeout(directSilenceTimer);
      directSilenceTimer = setTimeout(() => {
        stopDirectMicInput(true);
      }, 1200);
    }
  };

  directRecognition.onerror = (event) => {
    console.warn("Direct mic notice:", event.error);
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      alert("Microphone access blocked! Click the lock/tune icon near http://localhost:8000 in your browser address bar to Allow microphone access.");
    }
    stopDirectMicInput(false);
  };

  directRecognition.onend = () => {
    if (isDirectMicActive) {
      stopDirectMicInput(true);
    }
  };

  try {
    directRecognition.start();
  } catch (err) {
    console.warn("Could not start direct mic:", err);
    stopDirectMicInput(false);
  }
}

function stopDirectMicInput(shouldSubmit = true) {
  clearTimeout(directSilenceTimer);
  isDirectMicActive = false;
  if (btnMicInputEl) btnMicInputEl.classList.remove("recording");

  if (directRecognition) {
    try {
      directRecognition.stop();
    } catch (e) {}
    directRecognition = null;
  }

  // Restore hands-free state if it was active
  if (isVoiceActive) {
    if (voiceActiveBannerEl) {
      voiceActiveBannerEl.style.display = "flex";
      setVoiceStandby();
    }
    safeStartRecognition();
  } else {
    if (voiceActiveBannerEl) {
      voiceActiveBannerEl.style.display = "none";
    }
  }

  if (shouldSubmit && chatInputEl.value.trim().length > 0) {
    handleSendMessage();
  }
}

function initSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    alert("Speech recognition is not natively supported in this browser. Please open in Google Chrome or Microsoft Edge.");
    return false;
  }

  recognition = new SpeechRecognition();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = "en-US";

  recognition.onstart = () => {
    isRecognizing = true;
    if (btnVoiceToggleEl) {
      btnVoiceToggleEl.className = "btn-voice-toggle active woken";
      voiceToggleLabelEl.innerText = "Voice: ON (Listening...)";
    }
    if (voiceActiveBannerEl) {
      voiceActiveBannerEl.style.display = "flex";
      voiceBannerTextEl.innerText = '⚡ Jarvis Listening... Say "Hey Jarvis" or speak command';
      voiceIndicatorDotEl.className = "voice-indicator-dot active";
    }
  };

  recognition.onresult = (event) => {
    let interimTranscript = "";
    let finalTranscript = "";

    for (let i = event.resultIndex; i < event.results.length; ++i) {
      if (event.results[i].isFinal) {
        finalTranscript += event.results[i][0].transcript;
      } else {
        interimTranscript += event.results[i][0].transcript;
      }
    }

    const spokenText = (finalTranscript || interimTranscript).toLowerCase().trim();
    if (!spokenText) return;

    if (voiceBannerTextEl && spokenText) {
      voiceBannerTextEl.innerText = `🎙️ Hearing: "${spokenText}"...`;
    }

    handleVoiceTranscript(spokenText, !!finalTranscript);
  };

  recognition.onerror = (event) => {
    isRecognizing = false;
    console.warn("Speech recognition notice:", event.error);
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      if (voiceBannerTextEl) {
        voiceBannerTextEl.innerText = "❌ Mic blocked! Click the lock/tune icon near http://localhost:8000 in address bar to Allow.";
      }
      setTimeout(() => toggleVoiceMode(false), 5000);
    } else if (event.error === "network") {
      if (voiceBannerTextEl) {
        voiceBannerTextEl.innerText = "⚠️ Browser speech needs network. Double-click start_voice_service.bat for offline voice!";
      }
    }
  };

  recognition.onend = () => {
    isRecognizing = false;
    if (isVoiceActive && !isDirectMicActive) {
      setTimeout(() => {
        if (isVoiceActive && !isRecognizing && !isDirectMicActive) {
          safeStartRecognition();
        }
      }, 300);
    }
  };

  return true;
}

function toggleVoiceMode(forceState = null) {
  const target = forceState !== null ? forceState : !isVoiceActive;

  if (target) {
    isVoiceActive = true;
    voiceState = "COMMAND";

    // Immediate zero-delay UI activation
    if (btnVoiceToggleEl) {
      btnVoiceToggleEl.className = "btn-voice-toggle active woken";
      voiceToggleLabelEl.innerText = "Voice: ON (Listening...)";
    }
    if (voiceActiveBannerEl) {
      voiceActiveBannerEl.style.display = "flex";
      voiceBannerTextEl.innerText = '⚡ Jarvis Listening... Speak your command or question!';
      voiceIndicatorDotEl.className = "voice-indicator-dot active";
    }

    if (!recognition) {
      if (!initSpeechRecognition()) return;
    }

    safeStartRecognition();
    playChime(587.33, 880);

    clearTimeout(commandTimer);
    commandTimer = setTimeout(() => {
      if (isVoiceActive) setVoiceStandby();
    }, 15000);
  } else {
    isVoiceActive = false;
    voiceState = "OFF";
    safeStopRecognition();

    if (btnVoiceToggleEl) {
      btnVoiceToggleEl.className = "btn-voice-toggle";
      voiceToggleLabelEl.innerText = "Voice: OFF";
    }
    if (voiceActiveBannerEl) {
      voiceActiveBannerEl.style.display = "none";
    }
    if (window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
  }
}

function setVoiceActiveListening() {
  voiceState = "COMMAND";
  btnVoiceToggleEl.className = "btn-voice-toggle woken";
  voiceIndicatorDotEl.className = "voice-indicator-dot active";
  voiceBannerTextEl.innerText = '⚡ Jarvis Listening... Speak command or say "Hey Jarvis"';

  clearTimeout(commandTimer);
  commandTimer = setTimeout(() => {
    if (isVoiceActive) setVoiceStandby();
  }, 12000);
}

function setVoiceStandby() {
  voiceState = "STANDBY";
  btnVoiceToggleEl.className = "btn-voice-toggle listening";
  voiceIndicatorDotEl.className = "voice-indicator-dot";
  voiceBannerTextEl.innerText = 'Listening for "hey jarvis"...';
}

let speechDebounceTimer = null;
let lastProcessedCommand = "";

function handleVoiceTranscript(rawText, isFinal) {
  const text = rawText.toLowerCase().trim();
  if (!text) return;

  // Sleep commands
  if (text.includes("go to sleep") || text.includes("stop listening") || text.includes("jarvis sleep") || text.includes("turn off voice")) {
    clearTimeout(speechDebounceTimer);
    speakText("Going to sleep. Say hey jarvis whenever you need me.");
    setVoiceStandby();
    return;
  }

  // Wake words (including common phonetics & variations)
  const wakeWords = ["hey jarvis", "jarvis", "hey jarv", "jarv", "hey travis", "hey harvest", "hey assistant", "gum gum", "gumgum"];
  const matchedWake = wakeWords.find(w => text.includes(w));

  // If in STANDBY mode, check for wake word
  if (voiceState === "STANDBY") {
    if (matchedWake) {
      playChime(587.33, 880);
      setVoiceActiveListening();

      // Check if command was spoken in the same breath
      const wakeIdx = text.indexOf(matchedWake);
      const afterWake = text.slice(wakeIdx + matchedWake.length).trim();
      if (afterWake.length > 1) {
        scheduleCommandExecution(afterWake, isFinal);
      }
    }
    return;
  }

  // If in COMMAND mode (Active Listening):
  if (voiceState === "COMMAND") {
    let cmd = text;
    if (matchedWake && cmd.includes(matchedWake)) {
      cmd = cmd.replace(matchedWake, "").trim();
    }
    if (cmd.length > 1) {
      scheduleCommandExecution(cmd, isFinal);
    }
  }
}

function scheduleCommandExecution(cmdText, isFinal) {
  clearTimeout(commandTimer);
  clearTimeout(speechDebounceTimer);

  const cleanCmd = cmdText.trim();
  if (!cleanCmd) return;

  if (isFinal) {
    lastProcessedCommand = cleanCmd;
    processVoiceCommand(cleanCmd);
  } else {
    // Execute after 1.0 seconds of silence
    speechDebounceTimer = setTimeout(() => {
      lastProcessedCommand = cleanCmd;
      processVoiceCommand(cleanCmd);
    }, 1000);
  }
}

async function processVoiceCommand(cmd) {
  clearTimeout(speechDebounceTimer);
  setVoiceStandby();
  
  if (!currentChatId) {
    await startNewChat();
  }

  // Render user speech command
  appendMessageRow("user", `🎙️ *"${cmd}"*`);

  if (voiceBannerTextEl) {
    voiceBannerTextEl.innerText = `⚡ Executing: "${cmd}"...`;
  }

  try {
    const res = await fetch("/api/system/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        command: cmd,
        chat_id: currentChatId,
        model: currentModel,
        persona: currentPersona
      })
    });

    const data = await res.json();
    if (data.spoken) {
      speakText(data.spoken);
    }

    if (data.action && data.action !== "none" && data.action !== "llm_answer") {
      appendMessageRow("assistant", `⚡ **${data.spoken}**`);
    } else if (data.full_text) {
      appendMessageRow("assistant", data.full_text);
    } else {
      appendMessageRow("assistant", data.spoken || "Command processed.");
    }
  } catch (err) {
    speakText("Sorry, I could not complete that command.");
    appendMessageRow("assistant", `❌ Error executing command: ${err.message}`);
  }
}

// --- Setup Event Listeners ---
function setupEventListeners() {
  // Voice Toggle & Mute
  if (btnVoiceToggleEl) {
    btnVoiceToggleEl.addEventListener("click", () => toggleVoiceMode());
  }

  // Single-Click Mic Input in Chat Bar (Direct dictation)
  if (btnMicInputEl) {
    btnMicInputEl.addEventListener("click", (e) => {
      e.preventDefault();
      toggleDirectMicInput();
    });
  }

  if (btnVoiceMuteEl) {
    btnVoiceMuteEl.addEventListener("click", () => {
      isVoiceSpeakingEnabled = !isVoiceSpeakingEnabled;
      iconSpeakerOnEl.style.display = isVoiceSpeakingEnabled ? "block" : "none";
      iconSpeakerOffEl.style.display = isVoiceSpeakingEnabled ? "none" : "block";
      if (!isVoiceSpeakingEnabled && window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
    });
  }
  // Send button & Input Enter
  btnSendEl.addEventListener("click", handleSendMessage);
  chatInputEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  });

  // Auto-resize textarea
  chatInputEl.addEventListener("input", () => {
    chatInputEl.style.height = "auto";
    chatInputEl.style.height = Math.min(chatInputEl.scrollHeight, 180) + "px";
  });

  // New Chat
  btnNewChatEl.addEventListener("click", startNewChat);

  // Persona & Model Selectors
  personaSelectorEl.addEventListener("change", (e) => {
    currentPersona = e.target.value;
  });

  modelSelectorEl.addEventListener("change", (e) => {
    currentModel = e.target.value;
  });

  // Export
  btnExportEl.addEventListener("click", exportCurrentChat);

  // Modals
  btnOpenDocsEl.addEventListener("click", () => {
    docsModalEl.classList.add("active");
    loadDocuments();
  });
  btnCloseDocsModalEl.addEventListener("click", () => docsModalEl.classList.remove("active"));

  btnOpenSettingsEl.addEventListener("click", () => {
    settingsModalEl.classList.add("active");
    checkStatus();
  });
  btnCloseSettingsModalEl.addEventListener("click", () => settingsModalEl.classList.remove("active"));

  // Close modals on background click
  window.addEventListener("click", (e) => {
    if (e.target === docsModalEl) docsModalEl.classList.remove("active");
    if (e.target === settingsModalEl) settingsModalEl.classList.remove("active");
  });

  // Drag and drop in Docs Dropzone
  dropzoneEl.addEventListener("click", () => fileUploadInputEl.click());
  dropzoneEl.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzoneEl.classList.add("dragover");
  });
  dropzoneEl.addEventListener("dragleave", () => dropzoneEl.classList.remove("dragover"));
  dropzoneEl.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzoneEl.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      uploadFile(e.dataTransfer.files[0]);
    }
  });

  // File Upload Input
  fileUploadInputEl.addEventListener("change", (e) => {
    if (e.target.files && e.target.files.length > 0) {
      uploadFile(e.target.files[0]);
    }
  });
}
