"""
Smart Assistant - Background Voice Service (v0001)
Listens for wake word "hey jarvis" and executes system operations
even when the web browser is minimized or closed.
"""

import sys
import time
import json
import urllib.request
import urllib.error
import subprocess
import os

SERVER_URL = "http://localhost:8000/api/system/execute"
WAKE_WORDS = ["hey jarvis", "jarvis", "hey assistant", "gum gum"]
SLEEP_WORDS = ["go to sleep", "stop listening", "jarvis sleep", "turn off voice"]

def speak(text: str):
    """Speaks text using Windows Speech Synthesis."""
    clean_text = text.replace('"', '').replace("'", "").replace('\n', ' ')[:200]
    ps_cmd = f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{clean_text}')"
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, timeout=10)
    except Exception:
        pass

def send_command_to_assistant(command: str):
    """Sends command to local FastAPI backend."""
    req_data = json.dumps({"command": command}).encode("utf-8")
    req = urllib.request.Request(
        SERVER_URL,
        data=req_data,
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data
    except Exception as e:
        return {"success": False, "spoken": f"Could not reach local server: {e}"}

def run_voice_loop():
    print("=" * 60)
    print("   SMART ASSISTANT - BACKGROUND VOICE SERVICE")
    print("   Wake Word: 'hey jarvis' | Sleep: 'go to sleep'")
    print("=" * 60)
    print("\n[INFO] Checking microphone support...")

    # Check if speech_recognition is installed
    try:
        import speech_recognition as sr
        has_sr = True
    except ImportError:
        has_sr = False

    if has_sr:
        r = sr.Recognizer()
        r.energy_threshold = 300
        r.dynamic_energy_threshold = True

        try:
            mic = sr.Microphone()
            with mic as source:
                r.adjust_for_ambient_noise(source, duration=1)
            print("[✓] Microphone connected successfully!")
        except Exception as e:
            print(f"[!] Could not access microphone directly ({e}). Falling back to interactive command mode.")
            has_sr = False

    is_listening_for_command = False
    is_active = True

    print("\n🟢 Background Service Running.")
    print("   • Say (or type) 'gum gum' followed by your command.")
    print("   • E.g.: 'gum gum open notepad', 'gum gum check battery', 'gum gum volume up'")
    print("   • Say 'go to sleep' to pause listening.\n")

    if has_sr:
        mic = sr.Microphone()
        with mic as source:
            while is_active:
                try:
                    if not is_listening_for_command:
                        print("👂 Listening for 'gum gum'...")
                    else:
                        print("⚡ Gum Gum Active! Listening for command...")

                    audio = r.listen(source, phrase_time_limit=6, timeout=10)
                    text = r.recognize_google(audio).lower().strip()
                    print(f"🎙️ Heard: \"{text}\"")

                    # Check for sleep
                    if any(sw in text for sw in SLEEP_WORDS):
                        print("💤 Going to sleep...")
                        speak("Going to sleep. Say gum gum when you need me.")
                        is_listening_for_command = False
                        continue

                    # Check for wake word
                    matched_wake = any(w in text for w in WAKE_WORDS)

                    if matched_wake:
                        # Extract command if said together
                        cmd = text
                        for w in WAKE_WORDS:
                            if w in cmd:
                                cmd = cmd.replace(w, "").strip()

                        if cmd:
                            print(f"🚀 Executing: {cmd}")
                            res = send_command_to_assistant(cmd)
                            spoken = res.get("spoken", "Done.")
                            print(f"🤖 Response: {spoken}\n")
                            speak(spoken)
                            is_listening_for_command = False
                        else:
                            is_listening_for_command = True
                            speak("Yes? How can I help?")
                    elif is_listening_for_command:
                        print(f"🚀 Executing: {text}")
                        res = send_command_to_assistant(text)
                        spoken = res.get("spoken", "Done.")
                        print(f"🤖 Response: {spoken}\n")
                        speak(spoken)
                        is_listening_for_command = False

                except sr.WaitTimeoutError:
                    pass
                except sr.UnknownValueError:
                    pass
                except KeyboardInterrupt:
                    print("\nStopping background voice service.")
                    break
                except Exception as e:
                    time.sleep(1)
    else:
        # Interactive console fallback when microphone packages aren't installed yet
        print("[TIP] You can also run commands directly from this background terminal:")
        while True:
            try:
                user_cmd = input("\n[Gum Gum Console] > ").strip()
                if not user_cmd:
                    continue
                if user_cmd.lower() in ["exit", "quit", "q"]:
                    break
                res = send_command_to_assistant(user_cmd)
                spoken = res.get("spoken", "Done.")
                print(f"🤖 {spoken}")
                speak(spoken)
            except (KeyboardInterrupt, EOFError):
                break

if __name__ == "__main__":
    run_voice_loop()
