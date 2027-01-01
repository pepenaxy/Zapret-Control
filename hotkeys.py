# -*- coding: utf-8 -*-
"""Глобальные горячие клавиши Windows через WinAPI RegisterHotKey.

Комбинации задаются пользователем в config.json:
  * hotkey_toggle  — включить/выключить службу zapret (по умолчанию Ctrl+Alt+Z);
  * hotkey_restart — принудительно перезапустить текущий профиль (по умолчанию Ctrl+Alt+X).

Формат строк — «Ctrl+Alt+Z», «Ctrl+Shift+F9», «Alt+X», «F10»:
модификаторы Ctrl / Alt / Shift / Win; клавиши A–Z, 0–9, F1–F12, Insert,
Delete, Home, End, PageUp, PageDown, Pause, Space. Одиночные буквы и цифры
без модификатора запрещены, чтобы не блокировать ввод текста в системе;
одиночные функциональные клавиши F1–F12 и Pause разрешены.

Без сторонних зависимостей: только ctypes + Qt native event filter.
"""

import ctypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

import config

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

HOTKEY_TOGGLE_ID = 0x5A01
HOTKEY_RESTART_ID = 0x5A02

VK_Z = 0x5A
VK_X = 0x58

DEFAULT_TOGGLE_SEQUENCE = getattr(config, "DEFAULT_HOTKEY_TOGGLE", "Ctrl+Alt+Z")
DEFAULT_RESTART_SEQUENCE = getattr(config, "DEFAULT_HOTKEY_RESTART", "Ctrl+Alt+X")

# Совместимость со старыми именами.
HOTKEY_SPECS = (
    (HOTKEY_TOGGLE_ID, VK_Z, DEFAULT_TOGGLE_SEQUENCE, "включить/выключить службу"),
    (HOTKEY_RESTART_ID, VK_X, DEFAULT_RESTART_SEQUENCE, "перезапустить текущий профиль"),
)

_MODIFIER_TOKENS = {
    "CTRL": MOD_CONTROL,
    "CONTROL": MOD_CONTROL,
    "ALT": MOD_ALT,
    "SHIFT": MOD_SHIFT,
    "WIN": MOD_WIN,
    "WINDOWS": MOD_WIN,
    "META": MOD_WIN,
}

_MODIFIER_ORDER = (
    (MOD_CONTROL, "Ctrl"),
    (MOD_ALT, "Alt"),
    (MOD_SHIFT, "Shift"),
    (MOD_WIN, "Win"),
)

_VK_NAMES = {
    "SPACE": 0x20,
    "PAUSE": 0x13,
    "INSERT": 0x2D,
    "INS": 0x2D,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PGUP": 0x21,
    "PAGE_UP": 0x21,
    "PAGEDOWN": 0x22,
    "PGDN": 0x22,
    "PAGE_DOWN": 0x22,
}
for _i in range(1, 13):
    _VK_NAMES["F%d" % _i] = 0x6F + _i
for _c in range(ord("A"), ord("Z") + 1):
    _VK_NAMES[chr(_c)] = _c
for _d in range(10):
    _VK_NAMES[str(_d)] = 0x30 + _d

# Одиночные (без модификаторов) разрешены только для F1–F12 и Pause.
_STANDALONE_VK = {0x6F + _i for _i in range(1, 13)} | {0x13}

_KEY_LABELS = {
    0x20: "Space",
    0x13: "Pause",
    0x2D: "Insert",
    0x2E: "Delete",
    0x24: "Home",
    0x23: "End",
    0x21: "PageUp",
    0x22: "PageDown",
}
for _i in range(1, 13):
    _KEY_LABELS[0x6F + _i] = "F%d" % _i
for _c in range(ord("A"), ord("Z") + 1):
    _KEY_LABELS[_c] = chr(_c)
for _d in range(10):
    _KEY_LABELS[0x30 + _d] = str(_d)

SINGLE_KEY_ERROR = (
    "Одиночные буквы и цифры без модификатора запрещены — "
    "добавьте Ctrl, Alt, Shift или Win"
)


class HotkeyError(ValueError):
    """Некорректная комбинация клавиш."""


