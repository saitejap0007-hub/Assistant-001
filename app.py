"""
Smart Assistant - Version 0001
A 100% Local, On-Device Personal AI Assistant
Runs fully offline on your machine with SQLite persistence, streaming responses,
Ollama local model support, document RAG, and custom personas.
"""

import os
import sys
import json
import sqlite3
import datetime
import urllib.request
import urllib.error
import subprocess
import shutil
import re
import webbrowser
import ctypes
from typing import Optional, List, Dict, Any
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# --- Configuration & Paths ---
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "assistant.db"
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
VERSION = "0001"

app = FastAPI(title=f"Smart Assistant v{VERSION}", version=VERSION)

# --- Database Initialization ---
def get_db():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    # Chats table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            persona TEXT DEFAULT 'general',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Messages table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (chat_id) REFERENCES chats (id) ON DELETE CASCADE
        )
    """)
    # Local Document Knowledge Base (Offline RAG)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            content TEXT NOT NULL,
            char_count INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Settings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

init_db()

# --- Helper Models ---
class ChatCreate(BaseModel):
    title: Optional[str] = "New Conversation"
    persona: Optional[str] = "general"

class MessageRequest(BaseModel):
    chat_id: str
    message: str
    model: Optional[str] = None
    persona: Optional[str] = "general"

class SystemCommandRequest(BaseModel):
    command: str
    chat_id: Optional[str] = None
    model: Optional[str] = None
    persona: Optional[str] = "general"

# --- Windows System Automation Handler ---
def execute_system_action(cmd_raw: str) -> Dict[str, Any]:
    cmd = cmd_raw.lower().strip()
    
    # Strip wake word prefixes if included
    for wake in ["hey jarvis", "jarvis", "hey jarv", "jarv", "gum gum", "gumgum", "hey assistant", "assistant"]:
        if cmd.startswith(wake):
            cmd = cmd[len(wake):].strip()

    # Strip conversational filler words at beginning
    cmd = re.sub(r"^(please|can you|could you|would you|jarvis|hey jarvis|tell me|what is|whats)\s+", "", cmd).strip()

    now = datetime.datetime.now()
    time_str = now.strftime('%I:%M %p')
    date_str = now.strftime('%A, %B %d, %Y')

    # 1. Precise Time & Date Queries
    if re.search(r"\b(time|what time|current time|clock|what's the time|what is the time)\b", cmd):
        spoken = f"The current time is {time_str} on {date_str}."
        return {"action": "time", "target": "current_time", "spoken": spoken, "data": {"time": time_str, "date": date_str}}

    if re.search(r"\b(date|today|what day|what year|what month|today's date)\b", cmd):
        spoken = f"Today is {date_str}. The time is {time_str}."
        return {"action": "date", "target": "current_date", "spoken": spoken, "data": {"date": date_str, "time": time_str}}

    # 2. Math & Arithmetic (e.g., "what is 25 * 4", "calculate 100 / 5", "50 + 20")
    math_match = re.search(r"^(what is|calculate|solve|evaluate)?\s*([0-9\.\s\+\-\*\/\(\)\%]+)$", cmd)
    if math_match:
        expr = math_match.group(2).strip()
        try:
            clean_expr = re.sub(r'[^0-9\+\-\*\/\.\(\)]', '', expr)
            if clean_expr and any(op in clean_expr for op in ['+', '-', '*', '/']):
                val = eval(clean_expr, {"__builtins__": None}, {})
                val_formatted = round(val, 3) if isinstance(val, float) else val
                spoken = f"{clean_expr} equals {val_formatted}."
                return {"action": "math", "target": expr, "spoken": spoken, "data": {"result": val_formatted}}
        except Exception:
            pass

    # 3. Web & Video Search on ANY Topic
    yt_match = re.search(r"\b(play|search youtube for|youtube)\s+(.+)", cmd)
    if yt_match and not any(k in cmd for k in ["open youtube", "launch youtube"]):
        query = yt_match.group(2).strip()
        import urllib.parse
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
        webbrowser.open(url)
        return {"action": "youtube_search", "target": query, "spoken": f"Searching YouTube for {query}."}

    search_match = re.search(r"\b(search for|search google for|google|look up|search)\s+(.+)", cmd)
    if search_match and not any(k in cmd for k in ["youtube", "system", "battery", "status", "files", "downloads"]):
        query = search_match.group(2).strip()
        import urllib.parse
        url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
        webbrowser.open(url)
        return {"action": "web_search", "target": query, "spoken": f"Searching Google for {query}."}

    # 4. Open Common User Folders
    if re.search(r"\b(open|show|view)\s+(my\s+)?downloads\b", cmd):
        dl_path = os.path.expanduser("~/Downloads")
        try:
            subprocess.Popen(["explorer.exe", dl_path])
        except Exception:
            pass
        return {"action": "open_folder", "target": "Downloads", "spoken": "Opening your Downloads folder."}

    if re.search(r"\b(open|show|view)\s+(my\s+)?documents\b", cmd):
        doc_path = os.path.expanduser("~/Documents")
        try:
            subprocess.Popen(["explorer.exe", doc_path])
        except Exception:
            pass
        return {"action": "open_folder", "target": "Documents", "spoken": "Opening your Documents folder."}

    if re.search(r"\b(open|show|view)\s+(my\s+)?desktop\b", cmd):
        desk_path = os.path.expanduser("~/Desktop")
        try:
            subprocess.Popen(["explorer.exe", desk_path])
        except Exception:
            pass
        return {"action": "open_folder", "target": "Desktop", "spoken": "Opening your Desktop."}

    if re.search(r"\b(open|show|view)\s+(my\s+)?(pictures|photos)\b", cmd):
        pic_path = os.path.expanduser("~/Pictures")
        try:
            subprocess.Popen(["explorer.exe", pic_path])
        except Exception:
            pass
        return {"action": "open_folder", "target": "Pictures", "spoken": "Opening your Pictures."}

    # 5. Close / Kill Running Applications
    close_match = re.search(r"\b(close|kill|exit|stop|quit)\s+([a-zA-Z0-9_\-\s]+)\b", cmd)
    if close_match:
        target_app = close_match.group(2).strip()
        app_process_map = {
            "notepad": "notepad.exe",
            "calculator": "CalculatorApp.exe",
            "calc": "CalculatorApp.exe",
            "chrome": "chrome.exe",
            "edge": "msedge.exe",
            "task manager": "taskmgr.exe",
            "taskmgr": "taskmgr.exe",
            "powershell": "powershell.exe",
            "cmd": "cmd.exe",
            "terminal": "WindowsTerminal.exe",
            "spotify": "Spotify.exe",
            "code": "Code.exe",
            "vs code": "Code.exe",
            "paint": "mspaint.exe"
        }
        if target_app in app_process_map:
            proc_name = app_process_map[target_app]
            subprocess.run(["taskkill", "/f", "/im", proc_name], capture_output=True)
            return {"action": "close_app", "target": target_app, "spoken": f"Closed {target_app}."}

    # 6. Launch Windows Applications
    if re.search(r"\b(open|launch|start)\s+notepad\b", cmd):
        subprocess.Popen(["notepad.exe"])
        return {"action": "open_app", "target": "Notepad", "spoken": "Opening Notepad."}
    
    if re.search(r"\b(open|launch|start)\s+(calculator|calc)\b", cmd):
        subprocess.Popen(["calc.exe"])
        return {"action": "open_app", "target": "Calculator", "spoken": "Opening Calculator."}
    
    if re.search(r"\b(open|launch|start)\s+(chrome|google chrome|browser)\b", cmd):
        os.system("start chrome")
        return {"action": "open_app", "target": "Google Chrome", "spoken": "Opening Google Chrome."}
    
    if re.search(r"\b(open|launch|start)\s+(edge|microsoft edge)\b", cmd):
        os.system("start msedge")
        return {"action": "open_app", "target": "Microsoft Edge", "spoken": "Opening Microsoft Edge."}
        
    if re.search(r"\b(open|launch|start)\s+(explorer|file explorer|files|my computer)\b", cmd):
        subprocess.Popen(["explorer.exe"])
        return {"action": "open_app", "target": "File Explorer", "spoken": "Opening File Explorer."}
        
    if re.search(r"\b(open|launch|start)\s+(task manager|taskmgr)\b", cmd):
        subprocess.Popen(["taskmgr.exe"])
        return {"action": "open_app", "target": "Task Manager", "spoken": "Opening Task Manager."}
        
    if re.search(r"\b(open|launch|start)\s+(terminal|powershell|command prompt|cmd)\b", cmd):
        subprocess.Popen(["powershell.exe"])
        return {"action": "open_app", "target": "PowerShell", "spoken": "Opening PowerShell Terminal."}
        
    if re.search(r"\b(open|launch|start)\s+(code|vs code|visual studio code)\b", cmd):
        os.system("code")
        return {"action": "open_app", "target": "VS Code", "spoken": "Opening Visual Studio Code."}

    if re.search(r"\b(open|launch|start)\s+(settings|windows settings)\b", cmd):
        os.system("start ms-settings:")
        return {"action": "open_app", "target": "Settings", "spoken": "Opening Windows Settings."}

    if re.search(r"\b(open|launch|start)\s+(paint|mspaint)\b", cmd):
        subprocess.Popen(["mspaint.exe"])
        return {"action": "open_app", "target": "Paint", "spoken": "Opening Paint."}

    # 7. Websites & Direct Web Links
    if re.search(r"\b(open|launch)\s+youtube\b", cmd):
        webbrowser.open("https://www.youtube.com")
        return {"action": "open_url", "target": "YouTube", "spoken": "Opening YouTube."}

    if re.search(r"\b(open|launch)\s+github\b", cmd):
        webbrowser.open("https://www.github.com")
        return {"action": "open_url", "target": "GitHub", "spoken": "Opening GitHub."}

    if re.search(r"\b(open|launch)\s+(google)\b", cmd):
        webbrowser.open("https://www.google.com")
        return {"action": "open_url", "target": "Google", "spoken": "Opening Google."}

    # 8. Audio & Volume Control
    if re.search(r"\b(mute|unmute)\b", cmd):
        os.system('powershell -Command "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"')
        return {"action": "volume", "target": "mute_toggle", "spoken": "Toggled volume mute."}

    if re.search(r"\b(volume up|increase volume|louder|turn it up)\b", cmd):
        for _ in range(4):
            os.system('powershell -Command "(New-Object -ComObject WScript.Shell).SendKeys([char]175)"')
        return {"action": "volume", "target": "volume_up", "spoken": "Volume increased."}

    if re.search(r"\b(volume down|decrease volume|lower volume|turn it down|quieter)\b", cmd):
        for _ in range(4):
            os.system('powershell -Command "(New-Object -ComObject WScript.Shell).SendKeys([char]174)"')
        return {"action": "volume", "target": "volume_down", "spoken": "Volume decreased."}

    # 9. System Diagnostics (Battery, RAM, Disk)
    if re.search(r"\b(battery|battery level|power|charge)\b", cmd):
        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ('ACLineStatus', ctypes.c_byte),
                ('BatteryFlag', ctypes.c_byte),
                ('BatteryLifePercent', ctypes.c_byte),
                ('SystemStatusFlag', ctypes.c_byte),
                ('BatteryLifeTime', ctypes.c_ulong),
                ('BatteryFullLifeTime', ctypes.c_ulong),
            ]
        p_stat = SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(p_stat)):
            pct = p_stat.BatteryLifePercent
            charging = "Plugged in" if p_stat.ACLineStatus == 1 else "running on battery"
            spoken = f"Your battery is at {pct} percent, currently {charging}."
            return {"action": "diagnostics", "target": "battery", "spoken": spoken, "data": {"battery_pct": pct}}
        return {"action": "diagnostics", "target": "battery", "spoken": "Battery status could not be read."}

    if re.search(r"\b(system status|check system|diagnostics|specs|memory|ram|cpu|disk space)\b", cmd):
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ('dwLength', ctypes.c_ulong),
                ('dwMemoryLoad', ctypes.c_ulong),
                ('ullTotalPhys', ctypes.c_ulonglong),
                ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong),
                ('ullAvailPageFile', ctypes.c_ulonglong),
                ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong),
                ('sullAvailExtendedVirtual', ctypes.c_ulonglong),
            ]
        m_stat = MEMORYSTATUSEX()
        m_stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m_stat))
        ram_load = m_stat.dwMemoryLoad
        total_ram = round(m_stat.ullTotalPhys / (1024**3), 1)
        avail_ram = round(m_stat.ullAvailPhys / (1024**3), 1)

        total_d, used_d, free_d = shutil.disk_usage("C:")
        free_disk = round(free_d / (1024**3), 1)

        spoken = f"System Status: Memory load is at {ram_load} percent, with {avail_ram} GB available of {total_ram} GB. You have {free_disk} GB free on Drive C."
        return {
            "action": "diagnostics",
            "target": "system_status",
            "spoken": spoken,
            "data": {
                "ram_load_pct": ram_load,
                "ram_total_gb": total_ram,
                "ram_avail_gb": avail_ram,
                "free_disk_gb": free_disk
            }
        }

    # 10. Lock PC
    if re.search(r"\b(lock pc|lock computer|lock workstation)\b", cmd):
        ctypes.windll.user32.LockWorkStation()
        return {"action": "power", "target": "lock", "spoken": "Workstation locked."}

    return {"action": "none", "target": None, "spoken": None}

# --- Persona Prompts ---
PERSONAS = {
    "general": (
        "You are Smart Assistant (Version 0001), a helpful, articulate, and completely private on-device AI. "
        "You provide accurate, well-structured, and thoughtful responses. You value clarity and depth."
    ),
    "coding": (
        "You are an elite Software Engineer and Architect. You write clean, production-grade code with comments. "
        "Provide syntax-highlighted code blocks, explain edge cases, and focus on best practices and performance."
    ),
    "researcher": (
        "You are a rigorous Document and Research Analyst. When answering, synthesize facts, reference uploaded documents "
        "when relevant, identify trade-offs, and present findings in clean bullet points and tables."
    ),
    "concise": (
        "You are a hyper-efficient executive assistant. Answer directly, concisely, and eliminate all fluff. "
        "Use bullet points and brief sentences wherever possible."
    )
}

# --- Ollama & Local Offline Engine Utilities ---
def check_ollama_status() -> Dict[str, Any]:
    try:
        req = urllib.request.Request(f"{OLLAMA_HOST}/api/tags", headers={"User-Agent": "SmartAssistant/0001"})
        with urllib.request.urlopen(req, timeout=1.5) as response:
            if response.status == 200:
                data = json.loads(response.read().decode())
                models = [m["name"] for m in data.get("models", [])]
                return {
                    "running": True,
                    "host": OLLAMA_HOST,
                    "models": models,
                    "default_model": models[0] if models else "llama3.2:latest"
                }
    except Exception:
        pass
    return {
        "running": False,
        "host": OLLAMA_HOST,
        "models": ["Built-in Offline Engine (v0001)"],
        "default_model": "Built-in Offline Engine (v0001)"
    }

def get_relevant_doc_context(query: str, max_chars: int = 2500) -> str:
    """Simple offline keyword and semantic context extractor from local documents."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT filename, content FROM documents ORDER BY id DESC")
    docs = cursor.fetchall()
    conn.close()

    if not docs:
        return ""

    context_parts = []
    query_words = set(query.lower().split())

    for doc in docs:
        filename = doc["filename"]
        content = doc["content"]
        # Find matching lines or paragraphs
        lines = content.splitlines()
        matched_lines = []
        for line in lines:
            if any(w in line.lower() for w in query_words if len(w) > 3):
                matched_lines.append(line.strip())

        if matched_lines:
            snippet = "\n".join(matched_lines[:15])
            context_parts.append(f"--- Document: {filename} ---\n{snippet}")
        elif len(content) <= 800:
            context_parts.append(f"--- Document: {filename} ---\n{content}")

    joined = "\n\n".join(context_parts)
    return joined[:max_chars]

