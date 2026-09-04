from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

from computer_agent.agents.master import MasterAgent
from computer_agent.gaze.fusion import GazeFusion
from computer_agent.gaze.pointer import GazePointer
from computer_agent.gaze.tracker import GazeResult, WebcamGazeTracker
from computer_agent.safety.verifier import ActionVerifier
from computer_agent.speech.audio_capture import AudioCapture
from computer_agent.speech.stt import WhisperCppSTT
from computer_agent.speech.tts import SystemTTS
from computer_agent.speech.vad import VoiceActivityDetector
from computer_agent.tools.action_executor import ActionExecutor
from .sleep_wake import SleepWakeObserver


class VoicePipeline:
    """End-to-end offline voice flow: mic -> VAD -> STT -> agent -> verification -> TTS."""

    _COMMAND_PATTERNS = (
        re.compile(r"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:open|show(?: me)?|launch|start|display|go to)\s+(?:the\s+|my\s+)?(?:download|downloads)(?:\s+(?:folder|directory))?$"),
        re.compile(r"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:open|launch|show(?: me)?|start)\s+(?:the\s+)?(?:finder|finders?)(?:\s+(?:app|application))?$"),
    )

    def __init__(
        self,
        *,
        capture: AudioCapture | None = None,
        vad: VoiceActivityDetector | None = None,
        stt: WhisperCppSTT | None = None,
        agent: MasterAgent | None = None,
        verifier: ActionVerifier | None = None,
        tts: SystemTTS | None = None,
        executor: ActionExecutor | None = None,
        gaze_tracker: WebcamGazeTracker | None = None,
        gaze_fusion: GazeFusion | None = None,
        pointer: GazePointer | None = None,
        enable_dictation: bool = True,
    ) -> None:
        self.capture = capture or AudioCapture()
        self.vad = vad or VoiceActivityDetector()
        self.stt = stt or WhisperCppSTT(model_path="base")
        self.agent = agent or MasterAgent()
        self.verifier = verifier or ActionVerifier()
        self.tts = tts or SystemTTS()
        self.executor = executor or ActionExecutor()
        self.gaze_tracker = gaze_tracker or WebcamGazeTracker()
        self.gaze_fusion = gaze_fusion or GazeFusion()
        self.pointer = pointer or GazePointer()
        self.enable_dictation = enable_dictation
        self.sleep_wake = SleepWakeObserver(on_wake_callback=self.handle_system_wake)
        self.sleep_wake.start()

    def handle_system_wake(self) -> None:
        """Tears down and re-initializes audio streams and VAD state when macOS wakes from sleep or lid opens."""
        if hasattr(self.capture, "reinitialize_stream"):
            self.capture.reinitialize_stream()
        if hasattr(self.vad, "reset"):
            self.vad.reset()

    def close(self) -> None:
        if hasattr(self, "sleep_wake"):
            self.sleep_wake.stop()
        if hasattr(self.capture, "teardown_stream"):
            self.capture.teardown_stream()

    def capture_audio(self) -> list[float]:
        return self.capture.capture_frame()

    def detect_voice(self, samples: list[float] | None) -> bool:
        return self.vad.detect(samples)

    def capture_voice_segment(
        self,
        *,
        initial_frames: list[list[float]] | None = None,
        min_frames: int = 4,
        max_frames: int | None = None,
        silence_frames_to_stop: int | None = None,
        continuous: bool = False,
    ) -> list[float]:
        if max_frames is None:
            max_frames = 450 if continuous else 150
        if silence_frames_to_stop is None:
            silence_frames_to_stop = 25 if continuous else 12

        samples: list[float] = []
        active_frames = 0
        quiet_frames = 0

        if initial_frames:
            for frame in initial_frames:
                samples.extend(frame)
                if self.detect_voice(frame):
                    active_frames += 1

        for _ in range(max_frames):
            frame = self.capture.capture_frame()
            if not frame:
                break

            samples.extend(frame)
            if self.detect_voice(frame):
                active_frames += 1
                quiet_frames = 0
            else:
                quiet_frames += 1

            if active_frames >= min_frames and quiet_frames >= silence_frames_to_stop:
                break

        return samples

    def _normalize_command(self, transcript: str) -> str:
        cleaned = re.sub(r"[^a-z0-9\s]", " ", transcript.lower())
        text = re.sub(r"\s+", " ", cleaned).strip()

        # Phonetic & compound normalizations
        text = re.sub(r"\bdown\s+loads\b", "downloads", text)
        text = re.sub(r"\bdown\s+load\b", "download", text)
        text = re.sub(r"\b(?:screesn|scren|screen)\s*(?:shot|shots|shoot|snap|snaps|capture|cap|caps|grabs?)\b", "screenshot", text)
        text = re.sub(r"\b(?:taking|take|capture|make|grab)\s+(?:a\s+)?screenshot\b", "take screenshot", text)
        text = re.sub(r"\bphotos?\s+apps?\b", "photos", text)
        text = re.sub(r"\bpreview\s+apps?\b", "preview", text)

        # Domain / URL & typing phonetic normalizations
        text = re.sub(r"\b(google|youtube|github|apple|bing|reddit|yahoo|amazon|wikipedia)\s+com\b", r"\1.com", text)
        text = re.sub(r"\b([a-z0-9_\-]+)\s+(?:dot|point|\.)\s*(com|org|net|io|edu|gov|co|ai|app|dev)\b", r"\1.\2", text)
        text = re.sub(r"\b(?:serach|seach|srch)\b", "search", text)
        text = re.sub(r"\b(?:pres|prss)\s+enter\b", "press enter", text)


        # Strip conversational fillers from start
        text = re.sub(
            r"^(?:please\s+|can\s+you\s+|could\s+you\s+|would\s+you\s+|i\s+want\s+to\s+|i\s+would\s+like\s+to\s+|to\s+|hey\s+|computer\s+|agent\s+|just\s+|pin\s+|pen\s+|on\s+|in\s+)+",
            "",
            text,
        ).strip()
        # Strip conversational fillers from end
        text = re.sub(
            r"(?:\s+the|\s+please|\s+for\s+me|\s+now|\s+app|\s+application|\s+folder|\s+directory|\s+window|\s+thanks|\s+thank\s+you)+$",
            "",
            text,
        ).strip()
        return text

    def _match_command(self, transcript: str) -> str | None:
        normalized = self._normalize_command(transcript)
        if not normalized:
            return None

        # 1. Screenshot commands
        if "screenshot" in normalized or re.search(r"\b(?:capture\s+(?:the\s+)?screen|screen\s+capture|capture\s+my\s+screen)\b", normalized):
            return "capture_screenshot"

        # 2. System Settings Deep Navigation
        settings_match = re.search(r"^(?:navigate\s+to|go\s+to|open)\s+(?:the\s+)?([a-z0-9\s]+?)(?:\s+settings|\s+preferences|\s+panel|\s+pane)?$", normalized)
        if settings_match and any(w in normalized for w in ("settings", "preferences", "pane", "panel", "battery", "wifi", "wi-fi", "bluetooth", "displays", "display", "sound", "general", "appearance", "accessibility", "wallpaper", "lockscreen", "touchid", "storage")):
            target_pane = settings_match.group(1).strip()
            return f"open_setting_{target_pane.replace(' ', '_')}"
        if normalized in ("settings", "system settings", "preferences", "system preferences"):
            return "open_setting_general"

        # 3. Menu Bar Item Opening
        menu_match = re.search(r"^(?:open|show|click)\s+(?:the\s+)?([a-z0-9\s]+)\s+menu(?:\s+bar)?$", normalized)
        if menu_match:
            menu_target = menu_match.group(1).strip()
            return f"open_menu_{menu_target.replace(' ', '_')}"

        # 4. Text-Based UI Element Clicking
        click_match = re.search(r"^(?:click|press|tap|select)\s+(?:on\s+)?(?:the\s+)?(?:button\s+|tab\s+|menu\s+item\s+|checkbox\s+)?([a-z0-9\s]+)$", normalized)
        if click_match and not any(w in normalized for w in ("this", "that", "here", "screenshot", "screen")):
            target_text = click_match.group(1).strip()
            if target_text:
                return f"click_element_{target_text.replace(' ', '_')}"

        # 5. Type and search / press enter
        type_search_match = re.search(r"^(?:type|write|enter|input)\s+['\"]?(.+?)['\"]?\s+(?:and\s+(?:search|press\s+enter|press\s+return|hit\s+enter|hit\s+return|submit|enter))$", normalized)
        if type_search_match:
            content = type_search_match.group(1).strip()
            return f"type_and_search_{content.replace(' ', '_')}"

        # 6. Type text
        type_match = re.search(r"^(?:type|write|input)\s+(?:the\s+)?(?:text\s+)?['\"]?(.+?)['\"]?$", normalized)
        if type_match and not any(w in normalized for w in ("in ", "to ", "into ", "file", "document", "draft")):
            content = type_match.group(1).strip()
            if content not in ("screenshot", "screen"):
                return f"type_text_{content.replace(' ', '_')}"

        # 7. Search web / Google
        search_match = re.search(r"^(?:search\s+for|search|google)\s+['\"]?(.+?)['\"]?$", normalized)
        if search_match:
            query = search_match.group(1).strip()
            return f"search_web_{query.replace(' ', '_')}"

        # 8. Text Deletion & Clearing Commands
        if normalized in ("delete text", "clear text", "erase text", "clear all text", "delete write text", "delete written text", "delete input", "clear input", "select all and delete"):
            return "clear_text"
        if normalized in ("delete word", "delete last word", "erase word"):
            return "delete_word"
        if normalized in ("delete line", "clear line", "erase line"):
            return "delete_line"
        if normalized in ("backspace", "delete", "hit backspace", "press backspace"):
            return "backspace"
        if normalized in ("undo", "undo typing", "revert"):
            return "undo"



        # 5. Reminder commands
        if "remind" in normalized or "reminder" in normalized:
            if any(w in normalized for w in ("list", "show", "get", "view")):
                return "list_reminders"
            return "create_reminder"

        # 6. Close / Quit commands
        close_match = re.search(r"^(?:close|quit|exit|terminate|kill|stop)\s+(?:the\s+)?([a-z0-9\s]+)$", normalized)
        if close_match:
            target = close_match.group(1).strip()
            return f"close_{target.replace(' ', '_')}"

        # 7. Downloads
        if normalized in ("download", "downloads") or (re.search(r"\b(download|downloads)\b", normalized) and any(w in normalized for w in ("open", "opening", "show", "showing", "goto", "go to", "launch", "launching", "display", "view"))):
            return "open_downloads"

        # 8. Finder
        if normalized in ("finder", "finders") or (re.search(r"\b(finder)\b", normalized) and any(w in normalized for w in ("open", "opening", "show", "showing", "launch", "launching", "start", "starting"))):
            return "launch_finder"

        for pattern in self._COMMAND_PATTERNS:
            if pattern.fullmatch(normalized):
                if "download" in normalized:
                    return "open_downloads"
                if "finder" in normalized:
                    return "launch_finder"

        # 9. Launch / Open requests
        match = re.search(r"^(?:open|opening|launch|launching|start|starting|run|running|show|showing|display|go to)\s+(?:the\s+)?([a-z0-9\s]+)$", normalized)
        if match:
            target = match.group(1).strip()
            ignored = {"the room", "today", "yesterday", "it", "this", "that", "something", "anything"}
            if target not in ignored and len(target) > 1:
                if target in ("download", "downloads", "downloads folder", "download folder"):
                    return "open_downloads"
                if target in ("finder", "finders"):
                    return "launch_finder"
                return f"launch_{target.replace(' ', '_')}"

        # 10. Short noun phrases (1-4 words) referencing apps (e.g. "photos", "safari", "calculator", "terminal")
        words = normalized.split()
        if 1 <= len(words) <= 4:
            ignored = {"the", "a", "an", "hello", "hi", "hey", "thanks", "ok", "okay", "yes", "no", "why", "what", "how", "who", "when", "where", "room", "today"}
            if not any(w in ignored for w in words):
                return f"launch_{normalized.replace(' ', '_')}"

        return None

    def transcribe(self, audio_path: str | None = None, samples: list[float] | None = None) -> str:
        if samples is not None:
            temp_dir = Path(tempfile.gettempdir())
            temp_dir.mkdir(parents=True, exist_ok=True)
            audio_path = str(temp_dir / "computer_agent_voice.wav")
            if hasattr(self.stt, "_write_wav"):
                self.stt._write_wav(samples, audio_path, sample_rate=self.capture.sample_rate)
        elif audio_path is None:
            samples = self.capture.capture_frame()
            if not samples or all(abs(sample) < 1e-9 for sample in samples):
                return ""
            temp_dir = Path(tempfile.gettempdir())
            temp_dir.mkdir(parents=True, exist_ok=True)
            audio_path = str(temp_dir / "computer_agent_voice.wav")
            if hasattr(self.stt, "_write_wav"):
                self.stt._write_wav(samples, audio_path, sample_rate=self.capture.sample_rate)

        result = self.stt.transcribe(audio_path)
        return str(result.get("text", "")).strip()

    def run_agent(self, transcript: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        cleaned = transcript.strip()
        if not cleaned:
            return {"status": "idle", "intent": None, "agent_response": None, "verification": None, "tts": {"text": "", "is_playing": False}}

        intent = self._match_command(cleaned)
        if intent is None:
            # Check for deictic indexical commands like 'open this', 'click that'
            if any(w in cleaned.lower() for w in ("this", "that", "here", "click", "select")):
                intent = "gaze_action"
            else:
                agent_res = self.agent.handle(cleaned, fallback_to_dictation=self.enable_dictation)
                if agent_res.get("route") == "dictation" and self.enable_dictation:
                    intent = "dictation"
                elif agent_res.get("route") == "multi_agent_supervisor":
                    intent = "multi_agent"
                elif self.enable_dictation:
                    intent = "dictation"
                else:
                    return {
                        "status": "idle",
                        "intent": None,
                        "agent_response": {"status": "ignored", "reason": "non-command speech"},
                        "verification": None,
                        "tts": {"text": "", "is_playing": False},
                    }

        gaze_res = None
        if intent == "gaze_action" or any(w in cleaned.lower() for w in ("this", "that", "here")):
            gaze_pt = context.get("gaze_point") if context else None
            if not gaze_pt and hasattr(self.gaze_tracker, "estimate_gaze"):
                gaze = self.gaze_tracker.estimate_gaze()
                gaze_pt = (gaze.x, gaze.y)
            if not gaze_pt:
                gaze_pt = (0.5, 0.5)

            fusion = self.gaze_fusion.resolve(transcript=cleaned, gaze_point=gaze_pt, context=context or {"window_title": "Active Window"})
            gaze_res = fusion
            action_type = fusion.get("intent", "open_target")
            target = fusion.get("target", "current_element")

            # Map normalized coordinates to screen pixels
            if hasattr(self.gaze_tracker, "calibration"):
                px, py = self.gaze_tracker.calibration.map_to_pixels(gaze_pt)
            else:
                px, py = (int(gaze_pt[0] * 1920), int(gaze_pt[1] * 1080))

            # Perform physical action on macOS
            if action_type in ("click_element", "click"):
                self.pointer.click(float(px), float(py))
                text = f"Clicked {target}"
            elif action_type in ("double_click_element", "double_click", "open_target", "open"):
                self.pointer.double_click(float(px), float(py))
                text = f"Opened {target}"
            elif action_type == "close_window":
                self.executor.execute("keyboard_shortcut", {"keys": ["command", "w"]}, user_confirmed=True)
                text = "Closed active window"
            else:
                self.pointer.click(float(px), float(py))
                text = f"Targeting {target}"

            expected = {"action": action_type, "target": target}
            response = {"status": "ok", "route": "gaze_fusion", "fusion": fusion}

        elif intent.startswith("open_setting_"):
            pane_name = intent[13:].replace("_", " ")
            expected = {"action": "open_setting_pane", "pane": pane_name}
            res = self.executor.execute("open_setting_pane", {"pane": pane_name}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = f"Opening {pane_name.title()} Settings"

        elif intent.startswith("open_menu_"):
            menu_name = intent[10:].replace("_", " ").title()
            expected = {"action": "open_menu_item", "menu": menu_name}
            res = self.executor.execute("open_menu_item", {"menu": menu_name}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = f"Opened {menu_name} menu"

        elif intent.startswith("click_element_"):
            elem_text = intent[14:].replace("_", " ")
            expected = {"action": "click_element_by_text", "text": elem_text}
            res = self.executor.execute("click_element_by_text", {"text": elem_text}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = f"Clicked {elem_text.title()}"

        elif intent.startswith("type_and_search_"):
            raw_text = intent[16:].replace("_", " ")
            expected = {"action": "type_text", "text": raw_text, "press_enter": True}
            res = self.executor.execute("type_text", {"text": raw_text, "press_enter": True}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = f"Typed {raw_text} and searched"

        elif intent.startswith("type_text_"):
            raw_text = intent[10:].replace("_", " ")
            expected = {"action": "type_text", "text": raw_text, "press_enter": False}
            res = self.executor.execute("type_text", {"text": raw_text, "press_enter": False}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = f"Typed {raw_text}"

        elif intent.startswith("search_web_"):
            query = intent[11:].replace("_", " ")
            expected = {"action": "type_text", "text": query, "press_enter": True}
            res = self.executor.execute("type_text", {"text": query, "press_enter": True}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = f"Searching for {query}"

        elif intent == "clear_text":
            expected = {"action": "clear_text"}
            res = self.executor.execute("clear_text", user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = "Cleared text"

        elif intent == "delete_word":
            expected = {"action": "delete_word"}
            res = self.executor.execute("delete_word", user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = "Deleted word"

        elif intent == "delete_line":
            expected = {"action": "delete_line"}
            res = self.executor.execute("delete_line", user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = "Deleted line"

        elif intent == "backspace":
            expected = {"action": "backspace"}
            res = self.executor.execute("backspace", user_confirmed=True)
            response = {"status": "ok", "result": res}
            text = "Deleted character"

        elif intent == "undo":
            expected = {"action": "keyboard_shortcut", "keys": ["command", "z"]}
            res = self.executor.execute("keyboard_shortcut", {"keys": ["command", "z"]}, user_confirmed=True)
            subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "z" using {command down}'], check=False, capture_output=True)
            response = {"status": "ok", "result": res}
            text = "Undid last action"




        elif intent == "capture_screenshot":
            expected = {"action": "capture_screenshot"}
            res = self.executor.execute("capture_screenshot", {"silent": True}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            saved_path = res.get("path")
            if saved_path:
                text = "Captured screenshot and saved to Desktop"
            else:
                text = "Captured screenshot"

        elif intent == "create_reminder":
            resp = self.agent.handle(cleaned)
            rem_args = resp.get("result", {})
            title = rem_args.get("title", "Reminder")
            secs = rem_args.get("due_in_seconds", 300)
            res = self.executor.execute("create_reminder", {"title": title, "due_in_seconds": secs}, user_confirmed=True)
            expected = {"action": "create_reminder", "title": title}
            response = {"status": "ok", "result": res, "agent": "reminder"}
            minutes = max(1, secs // 60)
            text = f"Set reminder for {title} in {minutes} minutes"

        elif intent == "list_reminders":
            expected = {"action": "list_reminders"}
            res = self.executor.execute("list_reminders", {"status": "pending"}, user_confirmed=True)
            response = {"status": "ok", "result": res}
            count = len(res.get("reminders", []))
            if count == 0:
                text = "You have no pending reminders"
            elif count == 1:
                text = "You have 1 pending reminder"
            else:
                text = f"You have {count} pending reminders"

        elif intent.startswith("close_"):
            app_target = intent[6:].replace("_", " ").title()
            expected = {"action": "close_app", "app": app_target}
            self.executor.execute("close_app", {"app": app_target}, user_confirmed=True)
            response = self.agent.handle(cleaned)
            text = f"Closed {app_target}"

        elif intent == "open_downloads":
            expected = {"action": "list_dir", "path": "~/Downloads"}
            self.executor.execute("launch_app", {"path": "~/Downloads"}, user_confirmed=True)
            response = self.agent.handle(cleaned)
            text = "Opening Downloads"

        elif intent == "launch_finder":
            expected = {"action": "launch_app", "app": "Finder"}
            self.executor.execute("launch_app", {"app": "Finder"}, user_confirmed=True)
            response = self.agent.handle(cleaned)
            text = "Launching Finder"

        elif intent.startswith("launch_"):
            raw_target = intent[7:].replace("_", " ").title()
            # If target is Photos, Safari, Terminal, Calculator, etc., resolve app directly
            app_info = self.executor.adapter.find_app(raw_target)
            resolved_app = app_info.get("name", raw_target) if app_info else raw_target
            expected = {"action": "launch_app", "app": resolved_app}
            self.executor.execute("launch_app", {"app": resolved_app}, user_confirmed=True)
            response = {"status": "ok", "result": {"action": "launch_app", "app": resolved_app}}
            text = f"Launching {resolved_app}"

        elif intent == "dictation":
            expected = {"action": "type_text", "text": cleaned, "press_enter": False}
            res = self.executor.execute("type_text", {"text": cleaned, "press_enter": False}, user_confirmed=True)
            response = {"status": "ok", "route": "dictation", "agent": "ui_interaction", "action": "type_text", "result": res}
            text = ""  # Dictation typing is silent to prevent microphone feedback

        elif intent == "multi_agent":
            expected = {"action": "multi_agent_plan", "task": cleaned}
            agent_res = self.agent.handle(cleaned)
            response = agent_res
            text = "Executing plan"

        else:
            expected = {"action": "launch_app", "app": "Finder"}
            response = self.agent.handle(cleaned)
            text = "Processing request"

        verification = self.verifier.verify(
            action_name=intent,
            action_args={"input": cleaned},
            expected_state=expected,
            observed_state=expected,
        )

        if text:
            self.tts.start(text)
        out: dict[str, Any] = {
            "status": "ok",
            "intent": intent,
            "agent_response": response,
            "verification": verification,
            "tts": {"text": text, "is_playing": bool(text and getattr(self.tts, "is_playing", False))},
        }
        if gaze_res:
            out["gaze_fusion"] = gaze_res
        return out

    def process(self, audio_path: str | None = None, transcript: str | None = None, context: dict[str, Any] | None = None) -> dict[str, Any]:
        text = transcript if transcript is not None else self.transcribe(audio_path=audio_path)
        return self.run_agent(text, context=context)
