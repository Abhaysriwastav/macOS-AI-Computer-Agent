from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from .application import ApplicationAgent
from .browser import BrowserAgent
from .document import DocumentAgent
from .email import EmailAgent
from .file import FileAgent
from .ui_interaction import UIInteractionAgent


class AgentRegistry:
    """Central registry holding specialized sub-agents for multi-agent delegation."""

    def __init__(
        self,
        file_agent: FileAgent | None = None,
        document_agent: DocumentAgent | None = None,
        ui_agent: UIInteractionAgent | None = None,
        app_agent: ApplicationAgent | None = None,
        browser_agent: BrowserAgent | None = None,
        email_agent: EmailAgent | None = None,
    ) -> None:
        self._agents: dict[str, Any] = {
            "file": file_agent or FileAgent(),
            "document": document_agent or DocumentAgent(),
            "ui": ui_agent or UIInteractionAgent(),
            "ui_interaction": ui_agent or UIInteractionAgent(),
            "application": app_agent or ApplicationAgent(),
            "app": app_agent or ApplicationAgent(),
            "browser": browser_agent or BrowserAgent(),
            "email": email_agent or EmailAgent(),
        }

    def get(self, name: str) -> Any | None:
        return self._agents.get(name.lower().strip())

    def register(self, name: str, agent: Any) -> None:
        self._agents[name.lower().strip()] = agent

    def list_agents(self) -> list[str]:
        return sorted(list(set(self._agents.keys())))