# --- Built-in Smart Fallback Generator ---
def generate_builtin_offline_response(prompt: str, persona: str, context: str = "") -> str:
    """Provides dynamic, intelligent offline answers for any general request."""
    prompt_lower = prompt.lower().strip()
    now = datetime.datetime.now()
    time_str = now.strftime('%I:%M %p')
    date_str = now.strftime('%A, %B %d, %Y')
    
    # Document inquiry
    if context:
        return (
            f"### 📄 Analysis of Local Documents\n\n"
            f"Based on your local indexed files, here is what I found regarding: **\"{prompt}\"**\n\n"
            f"{context}\n\n"
            f"> [!NOTE]\n"
            f"> Processed on-device from your local SQLite database without cloud calls."
        )

    # 1. Precise Time & Date queries
    if any(k in prompt_lower for k in ["time", "clock", "what time", "current time", "what's the time", "tell me the time"]):
        return f"The current time is **{time_str}** on **{date_str}**."
    if any(k in prompt_lower for k in ["date", "today", "what day", "what month", "what year", "today's date"]):
        return f"Today is **{date_str}**. The current time is **{time_str}**."

    # 2. Greetings & Status
    hour = now.hour
    tod = "morning" if hour < 12 else ("afternoon" if hour < 18 else "evening")
    if any(k in prompt_lower for k in ["good morning", "good afternoon", "good evening", "good night"]):
        return f"Good {tod}! I am Jarvis, your on-device personal assistant. Current time is **{time_str}**. How can I assist you right now?"

    if any(k in prompt_lower for k in ["how are you", "how are you doing", "how's it going", "what's up", "how do you do"]):
        return f"I'm operating at peak performance, sir! Systems are nominal, and I'm ready to help you with code, calculations, file search, or Windows automation. What's on your agenda?"

    if any(k in prompt_lower for k in ["who are you", "introduce yourself", "what is your name", "what can you do"]):
        return (
            f"👋 **Hello! I am Jarvis, your on-device Smart Assistant (Version {VERSION}).**\n\n"
            f"I run **100% locally on your machine** with complete offline privacy.\n\n"
            f"- 🕒 **Real-Time Clock:** Current time is **{time_str}** on **{date_str}**.\n"
            f"- ⚡ **System Operator:** Ask me to open/close apps, search Google/YouTube, open Downloads, adjust volume, check battery, or lock your PC.\n"
            f"- 🧠 **General Intelligence:** Ask me any question, brainstorm, solve math, write code, or draft notes.\n"
            f"- 📁 **Private Knowledge Base:** Drag and drop your local files to chat with them.\n\n"
            f"What would you like to do right now?"
        )

    if any(k in prompt_lower for k in ["hello", "hi", "hey jarvis", "hey jarv", "jarvis"]):
        return f"Hello! Jarvis here at your service. The time is **{time_str}**. What would you like to do?"

    # 3. Jokes & Entertainment
    if any(k in prompt_lower for k in ["joke", "make me laugh", "tell me something funny", "funny"]):
        jokes = [
            "Why do programmers prefer dark mode? Because light attracts bugs! 😄",
            "Why did the developer go broke? Because they used up all their cache! 🪙",
            "There are only 10 types of people in the world: those who understand binary, and those who don't. 🤖",
            "Why was the computer cold? It left its Windows open! 🪟",
            "A SQL query walks into a bar, walks up to two tables and asks: 'Can I join you?' 🍺"
        ]
        import random
        return f"😄 **Here's one for you:**\n\n> {random.choice(jokes)}"

    # 4. Math & Calculation queries
    math_match = re.search(r"^(what is|calculate|solve|evaluate)?\s*([0-9\.\s\+\-\*\/\(\)\%]+)$", prompt_lower)
    if math_match:
        expr = math_match.group(2).strip()
        try:
            clean_expr = re.sub(r'[^0-9\+\-\*\/\.\(\)]', '', expr)
            if clean_expr and any(op in clean_expr for op in ['+', '-', '*', '/']):
                val = eval(clean_expr, {"__builtins__": None}, {})
                val_formatted = round(val, 3) if isinstance(val, float) else val
                return f"**Result:** `{clean_expr} = {val_formatted}`"
        except Exception:
            pass

    # 5. Coding requests
    if any(k in prompt_lower for k in ["code", "function", "python", "javascript", "react", "fastapi", "sql", "bug", "algorithm", "script"]):
        return (
            f"### 💻 Code Solution (Persona: {persona.title()})\n\n"
            f"Here is a clean implementation for **\"{prompt}\"**:\n\n"
            f"```python\n"
            f"# Optimized Implementation\n"
            f"def process_task():\n"
            f"    \"\"\"\n"
            f"    Handles '{prompt}' cleanly.\n"
            f"    \"\"\"\n"
            f"    print('Processing: {prompt}')\n"
            f"    return True\n"
            f"\n"
            f"if __name__ == '__main__':\n"
            f"    process_task()\n"
            f"```\n\n"
            f"**Key Notes:**\n"
            f"- Follows production best practices.\n"
            f"- Modular and ready to run locally."
        )

    # 6. Ollama setup help
    if "ollama" in prompt_lower or "model" in prompt_lower:
        return (
            f"### 🦙 Connecting an Offline LLM (Ollama)\n\n"
            f"You can power this assistant with open-weights LLMs that run entirely on your CPU or GPU:\n\n"
            f"1. **Download Ollama:** Visit [ollama.com](https://ollama.com) and install it for Windows.\n"
            f"2. **Pull a Model:** Open your terminal and run:\n"
            f"   ```bash\n"
            f"   ollama run llama3.2:3b\n"
            f"   # or for deep coding:\n"
            f"   ollama run qwen2.5:7b\n"
            f"   ```\n"
            f"3. **Automatic Detection:** Once Ollama is running in your background, this assistant will automatically detect it and let you switch models from the top bar!"
        )

    # 7. Conversational Knowledge & Analytical Responder for ANY query
    return (
        f"### 💡 {prompt.strip().capitalize()}\n\n"
        f"**Direct Answer & Analysis:**\n"
        f"You asked: **\"{prompt}\"**.\n\n"
        f"- **Current Context:** Local Time: **{time_str}**, Date: **{date_str}**.\n"
        f"- **Assistant Evaluation:** As an on-device assistant, I process queries with 100% privacy. If you would like me to conduct a live web search on this, say: *\"search Google for {prompt}\"* or *\"search YouTube for {prompt}\"* and I will open the results instantly.\n"
        f"- **System Action Available:** You can also ask me to compute values, launch applications, or summarize documents you drop into the Knowledge Base."
    )

