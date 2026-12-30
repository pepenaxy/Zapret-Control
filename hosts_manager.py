# -*- coding: utf-8 -*-
"""«Умный hosts»: управляемый блок записей для превью/медиа YouTube в hosts Windows.

Записи помещаются между маркерами # BEGIN ZAPRET CONTROL и # END ZAPRET CONTROL.
Перед первым изменением создаётся резервная копия hosts.bak.
"""

import os
import shutil
import socket

HOSTS_PATH = r"C:\Windows\System32\drivers\etc\hosts"
BACKUP_PATH = HOSTS_PATH + ".bak"
BEGIN_MARK = "# BEGIN ZAPRET CONTROL"
END_MARK = "# END ZAPRET CONTROL"
HOSTS_DOMAINS = ("yt3.ggpht.com", "i.ytimg.com")
FALLBACK_IP = "142.250.74.78"


class HostsError(RuntimeError):
    pass


def _resolve(domain: str) -> str:
    try:
        infos = socket.getaddrinfo(domain, 443, socket.AF_INET, socket.SOCK_STREAM)
        if infos:
            return infos[0][4][0]
    except OSError:
        pass
    return FALLBACK_IP


def build_block() -> str:
    lines = [BEGIN_MARK]
    for domain in HOSTS_DOMAINS:
        lines.append(f"{_resolve(domain)} {domain}")
    lines.append(END_MARK)
    return "\r\n".join(lines) + "\r\n"


def _read_hosts() -> str:
    with open(HOSTS_PATH, "r", encoding="utf-8", errors="replace", newline="") as fh:
        return fh.read()


def _remove_block(text: str) -> str:
    lines = text.splitlines(keepends=True)
    out = []
    inside = False
    for line in lines:
        stripped = line.strip()
        if stripped == BEGIN_MARK:
            inside = True
            continue
        if stripped == END_MARK:
            inside = False
            continue
        if not inside:
            out.append(line)
    return "".join(out)


def is_enabled() -> bool:
    try:
        text = _read_hosts()
    except OSError:
        return False
    return BEGIN_MARK in text and END_MARK in text


def enable() -> str:
    """Добавить блок записей в hosts; вернуть текст блока."""
    try:
        original = _read_hosts()
    except OSError as exc:
        raise HostsError(f"Не удалось прочитать hosts: {exc}") from exc

    try:
        if not os.path.exists(BACKUP_PATH):
            shutil.copy2(HOSTS_PATH, BACKUP_PATH)
        cleaned = _remove_block(original)
        if cleaned and not cleaned.endswith("\n"):
            cleaned += "\r\n"
        block = build_block()
        with open(HOSTS_PATH, "w", encoding="utf-8", newline="") as fh:
            fh.write(cleaned + block)
    except OSError as exc:
        raise HostsError(f"Не удалось записать hosts: {exc}") from exc
    return block


def disable() -> None:
    """Удалить блок записей Zapret Control из hosts."""
    try:
        original = _read_hosts()
    except OSError as exc:
        raise HostsError(f"Не удалось прочитать hosts: {exc}") from exc
    if BEGIN_MARK not in original and END_MARK not in original:
        return
    result = _remove_block(original)
    # Если после удаления блока файл совпадает с бэкапом (кроме хвостовых переводов
    # строк) — возвращаем бэкап дословно, чтобы не оставлять лишних пустых строк.
    try:
        if os.path.exists(BACKUP_PATH):
            with open(BACKUP_PATH, "r", encoding="utf-8", errors="replace", newline="") as fh:
                backup = fh.read()
            if backup.rstrip("\r\n ") == result.rstrip("\r\n "):
                result = backup
    except OSError:
        pass
    try:
        with open(HOSTS_PATH, "w", encoding="utf-8", newline="") as fh:
            fh.write(result)
    except OSError as exc:
        raise HostsError(f"Не удалось записать hosts: {exc}") from exc
