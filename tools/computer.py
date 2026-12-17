import ctypes
import io
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path

import httpx
import pyautogui
from PIL import Image
from google.genai import types

import config
from config import client

pyautogui.PAUSE = 0.05
pyautogui.FAILSAFE = True

BASE_DIR = Path(__file__).resolve().parent.parent
VCF_FILE = BASE_DIR / "contacts.vcf"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

VISION_MODEL = getattr(config, "MODEL_NAME", None) or getattr(config, "GEMINI_MODEL", "gemini-2.5-flash")

import difflib

def _phonetic_key(text: str) -> str:
    """Normalize Indian-English phonetic variants (w/v, ph/f, th/t, double vowels)."""
    s = re.sub(r"[^a-z0-9\s]", "", text.lower()).strip()
    s = re.sub(r"ph", "f", s)
    s = re.sub(r"v", "w", s)
    s = re.sub(r"th", "t", s)
    s = re.sub(r"([a-z])\1+", r"\1", s)
    return s

def resolve_contact_name(spoken_name: str, contacts: dict):
    """Auto-correct phonetic/fuzzy Indian-English contact names."""
    clean = re.sub(r"[^\w\s]", "", spoken_name).strip().lower()
    if not clean or not contacts:
        return None, None

    # 1. Exact or substring match
    if clean in contacts:
        return clean, contacts[clean]
    for name, num in contacts.items():
        if clean in name or name in clean:
            return name, num

    # 2. Fuzzy string match
    close = difflib.get_close_matches(clean, list(contacts.keys()), n=1, cutoff=0.52)
    if close:
        return close[0], contacts[close[0]]

    # 3. Phonetic skeleton match (catches Indian-English STT slips)
    spoken_phon = _phonetic_key(clean)
    phon_map = {_phonetic_key(k): k for k in contacts.keys()}
    phon_close = difflib.get_close_matches(spoken_phon, list(phon_map.keys()), n=1, cutoff=0.55)
    if phon_close:
        orig_name = phon_map[phon_close[0]]
        return orig_name, contacts[orig_name]

    return None, None

MANUAL_CONTACTS = {
    "mom": "919876543210",
    "dad": "919876543211",
    "pottiii felloww": "Pottiii Felloww",
    "potty fellow": "Pottiii Felloww",
    "potti fellow": "Pottiii Felloww",
}

ALLOWED_DIRS = [
    Path.home() / "Desktop",
    Path.home() / "Documents",
    Path.home() / "Downloads",
    BASE_DIR,
]

APP_ALIASES = {
    "google chrome": "chrome",
    "chrome": "chrome",
    "microsoft edge": "msedge",
    "edge": "msedge",
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "file explorer": "explorer",
    "files": "explorer",
    "explorer": "explorer",
    "command prompt": "cmd",
    "cmd": "cmd",
    "powershell": "powershell",
    "vs code": "code",
    "visual studio code": "code",
    "vscode": "code",
    "task manager": "taskmgr",
    "settings": "ms-settings:",
    "spotify": "spotify",
    "whatsapp": "whatsapp",
    "youtube": "youtube",
}

COMMON_PATHS = {
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ],
    "msedge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
    "code": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
        r"C:\Program Files\Microsoft VS Code\Code.exe",
    ],
}


# ============================================================
# IMAGE GENERATION (IMAGEN -> GEMINI IMAGE -> FREE FALLBACK)
# ============================================================
def _save_and_open_image(img_bytes: bytes, out_path: Path, open_after: bool) -> bool:
    try:
        img = Image.open(io.BytesIO(img_bytes))
        img.verify()
        img = Image.open(io.BytesIO(img_bytes))
        img.save(out_path, format="PNG")
    except Exception:
        return False

    if open_after:
        try:
            os.startfile(str(out_path))
        except Exception:
            pass
    return True


