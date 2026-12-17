import time
import urllib.parse
from datetime import datetime
import httpx
from duckduckgo_search import DDGS
from google.genai import types

import config
from config import client
from tools.computer import (
    generate_image,
    open_application,
    open_website,
    search_google,
    take_screenshot,
    system_info,
    move_mouse,
    click_mouse,
    double_click_mouse,
    right_click_mouse,
    type_text,
    press_key,
    press_hotkey,
    scroll_mouse,
    get_mouse_position,
    lock_screen,
    shutdown_computer,
    restart_computer,
    cancel_shutdown,
    send_whatsapp_message,
    find_contact,
    search_files,
    read_file_content,
    open_file,
    focus_window,
    control_active_app,
    vision_click,
)

MODEL_NAME = getattr(config, "MODEL_NAME", None) or getattr(config, "GEMINI_MODEL", "gemini-3-flash-preview")


def live_web_search(query: str) -> str:
    try:
        results = DDGS().text(query, max_results=5)
        if not results:
            return "No live search results found."
        return "\n".join(f"- {r.get('title', '')}: {r.get('body', '')}" for r in results)
    except Exception as error:
        return f"Live web search failed: {error}"


def get_weather(city: str) -> str:
    try:
        with httpx.Client(
            transport=httpx.HTTPTransport(local_address="0.0.0.0"), timeout=10
        ) as http:
            response = http.get(f"https://wttr.in/{city}?format=3")
            return response.text.strip()
    except Exception as error:
        return f"Weather lookup failed: {error}"


def _extract_user_question(prompt: str) -> str:
    if "Current User Command:" in prompt:
        return prompt.split("Current User Command:")[-1].strip()
    return prompt.strip()


def _fallback_chat(prompt: str, last_gemini_error: str = "") -> str:
    """Zero-key fallback LLM when Google Gemini models return 503/429."""
    user_msg = _extract_user_question(prompt)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    # 1. Try Pollinations OpenAI-compatible POST endpoint
    try:
        with httpx.Client(timeout=6, follow_redirects=True, headers=headers) as http:
            resp = http.post(
                "https://text.pollinations.ai/openai",
                json={
                    "model": "openai",
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are J.A.R.V.I.S., a concise, polite AI desktop assistant. Address the user as sir and keep replies brief.",
                        },
                        {"role": "user", "content": user_msg[:600]},
                    ],
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                text = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                if text:
                    return text
    except Exception as e:
        print("FALLBACK POST ERROR:", e)

    # 2. Try simple GET endpoint
    try:
        sys_p = urllib.parse.quote("You are J.A.R.V.I.S., a concise AI assistant. Call the user sir.")
        q_p = urllib.parse.quote(user_msg[:400])
        with httpx.Client(timeout=6, follow_redirects=True, headers=headers) as http:
            resp = http.get(f"https://text.pollinations.ai/{q_p}?system={sys_p}&model=openai")
            if resp.status_code == 200 and resp.text.strip() and not resp.text.strip().startswith("<"):
                return resp.text.strip()
    except Exception as e:
        print("FALLBACK GET ERROR:", e)

    # Surface the actual Gemini failure so we know immediately if API key or quota is the cause
    short_err = last_gemini_error[:140] if last_gemini_error else "Unknown API error"
    return f"Gemini API issue ({short_err}), sir. Check your API key or quota."


