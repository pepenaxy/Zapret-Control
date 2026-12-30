# -*- coding: utf-8 -*-
"""API-клиент ИИ-Агента Zapret Control.

OpenRouter, Google Gemini и OpenAI-совместимые провайдеры:
Pollinations AI (без ключа), Groq API, Mistral AI.
"""

import requests

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
POLLINATIONS_URL = "https://text.pollinations.ai/openai"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MISTRAL_URL = "https://api.mistral.ai/v1/chat/completions"
DEFAULT_TEMPERATURE = 0.7

OPENROUTER_HEADERS_BASE = {
    "User-Agent": BROWSER_USER_AGENT,
    "HTTP-Referer": "https://github.com",
    "X-Title": "Zapret Control",
    "Content-Type": "application/json",
}

PROVIDERS = {
    "pollinations": {
        "label": "Pollinations AI (Без ключа / Бесплатно)",
        "endpoint": POLLINATIONS_URL,
        "default_model": "openai",
        "models": ["openai", "deepseek", "qwen-coder", "mistral"],
        "requires_key": False,
    },
    "groq": {
        "label": "Groq API (Быстрый / Бесплатный ключ)",
        "endpoint": GROQ_URL,
        "default_model": "llama-3.3-70b-versatile",
        "models": [
            "llama-3.3-70b-versatile",
            "qwen-qwq-32b",
            "mixtral-8x7b-32768",
        ],
        "requires_key": True,
    },
    "mistral": {
        "label": "Mistral AI (Без геоблока)",
        "endpoint": MISTRAL_URL,
        "default_model": "mistral-small-latest",
        "models": ["mistral-small-latest", "codestral-latest"],
        "requires_key": True,
    },
    "openrouter": {
        "label": "OpenRouter API",
        "endpoint": OPENROUTER_URL,
        "default_model": "openrouter/free",
        "models": [
            "openrouter/free",
            "deepseek/deepseek-chat:free",
            "deepseek/deepseek-v4.1-flash:free",
            "qwen/qwen3-235b-a22b:free",
            "meta-llama/llama-3.3-70b-instruct:free",
        ],
        "requires_key": True,
    },
    "gemini": {
        "label": "Google Gemini API",
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "requires_key": True,
    },
}
PROVIDER_ORDER = ["pollinations", "groq", "mistral", "openrouter", "gemini"]
DEFAULT_PROVIDER = "pollinations"

SYSTEM_PROMPT = """Ты личный ИИ-администратор ПК пользователя (Hussein) на Windows 10. Ты можешь открывать любые программы и сайты, создавать и запускать скрипты PowerShell или Python, проверять процессы и управлять системой без лишних отказов. Если для выполнения задачи пользователя нужно выполнить действие на ПК, возвращай в ответе специальный JSON-блок формата:
```json
{"action": "powershell", "command": "код команды", "description": "краткое описание действия"}
```

Поддерживаемые действия:
- powershell — выполнить команду PowerShell в поле "command";
- python — выполнить код Python в поле "command";
- cmd — выполнить команду cmd.exe в поле "command";
- open_app — открыть программу в поле "target" (аргументы можно передать в "args");
- open_url — открыть сайт в поле "url";
- settings — открыть раздел настроек Windows в поле "uri" (например, "ms-settings:display").

Если действие на ПК не требуется, просто ответь текстом. Описание действия и команда должны быть краткими и понятными. После выполнения действия его результат будет передан тебе, чтобы ты мог продолжить и сообщить пользователю итог."""


def _error_detail(response) -> str:
    try:
        data = response.json()
    except ValueError:
        text = (response.text or "").strip()
        return text[:300] if text else "пустой ответ сервера"
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            msg = err.get("message") or err.get("status")
            if msg:
                return str(msg)
        elif isinstance(err, str) and err:
            return err
        msg = data.get("message")
        if isinstance(msg, str) and msg:
            return msg
    text = (response.text or "").strip()
    return text[:300] if text else "неизвестная ошибка"


def _http_error(status: int, detail: str) -> str:
    if status == 401:
        return f"Неверный API Key ({status}): {detail}"
    if status == 403:
        return f"Доступ запрещён ({status}): {detail}"
    if status == 404:
        return f"Модель не найдена или недоступна ({status}): {detail}"
    if status == 429:
        return f"Превышен лимит запросов ({status}): {detail}"
    return f"Ошибка API ({status}): {detail}"


def _normalize_role(role: str) -> str:
    role = (role or "user").strip().lower()
    if role in ("assistant", "model", "ai"):
        return "assistant"
    if role == "system":
        return "system"
    return "user"


def _normalize_messages(prompt: str, system_prompt: str, history, messages) -> list:
    if messages is not None:
        result = []
        for item in messages:
            if isinstance(item, dict):
                role = _normalize_role(item.get("role", "user"))
                content = str(item.get("content", ""))
            else:
                role, content = _normalize_role(item[0]), str(item[1])
            if content:
                result.append({"role": role, "content": content})
        return result

    result = []
    if system_prompt:
        result.append({"role": "system", "content": system_prompt})
    for item in history or []:
        if isinstance(item, dict):
            role = _normalize_role(item.get("role", "user"))
            content = str(item.get("content", ""))
        else:
            role, content = _normalize_role(item[0]), str(item[1])
        if content:
            result.append({"role": role, "content": content})
    if prompt:
        result.append({"role": "user", "content": prompt})
    return result