def parse_hotkey(text):
    """Разобрать строку комбинации в (modifiers, vk_code) для RegisterHotKey.

    Бросает HotkeyError с понятным сообщением при ошибке.
    """
    raw = " ".join(str(text or "").replace("＋", "+").split())
    if not raw:
        raise HotkeyError("Комбинация не задана")
    tokens = [token.strip() for token in raw.split("+")]
    if any(not token for token in tokens):
        raise HotkeyError(f"Некорректная комбинация: {raw}")

    modifiers = 0
    key_vk = None
    for token in tokens:
        up = token.upper()
        if up in _MODIFIER_TOKENS:
            if key_vk is not None:
                raise HotkeyError(f"Модификатор должен стоять до клавиши: {raw}")
            modifiers |= _MODIFIER_TOKENS[up]
            continue
        if key_vk is not None:
            raise HotkeyError(f"В комбинации должна быть одна основная клавиша: {raw}")
        if up not in _VK_NAMES:
            raise HotkeyError(f"Неизвестная клавиша: {token}")
        key_vk = _VK_NAMES[up]
    if key_vk is None:
        raise HotkeyError("Не указана основная клавиша")
    if modifiers == 0 and key_vk not in _STANDALONE_VK:
        raise HotkeyError(SINGLE_KEY_ERROR)
    return modifiers, key_vk


def format_hotkey(modifiers: int, vk: int) -> str:
    """Каноническая запись комбинации: «Ctrl+Alt+Z», «F10» и т.п."""
    parts = [name for bit, name in _MODIFIER_ORDER if modifiers & bit]
    parts.append(_KEY_LABELS.get(vk, "Key%02X" % vk))
    return "+".join(parts)


def normalize_hotkey(text) -> str:
    """Каноническая строка комбинации или "" если комбинация некорректна."""
    try:
        modifiers, vk = parse_hotkey(text)
    except HotkeyError:
        return ""
    return format_hotkey(modifiers, vk)


def validate_hotkey(text):
    """Вернуть (каноническая строка, текст ошибки или "")."""
    try:
        modifiers, vk = parse_hotkey(text)
    except HotkeyError as exc:
        return "", str(exc)
    return format_hotkey(modifiers, vk), ""


if sys.platform == "win32":
    from ctypes import wintypes
    _USER32 = ctypes.windll.user32
else:  # pragma: no cover - приложение работает под Windows
    wintypes = None
    _USER32 = None