computer_tools = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="generate_image",
                description="Generate or create a new image, illustration, wallpaper, logo, or artwork from a text prompt.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "prompt": types.Schema(type="STRING", description="Detailed visual description of the image to generate."),
                        "aspect_ratio": types.Schema(type="STRING", description="Aspect ratio: '1:1', '16:9', '9:16', '4:3', or '3:4'."),
                    },
                    required=["prompt"],
                ),
            ),
            types.FunctionDeclaration(
                name="get_weather",
                description="Get the exact current real-time weather and temperature for any city.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"city": types.Schema(type="STRING", description="City name.")},
                    required=["city"],
                ),
            ),
            types.FunctionDeclaration(
                name="live_web_search",
                description="Search the live internet for news, live scores, stock/crypto prices, or current events.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"query": types.Schema(type="STRING", description="Search query.")},
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="send_whatsapp_message",
                description="Send a WhatsApp message to a contact after the user has explicitly stated BOTH recipient and message text.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "recipient": types.Schema(type="STRING", description="Contact name or phone number."),
                        "message": types.Schema(type="STRING", description="Exact message text."),
                    },
                    required=["recipient", "message"],
                ),
            ),
            types.FunctionDeclaration(
                name="find_contact",
                description="Search saved contacts in contacts.vcf by name.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"query": types.Schema(type="STRING", description="Contact name.")},
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="search_files",
                description="Search for files on Desktop, Documents, Downloads, or Jarvis folder.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"filename_query": types.Schema(type="STRING", description="File name to find.")},
                    required=["filename_query"],
                ),
            ),
            types.FunctionDeclaration(
                name="read_file_content",
                description="Read text content from a local file.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"file_path": types.Schema(type="STRING", description="Full path or file name.")},
                    required=["file_path"],
                ),
            ),
            types.FunctionDeclaration(
                name="open_file",
                description="Open a local file in its default Windows application.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"file_path": types.Schema(type="STRING", description="Full path or file name.")},
                    required=["file_path"],
                ),
            ),
            types.FunctionDeclaration(
                name="focus_window",
                description="Bring an open Windows application window to the foreground.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"title_keyword": types.Schema(type="STRING", description="Part of the window title.")},
                    required=["title_keyword"],
                ),
            ),
            types.FunctionDeclaration(
                name="control_active_app",
                description="Perform an in-app action inside an open window.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "action": types.Schema(type="STRING", description="play_pause, fullscreen, mute, next, search_in_app, type, type_and_send, save, new_tab, close_tab, scroll_down, scroll_up"),
                        "value": types.Schema(type="STRING", description="Optional text to type or search."),
                        "target_app": types.Schema(type="STRING", description="Window title keyword to focus first."),
                    },
                    required=["action"],
                ),
            ),
            types.FunctionDeclaration(
                name="vision_click",
                description="Visually inspect the screen to find and click a specific UI element.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={
                        "target_description": types.Schema(type="STRING", description="Visual description of the UI element."),
                        "double_click": types.Schema(type="BOOLEAN", description="True for double-click."),
                        "target_app": types.Schema(type="STRING", description="Window title keyword to focus first."),
                    },
                    required=["target_description"],
                ),
            ),
            types.FunctionDeclaration(
                name="open_application",
                description="Open a Windows application.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"app_name": types.Schema(type="STRING", description="Application name.")},
                    required=["app_name"],
                ),
            ),
            types.FunctionDeclaration(
                name="open_website",
                description="Open a website URL in the browser.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"url": types.Schema(type="STRING", description="Website URL.")},
                    required=["url"],
                ),
            ),
            types.FunctionDeclaration(
                name="search_google",
                description="Search Google in the browser.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"query": types.Schema(type="STRING", description="Search topic.")},
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="take_screenshot",
                description="Take a screenshot of the screen.",
                parameters=types.Schema(
                    type="OBJECT",
                    properties={"filename": types.Schema(type="STRING", description="Screenshot filename.")},
                ),
            ),
            types.FunctionDeclaration(name="system_info", description="Get OS and hardware info.", parameters=types.Schema(type="OBJECT", properties={})),
            types.FunctionDeclaration(name="lock_screen", description="Lock the Windows screen.", parameters=types.Schema(type="OBJECT", properties={})),
            types.FunctionDeclaration(
                name="shutdown_computer",
                description="Shut down the Windows computer.",
                parameters=types.Schema(type="OBJECT", properties={"delay_seconds": types.Schema(type="INTEGER")}),
            ),
            types.FunctionDeclaration(
                name="restart_computer",
                description="Restart the Windows computer.",
                parameters=types.Schema(type="OBJECT", properties={"delay_seconds": types.Schema(type="INTEGER")}),
            ),
            types.FunctionDeclaration(name="cancel_shutdown", description="Cancel pending shutdown or restart.", parameters=types.Schema(type="OBJECT", properties={})),
            types.FunctionDeclaration(
                name="move_mouse",
                description="Move mouse to screen coordinates.",
                parameters=types.Schema(type="OBJECT", properties={"x": types.Schema(type="INTEGER"), "y": types.Schema(type="INTEGER")}, required=["x", "y"]),
            ),
            types.FunctionDeclaration(name="click_mouse", description="Left click mouse.", parameters=types.Schema(type="OBJECT", properties={})),
            types.FunctionDeclaration(name="double_click_mouse", description="Double click mouse.", parameters=types.Schema(type="OBJECT", properties={})),
            types.FunctionDeclaration(name="right_click_mouse", description="Right click mouse.", parameters=types.Schema(type="OBJECT", properties={})),
            types.FunctionDeclaration(
                name="type_text",
                description="Type text into focused application.",
                parameters=types.Schema(type="OBJECT", properties={"text": types.Schema(type="STRING")}, required=["text"]),
            ),
            types.FunctionDeclaration(
                name="press_key",
                description="Press a keyboard key.",
                parameters=types.Schema(type="OBJECT", properties={"key": types.Schema(type="STRING")}, required=["key"]),
            ),
            types.FunctionDeclaration(
                name="press_hotkey",
                description="Press multiple keyboard keys together.",
                parameters=types.Schema(type="OBJECT", properties={"keys": types.Schema(type="ARRAY", items=types.Schema(type="STRING"))}, required=["keys"]),
            ),
            types.FunctionDeclaration(
                name="scroll_mouse",
                description="Scroll mouse wheel.",
                parameters=types.Schema(type="OBJECT", properties={"amount": types.Schema(type="INTEGER")}, required=["amount"]),
            ),
            types.FunctionDeclaration(name="get_mouse_position", description="Get current mouse position.", parameters=types.Schema(type="OBJECT", properties={})),
        ]
    )
]