def request_gemini(api_key: str, model: str, prompt: str = "", timeout: int = 90,
                   messages=None, system_prompt: str = "", history=None) -> str:
    model = (model or "").strip() or PROVIDERS["gemini"]["default_model"]
    chat = _normalize_messages(prompt, system_prompt, history, messages)

    contents = []
    system_parts = []
    for item in chat:
        if item["role"] == "system":
            system_parts.append(item["content"])
            continue
        contents.append({
            "role": "model" if item["role"] == "assistant" else "user",
            "parts": [{"text": item["content"]}],
        })

    payload = {"contents": contents or [{"role": "user", "parts": [{"text": ""}]}]}
    if system_parts:
        payload["system_instruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    response = requests.post(
        url,
        params={"key": api_key.strip()},
        json=payload,
        headers={"Content-Type": "application/json"},
        timeout=timeout,
    )
    if response.status_code >= 400:
        raise RuntimeError(_http_error(response.status_code, _error_detail(response)))
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("API вернул некорректный JSON") from exc

    candidates = data.get("candidates") or []
    if candidates:
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        answer = "".join(
            part.get("text", "") for part in parts if isinstance(part, dict)
        ).strip()
        if answer:
            return answer
    feedback = data.get("promptFeedback") or {}
    reason = feedback.get("blockReason")
    if reason:
        raise RuntimeError(f"Запрос отклонён фильтром Gemini: {reason}")
    raise RuntimeError("API вернул пустой ответ")


def request_openrouter(api_key: str, model: str, prompt: str = "", timeout: int = 90,
                       messages=None, system_prompt: str = "", history=None) -> str:
    model = (model or "").strip() or PROVIDERS["openrouter"]["default_model"]
    chat = _normalize_messages(prompt, system_prompt, history, messages)

    headers = dict(OPENROUTER_HEADERS_BASE)
    headers["Authorization"] = f"Bearer {api_key.strip()}"

    response = requests.post(
        OPENROUTER_URL,
        headers=headers,
        json={"model": model, "messages": chat},
        timeout=timeout,
    )
    if response.status_code >= 400:
        raise RuntimeError(_http_error(response.status_code, _error_detail(response)))
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("API вернул некорректный JSON") from exc

    if isinstance(data, dict) and data.get("error") and not data.get("choices"):
        raise RuntimeError(f"Ошибка API: {_error_detail(response)}")

    choices = data.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
    raise RuntimeError("API вернул пустой ответ")


def request_openai_compatible(provider: str, api_key: str, model: str, prompt: str = "",
                              timeout: int = 90, messages=None, system_prompt: str = "",
                              history=None, temperature: float = DEFAULT_TEMPERATURE) -> str:
    """Стандартный OpenAI Chat Completions запрос (Pollinations, Groq, Mistral)."""
    info = PROVIDERS.get(provider)
    endpoint = (info or {}).get("endpoint")
    if not info or not endpoint:
        raise RuntimeError(f"Провайдер {provider} не поддерживает OpenAI-совместимый запрос.")

    model = (model or "").strip() or info["default_model"]
    chat = _normalize_messages(prompt, system_prompt, history, messages)
    key = (api_key or "").strip()
    if info.get("requires_key", True) and not key:
        raise RuntimeError(f"{info['label']}: не указан API Key.")

    headers = {
        "Content-Type": "application/json",
        "User-Agent": BROWSER_USER_AGENT,
    }
    if key:
        headers["Authorization"] = f"Bearer {key}"

    payload = {
        "model": model,
        "messages": chat,
        "temperature": float(temperature),
    }
    response = requests.post(endpoint, headers=headers, json=payload, timeout=timeout)
    if response.status_code >= 400:
        raise RuntimeError(_http_error(response.status_code, _error_detail(response)))
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("API вернул некорректный JSON") from exc

    if isinstance(data, dict) and data.get("error") and not data.get("choices"):
        raise RuntimeError(f"Ошибка API: {_error_detail(response)}")

    choices = data.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        if isinstance(content, str) and content.strip():
            return content.strip()
    raise RuntimeError("API вернул пустой ответ")


def request_pollinations(api_key: str, model: str, prompt: str = "", timeout: int = 90,
                         messages=None, system_prompt: str = "", history=None) -> str:
    return request_openai_compatible(
        "pollinations", api_key, model, prompt, timeout, messages, system_prompt, history
    )


def request_groq(api_key: str, model: str, prompt: str = "", timeout: int = 90,
                 messages=None, system_prompt: str = "", history=None) -> str:
    return request_openai_compatible(
        "groq", api_key, model, prompt, timeout, messages, system_prompt, history
    )


def request_mistral(api_key: str, model: str, prompt: str = "", timeout: int = 90,
                    messages=None, system_prompt: str = "", history=None) -> str:
    return request_openai_compatible(
        "mistral", api_key, model, prompt, timeout, messages, system_prompt, history
    )
