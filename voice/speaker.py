import win32com.client
import re
import threading
import time

speaker = win32com.client.Dispatch("SAPI.SpVoice")

speaker.Rate = 0
speaker.Volume = 100

speaking = False
stop_requested = False


def clean_text(text):
    text = str(text)

    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"\*(.*?)\*", r"\1", text)
    text = re.sub(r"`(.*?)`", r"\1", text)
    text = re.sub(r"#+\s*", "", text)
    text = re.sub(r"\n+", ". ", text)

    return text.strip()


def speak(text):
    global speaking
    global stop_requested

    text = clean_text(text)

    if not text:
        return

    print("🔊 Jarvis:", text)

    stop_requested = False
    speaking = True

    # Start SAPI speech asynchronously
    speaker.Speak(text, 1)

    # Wait until speech finishes or STOP is requested
    while speaking:

        if stop_requested:
            break

        time.sleep(0.05)

        try:
            if speaker.Status.RunningState == 1:
                speaking = False
        except Exception:
            pass

    speaking = False


def stop_speaking():
    global speaking
    global stop_requested

    stop_requested = True
    speaking = False

    try:
        # 2 = purge current speech
        speaker.Speak("", 2)
    except Exception as error:
        print("Speech stop error:", error)

    print("🛑 Jarvis speech interrupted.")