def generate_image(prompt: str, aspect_ratio: str = "1:1", open_after: bool = True) -> str:
    """Generate an image locally, save to uploads/, open on Windows, and return HUD preview URL."""
    clean_prompt = prompt.strip()
    if not clean_prompt:
        return "Please provide a description of the image to generate, sir."

    slug = re.sub(r"[^a-zA-Z0-9]+", "_", clean_prompt.lower()).strip("_")[:36] or "jarvis_img"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{slug}_{timestamp}.png"
    out_path = UPLOAD_DIR / filename

    dimensions = {
        "1:1": (1024, 1024),
        "16:9": (1280, 720),
        "9:16": (720, 1280),
        "4:3": (1024, 768),
        "3:4": (768, 1024),
    }
    ratio = aspect_ratio if aspect_ratio in dimensions else "1:1"
    width, height = dimensions[ratio]
    errors = []

    # 1. Try Gemini native image models (works if API key has image quota)
    for gemini_img_model in ("gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation"):
        try:
            resp = client.models.generate_content(
                model=gemini_img_model,
                contents=clean_prompt,
                config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
            )
            for candidate in resp.candidates or []:
                for part in candidate.content.parts or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        if _save_and_open_image(inline.data, out_path, open_after):
                            return f"IMAGE_URL:/uploads/{filename} | Generated image '{filename}' for: {clean_prompt}"
        except Exception as err:
            errors.append(f"{gemini_img_model}: {str(err)[:90]}")

    # 2. Try Imagen via Gemini SDK
    for img_model in ("imagen-3.0-generate-002",):
        try:
            result = client.models.generate_images(
                model=img_model,
                prompt=clean_prompt,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio=ratio,
                    output_mime_type="image/png",
                ),
            )
            if result.generated_images:
                img_bytes = result.generated_images[0].image.image_bytes
                if _save_and_open_image(img_bytes, out_path, open_after):
                    return f"IMAGE_URL:/uploads/{filename} | Generated image '{filename}' for: {clean_prompt}"
        except Exception as err:
            errors.append(f"{img_model}: {str(err)[:90]}")

    # 3. Free zero-key fallback endpoints (Pollinations Flux & Turbo)
    encoded = urllib.parse.quote(clean_prompt)
    seed = int(time.time())
    fallback_urls = [
        f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&model=flux&nologo=true&seed={seed}",
        f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&model=turbo&nologo=true&seed={seed}",
    ]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }

    for url in fallback_urls:
        try:
            with httpx.Client(follow_redirects=True, timeout=60, headers=headers) as http:
                resp = http.get(url)
                ctype = resp.headers.get("content-type", "")
                if resp.status_code == 200 and "image" in ctype and len(resp.content) > 2000:
                    if _save_and_open_image(resp.content, out_path, open_after):
                        return f"IMAGE_URL:/uploads/{filename} | Generated image '{filename}' for: {clean_prompt}"
                errors.append(f"Pollinations HTTP {resp.status_code} ({ctype}, {len(resp.content)}B)")
        except Exception as err:
            errors.append(f"Pollinations: {str(err)[:90]}")

    detail = errors[-1] if errors else "Unknown network error"
    print("IMAGE GENERATION ERRORS:", " | ".join(errors))
    return f"Image generation failed ({detail}), sir."


# ============================================================
# CONTACTS (.VCF) LOADER & WHATSAPP MESSAGING
# ============================================================
def load_all_contacts() -> dict:
    contacts = {k.lower(): v for k, v in MANUAL_CONTACTS.items()}
    if not VCF_FILE.exists():
        return contacts

    raw = VCF_FILE.read_text(encoding="utf-8", errors="ignore")
    cards = raw.split("BEGIN:VCARD")
    for card in cards:
        fn_match = re.search(r"^FN[^:]*:(.+)$", card, re.MULTILINE)
        tel_match = re.search(r"^TEL[^:]*:(.+)$", card, re.MULTILINE)
        if fn_match and tel_match:
            name = fn_match.group(1).strip().lower()
            digits = "".join(ch for ch in tel_match.group(1) if ch.isdigit())
            if len(digits) == 10:
                digits = "91" + digits
            if name and digits:
                contacts[name] = digits
    return contacts


def find_contact(query: str) -> str:
    contacts = load_all_contacts()
    q = query.strip().lower()
    matches = [f"{name.title()}: +{num}" for name, num in contacts.items() if q in name]
    if not matches:
        return f"No contact matching '{query}' found."
    return "Matching contacts:\n" + "\n".join(matches[:10])