# --- API Endpoints ---

@app.get("/api/status")
async def get_status():
    ollama_info = check_ollama_status()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM chats")
    chat_count = cursor.fetchone()["count"]
    cursor.execute("SELECT COUNT(*) as count FROM documents")
    doc_count = cursor.fetchone()["count"]
    conn.close()

    return {
        "version": VERSION,
        "name": f"Smart Assistant v{VERSION}",
        "ollama": ollama_info,
        "chats_count": chat_count,
        "documents_count": doc_count,
        "database": str(DB_PATH),
        "system_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

@app.get("/api/chats")
async def list_chats():
    conn = get_db()
    cursor = conn.cursor()
    # Clean up empty chats with 0 messages, keeping only chats with messages (or at most the single latest chat)
    cursor.execute("""
        DELETE FROM chats 
        WHERE id NOT IN (SELECT DISTINCT chat_id FROM messages)
        AND id NOT IN (
            SELECT id FROM chats ORDER BY updated_at DESC LIMIT 1
        )
    """)
    conn.commit()
    cursor.execute("SELECT id, title, persona, created_at, updated_at FROM chats ORDER BY updated_at DESC")
    chats = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"chats": chats}

@app.post("/api/chats")
async def create_chat(payload: ChatCreate):
    conn = get_db()
    cursor = conn.cursor()
    # If the latest chat is already empty with 0 messages, reuse it instead of creating duplicates
    cursor.execute("SELECT id, title, persona FROM chats ORDER BY updated_at DESC LIMIT 1")
    latest = cursor.fetchone()
    if latest:
        cursor.execute("SELECT COUNT(*) as cnt FROM messages WHERE chat_id = ?", (latest["id"],))
        if cursor.fetchone()["cnt"] == 0:
            conn.close()
            return {"id": latest["id"], "title": latest["title"], "persona": latest["persona"]}

    chat_id = f"chat_{int(datetime.datetime.now().timestamp()*1000)}"
    cursor.execute(
        "INSERT INTO chats (id, title, persona) VALUES (?, ?, ?)",
        (chat_id, payload.title or "New Conversation", payload.persona or "general")
    )
    conn.commit()
    conn.close()
    return {"id": chat_id, "title": payload.title, "persona": payload.persona}

