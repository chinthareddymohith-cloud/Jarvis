import speech_recognition as sr


recognizer = sr.Recognizer()

# Make Jarvis react faster to speech
recognizer.energy_threshold = 300
recognizer.dynamic_energy_threshold = True
recognizer.pause_threshold = 0.6
recognizer.non_speaking_duration = 0.3


def listen():

    try:

        with sr.Microphone() as source:

            print("🎤 Listening...")

            # Short calibration
            recognizer.adjust_for_ambient_noise(
                source,
                duration=0.3
            )

            audio = recognizer.listen(
                source,
                timeout=None,
                phrase_time_limit=8
            )

        try:

            text = recognizer.recognize_google(
                audio
            )

            text = text.strip()

            print(
                "You:",
                text
            )

            return text

        except sr.UnknownValueError:

            print(
                "❌ I couldn't understand that."
            )

            return ""

        except sr.RequestError as error:

            print(
                "❌ Speech recognition service error:",
                error
            )

            return ""

    except Exception as error:

        print(
            "❌ Microphone error:",
            error
        )

        return ""