from core.brain import ask_jarvis
from core.router import handle_command
from voice.listener import listen
from voice.speaker import speak


if __name__ == "__main__":

	speak("Hello sir. I am Jarvis. I am ready.")

	while True:

		question = listen()

		if not question:
			continue

		if question.lower().strip() in ["exit", "quit", "shutdown"]:
			speak("Goodbye sir.")
			break

		print("🧠 Thinking...")

		# 1. Try fast local computer commands first
		answer = handle_command(question)

		# 2. Otherwise use Gemini with live weather, web search, and computer tools
		if answer is None:
			answer = ask_jarvis(question)

		speak(answer)