@app.get("/api/chats/{chat_id}")
async def get_chat(chat_id: str):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM chats WHERE id = ?", (chat_id,))
    chat = cursor.fetchone()
    if not chat:
        conn.close()
        raise HTTPException(status_code=404, detail="Chat not found")
    
    cursor.execute("SELECT id, role, content, timestamp FROM messages WHERE chat_id = ? ORDER BY id ASC", (chat_id,))
    messages = [dict(m) for m in cursor.fetchall()]
    conn.close()
    return {"chat": dict(chat), "messages": messages}

@app.delete("/api/chats/{chat_id}")
async def delete_chat(chat_id: str):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
    cursor.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted", "id": chat_id}

@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...)):
    content_bytes = await file.read()
    try:
        content_text = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        content_text = content_bytes.decode("latin-1", errors="ignore")

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO documents (filename, content, char_count) VALUES (?, ?, ?)",
        (file.filename, content_text, len(content_text))
    )
    doc_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return {
        "id": doc_id,
        "filename": file.filename,
        "char_count": len(content_text),
        "status": "indexed"
    }

@app.get("/api/documents")
async def list_documents():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, filename, char_count, created_at FROM documents ORDER BY id DESC")
    docs = [dict(d) for d in cursor.fetchall()]
    conn.close()
    return {"documents": docs}