def send_whatsapp_message(recipient: str, message: str) -> str:
    clean_name = recipient.strip()
    key = clean_name.lower()
    msg_text = message.strip()
    if not msg_text:
        return f"Please tell me what message you want to send to {clean_name}, sir."

    contacts = load_all_contacts()
    phone = contacts.get(key, "")

    if not phone:
        for saved_name, saved_num in contacts.items():
            if key in saved_name or saved_name in key:
                phone = saved_num
                break

    digits = "".join(ch for ch in (phone or clean_name) if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits

    if len(digits) >= 11:
        encoded = urllib.parse.quote(msg_text)
        try:
            os.startfile(f"whatsapp://send?phone={digits}&text={encoded}")
            time.sleep(3.5)
            pyautogui.press("enter")
            return f"Sent WhatsApp message to {clean_name}: '{msg_text}'."
        except OSError:
            webbrowser.open(f"https://web.whatsapp.com/send?phone={digits}&text={encoded}")
            time.sleep(6.5)
            pyautogui.press("enter")
            return f"Sent WhatsApp Web message to {clean_name}: '{msg_text}'."

    try:
        os.startfile("whatsapp:")
        time.sleep(2.5)
        pyautogui.hotkey("ctrl", "f")
        time.sleep(0.4)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        pyautogui.write(clean_name, interval=0.04)
        time.sleep(1.2)
        pyautogui.press("down")
        time.sleep(0.3)
        pyautogui.press("enter")
        time.sleep(0.6)
        pyautogui.write(msg_text, interval=0.03)
        time.sleep(0.3)
        pyautogui.press("enter")
        return f"Sent WhatsApp message to {clean_name}: '{msg_text}'."
    except Exception as e:
        return f"Could not send WhatsApp message to '{clean_name}': {e}"


# ============================================================
# LOCAL FILE ACCESS (SEARCH, READ & OPEN FILES)
# ============================================================
def search_files(filename_query: str) -> str:
    q = filename_query.strip().lower()
    found = []
    for folder in ALLOWED_DIRS:
        if not folder.exists():
            continue
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d not in ("venv", "__pycache__", ".git", "node_modules")]
            for fname in files:
                if q in fname.lower():
                    found.append(str(Path(root) / fname))
                    if len(found) >= 15:
                        break
            if len(found) >= 15:
                break

    if not found:
        return f"No files matching '{filename_query}' found."
    return "Found files:\n" + "\n".join(found)


def read_file_content(file_path: str, max_chars: int = 3000) -> str:
    target = Path(file_path).expanduser()
    if not target.is_absolute():
        for folder in ALLOWED_DIRS:
            candidate = folder / file_path
            if candidate.exists():
                target = candidate
                break

    if not target.exists() or not target.is_file():
        return f"File not found: {file_path}"

    try:
        content = target.read_text(encoding="utf-8", errors="ignore")
        if len(content) > max_chars:
            return content[:max_chars] + "\n...[truncated]"
        return content or "(File is empty)"
    except Exception as e:
        return f"Could not read '{target.name}': {e}"


def open_file(file_path: str) -> str:
    target = Path(file_path).expanduser()
    if not target.is_absolute():
        for folder in ALLOWED_DIRS:
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d not in ("venv", "__pycache__", ".git")]
                for fname in files:
                    if file_path.lower() in fname.lower():
                        target = Path(root) / fname
                        break
                if target.exists():
                    break
            if target.exists():
                break

    if not target.exists():
        return f"Could not find file '{file_path}'."
    os.startfile(str(target))
    return f"Opened file: {target.name}"


# ============================================================
# WINDOW MANAGEMENT & SCREEN-VISION CLICKING
# ============================================================
def get_active_window_title() -> str:
    try:
        import pygetwindow as gw
        win = gw.getActiveWindow()
        return win.title.strip() if win and win.title else ""
    except Exception:
        return ""


def list_open_windows() -> list:
    try:
        import pygetwindow as gw
        titles = []
        for w in gw.getAllWindows():
            t = (w.title or "").strip()
            if t and w.visible and "j.a.r.v.i.s." not in t.lower():
                titles.append(t)
        return titles
    except Exception:
        return []


