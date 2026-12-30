# -*- coding: utf-8 -*-
"""Разбор и выполнение действий ИИ-Агента на локальном ПК (Windows 10).

Агент возвращает JSON-блоки вида
    {"action": "powershell", "command": "...", "description": "..."}
которые разбираются здесь и выполняются в скрытом режиме без консольных окон.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import webbrowser

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
MAX_OUTPUT_CHARS = 6000
DEFAULT_TIMEOUT = 90


def _startupinfo():
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info


# --------------------------------------------------------------------------- #
#  Разбор ответа модели
# --------------------------------------------------------------------------- #

def extract_actions(text: str):
    """Найти все JSON-объекты с полем action. Вернуть (actions, spans)."""
    if not text:
        return [], []
    actions = []
    spans = []
    seen = set()
    decoder = json.JSONDecoder()
    index = 0
    length = len(text)
    while index < length:
        start = text.find("{", index)
        if start < 0:
            break
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            index = start + 1
            continue
        if isinstance(obj, dict) and isinstance(obj.get("action"), str) and obj["action"].strip():
            key = json.dumps(obj, ensure_ascii=False, sort_keys=True)
            if key not in seen:
                seen.add(key)
                actions.append(obj)
                spans.append((start, end))
            index = end
        else:
            index = start + 1
    return actions, spans


def clean_text_without_actions(text: str, spans) -> str:
    """Убрать JSON-блоки действий и пустые ```-обёртки из текста для чата."""
    if not text:
        return ""
    if not spans:
        return text.strip()
    parts = []
    pos = 0
    for start, end in spans:
        parts.append(text[pos:start])
        pos = end
    parts.append(text[pos:])
    cleaned = "".join(parts)
    cleaned = re.sub(r"```(?:json)?\s*```", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"```[a-zA-Z0-9_-]*\s*", "", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def action_preview(action: dict) -> str:
    action_type = str(action.get("action") or "").strip().lower() or "action"
    description = str(action.get("description") or "").strip()
    detail = (
        action.get("command")
        or action.get("url")
        or action.get("target")
        or action.get("uri")
        or action.get("page")
        or ""
    )
    detail = str(detail).strip()
    if len(detail) > 400:
        detail = detail[:397] + "…"
    head = f"{description} · {action_type}" if description else action_type
    return f"{head}\n{detail}" if detail else head


def format_results_summary(results: list) -> str:
    lines = []
    for index, result in enumerate(results, 1):
        status = "OK" if result.get("ok") else "ОШИБКА"
        lines.append(
            f"{index}. {result.get('description') or result.get('action')} "
            f"[{result.get('action')}] — {status}\n{result.get('output', '')}"
        )
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
#  Выполнение действий
# --------------------------------------------------------------------------- #