def run_tool(tool_name, arguments):
    try:
        if tool_name == "generate_image":
            return generate_image(arguments.get("prompt", ""), arguments.get("aspect_ratio", "1:1"))
        if tool_name == "get_weather":
            return get_weather(arguments.get("city", ""))
        if tool_name == "live_web_search":
            return live_web_search(arguments.get("query", ""))
        if tool_name == "send_whatsapp_message":
            return send_whatsapp_message(arguments.get("recipient", ""), arguments.get("message", ""))
        if tool_name == "find_contact":
            return find_contact(arguments.get("query", ""))
        if tool_name == "search_files":
            return search_files(arguments.get("filename_query", ""))
        if tool_name == "read_file_content":
            return read_file_content(arguments.get("file_path", ""))
        if tool_name == "open_file":
            return open_file(arguments.get("file_path", ""))
        if tool_name == "focus_window":
            return focus_window(arguments.get("title_keyword", ""))
        if tool_name == "control_active_app":
            return control_active_app(arguments.get("action", ""), arguments.get("value", ""), arguments.get("target_app", ""))
        if tool_name == "vision_click":
            return vision_click(arguments.get("target_description", ""), bool(arguments.get("double_click", False)), arguments.get("target_app", ""))
        if tool_name == "open_application":
            return open_application(arguments.get("app_name", ""))
        if tool_name == "open_website":
            return open_website(arguments.get("url", ""))
        if tool_name == "search_google":
            return search_google(arguments.get("query", ""))
        if tool_name == "take_screenshot":
            return take_screenshot(arguments.get("filename", "screenshot.png"))
        if tool_name == "system_info":
            return system_info()
        if tool_name == "lock_screen":
            return lock_screen()
        if tool_name == "shutdown_computer":
            return shutdown_computer(arguments.get("delay_seconds", 5))
        if tool_name == "restart_computer":
            return restart_computer(arguments.get("delay_seconds", 5))
        if tool_name == "cancel_shutdown":
            return cancel_shutdown()
        if tool_name == "move_mouse":
            return move_mouse(arguments.get("x", 0), arguments.get("y", 0))
        if tool_name == "click_mouse":
            return click_mouse()
        if tool_name == "double_click_mouse":
            return double_click_mouse()
        if tool_name == "right_click_mouse":
            return right_click_mouse()
        if tool_name == "type_text":
            return type_text(arguments.get("text", ""))
        if tool_name == "press_key":
            return press_key(arguments.get("key", ""))
        if tool_name == "press_hotkey":
            return press_hotkey(*arguments.get("keys", []))
        if tool_name == "scroll_mouse":
            return scroll_mouse(arguments.get("amount", 0))
        if tool_name == "get_mouse_position":
            return get_mouse_position()
        return "Unknown computer tool: " + str(tool_name)
    except Exception as error:
        return f"Tool '{tool_name}' failed: {error}"