def focus_window(title_keyword: str) -> str:
    try:
        import pygetwindow as gw
        kw = title_keyword.strip().lower()
        for w in gw.getAllWindows():
            if kw in (w.title or "").lower():
                if w.isMinimized:
                    w.restore()
                w.activate()
                time.sleep(0.35)
                return f"Focused window '{w.title}'."
        return f"No open window matching '{title_keyword}' found."
    except Exception as e:
        return f"Could not focus window '{title_keyword}': {e}"


def control_active_app(action: str, value: str = "", target_app: str = "") -> str:
    if target_app:
        focus_window(target_app)

    act = action.strip().lower()
    if act == "play_pause":
        pyautogui.press("space")
        return "Toggled play/pause."
    if act == "fullscreen":
        pyautogui.press("f")
        return "Toggled fullscreen."
    if act == "mute":
        pyautogui.press("m")
        return "Toggled mute."
    if act == "next":
        pyautogui.hotkey("shift", "n")
        return "Skipped to next track/video."
    if act == "search_in_app":
        pyautogui.press("/")
        time.sleep(0.25)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.write(value, interval=0.03)
        pyautogui.press("enter")
        return f"Searched for '{value}' inside the app."
    if act == "type":
        pyautogui.write(value, interval=0.02)
        return f"Typed: {value}"
    if act == "type_and_send":
        pyautogui.write(value, interval=0.02)
        pyautogui.press("enter")
        return f"Typed and sent: {value}"
    if act == "save":
        pyautogui.hotkey("ctrl", "s")
        return "Pressed Ctrl+S to save."
    if act == "new_tab":
        pyautogui.hotkey("ctrl", "t")
        return "Opened a new tab."
    if act == "close_tab":
        pyautogui.hotkey("ctrl", "w")
        return "Closed the current tab."
    if act == "scroll_down":
        pyautogui.scroll(-500)
        return "Scrolled down."
    if act == "scroll_up":
        pyautogui.scroll(500)
        return "Scrolled up."
    return f"Unsupported in-app action: {action}"


