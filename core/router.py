import re
from datetime import datetime
from tools.computer import (
    cancel_shutdown,
    generate_image,
    lock_screen,
    open_application,
    open_website,
    restart_computer,
    search_google,
    shutdown_computer,
    system_info,
    take_screenshot,
)


def route_command(question: str):
    q = question.strip()
    q_lower = re.sub(r"[?.!,]+$", "", q.lower()).strip()

    # Instant greetings & status (zero API calls)
    if q_lower in ("hello", "hi", "hey", "hey jarvis", "hello jarvis", "jarvis", "are you there", "wake up"):
        return "At your service, sir. All systems are online."

    if q_lower in ("how are you", "status", "system status"):
        return "All neural and local subsystems are operating at peak efficiency, sir."

    if q_lower in ("what time is it", "time", "current time", "tell me the time"):
        return f"The current time is {datetime.now().strftime('%I:%M %p')}, sir."

    if q_lower in ("what is today's date", "date", "today's date", "what day is it"):
        return f"Today is {datetime.now().strftime('%A, %B %d, %Y')}, sir."

    # Instant local image generation
    img_match = re.match(
        r"^(?:please\s+)?(?:create|generate|draw|make)\s+(?:an?\s+)?(?:image|picture|wallpaper|logo|artwork|photo|illustration)(?:\s+of|\s+for|\s+showing)?\s+(.+)$",
        q,
        re.IGNORECASE,
    )
    if not img_match:
        img_match = re.match(
            r"^(?:please\s+)?(?:create|generate|draw|make)\s+(?:an?\s+)?(.+?\b(?:wallpaper|logo|illustration|artwork|image|picture))\b(.*)$",
            q,
            re.IGNORECASE,
        )

    if img_match:
        full_prompt = " ".join(part.strip() for part in img_match.groups() if part and part.strip())
        ratio = "1:1"
        if "16:9" in q_lower or "wallpaper" in q_lower or "landscape" in q_lower:
            ratio = "16:9"
        elif "9:16" in q_lower or "portrait" in q_lower or "phone" in q_lower:
            ratio = "9:16"
        elif "4:3" in q_lower:
            ratio = "4:3"
        elif "3:4" in q_lower:
            ratio = "3:4"

        clean_prompt = re.sub(r"\b(?:in\s+)?(?:16:9|9:16|4:3|3:4|1:1)\b", "", full_prompt, flags=re.IGNORECASE).strip(" ,.-")
        return generate_image(clean_prompt or full_prompt, aspect_ratio=ratio)

    # Power & lock shortcuts
    if re.search(r"\b(lock|lockdown)\b.*\b(computer|pc|screen|system|windows)?\b", q_lower):
        return lock_screen()

    if re.search(r"\b(cancel|abort|stop)\b.*\b(shutdown|restart|reboot)\b", q_lower):
        return cancel_shutdown()

    if re.search(r"\b(shut\s*down|power\s*off)\b.*\b(computer|pc|system|windows)?\b", q_lower):
        return shutdown_computer(5)

    if re.search(r"\b(restart|reboot)\b.*\b(computer|pc|system|windows)?\b", q_lower):
        return restart_computer(5)

    # Screenshot & system info
    if "screenshot" in q_lower or "capture screen" in q_lower:
        return take_screenshot()

    if q_lower in ("system info", "system information", "pc specs", "hardware info"):
        return system_info()

    # Direct single-app open commands
    open_match = re.match(r"^(?:open|launch|start)\s+([a-zA-Z0-9 ._-]+)$", q_lower)
    if open_match:
        target = open_match.group(1).strip()
        if "." in target and " " not in target:
            return open_website(target)
        return open_application(target)

    # Direct Google search commands
    search_match = re.match(r"^(?:search google for|google)\s+(.+)$", q_lower)
    if search_match:
        return search_google(search_match.group(1).strip())

    return None