from __future__ import annotations

import re
from typing import Any

from .application import ApplicationAgent
from .document import DocumentAgent
from .email import EmailAgent
from .file import FileAgent
from .intent_router import IntentRouter
from .supervisor import AgentRegistry, ExecutionContext, MultiAgentSupervisor
from .ui_interaction import UIInteractionAgent


class MasterAgent:
    """Master planning supervisor that decomposes compound tasks and orchestrates specialized worker agents."""

    system_prompt = '''You are the master planning supervisor for a local-first macOS AI computer agent operating 100% offline.

Roles & Principles:
1. Planning Supervisor: Break complex multi-step user prompts into a sequential TaskGraph and delegate steps to specialized worker agents (FileAgent, DocumentAgent, UIInteractionAgent, ApplicationAgent, BrowserAgent, EmailAgent).
2. State Hand-off: Pass context, resolved file paths, and output variables seamlessly from one worker agent to the next.
3. Universal App Control: Fast-path single actions like "open [app]", "close [app]", "open settings", "click [element]" for instant sub-millisecond execution.
4. Deep Navigation: Support direct preference pane navigation via open_setting_pane and menu bar selection.
5. Reminders & Alerts: Manage local reminders, background daemon tracking, and offline notifications.
6. Screenshots & Media: High-fidelity natural captures and local image inspection.
7. Safety: Critical actions like package installation require user confirmation.
8. Execution Pacing: Organic typing cadence and micro-delays between action executions.
9. Email & Outbox Resilience: Manage SMTP alerts, offline email outbox queuing with background auto-sync, and secure macOS Keychain credentials via python-keyring.
10. Universal Dictation: Automatically fallback unhandled continuous voice transcripts to UIInteractionAgent type_text, streaming spoken words directly into whatever text field or document has keyboard focus with natural human cadence.
'''.strip()


    def __init__(
        self,
        router: IntentRouter | None = None,
        file_agent: FileAgent | None = None,
        app_agent: ApplicationAgent | None = None,
        doc_agent: DocumentAgent | None = None,
        ui_agent: UIInteractionAgent | None = None,
        email_agent: EmailAgent | None = None,
        supervisor: MultiAgentSupervisor | None = None,
        fallback_to_dictation: bool = True,
    ) -> None:
        self.router = router or IntentRouter()
        self.fallback_to_dictation = fallback_to_dictation
        self.file_agent = file_agent or FileAgent()
        self.application_agent = app_agent or ApplicationAgent()
        self.document_agent = doc_agent or DocumentAgent()
        self.ui_agent = ui_agent or UIInteractionAgent()
        self.email_agent = email_agent or EmailAgent()

        registry = AgentRegistry(
            file_agent=self.file_agent,
            document_agent=self.document_agent,
            ui_agent=self.ui_agent,
            app_agent=self.application_agent,
            email_agent=self.email_agent,
        )
        self.supervisor = supervisor or MultiAgentSupervisor(registry=registry)

    def handle(self, user_input: str, fallback_to_dictation: bool | None = None) -> dict[str, Any]:
        use_dictation = self.fallback_to_dictation if fallback_to_dictation is None else fallback_to_dictation
        route = self.router.route(user_input, fallback_to_dictation=use_dictation)
        lower = user_input.lower().strip()

        # Check for multi-step / compound tasks (e.g. containing " and ", " then ", "find X and open", "create X and write", "find X and email")
        is_compound = any(connector in lower for connector in (" and ", " then ", " after that ")) or (
            ("find " in lower or "search " in lower) and ("open" in lower or "page" in lower or "email" in lower or "mail" in lower)
        ) or (
            ("create " in lower or "write " in lower) and ("open" in lower or "save" in lower)
        )


        if is_compound:
            sup_res = self.supervisor.plan_and_execute(user_input)
            return {
                "status": sup_res.get("status", "ok"),
                "route": "multi_agent_supervisor",
                "agent": "supervisor",
                "result": sup_res,
                "system_prompt": self.system_prompt,
            }

        if route == "fast_path":
            # 1. Screenshot intent
            if re.search(r"\b(?:screenshot|screen\s+capture|capture\s+(?:the\s+)?screen)\b", lower):
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "utility",
                    "result": {"action": "capture_screenshot", "silent": True},
                    "system_prompt": self.system_prompt,
                }

            # 2. System Settings Deep-Navigation
            settings_match = re.search(r"^(?:navigate\s+to|go\s+to|open)\s+(?:the\s+)?([a-z0-9\s]+?)(?:\s+settings|\s+preferences|\s+panel|\s+pane)?$", lower)
            if settings_match and any(w in lower for w in ("settings", "preferences", "pane", "panel", "battery", "wifi", "wi-fi", "bluetooth", "displays", "display", "sound", "general", "appearance", "accessibility", "wallpaper", "lockscreen", "touchid", "storage")):
                pane_name = settings_match.group(1).strip()
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "navigation",
                    "result": {"action": "open_setting_pane", "pane": pane_name or "general"},
                    "system_prompt": self.system_prompt,
                }
            if lower in ("settings", "system settings", "preferences", "system preferences"):
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "navigation",
                    "result": {"action": "open_setting_pane", "pane": "general"},
                    "system_prompt": self.system_prompt,
                }

            # 3. Menu Bar Item Opening
            menu_match = re.search(r"^(?:open|show|click)\s+(?:the\s+)?([a-z0-9\s]+)\s+menu(?:\s+bar)?$", lower)
            if menu_match:
                menu_name = menu_match.group(1).strip().capitalize()
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "accessibility",
                    "result": {"action": "open_menu_item", "menu": menu_name},
                    "system_prompt": self.system_prompt,
                }

            # 4. Text-Based UI Element Clicking
            raw_click_match = re.search(r"^(?:click|press|tap|select)\s+(?:on\s+)?(?:the\s+)?(?:button\s+|tab\s+|menu\s+item\s+|checkbox\s+)?([A-Za-z0-9\s]+)$", user_input.strip(), re.IGNORECASE)
            if raw_click_match and not any(w in lower for w in ("this", "that", "here", "screenshot", "screen")):
                target_text = raw_click_match.group(1).strip()
                if target_text:
                    return {
                        "status": "ok",
                        "route": "fast_path",
                        "agent": "accessibility",
                        "result": {"action": "click_element_by_text", "text": target_text},
                        "system_prompt": self.system_prompt,
                    }

            # 5. Type and Search / Type Text
            type_search_match = re.search(r"^(?:type|write|enter|input)\s+['\"]?(.+?)['\"]?\s+(?:and\s+(?:search|press\s+enter|press\s+return|hit\s+enter|hit\s+return|submit|enter))$", user_input.strip(), re.IGNORECASE)
            if type_search_match:
                content = type_search_match.group(1).strip()
                # Normalize domain dots e.g. "google .com" -> "google.com"
                content = re.sub(r"\b([a-zA-Z0-9_\-]+)\s*(?:\.|\bdot\b)\s*(com|org|net|io|edu|gov|co|ai|app|dev)\b", r"\1.\2", content)
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "ui_interaction",
                    "result": {"action": "type_text", "text": content, "press_enter": True},
                    "system_prompt": self.system_prompt,
                }

            type_match = re.search(r"^(?:type|write|input)\s+(?:the\s+)?(?:text\s+)?['\"]?(.+?)['\"]?$", user_input.strip(), re.IGNORECASE)
            if type_match and not any(w in lower for w in ("in ", "to ", "into ", "file", "document", "draft")):
                content = type_match.group(1).strip()
                if content.lower() not in ("screenshot", "screen"):
                    content = re.sub(r"\b([a-zA-Z0-9_\-]+)\s*(?:\.|\bdot\b)\s*(com|org|net|io|edu|gov|co|ai|app|dev)\b", r"\1.\2", content)
                    return {
                        "status": "ok",
                        "route": "fast_path",
                        "agent": "ui_interaction",
                        "result": {"action": "type_text", "text": content, "press_enter": False},
                        "system_prompt": self.system_prompt,
                    }

            search_match = re.search(r"^(?:search\s+for|search|google)\s+['\"]?(.+?)['\"]?$", user_input.strip(), re.IGNORECASE)
            if search_match:
                query = search_match.group(1).strip()
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "ui_interaction",
                    "result": {"action": "type_text", "text": query, "press_enter": True},
                    "system_prompt": self.system_prompt,
                }

            # Text Deletion & Clearing Intents
            if lower in ("delete text", "clear text", "erase text", "clear all text", "delete write text", "delete written text", "delete input", "clear input", "select all and delete"):
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "ui_interaction",
                    "result": {"action": "clear_text"},
                    "system_prompt": self.system_prompt,
                }
            if lower in ("delete word", "delete last word", "erase word"):
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "ui_interaction",
                    "result": {"action": "delete_word"},
                    "system_prompt": self.system_prompt,
                }
            if lower in ("delete line", "clear line", "erase line"):
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "ui_interaction",
                    "result": {"action": "delete_line"},
                    "system_prompt": self.system_prompt,
                }
            if lower in ("backspace", "delete", "hit backspace", "press backspace"):
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "ui_interaction",
                    "result": {"action": "backspace"},
                    "system_prompt": self.system_prompt,
                }
            if lower in ("undo", "undo typing", "revert"):
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "ui_interaction",
                    "result": {"action": "press_hotkey", "keys": ["command", "z"]},
                    "system_prompt": self.system_prompt,
                }

            # Email and Outbox Intents
            if "outbox" in lower:
                if any(w in lower for w in ("sync", "flush", "send", "retry")):
                    res = self.email_agent.sync_outbox()
                else:
                    res = self.email_agent.get_outbox_status()
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "email",
                    "result": res,
                    "system_prompt": self.system_prompt,
                }

            if any(w in lower for w in ("read email", "check email", "fetch email", "list email", "inbox")):
                res = self.email_agent.fetch_emails()
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "email",
                    "result": res,
                    "system_prompt": self.system_prompt,
                }

            if (lower.startswith("send email") or lower.startswith("email ") or lower.startswith("compose email")) and ("@" in user_input or "to " in lower):
                res = self.email_agent.execute(user_input, user_confirmed=True)
                return {
                    "status": res.get("status", "ok"),
                    "route": "fast_path",
                    "agent": "email",
                    "result": res,
                    "system_prompt": self.system_prompt,
                }

            # 5. Reminder intents

            if "remind" in lower or "reminder" in lower:
                if any(w in lower for w in ("list", "show", "get", "view")):
                    return {
                        "status": "ok",
                        "route": "fast_path",
                        "agent": "reminder",
                        "result": {"action": "list_reminders", "status": "pending"},
                        "system_prompt": self.system_prompt,
                    }
                # Extract reminder text and duration
                time_match = re.search(r"in\s+(\d+)\s+(minute|minutes|min|mins|second|seconds|sec|secs|hour|hours)", lower)
                seconds = 300
                if time_match:
                    num = int(time_match.group(1))
                    unit = time_match.group(2)
                    if "hour" in unit:
                        seconds = num * 3600
                    elif "min" in unit:
                        seconds = num * 60
                    else:
                        seconds = num

                cleaned_title = re.sub(r"^(?:please\s+|can\s+you\s+)?(?:remind\s+me|set\s+(?:a\s+)?reminder)\s+(?:in\s+\d+\s+(?:minutes?|seconds?|hours?|mins?|secs?)\s+(?:to\s+)?)?", "", lower)
                cleaned_title = re.sub(r"^(?:to\s+)?", "", cleaned_title).strip()
                cleaned_title = re.sub(r"\s+in\s+\d+\s+(?:minutes?|seconds?|hours?|mins?|secs?)", "", cleaned_title).strip()
                if cleaned_title.lower() in ("set reminder", "reminder", "set a reminder", "create reminder", "remind me", ""):
                    cleaned_title = "Reminder"
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "reminder",
                    "result": {
                        "action": "create_reminder",
                        "title": cleaned_title.capitalize(),
                        "due_in_seconds": seconds,
                    },
                    "system_prompt": self.system_prompt,
                }

            # 6. Downloads & Navigation
            if "downloads" in lower or "download" in lower:
                return {
                    "status": "ok",
                    "route": "fast_path",
                    "agent": "file",
                    "result": {"action": "list_dir", "path": "~/Downloads"},
                    "system_prompt": self.system_prompt,
                }

            # 7. Local image inspection
            if "image" in lower or "picture" in lower:
                if "inspect" in lower or "metadata" in lower or "details" in lower:
                    return {
                        "status": "ok",
                        "route": "fast_path",
                        "agent": "image",
                        "result": {"action": "inspect_image", "path": "~/Desktop"},
                        "system_prompt": self.system_prompt,
                    }
                if "recent" in lower or "list" in lower:
                    return {
                        "status": "ok",
                        "route": "fast_path",
                        "agent": "image",
                        "result": {"action": "list_recent_images", "directory": "~/Desktop"},
                        "system_prompt": self.system_prompt,
                    }

            # 8. Application Launch or Close (Handles Photos, Safari, Blender, Finder, etc.)
            app_res = self.application_agent.execute(user_input)
            return {
                "status": "ok",
                "route": "fast_path",
                "agent": "application",
                "result": app_res.get("result", {"action": "launch_app", "app": "Finder"}),
                "system_prompt": self.system_prompt,
            }

        # If complex path has actionable task keywords, delegate to supervisor
        if any(w in lower for w in ("open", "create", "find", "search", "write", "type", "edit", "replace", "click", "jump")):
            sup_res = self.supervisor.plan_and_execute(user_input)
            return {
                "status": sup_res.get("status", "ok"),
                "route": "multi_agent_supervisor",
                "agent": "supervisor",
                "result": sup_res,
                "system_prompt": self.system_prompt,
            }

        if use_dictation:
            dict_res = self.ui_agent.type_text(user_input, press_enter=False)
            return {
                "status": "ok",
                "route": "dictation",
                "agent": "ui_interaction",
                "result": {
                    "action": "type_text",
                    "text": user_input,
                    "dictation": True,
                    **dict_res,
                },
                "system_prompt": self.system_prompt,
            }

        return {
            "status": "idle",
            "route": "complex_path",
            "agent": "master",
            "result": {"task": user_input, "reason": "ignoring non-command speech"},
            "system_prompt": self.system_prompt,
        }
