# -*- coding: utf-8 -*-
"""Чтение и запись флагов-переключателей zapret.

  * utils\\game_filter.enabled  — Game Filter (disabled / enabled)
  * utils\\youtube_ws.enabled    — WS Mode (ws-disorder / ws-disorder2)
  * lists\\ipset-all.txt         — IPSet Filter (none / loaded)
"""

import os
import re

import config

DEFAULT_GAME_TCP = "1024-65535"
DEFAULT_GAME_UDP = "1024-65535"
GAME_OFF_TOKEN = "12"
IPSET_NONE_MARKER = "203.0.113.113/32"

_YT_MODES = {
    "disabled": ("", ""),
    "ws-fake": (
        "--lua-desync=fake:blob=gz:tcp_seq=-10000:tcp_ack=-66000:ip_id=zero:repeats=5 "
        "--lua-desync=multidisorder:pos=1,midsld:ip_id=zero",
        "--blob=gz:0x00000000",
    ),
    "ws-disorder": ("--lua-desync=multidisorder:pos=1,midsld-1:ip_id=zero", ""),
    "ws-disorder2": (
        "--lua-desync=multidisorder:pos=1,sld+2,midsld+2,endhost-3:ip_id=zero",
        "",
    ),
}


def _valid_range(value: str) -> bool:
    if not value or not re.fullmatch(r"[0-9,\-]+", value):
        return False
    for item in value.split(","):
        if "-" in item:
            parts = item.split("-")
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                return False
            low, high = int(parts[0]), int(parts[1])
            if low > high or high > 65535:
                return False
        else:
            if not item.isdigit() or int(item) > 65535:
                return False
    return True


# --------------------------------------------------------------------------- #
#  Game Filter
# --------------------------------------------------------------------------- #

def read_game_filter() -> dict:
    """Вернуть {'enabled': bool, 'mode': str, 'tcp': str, 'udp': str, 'overall': str}."""
    mode = "disabled"
    tcp_range = DEFAULT_GAME_TCP
    udp_range = DEFAULT_GAME_UDP

    if os.path.exists(config.GAME_FILTER_FLAG):
        try:
            with open(config.GAME_FILTER_FLAG, "r", encoding="utf-8", errors="replace") as fh:
                raw = fh.read()
            for line in raw.splitlines():
                if "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip().lower()
                value = value.strip()
                if key == "mode" and value:
                    mode = value.lower()
                elif key == "all":
                    mode = "all"
                elif key == "tcp" and value:
                    if _valid_range(value):
                        tcp_range = value
                elif key == "udp" and value:
                    if _valid_range(value):
                        udp_range = value
        except OSError:
            pass

    if mode not in ("all", "tcp", "udp"):
        mode = "disabled"

    if mode == "all":
        tcp, udp, overall = tcp_range, udp_range, tcp_range
    elif mode == "tcp":
        tcp, udp, overall = tcp_range, GAME_OFF_TOKEN, tcp_range
    elif mode == "udp":
        tcp, udp, overall = GAME_OFF_TOKEN, udp_range, udp_range
    else:
        tcp, udp, overall = GAME_OFF_TOKEN, GAME_OFF_TOKEN, GAME_OFF_TOKEN

    return {
        "enabled": mode != "disabled",
        "mode": mode,
        "tcp": tcp,
        "udp": udp,
        "overall": overall,
    }


def write_game_filter_enabled(enabled: bool) -> None:
    """Включить (TCP и UDP) или выключить Game Filter, сохранив диапазоны портов."""
    current = read_game_filter()
    tcp_range = DEFAULT_GAME_TCP if current["tcp"] == GAME_OFF_TOKEN else current["tcp"]
    udp_range = DEFAULT_GAME_UDP if current["udp"] == GAME_OFF_TOKEN else current["udp"]
    tcp_range = tcp_range if _valid_range(tcp_range) else DEFAULT_GAME_TCP
    udp_range = udp_range if _valid_range(udp_range) else DEFAULT_GAME_UDP

    mode = "all" if enabled else "disabled"
    content = f"mode={mode}\r\ntcp={tcp_range}\r\nudp={udp_range}\r\n"
    with open(config.GAME_FILTER_FLAG, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)


# --------------------------------------------------------------------------- #
#  YouTube WS
# --------------------------------------------------------------------------- #