class GlobalHotkeyManager(QObject, QAbstractNativeEventFilter):
    """Регистрирует глобальные хоткеи и превращает WM_HOTKEY в Qt-сигналы."""

    toggle_requested = Signal()
    restart_requested = Signal()

    # (действие, id, комбинация по умолчанию, описание)
    ACTIONS = (
        ("toggle", HOTKEY_TOGGLE_ID, DEFAULT_TOGGLE_SEQUENCE, "включить/выключить службу"),
        ("restart", HOTKEY_RESTART_ID, DEFAULT_RESTART_SEQUENCE, "перезапустить текущий профиль"),
    )

    def __init__(self, parent=None, toggle_sequence=None, restart_sequence=None):
        super().__init__(parent)
        self._app = None
        self._attached = False
        self._registered_ids = []
        self._registered_actions = set()
        self._hwnd = 0
        self._sequences = {
            "toggle": normalize_hotkey(toggle_sequence) or DEFAULT_TOGGLE_SEQUENCE,
            "restart": normalize_hotkey(restart_sequence) or DEFAULT_RESTART_SEQUENCE,
        }
        self._errors = {}
        self.last_error = ""

    # ------------------------------------------------------------- фильтр ---
    def attach(self, app) -> None:
        if self._attached or app is None:
            return
        app.installNativeEventFilter(self)
        self._app = app
        self._attached = True

    def detach(self) -> None:
        self.disable()
        if self._attached and self._app is not None:
            try:
                self._app.removeNativeEventFilter(self)
            except Exception:  # noqa: BLE001
                pass
        self._attached = False
        self._app = None

    def nativeEventFilter(self, event_type, message):
        try:
            et = bytes(event_type) if not isinstance(event_type, (bytes, bytearray)) else event_type
        except Exception:  # noqa: BLE001
            return False, 0
        if et not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
        except Exception:  # noqa: BLE001
            return False, 0
        if msg.message == WM_HOTKEY:
            hotkey_id = int(msg.wParam)
            if hotkey_id == HOTKEY_TOGGLE_ID:
                self.toggle_requested.emit()
                return True, 0
            if hotkey_id == HOTKEY_RESTART_ID:
                self.restart_requested.emit()
                return True, 0
        return False, 0

    # --------------------------------------------------------- комбинации ---
    def sequences(self) -> dict:
        return dict(self._sequences)

    def errors(self) -> dict:
        """Словарь {действие: текст ошибки} для незарегистрированных сочетаний."""
        return dict(self._errors)

    def set_sequences(self, toggle_sequence=None, restart_sequence=None) -> bool:
        """Задать новые комбинации. Если менеджер активен — сразу перерегистрировать."""
        if toggle_sequence is not None:
            seq = normalize_hotkey(toggle_sequence)
            if seq:
                self._sequences["toggle"] = seq
        if restart_sequence is not None:
            seq = normalize_hotkey(restart_sequence)
            if seq:
                self._sequences["restart"] = seq
        if self._hwnd:
            return self._register_all()
        return False

    # ------------------------------------------------------- регистрация ---
    def _unregister_all(self) -> None:
        if sys.platform == "win32" and _USER32 is not None and self._hwnd:
            for hotkey_id in list(self._registered_ids):
                try:
                    _USER32.UnregisterHotKey(wintypes.HWND(self._hwnd), int(hotkey_id))
                except Exception:  # noqa: BLE001
                    pass
        self._registered_ids = []
        self._registered_actions = set()

    def _register_all(self) -> bool:
        self._unregister_all()
        self._errors = {}
        self.last_error = ""
        hwnd = self._hwnd
        if sys.platform != "win32":
            msg = "RegisterHotKey доступен только в Windows"
            self._errors = {action: msg for action, *_ in self.ACTIONS}
            self.last_error = msg
            return False
        if not hwnd:
            msg = "Нет окна для регистрации горячих клавиш"
            self._errors = {action: msg for action, *_ in self.ACTIONS}
            self.last_error = msg
            return False

        # Каждая комбинация регистрируется независимо: ошибка или занятость
        # одной не мешает регистрации остальных.
        for action, hotkey_id, _default, _desc in self.ACTIONS:
            seq = self._sequences.get(action, _default)
            try:
                modifiers, vk = parse_hotkey(seq)
            except HotkeyError as exc:
                self._errors[action] = f"[{seq}] {exc}"
                continue
            try:
                ok = bool(
                    _USER32.RegisterHotKey(
                        wintypes.HWND(hwnd), int(hotkey_id), modifiers | MOD_NOREPEAT, vk
                    )
                )
            except Exception as exc:  # noqa: BLE001
                self._errors[action] = f"[{seq}]: {exc}"
                continue
            if ok:
                self._registered_ids.append(hotkey_id)
                self._registered_actions.add(action)
            else:
                self._errors[action] = (
                    f"Сочетание [{seq}] занято другим приложением, выберите другое"
                )
        if self._errors:
            self.last_error = "; ".join(self._errors.values())
        return len(self._registered_actions) == len(self.ACTIONS)

    def enable(self, hwnd: int, toggle_sequence=None, restart_sequence=None) -> bool:
        """Зарегистрировать обе комбинации (независимо). True — если активны обе."""
        self.disable()
        if toggle_sequence is not None:
            seq = normalize_hotkey(toggle_sequence)
            if seq:
                self._sequences["toggle"] = seq
        if restart_sequence is not None:
            seq = normalize_hotkey(restart_sequence)
            if seq:
                self._sequences["restart"] = seq
        if sys.platform != "win32":
            self.last_error = "RegisterHotKey доступен только в Windows"
            self._errors = {action: self.last_error for action, *_ in self.ACTIONS}
            return False
        try:
            hwnd = int(hwnd)
        except (TypeError, ValueError):
            self.last_error = "Нет окна для регистрации горячих клавиш"
            self._errors = {action: self.last_error for action, *_ in self.ACTIONS}
            return False
        if not hwnd:
            self.last_error = "Нет окна для регистрации горячих клавиш"
            self._errors = {action: self.last_error for action, *_ in self.ACTIONS}
            return False
        self._hwnd = hwnd
        return self._register_all()

    def disable(self) -> None:
        self._unregister_all()
        self._errors = {}
        self._hwnd = 0

    @property
    def registered_count(self) -> int:
        return len(self._registered_ids)

    def is_registered(self) -> bool:
        return len(self._registered_actions) == len(self.ACTIONS)

    def is_action_registered(self, action: str) -> bool:
        return action in self._registered_actions

    def sequence_for(self, action: str) -> str:
        return self._sequences.get(action, "")
