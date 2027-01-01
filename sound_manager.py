# -*- coding: utf-8 -*-
"""Фирменные звуковые эффекты интерфейса Apex.

Звуки лежат в ``assets/sounds/*.wav`` (16-bit PCM, 44100 Hz) и
проигрываются асинхронно через ``winsound.PlaySound`` с флагами
``SND_FILENAME | SND_ASYNC | SND_NODEFAULT``: без сторонних
мультимедиа-библиотек (ничего лишнего в сборке PyInstaller) и без
блокировки интерфейса.
"""

import os
import threading

import config

try:
    import winsound
except ImportError:  # pragma: no cover - не Windows
    winsound = None

SND_FLAGS = 0
if winsound is not None:
    SND_FLAGS = winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT

SOUND_FILES = {
    "power_on": "power_on.wav",
    "power_off": "power_off.wav",
    "success": "success.wav",
    "alert": "alert.wav",
    "click": "click.wav",
}

_enabled = True
_lock = threading.Lock()


def sounds_dir() -> str:
    """Папка со звуками (в .exe — ресурсы PyInstaller ``assets/sounds``)."""
    return os.path.join(config.ASSET_DIR, "sounds")


def sound_path(name: str) -> str:
    filename = SOUND_FILES.get(name, "")
    if not filename:
        return ""
    return os.path.join(sounds_dir(), filename)


def is_available(name: str) -> bool:
    path = sound_path(name)
    return bool(winsound is not None and path and os.path.isfile(path))


def set_enabled(enabled: bool) -> None:
    """Включить или выключить звуковые эффекты интерфейса."""
    global _enabled
    _enabled = bool(enabled)


def is_enabled() -> bool:
    return _enabled


def play(name: str, force: bool = False) -> bool:
    """Асинхронно проиграть звук ``name``.

    ``force=True`` проигрывает звук даже при выключенных эффектах —
    используется для мгновенной пробы при включении переключателя.
    """
    if winsound is None or not SND_FLAGS:
        return False
    if not force and not _enabled:
        return False
    path = sound_path(name)
    if not path or not os.path.isfile(path):
        return False
    try:
        with _lock:
            winsound.PlaySound(path, SND_FLAGS)
        return True
    except Exception:  # noqa: BLE001 - звук не должен ломать интерфейс
        return False
