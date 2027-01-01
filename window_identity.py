# -*- coding: utf-8 -*-
"""Привязка окна к AppUserModelID и иконке для панели задач Windows.

Windows для процесса pythonw.exe (Store-версия Python) берёт иконку кнопки
панели задач из исполняемого файла. Чтобы кнопка показывала app_icon.ico,
окну через SHGetPropertyStoreForWindow задаются свойства AppUserModel:

  * RelaunchIconResource        — путь к app_icon.ico,0
  * RelaunchDisplayNameResource — "Apex" (config.APP_NAME)
  * RelaunchCommand             — команда перезапуска приложения
  * ID                          — hussein.apex.v1 (config.APP_USER_MODEL_ID)
"""

import ctypes
import os
import sys
from ctypes import POINTER, Structure, byref, c_void_p, wintypes

import config

APPID_FMTID_STR = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"
IPROPERTYSTORE_IID_STR = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"

PKEY_RELAUNCH_COMMAND = 2
PKEY_RELAUNCH_ICON = 3
PKEY_RELAUNCH_DISPLAY_NAME = 4
PKEY_APP_ID = 5

VT_LPWSTR = 31


class _GUID(Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _PROPERTYKEY(Structure):
    _fields_ = [("fmtid", _GUID), ("pid", wintypes.DWORD)]


class _PROPVARIANT(Structure):
    _fields_ = [
        ("vt", wintypes.WORD),
        ("r1", wintypes.WORD),
        ("r2", wintypes.WORD),
        ("r3", wintypes.WORD),
        ("p", c_void_p),
        ("p2", c_void_p),
    ]


def _guid(text: str) -> _GUID:
    g = _GUID()
    ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), byref(g))
    return g


def _relaunch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    script = os.path.join(config.APP_DIR, "ZapretControl.pyw")
    return f'"{sys.executable}" "{script}"'


def apply_taskbar_identity(hwnd: int) -> bool:
    """Задать окну свойства AppUserModel для иконки в панели задач (best-effort)."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        shell32 = ctypes.windll.shell32
        store = c_void_p()
        iid = _guid(IPROPERTYSTORE_IID_STR)
        hr = shell32.SHGetPropertyStoreForWindow(wintypes.HWND(hwnd), byref(iid), byref(store))
        if hr != 0 or not store.value:
            return False

        vtbl = ctypes.cast(store, POINTER(POINTER(c_void_p))).contents
        set_value = ctypes.WINFUNCTYPE(
            ctypes.c_long, c_void_p, POINTER(_PROPERTYKEY), POINTER(_PROPVARIANT)
        )(vtbl[6])
        commit = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p)(vtbl[7])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(vtbl[2])

        fmtid = _guid(APPID_FMTID_STR)
        if getattr(sys, "frozen", False):
            # В .exe-режиме иконка вшита в сам исполняемый файл
            icon_resource = f'"{sys.executable}",0'
        else:
            icon_resource = config.ICON_PATH + ",0"
        values = {
            PKEY_RELAUNCH_COMMAND: _relaunch_command(),
            PKEY_RELAUNCH_ICON: icon_resource,
            PKEY_RELAUNCH_DISPLAY_NAME: config.APP_NAME,
            PKEY_APP_ID: config.APP_USER_MODEL_ID,
        }
        buffers = []
        try:
            for pid, value in values.items():
                key = _PROPERTYKEY(fmtid=fmtid, pid=pid)
                buf = ctypes.create_unicode_buffer(value)
                buffers.append(buf)
                pv = _PROPVARIANT()
                pv.vt = VT_LPWSTR
                pv.p = ctypes.cast(buf, c_void_p)
                set_value(store, byref(key), byref(pv))
            hr_commit = commit(store)
        finally:
            release(store)
            del buffers
        return hr_commit == 0
    except Exception:  # noqa: BLE001 — окружение без Windows/окна не должно ломать запуск
        return False
