from __future__ import annotations

import re


class IntentRouter:
    """Deterministic intent router for fast-path, multi-agent compound plans, and free-form dictation fallback."""

    def route(self, user_input: str, fallback_to_dictation: bool = True) -> str:
        text = re.sub(r"[^a-z0-9\s]", " ", user_input.strip().lower())
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            return "complex_path"

        # Strip conversational fillers from start and end
        cleaned = re.sub(
            r"^(?:please\s+|can\s+you\s+|could\s+you\s+|would\s+you\s+|i\s+want\s+to\s+|to\s+|hey\s+|computer\s+|agent\s+|just\s+)+",
            "",
            text,
        ).strip()
        cleaned = re.sub(
            r"(?:\s+the|\s+please|\s+for\s+me|\s+now|\s+app|\s+application|\s+folder|\s+directory|\s+window|\s+thanks)+$",
            "",
            cleaned,
        ).strip()

        if not cleaned:
            return "complex_path"

        # Check for multi-agent compound tasks
        if any(connector in cleaned for connector in (" and ", " then ", " after that ")) and any(
            w in cleaned for w in ("open", "create", "find", "search", "write", "save", "email", "mail", "page", "edit", "replace", "click")
        ):
            return "complex_path"

        # Filter out known conversational non-command statements / questions
        conversational_prefixes = (
            "what is", "what are", "who is", "who are", "why is", "why are",
            "how to", "how do", "how can", "tell me", "explain", "write a", "create a story",
            "the room", "today is", "it is", "there is", "there are",
        )
        if any(cleaned.startswith(prefix) for prefix in conversational_prefixes):
            return "dictation" if fallback_to_dictation else "complex_path"

        # 1. Close / Quit application commands
        if re.search(r"^(?:close|quit|exit|terminate|kill|stop)\s+[a-z0-9\s]+$", cleaned):
            return "fast_path"

        # 2. UI Element and Menu Clicking commands
        if re.search(r"^(?:click|press|tap|select)\s+(?:on\s+)?(?:the\s+)?(?:button\s+|tab\s+|menu\s+item\s+|checkbox\s+)?[a-z0-9\s]+$", cleaned):
            return "fast_path"
        if re.search(r"^(?:open|show|click)\s+(?:the\s+)?[a-z0-9\s]+\s+menu(?:\s+bar)?$", cleaned):
            return "fast_path"

        # 3. System Settings Deep Navigation
        if re.search(r"^(?:navigate\s+to|go\s+to|open)\s+[a-z0-9\s]+(?:\s+settings|\s+preferences|\s+panel|\s+pane)$", cleaned):
            return "fast_path"
        if cleaned in ("settings", "system settings", "preferences", "system preferences"):
            return "fast_path"

        # 4. Reminder commands
        if re.search(r"^(?:remind\s+me|set\s+(?:a\s+)?reminder|create\s+(?:a\s+)?reminder|list\s+reminders|show\s+(?:my\s+)?reminders|cancel\s+reminder)\b", cleaned):
            return "fast_path"

        # 5. Screenshot commands
        if re.search(r"^(?:take\s+(?:a\s+)?screenshot|capture\s+(?:the\s+)?screen|screenshot|screen\s+capture)\b", cleaned):
            return "fast_path"

        # 6. Email and Outbox commands
        if re.search(r"\b(?:email|outbox|inbox|send email|compose email|check email|read email|fetch email)\b", cleaned):
            return "fast_path"

        # 7. Local Image handling commands
        if re.search(r"^(?:open|view|show|reveal|inspect|list)\s+(?:image|screenshot|photo|recent\s+images|pictures)\b", cleaned):
            return "fast_path"

        # 8. Offline installation commands
        if re.search(r"^(?:install|deploy)\s+(?:application|app|package|dmg|pkg)\b", cleaned):
            return "fast_path"

        # 9. Launch / Open / View verbs
        if re.search(r"^(?:open|opening|launch|launching|start|starting|run|running|show|showing|display|go to)\s+[a-z0-9\s]+$", cleaned):
            return "fast_path"

        # 10. Short noun phrases (1-4 words) referencing apps / folders / settings panes
        words = cleaned.split()
        if 1 <= len(words) <= 4:
            ignored_words = {"the", "a", "an", "hello", "hi", "hey", "thanks", "ok", "okay", "yes", "no", "why", "what", "how", "who", "when", "where"}
            if not any(w in ignored_words for w in words):
                return "fast_path"

        return "dictation" if fallback_to_dictation else "complex_path"
