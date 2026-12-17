import tkinter as tk
import threading

from core.brain import ask_jarvis
from core.router import handle_command

from voice.listener import listen
from voice.speaker import speak, stop_speaking


# ============================================================
# STATE
# ============================================================

jarvis_running = False
conversation_history = []


# ============================================================
# GUI FUNCTIONS
# ============================================================

def update_status(text):

    window.after(
        0,
        lambda: status_label.config(text=text)
    )


def add_message(text):

    def update():

        chat_box.config(state="normal")

        chat_box.insert(
            tk.END,
            text + "\n\n"
        )

        chat_box.config(state="disabled")

        chat_box.see(tk.END)

    window.after(
        0,
        update
    )


# ============================================================
# CONVERSATION
# ============================================================

def reset_conversation():

    global conversation_history

    conversation_history = []

    add_message(
        "🔄 New conversation started."
    )


# ============================================================
# COMPUTER COMMAND
# ============================================================

def execute_computer_command(question):

    """
    Send the user's command to router.py.

    If router.py recognizes it as a computer command,
    it executes it and returns the result.

    If it is not a computer command, it returns None.
    """

    try:

        result = handle_command(
            question
        )

        return result

    except Exception as error:

        print(
            "Computer command error:",
            error
        )

        return (
            "Computer command error: "
            + str(error)
        )


# ============================================================
# JARVIS
# ============================================================

def jarvis_loop():

    global jarvis_running

    try:

        speak(
            "Hello sir. I am Jarvis. I am ready."
        )

        while jarvis_running:

            update_status(
                "● LISTENING"
            )

            question = listen()

            if not jarvis_running:
                break

            if not question:
                continue

            question = question.strip()

            add_message(
                "You: " + question
            )

            command = question.lower().strip()

            # ==================================================
            # EXIT
            # ==================================================

            if command in [
                "exit",
                "quit",
                "shutdown",
                "close jarvis"
            ]:

                speak(
                    "Goodbye sir."
                )

                jarvis_running = False

                break

            # ==================================================
            # NEW CONVERSATION
            # ==================================================

            if command in [
                "stop",
                "new conversation",
                "start new conversation"
            ]:

                reset_conversation()

                speak(
                    "Understood sir. "
                    "Starting a new conversation."
                )

                continue

            # ==================================================
            # COMPUTER COMMANDS
            # ==================================================

            update_status(
                "● PROCESSING"
            )

            try:

                computer_result = (
                    execute_computer_command(
                        question
                    )
                )

                # ----------------------------------------------
                # COMPUTER COMMAND FOUND
                # ----------------------------------------------

                if computer_result is not None:

                    add_message(
                        "Jarvis: "
                        + str(computer_result)
                    )

                    update_status(
                        "● SPEAKING"
                    )

                    speak(
                        str(computer_result)
                    )

                    continue

                # ==================================================
                # GEMINI
                # ==================================================

                update_status(
                    "● THINKING"
                )

                answer = ask_jarvis(
                    question
                )

                add_message(
                    "Jarvis: " + answer
                )

                update_status(
                    "● SPEAKING"
                )

                speak(
                    answer
                )

            except Exception as error:

                print(
                    "Jarvis error:",
                    error
                )

                add_message(
                    "Jarvis error: "
                    + str(error)
                )

                speak(
                    "Sorry sir. "
                    "I encountered an error."
                )

    except Exception as error:

        print(
            "JARVIS LOOP ERROR:",
            error
        )

        add_message(
            "JARVIS ERROR: "
            + str(error)
        )

    finally:

        jarvis_running = False

        update_status(
            "● OFFLINE"
        )

        window.after(
            0,
            lambda: start_button.config(
                text="START JARVIS",
                command=start_jarvis
            )
        )


# ============================================================
# START
# ============================================================

def start_jarvis():

    global jarvis_running

    if jarvis_running:
        return

    jarvis_running = True

    start_button.config(
        text="STOP JARVIS",
        command=stop_jarvis
    )

    update_status(
        "● STARTING"
    )

    threading.Thread(
        target=jarvis_loop,
        daemon=True
    ).start()


# ============================================================
# STOP
# ============================================================

def stop_jarvis():

    global jarvis_running

    jarvis_running = False

    stop_speaking()

    update_status(
        "● OFFLINE"
    )

    start_button.config(
        text="START JARVIS",
        command=start_jarvis
    )


# ============================================================
# WINDOW
# ============================================================

window = tk.Tk()

window.title(
    "JARVIS"
)

window.geometry(
    "800x650"
)

window.configure(
    bg="#0b0f14"
)


# ============================================================
# TITLE
# ============================================================

title = tk.Label(
    window,
    text="J A R V I S",
    font=("Arial", 30, "bold"),
    fg="white",
    bg="#0b0f14"
)

title.pack(
    pady=(15, 5)
)


# ============================================================
# STATUS
# ============================================================

status_label = tk.Label(
    window,
    text="● OFFLINE",
    font=("Arial", 15),
    fg="gray",
    bg="#0b0f14"
)

status_label.pack(
    pady=5
)


# ============================================================
# START BUTTON
# ============================================================

start_button = tk.Button(
    window,
    text="START JARVIS",
    font=("Arial", 14, "bold"),
    command=start_jarvis,
    width=20,
    height=2
)

start_button.pack(
    pady=10
)


# ============================================================
# CHAT BOX
# ============================================================

chat_box = tk.Text(
    window,
    bg="#111820",
    fg="white",
    insertbackground="white",
    font=("Arial", 11),
    wrap="word",
    state="disabled"
)

chat_box.pack(
    padx=25,
    pady=(5, 20),
    fill="both",
    expand=True
)


# ============================================================
# CLOSE
# ============================================================

def close_window():

    global jarvis_running

    jarvis_running = False

    try:

        stop_speaking()

    except Exception:

        pass

    window.destroy()


window.protocol(
    "WM_DELETE_WINDOW",
    close_window
)


# ============================================================
# RUN
# ============================================================

window.mainloop()