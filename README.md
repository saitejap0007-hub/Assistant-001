# Smart Assistant — Version 0001 (Voice & System Co-Pilot)

A 100% private, on-device AI personal assistant and voice-activated system operator powered by **Ollama (`llama3.2`)** and **FastAPI**, designed to run locally on your machine with zero cloud data transmission.

---

## 🛠️ Prerequisites & Setup

1. **Install Python 3.10+** and clone this repository:
   ```powershell
   git clone <your-repo-url>
   cd assistant-v0001
   ```
2. **Install Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
   *(Optional: if you want hands-free microphone listening in `voice_service.py`, also run `pip install SpeechRecognition pyaudio`.)*
3. **Install Ollama and pull Llama 3.2:**
   - Download and install Ollama from [ollama.com](https://ollama.com).
   - Pull the model in PowerShell or Terminal:
     ```powershell
     ollama pull llama3.2
     ```
4. **Run the application:**
   - **Windows 1-Click:** Double-click `start.bat` (starts Ollama if needed, launches the server, and opens the browser).
   - **Manual:** Run `python app.py` and open [http://localhost:8000](http://localhost:8000).
   - *(Optional)* Set `OLLAMA_HOST` in your environment if Ollama is not running on the default `http://localhost:11434`.

---

## 🎙️ Voice & System Operator Controls

### Wake-Up Word: `"hey jarvis"`
* **To Wake Up:** Say **"hey jarvis"** (or say your command directly: *"hey jarvis open notepad"*).
* **To Pause/Sleep:** Say **"go to sleep"** or **"stop listening"**.
* **Toggle Voice Mode:** Click the **[ 🎙️ Voice: ON / OFF ]** button in the header at any time.

---

## ⚡ Supported System Operations

| Category | Spoken Commands (Examples) | Action Taken on Windows |
| :--- | :--- | :--- |
| **Time & Date** | *"what time is it"*<br>*"what is today's date"*<br>*"tell me the time"* | Reports exact real-time clock and date with zero latency. |
| **Math & Arithmetic** | *"what is 45 * 12"*<br>*"what is 100 / 4"*<br>*"calculate 250 + 75"* | Computes mathematical expressions instantly. |
| **Search Anything** | *"search for best laptops"*<br>*"google how to learn rust"*<br>*"play lofi on youtube"* | Opens Google or YouTube searching for whatever you said. |
| **App & Folder Control** | *"open notepad"* / *"close notepad"*<br>*"open calculator"* / *"close calculator"*<br>*"open downloads"* / *"open documents"* | Opens and closes applications and user folders. |
| **Media & Audio** | *"mute"* / *"unmute"*<br>*"volume up"* / *"volume down"* | Adjusts or mutes Windows system volume. |
| **Diagnostics** | *"check battery"*<br>*"system status"* / *"check ram and disk"* | Reports battery %, memory load %, and free disk space. |
| **Security** | *"lock pc"* / *"lock computer"* | Locks your Windows workstation. |
| **General AI Intelligence** | *"what is quantum computing?"*<br>*"explain black holes"*<br>*"draft an email to my manager"* | Dynamic conversational answers spoken aloud. |

---

## 🚀 Two Ways to Run Voice

### 1. In Your Browser (Zero Extra Installs)
1. Open [http://localhost:8000](http://localhost:8000).
2. Click the **[ 🎙️ Voice: OFF ]** button in the top header (or click the mic in the chat box).
3. Allow microphone access when prompted by Chrome/Edge.
4. Say **"hey jarvis"** (or just speak your command directly)!

### 2. Standalone Background Python Service
Run the background service so it can listen even when your browser is minimized or closed:
* Double-click [`start_voice_service.bat`](start_voice_service.bat).

---

## 📁 File Structure

```
assistant-v0001/
├── app.py                  # FastAPI server, SQLite persistence, Ollama client, System Command Controller
├── voice_service.py        # Background voice listener daemon
├── static/
│   ├── index.html          # Web UI with voice toggle and listening pulse
│   ├── style.css           # Modern dark-mode styling, voice banners & animations
│   └── app.js              # Web Speech recognition, TTS synthesis & streaming
├── data/                   # Auto-created at runtime for local SQLite storage (ignored by Git)
├── requirements.txt        # Python dependencies
├── start.bat               # 1-Click launcher for Web App
├── start_voice_service.bat # 1-Click launcher for Background Voice Service
├── .gitignore              # Excludes local DB, cache, and environment files
└── README.md               # Documentation
```
