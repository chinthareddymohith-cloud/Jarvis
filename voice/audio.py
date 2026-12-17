import threading
import time
import speech_recognition as sr

from voice.speaker import speak, stop_speaking


class AudioController:

    def __init__(self):

        self.recognizer = sr.Recognizer()

        self.recognizer.energy_threshold = 300
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.5
        self.recognizer.non_speaking_duration = 0.3

        self.microphone = sr.Microphone()

        self.stop_requested = False
        self.speaking = False
        self.running = False

    # ========================================================
    # NORMAL LISTENING
    # ========================================================

    def listen(self):

        try:

            with self.microphone as source:

                print("🎤 Listening...")

                audio = self.recognizer.listen(
                    source,
                    timeout=None,
                    phrase_time_limit=8
                )

            try:

                text = self.recognizer.recognize_google(
                    audio
                )

                text = text.strip()

                print("You:", text)

                return text

            except sr.UnknownValueError:

                print(
                    "❌ I couldn't understand that."
                )

                return ""

            except sr.RequestError as error:

                print(
                    "❌ Speech recognition error:",
                    error
                )

                return ""

        except Exception as error:

            print(
                "❌ Microphone error:",
                error
            )

            return ""

    # ========================================================
    # STOP DETECTION
    # ========================================================

    def check_for_stop(self):

        """
        Continuously watches the microphone for a short
        utterance while Jarvis is speaking.
        """

        print(
            "🛑 Barge-in detector active."
        )

        try:

            with self.microphone as source:

                while self.speaking:

                    try:

                        audio = self.recognizer.listen(
                            source,
                            timeout=0.5,
                            phrase_time_limit=1.5
                        )

                    except sr.WaitTimeoutError:

                        continue

                    try:

                        text = self.recognizer.recognize_google(
                            audio
                        )

                        text = text.lower().strip()

                        print(
                            "🎤 Barge-in heard:",
                            text
                        )

                        if self.is_stop_command(text):

                            print(
                                "🛑 STOP DETECTED!"
                            )

                            self.stop_requested = True

                            stop_speaking()

                            return

                    except sr.UnknownValueError:

                        continue

                    except sr.RequestError:

                        continue

        except Exception as error:

            print(
                "❌ Barge-in microphone error:",
                error
            )

        print(
            "🛑 Barge-in detector stopped."
        )

    # ========================================================
    # STOP COMMAND
    # ========================================================

    def is_stop_command(self, text):

        text = text.lower().strip()

        return (
            text == "stop"
            or text == "stop jarvis"
            or text == "stop speaking"
        )

    # ========================================================
    # SPEAK + BARGE-IN
    # ========================================================

    def speak_with_interrupt(self, text):

        self.stop_requested = False
        self.speaking = True

        # Start STOP detector
        monitor_thread = threading.Thread(
            target=self.check_for_stop,
            daemon=True
        )

        monitor_thread.start()

        # Start Jarvis speech
        speech_thread = threading.Thread(
            target=speak,
            args=(text,),
            daemon=True
        )

        speech_thread.start()

        # Wait for speech to finish
        while speech_thread.is_alive():

            if self.stop_requested:
                break

            time.sleep(0.05)

        # Stop monitoring
        self.speaking = False

        return not self.stop_requested

    # ========================================================
    # CLEANUP
    # ========================================================

    def close(self):

        self.speaking = False
        self.stop_requested = True