def read_youtube_ws() -> dict:
    """Вернуть {'mode': str, 'options': str, 'profile': str}."""
    mode = "ws-disorder"
    exists = os.path.exists(config.YOUTUBE_WS_FLAG)
    if exists:
        try:
            with open(config.YOUTUBE_WS_FLAG, "r", encoding="utf-8", errors="replace") as fh:
                raw = fh.read()
            for line in raw.splitlines():
                match = re.fullmatch(r"\s*mode\s*=\s*([a-z][a-z0-9-]*)\s*", line, re.IGNORECASE)
                if match:
                    mode = match.group(1).lower()
        except OSError:
            pass
    if mode not in _YT_MODES:
        mode = "ws-disorder"

    actions, extra = _YT_MODES[mode]
    options = ""
    profile = ""
    if mode != "disabled":
        options = (
            "--wf-tcp-empty=1 --ipcache-hostname=1 "
            '--lua-init=@"..\\lua\\wssize-compensate.lua" '
            '--lua-init=@"..\\lua\\wssize-retry.lua"'
        )
        if extra:
            options += " " + extra
        profile = (
            "--name=GooglevideoWS --filter-tcp=443 --hostlist-domains=googlevideo.com "
            "--payload=all --in-range=-s1 --lua-desync=wssize_first_retry "
            "--lua-desync=wssize_compensate --in-range=x --lua-desync=wssize:wsize=1:scale=1 "
            f"--payload=tls_client_hello {actions} --new"
        )
    return {"mode": mode, "options": options, "profile": profile}


def write_youtube_ws_mode(mode: str) -> None:
    if mode not in _YT_MODES:
        raise ValueError(f"Неизвестный режим WS: {mode}")
    with open(config.YOUTUBE_WS_FLAG, "w", encoding="utf-8", newline="") as fh:
        fh.write(f"mode={mode}\r\n")


# --------------------------------------------------------------------------- #
#  IPSet Filter
# --------------------------------------------------------------------------- #

def read_ipset_mode() -> str:
    """'none' | 'loaded' | 'any' (пустой файл)."""
    if not os.path.exists(config.IPSET_ALL):
        return "none"
    try:
        with open(config.IPSET_ALL, "r", encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
    except OSError:
        return "none"
    if not raw.strip():
        return "any"
    if IPSET_NONE_MARKER in raw:
        return "none"
    return "loaded"


def set_ipset_mode(target: str) -> None:
    """Переключить IPSet Filter между 'none' и 'loaded' (с резервной копией)."""
    current = read_ipset_mode()

    if target == "none":
        if current == "none":
            return
        # Резервная копия текущего рабочего списка (если его нет — пустышка).
        if os.path.exists(config.IPSET_ALL):
            with open(config.IPSET_ALL, "r", encoding="utf-8", errors="replace") as src:
                data = src.read()
            if data.strip() and IPSET_NONE_MARKER not in data:
                with open(config.IPSET_BACKUP, "w", encoding="utf-8", newline="") as dst:
                    dst.write(data)
        with open(config.IPSET_ALL, "w", encoding="utf-8", newline="") as fh:
            fh.write(IPSET_NONE_MARKER + "\r\n")
        return

    if target == "loaded":
        if current == "loaded":
            return
        if not os.path.exists(config.IPSET_BACKUP):
            raise FileNotFoundError(
                "Нет резервной копии ipset-all.txt.backup — нечего загружать. "
                "Обновите списки через service.bat."
            )
        with open(config.IPSET_BACKUP, "r", encoding="utf-8", errors="replace") as src:
            data = src.read()
        with open(config.IPSET_ALL, "w", encoding="utf-8", newline="") as dst:
            dst.write(data)
        try:
            os.remove(config.IPSET_BACKUP)
        except OSError:
            pass
        return

    raise ValueError(f"Неизвестный режим IPSet: {target}")


# --------------------------------------------------------------------------- #
#  Пользовательский список
# --------------------------------------------------------------------------- #

def read_user_list() -> str:
    try:
        with open(config.LIST_GENERAL_USER, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def write_user_list(text: str) -> None:
    # Файл в UTF-8 без BOM, переводы строк CRLF.
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    with open(config.LIST_GENERAL_USER, "w", encoding="utf-8", newline="") as fh:
        fh.write(normalized.replace("\n", "\r\n"))