def vision_click(target_description: str, double_click: bool = False, target_app: str = "") -> str:
    if target_app:
        focus_window(target_app)
    if not target_description:
        return "Target description is required."

    screen_w, screen_h = pyautogui.size()
    screenshot = pyautogui.screenshot()
    resized = screenshot.resize((1280, int(1280 * screen_h / screen_w)), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    resized.save(buf, format="JPEG", quality=80)

    prompt = (
        f"Locate the exact center of this UI element on the screen: '{target_description}'. "
        "Reply ONLY with two integers separated by a comma representing normalized coordinates "
        "from 0 to 1000 in the format: x,y (for example: 425,310). Do not include any other text."
    )

    try:
        resp = client.models.generate_content(
            model=VISION_MODEL,
            contents=[
                types.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg"),
                prompt,
            ],
        )
        raw = (resp.text or "").strip()
        match = re.search(r"(\d{1,4})\s*,\s*(\d{1,4})", raw)
        if not match:
            return f"Could not visually locate '{target_description}' on screen."

        norm_x = min(1000, max(0, int(match.group(1))))
        norm_y = min(1000, max(0, int(match.group(2))))
        real_x = int((norm_x / 1000.0) * screen_w)
        real_y = int((norm_y / 1000.0) * screen_h)

        pyautogui.moveTo(real_x, real_y, duration=0.25)
        if double_click:
            pyautogui.doubleClick()
        else:
            pyautogui.click()
        return f"Visually located and clicked '{target_description}' at ({real_x}, {real_y})."
    except Exception as e:
        return f"Vision click failed: {e}"


# ============================================================
# APPLICATION & WEB LAUNCHERS
# ============================================================
def open_application(app_name: str) -> str:
    key = app_name.strip().lower()
    target = APP_ALIASES.get(key, key)

    if target == "whatsapp":
        try:
            os.startfile("whatsapp:")
            return "Opened WhatsApp Desktop."
        except OSError:
            webbrowser.open("https://web.whatsapp.com")
            return "Opened WhatsApp Web."

    if target == "youtube":
        webbrowser.open("https://www.youtube.com")
        return "Opened YouTube."

    if target.endswith(":"):
        try:
            os.startfile(target)
            return f"Opened {app_name} successfully."
        except OSError:
            return f"Could not open '{app_name}'."

    for path in COMMON_PATHS.get(target, []):
        if Path(path).exists():
            subprocess.Popen([path], close_fds=True)
            return f"Opened {app_name} successfully."

    resolved = shutil.which(target) or shutil.which(f"{target}.exe")
    if resolved:
        subprocess.Popen([resolved], close_fds=True)
        return f"Opened {app_name} successfully."

    try:
        os.startfile(target)
        return f"Opened {app_name} successfully."
    except OSError:
        return f"Could not find '{app_name}' installed on this PC."


def open_website(url: str) -> str:
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url
    webbrowser.open(clean_url)
    return f"Opened website: {clean_url}"


def search_google(query: str) -> str:
    encoded = urllib.parse.quote_plus(query.strip())
    webbrowser.open(f"https://www.google.com/search?q={encoded}")
    return f"Searched Google for '{query}'."


# ============================================================
# SCREENSHOT & SYSTEM INFO
# ============================================================
def take_screenshot(filename: str = "screenshot.png") -> str:
    save_path = BASE_DIR / filename
    pyautogui.screenshot().save(save_path)
    return f"Screenshot saved to {save_path}."


def system_info() -> str:
    uname = platform.uname()
    screen_w, screen_h = pyautogui.size()
    return (
        f"OS: {uname.system} {uname.release}, "
        f"Processor: {uname.processor}, "
        f"Resolution: {screen_w}x{screen_h}."
    )


# ============================================================
# MOUSE & KEYBOARD AUTOMATION
# ============================================================
def move_mouse(x: int, y: int, duration: float = 0.2) -> str:
    pyautogui.moveTo(int(x), int(y), duration=duration)
    return f"Moved mouse to ({x}, {y})."


def click_mouse(x: int = None, y: int = None, button: str = "left") -> str:
    if x is not None and y is not None:
        pyautogui.click(int(x), int(y), button=button)
        return f"Clicked {button} at ({x}, {y})."
    pyautogui.click(button=button)
    return f"Clicked {button} mouse button."


def double_click_mouse(x: int = None, y: int = None) -> str:
    if x is not None and y is not None:
        pyautogui.doubleClick(int(x), int(y))
        return f"Double-clicked at ({x}, {y})."
    pyautogui.doubleClick()
    return "Double-clicked mouse."


def right_click_mouse(x: int = None, y: int = None) -> str:
    if x is not None and y is not None:
        pyautogui.rightClick(int(x), int(y))
        return f"Right-clicked at ({x}, {y})."
    pyautogui.rightClick()
    return "Right-clicked mouse."


def type_text(text: str, interval: float = 0.02) -> str:
    pyautogui.write(text, interval=interval)
    return f"Typed: {text}"


def press_key(key: str) -> str:
    pyautogui.press(key.strip().lower())
    return f"Pressed key '{key}'."


def press_hotkey(*keys: str) -> str:
    normalized = [k.strip().lower() for k in keys if k.strip()]
    pyautogui.hotkey(*normalized)
    return f"Pressed hotkey: {' + '.join(normalized)}."


def scroll_mouse(amount: int) -> str:
    pyautogui.scroll(int(amount))
    return f"Scrolled {amount} clicks."


def get_mouse_position() -> str:
    pos = pyautogui.position()
    return f"Current mouse position: ({pos.x}, {pos.y})."


# ============================================================
# WINDOWS POWER & LOCK CONTROLS
# ============================================================
def lock_screen() -> str:
    ctypes.windll.user32.LockWorkStation()
    return "Locking the computer now, sir."


def shutdown_computer(delay_seconds: int = 5) -> str:
    delay = max(1, int(delay_seconds))
    subprocess.run(["shutdown", "/s", "/t", str(delay)], check=False)
    return f"Shutting down the computer in {delay} seconds, sir."


def restart_computer(delay_seconds: int = 5) -> str:
    delay = max(1, int(delay_seconds))
    subprocess.run(["shutdown", "/r", "/t", str(delay)], check=False)
    return f"Restarting the computer in {delay} seconds, sir."


def cancel_shutdown() -> str:
    subprocess.run(["shutdown", "/a"], check=False)
    return "Pending shutdown or restart has been canceled, sir."



