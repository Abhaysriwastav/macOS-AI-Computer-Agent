from __future__ import annotations

from typing import Any

from computer_agent.safety.permission_manager import PermissionManager

from .os_adapter import OSAdapter
from .pacing import NaturalPacer


class ActionExecutor:
    """Secure action executor for filesystem, browsing, email, app lifecycle, settings, UI clicks, reminders, and media."""

    def __init__(
        self,
        adapter: OSAdapter | None = None,
        permission_manager: PermissionManager | None = None,
        pacer: NaturalPacer | None = None,
    ) -> None:
        self.adapter = adapter or OSAdapter()
        self.permission_manager = permission_manager or PermissionManager()
        self.pacer = pacer or NaturalPacer()

    def execute(self, action: str, arguments: dict[str, Any] | None = None, *, user_confirmed: bool = False) -> dict[str, Any]:
        args = arguments or {}

        # 1. Natural Organic Micro-Delay
        self.pacer.micro_delay()

        # 2. Risk evaluation matrix
        risk = {
            "launch_app": "medium",
            "close_app": "medium",
            "open_setting_pane": "low",
            "click_element_by_text": "low",
            "open_menu_item": "low",
            "install_application": "critical",
            "capture_screenshot": "low",
            "create_reminder": "low",
            "list_reminders": "low",
            "cancel_reminder": "low",
            "open_image": "low",
            "reveal_image": "low",
            "inspect_image": "low",
            "list_recent_images": "low",
            "read_file": "low",
            "write_file": "high",
            "list_dir": "low",
            "browser_get_state": "low",
            "browser_search": "low",
            "browser_navigate": "medium",
            "email_list_recent": "low",
            "email_send": "high",
            "document_extract": "low",
            "document_summarize": "low",
            "keyboard_shortcut": "low",
            "type_text": "low",
            "clear_text": "low",
            "delete_word": "low",
            "delete_line": "low",
            "backspace": "low",
        }.get(action, "medium")

        permission = self.permission_manager.evaluate(action, risk, user_confirmed=user_confirmed)
        if permission["decision"] == "DENY":
            return {"status": "denied", "action": action, "reason": permission["reason"]}
        if permission["decision"] == "CONFIRM":
            return {"status": "confirm_required", "action": action, "reason": permission["reason"]}

        # 3. Action Dispatching
        if action == "launch_app":
            return self.adapter.launch_app(**args)
        if action == "close_app":
            return self.adapter.close_app(**args)
        if action == "open_setting_pane":
            pane = args.get("pane") or args.get("name") or args.get("setting") or "general"
            return self.adapter.open_setting_pane(pane=pane)
        if action == "click_element_by_text":
            text = args.get("text") or args.get("target") or args.get("name") or ""
            role = args.get("role")
            app = args.get("app")
            return self.adapter.click_element_by_text(text=text, role=role, app=app)
        if action == "open_menu_item":
            menu_name = args.get("menu") or args.get("menu_name") or args.get("name") or "File"
            item_name = args.get("item") or args.get("item_name")
            app = args.get("app")
            return self.adapter.open_menu_item(menu_name=menu_name, item_name=item_name, app=app)
        if action == "type_text":
            text = args.get("text") or ""
            press_enter = bool(args.get("press_enter", False))
            target = args.get("target")
            return self.adapter.type_text(text=text, press_enter=press_enter, target=target)
        if action in ("clear_text", "delete_text", "erase_text"):
            return self.adapter.clear_text()
        if action == "delete_word":
            return self.adapter.delete_word()
        if action == "delete_line":
            return self.adapter.delete_line()
        if action == "backspace":
            return self.adapter.backspace(count=int(args.get("count", 1)))



        if action == "install_application":
            install_args = dict(args)
            source_path = install_args.pop("source_path", None) or install_args.pop("path", None) or install_args.pop("source", "")
            target_dir = install_args.pop("target_dir", "/Applications")
            return self.adapter.install_application(source_path=source_path, target_dir=target_dir, **install_args)

        if action == "capture_screenshot":
            return self.adapter.capture_screenshot(**args)
        if action == "create_reminder":
            return self.adapter.create_reminder(
                title=args.get("title", "Reminder"),
                due_at=args.get("due_at"),
                due_in_seconds=args.get("due_in_seconds"),
                notes=args.get("notes"),
            )
        if action == "list_reminders":
            return self.adapter.list_reminders(status=args.get("status", "pending"))

        if action == "cancel_reminder":
            return self.adapter.cancel_reminder(reminder_id=int(args.get("reminder_id", 0)))
        if action == "open_image":
            return self.adapter.open_image(path=args.get("path", ""), app=args.get("app", "Preview"))
        if action == "reveal_image":
            return self.adapter.reveal_image(path=args.get("path", ""))
        if action == "inspect_image":
            return self.adapter.inspect_image(path=args.get("path", ""))
        if action == "list_recent_images":
            return {"status": "ok", "images": self.adapter.list_recent_images(directory=args.get("directory", "~/Desktop"), limit=int(args.get("limit", 10)))}
        if action == "read_file":
            path = args.get("path", "")
            content = self.adapter.read_file(path)
            return {"status": "ok", "path": path, "content": content}
        if action == "write_file":
            path = args.get("path", "")
            content = args.get("content", "")
            result = self.adapter.write_file(path, content)
            return {"status": "ok", **result}
        if action == "list_dir":
            path = args.get("path", "")
            return {"status": "ok", "path": path, "items": self.adapter.list_dir(path)}
        if action == "browser_get_state":
            return self.adapter.browser_get_state(**args)
        if action == "browser_search":
            return self.adapter.browser_search(args.get("query", ""), site=args.get("site"))
        if action == "browser_navigate":
            return self.adapter.browser_navigate(args.get("url", ""))
        if action == "email_list_recent":
            return {"status": "ok", "count": len(self.adapter.email_list_recent(limit=int(args.get("limit", 5)))), "emails": self.adapter.email_list_recent(limit=int(args.get("limit", 5)))}
        if action == "email_send":
            return self.adapter.email_send(**args)
        if action == "document_extract":
            return self.adapter.document_extract(args.get("path", ""))
        if action == "document_summarize":
            return self.adapter.document_summarize(args.get("path", ""), max_sentences=int(args.get("max_sentences", 3)))
        if action == "keyboard_shortcut":
            return {"status": "ok", "action": "keyboard_shortcut", "keys": args.get("keys", [])}

        raise ValueError(f"Unsupported action: {action}")