class ExecutionContext:
    """Blackboard context passing state, file paths, and outputs between sequential sub-agents."""

    def __init__(self, initial_state: dict[str, Any] | None = None) -> None:
        self._state: dict[str, Any] = initial_state or {}
        self._step_outputs: list[dict[str, Any]] = []

    def set(self, key: str, value: Any) -> None:
        self._state[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self._state.get(key, default)

    def record_step(self, step_name: str, output: dict[str, Any]) -> None:
        self._step_outputs.append({"step": step_name, "output": output})
        # Automatically promote discovered paths, targets, or text to top-level context
        if isinstance(output, dict):
            if "path" in output and output["path"]:
                self._state["path"] = output["path"]
                self._state["last_file_path"] = output["path"]
            if "filename" in output and output["filename"]:
                self._state["filename"] = output["filename"]
            if "text" in output and output["text"]:
                self._state["last_text"] = output["text"]

    def resolve_arguments(self, args: dict[str, Any]) -> dict[str, Any]:
        """Interpolates variables like ${path}, ${last_file_path} or provides fallback context values."""
        resolved: dict[str, Any] = {}
        for k, v in args.items():
            if isinstance(v, str):
                # Pattern match ${var}
                for match in re.findall(r"\$\{([a-zA-Z0-9_]+)\}", v):
                    val = self._state.get(match, "")
                    v = v.replace(f"${{{match}}}", str(val))
                resolved[k] = v
            elif isinstance(v, list):
                new_list = []
                for item in v:
                    if isinstance(item, str):
                        for match in re.findall(r"\$\{([a-zA-Z0-9_]+)\}", item):
                            val = self._state.get(match, "")
                            item = item.replace(f"${{{match}}}", str(val))
                        new_list.append(item)
                    else:
                        new_list.append(item)
                resolved[k] = new_list
            else:
                resolved[k] = v

        # Implicit inheritance: if 'path' required but not given or empty, inherit from context
        if "path" in args and not args["path"] and "path" in self._state:
            resolved["path"] = self._state["path"]
        if "search_dir" in args and not resolved.get("search_dir"):
            resolved["search_dir"] = self._state.get("search_dir", "~")

        return resolved





    @property
    def state(self) -> dict[str, Any]:
        return dict(self._state)

    @property
    def history(self) -> list[dict[str, Any]]:
        return list(self._step_outputs)


@dataclass
class TaskNode:
    """A discrete execution node within a multi-agent task graph."""
    id: str
    agent_name: str
    action: str
    arguments: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    status: str = "pending"  # pending, running, waiting, retrying, completed, failed
    result: dict[str, Any] | None = None
    dependencies: list[str] = field(default_factory=list)
    max_retries: int = 3
    retry_delay_seconds: float = 0.2
    retries_attempted: int = 0


class TaskGraph:
    """Sequential dependency graph of sub-agent tasks."""

    def __init__(self, nodes: list[TaskNode] | None = None) -> None:
        self.nodes: list[TaskNode] = nodes or []

    def add_node(self, node: TaskNode) -> None:
        self.nodes.append(node)

    def __len__(self) -> int:
        return len(self.nodes)

    def __iter__(self):
        return iter(self.nodes)


class MultiAgentSupervisor:
    """Supervising planner that decomposes compound tasks and orchestrates specialized worker agents."""

    def __init__(self, registry: AgentRegistry | None = None) -> None:
        self.registry = registry or AgentRegistry()

    def plan(self, user_prompt: str) -> TaskGraph:
        """Decomposes a compound user prompt into a structured sequential TaskGraph."""
        prompt = user_prompt.strip()
        lower = prompt.lower()
        graph = TaskGraph()

        # Pattern 1: Find file and open/read/jump page (e.g. "find report.pdf and open it on page 4")
        if ("find " in lower or "search " in lower) and ("open" in lower or "read" in lower or "page" in lower):
            file_match = re.search(r"(?:find|search\s+for)\s+([a-zA-Z0-9_\-\.]+)", lower)
            fname = file_match.group(1) if file_match else "document.pdf"
            graph.add_node(TaskNode(
                id="step_1_find",
                agent_name="file",
                action="find_file",
                arguments={"filename": fname},
                description=f"Locate {fname} on macOS filesystem",
            ))

            page_match = re.search(r"page\s+(\d+)", lower)
            if page_match:
                page_num = int(page_match.group(1))
                graph.add_node(TaskNode(
                    id="step_2_jump_page",
                    agent_name="document",
                    action="jump_to_page",
                    arguments={"page_num": page_num, "path": "${path}"},
                    description=f"Open document and jump to page {page_num}",
                    dependencies=["step_1_find"],
                ))
            else:
                graph.add_node(TaskNode(
                    id="step_2_open_doc",
                    agent_name="document",
                    action="open_document",
                    arguments={"path": "${path}"},
                    description=f"Open document in native viewer",
                    dependencies=["step_1_find"],
                ))
            return graph

        # Pattern 2: Create file, write/type text, and save/open
        if ("create " in lower or "write " in lower) and ("file" in lower or "notes" in lower or ".txt" in lower or ".md" in lower):
            path_match = re.search(r"(?:file|named|to)\s+([a-zA-Z0-9_\-\.\/]+(?:\.txt|\.md|\.py|\.csv)?)", lower)
            target_path = path_match.group(1) if path_match else "~/Desktop/notes.txt"
            if not target_path.startswith("~") and not target_path.startswith("/"):
                target_path = f"~/Desktop/{target_path}"

            text_match = re.search(r"(?:with|content|text|type)\s+['\"]?([^'\"]+)['\"]?", prompt, re.IGNORECASE)
            text_content = text_match.group(1) if text_match else "Hello from Antigravity Agent"

            graph.add_node(TaskNode(
                id="step_1_create_file",
                agent_name="file",
                action="create_file",
                arguments={"path": target_path, "content": text_content},
                description=f"Create file {target_path}",
            ))

            if "open" in lower:
                graph.add_node(TaskNode(
                    id="step_2_open_doc",
                    agent_name="document",
                    action="open_document",
                    arguments={"path": "${path}"},
                    description="Open created document in Preview/TextEdit",
                    dependencies=["step_1_create_file"],
                ))
            return graph

        # Pattern 3: Document inline edit & save (e.g. "replace foo with bar in draft.txt and save")
        if "replace" in lower or "edit" in lower:
            rep_match = re.search(r"replace\s+['\"]?([^'\"]+?)['\"]?\s+with\s+['\"]?([^'\"]+?)['\"]?\s+in\s+([a-zA-Z0-9_\-\.\/]+)", prompt, re.IGNORECASE)
            if rep_match:
                old_t, new_t, doc_p = rep_match.groups()
                graph.add_node(TaskNode(
                    id="step_1_edit_doc",
                    agent_name="document",
                    action="edit_document",
                    arguments={"path": doc_p, "old_text": old_t, "new_text": new_t},
                    description=f"Replace '{old_t}' with '{new_t}' in {doc_p}",
                ))
                return graph

        # Pattern 4: Click button / UI interaction followed by hotkey (e.g. "click Save and press enter")
        if "click " in lower:
            elem_match = re.search(r"click\s+(?:on\s+)?(?:the\s+)?(?:button\s+)?([a-zA-Z0-9_\s]+?)(?:\s+and\s+|$)", prompt, re.IGNORECASE)
            elem_text = elem_match.group(1).strip() if elem_match else "OK"
            graph.add_node(TaskNode(
                id="step_1_click_ui",
                agent_name="ui",
                action="click_element",
                arguments={"text": elem_text},
                description=f"Click UI element '{elem_text}'",
            ))
            return graph

        # Pattern 5: Find file and email it (e.g. "find report.pdf and email it to boss@company.com with subject Q4 Report")
        if ("find " in lower or "search " in lower) and ("email" in lower or "mail" in lower or "send it to" in lower):
            file_match = re.search(r"(?:find|search\s+for)\s+([a-zA-Z0-9_\-\.]+)", lower)
            fname = file_match.group(1) if file_match else "report.pdf"
            graph.add_node(TaskNode(
                id="step_1_find",
                agent_name="file",
                action="find_file",
                arguments={"filename": fname, "search_dir": "${search_dir}"},
                description=f"Locate {fname} on macOS filesystem",
            ))


            email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", prompt)
            recipient = email_match.group(0) if email_match else "user@localhost"

            subj_match = re.search(r"subject\s+['\"]?(.+?)(?:\s+saying|\s+with\s+body|\s+body|\s+message|\s*$|['\"])", prompt, re.IGNORECASE)
            subject = subj_match.group(1).strip() if subj_match else f"File: {fname}"

            body_match = re.search(r"(?:saying|with\s+body|body|message)\s+['\"]?(.+?)['\"]?$", prompt, re.IGNORECASE)
            body = body_match.group(1).strip() if body_match else "Please find the requested file attached."

            graph.add_node(TaskNode(
                id="step_2_email",
                agent_name="email",
                action="send_email",
                arguments={
                    "to": recipient,
                    "subject": subject,
                    "body": body,
                    "attachments": ["${path}"],
                },
                description=f"Send email to {recipient} with attachment",
                dependencies=["step_1_find"],
            ))
            return graph

        # Pattern 6: Direct email sending (e.g. "send email to client@example.com with subject Invoice")
        if any(w in lower for w in ("send email", "email ", "compose email", "mail to")) and ("@" in prompt or "to " in lower):
            email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", prompt)
            recipient = email_match.group(0) if email_match else "user@localhost"

            subj_match = re.search(r"subject\s+['\"]?(.+?)(?:\s+saying|\s+with\s+body|\s+body|\s+message|\s*$|['\"])", prompt, re.IGNORECASE)
            subject = subj_match.group(1).strip() if subj_match else "New Message"

            body_match = re.search(r"(?:saying|with\s+body|body|message)\s+['\"]?(.+?)['\"]?$", prompt, re.IGNORECASE)
            body = body_match.group(1).strip() if body_match else prompt

            graph.add_node(TaskNode(
                id="step_1_email",
                agent_name="email",
                action="send_email",
                arguments={
                    "to": recipient,
                    "subject": subject,
                    "body": body,
                },
                description=f"Send email to {recipient}",
            ))
            return graph


        # Fallback default: single task node mapped to best matching agent
        graph.add_node(TaskNode(
            id="step_1_default",
            agent_name="application",
            action="execute",
            arguments={"task": prompt},
            description=f"Execute task: {prompt}",
        ))
        return graph

    def execute(self, graph: TaskGraph, initial_context: dict[str, Any] | None = None) -> dict[str, Any]:
        """Executes a TaskGraph sequentially with ExecutionContext state hand-off."""
        context = ExecutionContext(initial_context)
        step_results: list[dict[str, Any]] = []
        overall_status = "ok"

        for node in graph:
            node.status = "running"
            agent = self.registry.get(node.agent_name)
            if not agent:
                node.status = "failed"
                node.result = {"error": f"Agent {node.agent_name!r} not found"}
                overall_status = "error"
                step_results.append({"id": node.id, "agent": node.agent_name, "status": "failed", "error": f"Unknown agent: {node.agent_name}"})
                break

            # Resolve arguments using context
            resolved_args = context.resolve_arguments(node.arguments)

            # Self-healing retry loop with dynamic waiting states and adaptive backoff
            res: dict[str, Any] = {}
            success = False
            last_error = ""

            for attempt in range(max(1, node.max_retries)):
                node.retries_attempted = attempt
                if attempt > 0:
                    node.status = "retrying"
                    backoff = node.retry_delay_seconds * (1.5 ** (attempt - 1))
                    time.sleep(backoff)

                try:
                    if hasattr(agent, node.action):
                        method = getattr(agent, node.action)
                        res = method(**resolved_args)
                    elif hasattr(agent, "execute"):
                        res = agent.execute(node.description or node.action, **resolved_args)
                    else:
                        res = {"status": "error", "error": f"No executable method {node.action} on {node.agent_name}"}

                    if res.get("status") in ("ok", None):
                        success = True
                        break
                    else:
                        last_error = str(res.get("error") or res.get("reason") or "Step execution failed")
                except Exception as exc:
                    last_error = str(exc)
                    res = {"status": "error", "error": last_error}

            node.result = res
            if success:
                node.status = "completed"
                if node.retries_attempted > 0:
                    res["self_healed"] = True
                    res["retries_attempted"] = node.retries_attempted
            else:
                node.status = "failed"
                overall_status = "failed"

            context.record_step(node.id, res)
            step_record: dict[str, Any] = {
                "id": node.id,
                "agent": node.agent_name,
                "action": node.action,
                "status": node.status,
                "result": res,
                "retries": node.retries_attempted,
            }
            if node.retries_attempted > 0 and success:
                step_record["self_healed"] = True
            if not success:
                step_record["error"] = last_error
            step_results.append(step_record)

            if not success:
                break

        return {
            "status": overall_status,
            "route": "multi_agent_supervisor",
            "total_steps": len(graph),
            "completed_steps": len(step_results),
            "steps": step_results,
            "final_context": context.state,
        }

    def plan_and_execute(self, user_prompt: str, initial_context: dict[str, Any] | None = None) -> dict[str, Any]:
        """Convenience method to plan and execute a multi-agent compound task in one call."""
        graph = self.plan(user_prompt)
        return self.execute(graph, initial_context=initial_context)