def _decode(data: bytes) -> str:
    if not data:
        return ""
    for encoding in ("utf-8-sig", "utf-8", "cp866", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _truncate(text: str) -> str:
    text = (text or "").strip()
    if len(text) > MAX_OUTPUT_CHARS:
        return text[:MAX_OUTPUT_CHARS] + "\n… (вывод обрезан)"
    return text


def _format_run_result(completed) -> tuple:
    stdout = _decode(completed.stdout) if completed.stdout else ""
    stderr = _decode(completed.stderr) if completed.stderr else ""
    parts = []
    if stdout.strip():
        parts.append(stdout.strip())
    if stderr.strip():
        parts.append(stderr.strip())
    if not parts:
        parts.append(f"Команда выполнена (код возврата {completed.returncode}).")
    return completed.returncode == 0, _truncate("\n".join(parts))


def _python_executable() -> str:
    exe = sys.executable or ""
    base = os.path.basename(exe).lower()
    if base == "pythonw.exe":
        candidate = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.isfile(candidate):
            return candidate
    if "zapretcontrol" in base or not exe:
        exe = shutil.which("python") or shutil.which("python3") or exe or "python"
    return exe


def _parse_timeout(action: dict) -> int:
    try:
        value = int(action.get("timeout", DEFAULT_TIMEOUT))
    except (TypeError, ValueError):
        value = DEFAULT_TIMEOUT
    return max(5, min(value, 300))


def execute_action(action: dict) -> dict:
    """Выполнить одно действие агента. Возвращает {action, description, ok, output}."""
    action_type = str(action.get("action") or "").strip().lower()
    description = str(action.get("description") or action_type or "Действие").strip()
    timeout = _parse_timeout(action)
    home = os.path.expanduser("~")
    ok = False
    output = ""

    try:
        if action_type in ("powershell", "ps", "pwsh"):
            command = str(
                action.get("command") or action.get("code") or action.get("script") or ""
            ).strip()
            if not command:
                output = "Не указана команда PowerShell."
            else:
                completed = subprocess.run(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-WindowStyle",
                        "Hidden",
                        "-Command",
                        command,
                    ],
                    capture_output=True,
                    timeout=timeout,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    startupinfo=_startupinfo(),
                    cwd=home,
                )
                ok, output = _format_run_result(completed)

        elif action_type in ("python", "py"):
            code = str(
                action.get("command") or action.get("code") or action.get("script") or ""
            ).strip()
            if not code:
                output = "Не указан код Python."
            else:
                exe = _python_executable()
                completed = subprocess.run(
                    [exe, "-c", code],
                    capture_output=True,
                    timeout=timeout,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    startupinfo=_startupinfo(),
                    cwd=home,
                )
                ok, output = _format_run_result(completed)

        elif action_type in ("cmd", "command"):
            command = str(action.get("command") or action.get("code") or "").strip()
            if not command:
                output = "Не указана команда cmd."
            else:
                completed = subprocess.run(
                    ["cmd.exe", "/c", command],
                    capture_output=True,
                    timeout=timeout,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    startupinfo=_startupinfo(),
                    cwd=home,
                )
                ok, output = _format_run_result(completed)

        elif action_type in ("open_url", "url", "open_site"):
            url = str(
                action.get("url") or action.get("target") or action.get("command") or ""
            ).strip()
            if not url:
                output = "Не указан URL."
            else:
                if "://" not in url and not url.startswith(("mailto:", "tel:")):
                    url = "https://" + url
                ok = bool(webbrowser.open(url))
                output = f"Открыт адрес: {url}" if ok else f"Не удалось открыть адрес: {url}"

        elif action_type in ("open_app", "app", "run_program", "start"):
            target = str(
                action.get("target") or action.get("app") or action.get("command") or ""
            ).strip()
            args = action.get("args")
            if not target:
                output = "Не указана программа для запуска."
            else:
                if args:
                    if isinstance(args, str):
                        args = shlex.split(args, posix=False)
                    else:
                        args = [str(a) for a in args]
                    subprocess.Popen(
                        [target] + args,
                        cwd=home,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        startupinfo=_startupinfo(),
                    )
                else:
                    os.startfile(target)
                ok = True
                output = f"Запущено: {target}"

        elif action_type in ("settings", "open_settings", "windows_settings"):
            uri = str(
                action.get("uri") or action.get("page") or action.get("target")
                or action.get("command") or ""
            ).strip()
            if not uri:
                output = "Не указан раздел настроек Windows."
            else:
                if not uri.startswith("ms-settings:"):
                    uri = "ms-settings:" + uri.lstrip(":/")
                os.startfile(uri)
                ok = True
                output = f"Открыты настройки Windows: {uri}"

        else:
            output = f"Неизвестное действие: {action_type or 'пусто'}"

    except subprocess.TimeoutExpired:
        ok = False
        output = f"Действие превысило таймаут {timeout} с и было остановлено."
    except Exception as exc:  # noqa: BLE001 — ошибка показывается пользователю в чате
        ok = False
        output = f"Ошибка выполнения: {exc}"

    return {
        "action": action_type,
        "description": description,
        "ok": ok,
        "output": _truncate(output),
    }
