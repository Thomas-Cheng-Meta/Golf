"""Voice output for speaking distance results through Ray-Ban Meta speakers."""

import logging

from golf_distance_rbm import config
from golf_distance_rbm.distance.calculator import DistanceResult

logger = logging.getLogger(__name__)


class VoiceOutput:
    """Speaks distance measurements through Ray-Ban Meta glasses or local TTS."""

    def __init__(self, enabled: bool = config.VOICE_ENABLED):
        self._enabled = enabled
        self._engine = None
        self._glasses_audio = None

    def _init_local_tts(self):
        if self._engine is not None:
            return
        try:
            import pyttsx3

            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", config.VOICE_RATE)
            logger.info("Local TTS engine initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize local TTS: {e}")
            self._engine = None

    def speak_distance(self, result: DistanceResult):
        if not self._enabled:
            return
        text = self.format_distance_text(result)
        logger.info(f"Voice output: {text}")
        self._speak(text)

    def format_distance_text(self, result: DistanceResult) -> str:
        if result.confidence < 0.1:
            return "I couldn't measure the distance. Try pointing at the flag and ask again."

        if config.OUTPUT_UNIT == "yards":
            dist = result.distance_yards
            unit = "yards"
        else:
            dist = result.distance_meters
            unit = "meters"

        rounded = round(dist / 5) * 5

        if result.confidence > 0.7:
            return f"The flag is about {int(rounded)} {unit} away."
        elif result.confidence > 0.4:
            return f"I estimate the flag is roughly {int(rounded)} {unit} away, but I'm not fully confident."
        else:
            return f"My best guess is around {int(rounded)} {unit}, but the reading is uncertain."

    def speak_text(self, text: str):
        if not self._enabled:
            return
        logger.info(f"Voice output: {text}")
        self._speak(text)

    def _speak(self, text: str):
        if self._glasses_audio:
            try:
                self._glasses_audio.speak(text)
                return
            except Exception as e:
                logger.warning(f"Glasses audio failed: {e}")

        self._init_local_tts()
        if self._engine:
            try:
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception as e:
                logger.warning(f"Local TTS failed: {e}")

    def set_glasses_audio(self, audio_client):
        self._glasses_audio = audio_client
        logger.info("Glasses audio output connected")