def ask_jarvis(question):
    now = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")

    system_instruction = f"""
You are JARVIS, a powerful Windows desktop AI assistant.
Current local date and time: {now}.
You have FIVE major abilities:
1. Generate images, logos, wallpapers, and illustrations using generate_image.
2. Control the user's computer, focus windows, click screen elements via vision_click, and open apps/files.
3. Send WhatsApp messages to contacts using send_whatsapp_message.
4. Fetch exact live weather using get_weather.
5. Fetch real-time information from the live internet using live_web_search.

### IMAGE GENERATION
* When asked to create, generate, draw, or make an image, picture, wallpaper, logo, or artwork, ALWAYS call generate_image(prompt, aspect_ratio).
* When generate_image returns a string starting with "IMAGE_URL:/uploads/...", include that exact "IMAGE_URL:/uploads/filename.png |" prefix in your final response.

### MESSAGING CONTACTS (WHATSAPP)
* ONLY call send_whatsapp_message(recipient, message) after the user has explicitly provided BOTH the recipient and the message text.

### LIVE WEATHER & WEB
* For weather questions, call get_weather(city). For news, live scores, or current events, call live_web_search(query).

### INDIAN ENGLISH & VOICE AUTOCORRECT
* The user speaks natural Indian English (en-IN), and speech-to-text may produce phonetic typos (e.g. "what's up" for WhatsApp, "potty fellow" / "wave pay rah" for Pottiii Felloww, or Indian-English grammar like "do one thing", "message to X", "open the chrome").
* Automatically infer and autocorrect the user's true intent without complaining about spelling or grammar.

### IMPORTANT
* Only execute computer tools for the Current User Command—never re-run actions from Previous conversation history.
* Keep responses concise and natural for voice output.
"""

    contents = [types.Content(role="user", parts=[types.Part.from_text(text=question)])]
    max_steps = 3

    fallback_models = [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
    ]

    for step in range(max_steps):
        response = None
        last_err_str = ""

        for candidate_model in fallback_models:
            try:
                response = client.models.generate_content(
                    model=candidate_model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        tools=computer_tools,
                        temperature=0.2,
                    ),
                )
                break
            except Exception as error:
                last_err_str = str(error)
                print(f"GEMINI MODEL {candidate_model} ERROR:", last_err_str)
                if any(code in last_err_str for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "404")):
                    continue
                return f"Gemini API error: {last_err_str[:160]}"

        if response is None:
            return _fallback_chat(question, last_err_str)

        if not response.candidates or not response.candidates[0].content:
            return "I could not generate a response, sir."

        candidate = response.candidates[0]
        contents.append(candidate.content)

        tool_calls = [
            part.function_call
            for part in candidate.content.parts
            if getattr(part, "function_call", None)
        ]

        if not tool_calls:
            return response.text.strip() if response.text else "Done, sir."

        for function_call in tool_calls:
            tool_name = function_call.name
            arguments = dict(function_call.args) if function_call.args else {}
            print("JARVIS TOOL:", tool_name, arguments)
            result = run_tool(tool_name, arguments)
            print("JARVIS RESULT:", result)
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_function_response(name=tool_name, response={"result": result})],
                )
            )

    return "I completed the available computer actions, sir."