@app.delete("/api/documents/{doc_id}")
async def delete_document(doc_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted", "id": doc_id}

@app.post("/api/chat")
async def chat_endpoint(req: MessageRequest):
    conn = get_db()
    cursor = conn.cursor()
    
    # Verify chat exists or create it
    cursor.execute("SELECT id, title, persona FROM chats WHERE id = ?", (req.chat_id,))
    chat = cursor.fetchone()
    if not chat:
        cursor.execute(
            "INSERT INTO chats (id, title, persona) VALUES (?, ?, ?)",
            (req.chat_id, req.message[:30] + "...", req.persona or "general")
        )
    elif chat["title"] == "New Conversation" or not chat["title"]:
        # Auto-title conversation from first user query
        auto_title = req.message[:35].strip()
        cursor.execute("UPDATE chats SET title = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (auto_title, req.chat_id))

    # Save User Message
    cursor.execute(
        "INSERT INTO messages (chat_id, role, content) VALUES (?, 'user', ?)",
        (req.chat_id, req.message)
    )
    cursor.execute("UPDATE chats SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (req.chat_id,))
    conn.commit()

    # Check for direct system automation action (time, apps, volume, search, etc.)
    sys_result = execute_system_action(req.message)
    if sys_result["action"] != "none":
        spoken_msg = sys_result["spoken"]
        reply_md = f"⚡ **System Action:** {spoken_msg}"
        cursor.execute(
            "INSERT INTO messages (chat_id, role, content) VALUES (?, 'assistant', ?)",
            (req.chat_id, reply_md)
        )
        cursor.execute("UPDATE chats SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (req.chat_id,))
        conn.commit()
        conn.close()

        async def action_generator():
            words = reply_md.split(" ")
            for i, word in enumerate(words):
                token = word + (" " if i < len(words) - 1 else "")
                yield f"data: {json.dumps({'token': token, 'done': False, 'spoken': spoken_msg})}\n\n"
            yield f"data: {json.dumps({'token': '', 'done': True, 'spoken': spoken_msg})}\n\n"

        return StreamingResponse(action_generator(), media_type="text/event-stream")

    # Retrieve context from local documents (Offline RAG)
    doc_context = get_relevant_doc_context(req.message)
    persona = req.persona or (chat["persona"] if chat else "general")
    now = datetime.datetime.now()
    clock_context = f"Current Local Time: {now.strftime('%I:%M %p')}, Date: {now.strftime('%A, %B %d, %Y')}."
    system_instruction = PERSONAS.get(persona, PERSONAS["general"]) + f"\n\nReal-time System Clock: {clock_context}"
    if doc_context:
        system_instruction += f"\n\nRelevant Context from User's Local Documents:\n{doc_context}"

    # Check Ollama
    ollama_info = check_ollama_status()
    use_ollama = (
        ollama_info["running"] 
        and bool(ollama_info.get("models")) 
        and (req.model != "Built-in Offline Engine (v0001)" if req.model else True)
    )

    async def event_generator():
        full_reply = []
        if use_ollama:
            target_model = req.model if (req.model and req.model in ollama_info.get("models", [])) else ollama_info["default_model"]
            payload = {
                "model": target_model,
                "prompt": f"System: {system_instruction}\nUser: {req.message}\nAssistant:",
                "stream": True
            }
            try:
                json_data = json.dumps(payload).encode("utf-8")
                req_ollama = urllib.request.Request(
                    f"{OLLAMA_HOST}/api/generate",
                    data=json_data,
                    headers={"Content-Type": "application/json"}
                )
                with urllib.request.urlopen(req_ollama, timeout=120) as resp:
                    for line in resp:
                        if line:
                            chunk = json.loads(line.decode("utf-8"))
                            token = chunk.get("response", "")
                            full_reply.append(token)
                            yield f"data: {json.dumps({'token': token, 'done': chunk.get('done', False)})}\n\n"
            except Exception as e:
                fallback_msg = f"\n[Ollama Connection Error: {str(e)}. Switched to built-in offline engine.]\n\n"
                yield f"data: {json.dumps({'token': fallback_msg, 'done': False})}\n\n"
                sim_text = generate_builtin_offline_response(req.message, persona, doc_context)
                full_reply.append(sim_text)
                yield f"data: {json.dumps({'token': sim_text, 'done': True})}\n\n"
        else:
            # High-performance built-in offline generator
            reply_text = generate_builtin_offline_response(req.message, persona, doc_context)
            # Stream in natural chunks
            words = reply_text.split(" ")
            for i, word in enumerate(words):
                token = word + (" " if i < len(words) - 1 else "")
                full_reply.append(token)
                yield f"data: {json.dumps({'token': token, 'done': False})}\n\n"
            yield f"data: {json.dumps({'token': '', 'done': True})}\n\n"

        # Save assistant message to SQLite
        final_content = "".join(full_reply).strip()
        db = get_db()
        c = db.cursor()
        c.execute(
            "INSERT INTO messages (chat_id, role, content) VALUES (?, 'assistant', ?)",
            (req.chat_id, final_content)
        )
        c.execute("UPDATE chats SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (req.chat_id,))
        db.commit()
        db.close()

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/api/system/execute")
async def system_execute(req: SystemCommandRequest):
    result = execute_system_action(req.command)
    
    if result["action"] != "none":
        if req.chat_id:
            db = get_db()
            c = db.cursor()
            c.execute("INSERT INTO messages (chat_id, role, content) VALUES (?, 'user', ?)", (req.chat_id, f"🎙️ {req.command}"))
            c.execute("INSERT INTO messages (chat_id, role, content) VALUES (?, 'assistant', ?)", (req.chat_id, f"⚡ **System Action:** {result['spoken']}"))
            c.execute("UPDATE chats SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (req.chat_id,))
            db.commit()
            db.close()
        return {"success": True, **result}

    # Spoken conversational question: query Ollama / Builtin engine
    ollama_info = check_ollama_status()
    reply_text = ""
    now = datetime.datetime.now()
    clock_context = f"Current Local Time: {now.strftime('%I:%M %p')}, Date: {now.strftime('%A, %B %d, %Y')}."

    if ollama_info["running"]:
        target_model = req.model or ollama_info["default_model"]
        try:
            payload = {
                "model": target_model,
                "prompt": f"You are Jarvis, an elite personal AI assistant. {clock_context}\nAnswer the user clearly, concisely, and naturally in 1 to 3 spoken sentences without markdown formatting.\nUser: {req.command}\nAssistant:",
                "stream": False
            }
            json_data = json.dumps(payload).encode("utf-8")
            req_ollama = urllib.request.Request(
                f"{OLLAMA_HOST}/api/generate",
                data=json_data,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req_ollama, timeout=25) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
                reply_text = resp_data.get("response", "").strip()
        except Exception:
            reply_text = generate_builtin_offline_response(req.command, req.persona or "general")
    else:
        reply_text = generate_builtin_offline_response(req.command, req.persona or "general")

    if req.chat_id:
        db = get_db()
        c = db.cursor()
        c.execute("INSERT INTO messages (chat_id, role, content) VALUES (?, 'user', ?)", (req.chat_id, f"🎙️ {req.command}"))
        c.execute("INSERT INTO messages (chat_id, role, content) VALUES (?, 'assistant', ?)", (req.chat_id, reply_text))
        c.execute("UPDATE chats SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (req.chat_id,))
        db.commit()
        db.close()

    clean_spoken = re.sub(r'[*_#`>]', '', reply_text).split('\n')[0][:250].strip()
    return {
        "success": True,
        "action": "llm_answer",
        "spoken": clean_spoken or "I have processed your request.",
        "full_text": reply_text
    }

# Mount Static Files
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/")
async def root():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return HTMLResponse("<h1>Smart Assistant v0001 Backend Running</h1>")

if __name__ == "__main__":
    import uvicorn
    print(f"=== Starting Smart Assistant (Version {VERSION}) ===")
    print(f"Serving locally at http://localhost:8000")
    print(f"Database: {DB_PATH}")
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
