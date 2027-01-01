# -*- coding: utf-8 -*-
"""Автонастройка профилей Zapret Control.

Основной путь: скрытый запуск utils\\test zapret.ps1 с автоответами на Read-Host.
Если скрипт не сформировал свежий отчёт, запускается встроенный Python-фоллбэк:
по очереди поднимает winws2.exe с аргументами каждого general*.bat в скрытом
режиме и проверяет HTTPS-доступность YouTube, Discord и Google.
Каждый этап пишется в logger.py и передаётся в progress(message).
"""

import os
import re
import subprocess
import threading
import time

import requests

try:
    import psutil
except ImportError:  # необязательно — фоллбэк всё равно завершит процесс
    psutil = None

import bat_parser
import config
import services
from logger import log_event

DEFAULT_TIMEOUT = 1800  # 30 минут на полный прогон test zapret.ps1
BUILTIN_STARTUP_WAIT = 1.5
BUILTIN_REQUEST_TIMEOUT = 3.0
HTTPS_TARGETS = (
    ("YouTube", "https://www.youtube.com"),
    ("Discord", "https://discord.com"),
    ("Google", "https://www.google.com"),
)
_HTTPS_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ZapretControl/2.1",
}

_ANALYTICS_RE = re.compile(
    r"^(?P<name>.+?)\s*:\s*(?:HTTP\s+OK:|OK:)\s*(?P<ok>\d+)\s*,\s*(?:ERR:|FAIL:)\s*(?P<fail>\d+)"
)
_BEST_RE = re.compile(r"^Best strategy:\s*(.+?)\s*$", re.IGNORECASE)
_CONFIG_LINE_RE = re.compile(r"^\s*\[(\d+)/(\d+)\]\s+(.+?\.bat)\s*$", re.IGNORECASE)


def _startupinfo():
    """Скрывать консольные окна дочерних процессов (powershell, winws2)."""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info


class AutotestError(RuntimeError):
    pass


def _make_emitter(progress):
    def emit(message: str, level: str = "info") -> None:
        log_event(message, level)
        if progress:
            try:
                progress(message)
            except Exception:  # noqa: BLE001 — ошибка UI-колбэка не должна ломать тест
                pass

    return emit


# --------------------------------------------------------------------------- #
#  Разбор отчёта test zapret.ps1
# --------------------------------------------------------------------------- #

def parse_report(path: str) -> tuple:
    """Разобрать отчёт: (best_name, {profile: ok})."""
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read()

    scores = {}
    in_analytics = False
    best = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("=== ANALYTICS ==="):
            in_analytics = True
            continue
        if stripped.startswith("==="):
            in_analytics = False
            continue
        match = _BEST_RE.match(stripped)
        if match:
            best = match.group(1).strip()
            continue
        if in_analytics:
            m = _ANALYTICS_RE.match(stripped)
            if m:
                scores[m.group("name").strip()] = int(m.group("ok"))
    return best, scores


def _newest_report(since: float) -> str:
    if not os.path.isdir(config.TEST_RESULTS_DIR):
        return ""
    candidates = []
    for name in os.listdir(config.TEST_RESULTS_DIR):
        if not name.lower().endswith(".txt"):
            continue
        path = os.path.join(config.TEST_RESULTS_DIR, name)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if mtime >= since:
            candidates.append((mtime, path))
    if not candidates:
        return ""
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _resolve_profile(name: str, scores: dict) -> str:
    """Найти bat-файл профиля: сначала по имени из отчёта, затем по максимуму OK."""
    available = set(config.find_profiles())

    if name and name in available:
        return name

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    for candidate, _ in ranked:
        if candidate in available:
            return candidate
    raise AutotestError(
        "Не удалось определить профиль с лучшим результатом: в отчёте нет подходящих general*.bat."
    )


def _terminate_process_tree(proc) -> None:
    """Принудительно завершить процесс и его дочерние процессы (winws2 и т.п.)."""
    if proc is None:
        return
    if psutil is not None:
        try:
            parent = psutil.Process(proc.pid)
            children = parent.children(recursive=True)
            for child in children:
                try:
                    child.kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            try:
                parent.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            psutil.wait_procs(children + [parent], timeout=3)
            return
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return
        except Exception:  # noqa: BLE001
            pass
    try:
        proc.kill()
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------- #
#  Основной путь: скрытый запуск test zapret.ps1
# --------------------------------------------------------------------------- #

def _run_script_tests(emit, timeout: int):
    """Запустить test zapret.ps1. Вернуть (best, scores, report_path) или None."""
    if not os.path.isfile(config.TEST_SCRIPT):
        emit(f"Скрипт не найден: {config.TEST_SCRIPT}", "warn")
        return None

    started = time.time()
    emit("Запуск utils\\test zapret.ps1 (скрытый режим, автоответы на Read-Host)…", "info")
    try:
        proc = subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                config.TEST_SCRIPT,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
            startupinfo=_startupinfo(),
        )
    except OSError as exc:
        emit(f"Не удалось запустить PowerShell: {exc}", "warn")
        return None

    # 2 — DPI checkers, 1 — все конфигурации, затем переносы строк для Read-Host/pause в конце.
    try:
        proc.stdin.write(b"2\n1\n\n\n")
        proc.stdin.flush()
        proc.stdin.close()
    except OSError:
        pass

    tail = []
    last_emit = 0.0

    def reader() -> None:
        nonlocal last_emit
        try:
            for raw in iter(proc.stdout.readline, b""):
                line = raw.decode("oem", "replace").strip()
                if not line:
                    continue
                tail.append(line)
                if len(tail) > 200:
                    del tail[:100]

                cfg_match = _CONFIG_LINE_RE.match(line)
                if cfg_match:
                    num, total, name = cfg_match.groups()
                    emit(f"Тестирование: {name} ({num}/{total})…", "diag")
                    last_emit = time.monotonic()
                    continue

                lower = line.lower()
                if "best strategy:" in lower:
                    emit(line[:160], "info")
                    last_emit = time.monotonic()
                elif "results saved to" in lower:
                    emit(line[:160], "ok")
                    last_emit = time.monotonic()
                elif "all tests finished" in lower:
                    emit("Скрипт: все тесты завершены, формирую отчёт…", "info")
                    last_emit = time.monotonic()
                elif line.startswith("[ERROR]") or " an error occurred" in lower:
                    emit(line[:160], "error")
                    last_emit = time.monotonic()
                elif any(word in lower for word in ("[warning]", "select test", "total configs")):
                    now = time.monotonic()
                    if now - last_emit > 1.0:
                        emit(line[:140], "info")
                        last_emit = now
        except (OSError, ValueError):
            pass

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()

    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        emit(f"test zapret.ps1 не завершился за {timeout} с — останавливаю и перехожу на встроенный тестер.", "warn")
        _terminate_process_tree(proc)
        try:
            services.kill_winws()
        except Exception:  # noqa: BLE001
            pass
    finally:
        thread.join(timeout=3)
        try:
            if proc.poll() is None:
                proc.kill()
        except OSError:
            pass

    if timed_out:
        return None

    if proc.returncode not in (0, None):
        emit(f"test zapret.ps1 завершился с кодом {proc.returncode}", "warn")

    report_path = _newest_report(started - 5.0)
    if not report_path:
        hint = " | ".join(tail[-3:]) if tail else "нет вывода"
        emit(f"Свежий отчёт в «test results» не создан ({hint}). Перехожу на встроенный тестер.", "warn")
        return None

    try:
        best, scores = parse_report(report_path)
    except OSError as exc:
        emit(f"Не удалось прочитать отчёт {os.path.basename(report_path)}: {exc}", "warn")
        return None

    if not scores and not best:
        emit("В отчёте не найдена секция ANALYTICS. Перехожу на встроенный тестер.", "warn")
        return None

    emit(f"Отчёт получен: {os.path.basename(report_path)} (профилей: {len(scores)})", "ok")
    return best, scores, report_path


# --------------------------------------------------------------------------- #
#  Встроенный фоллбэк-тестер (winws2.exe + HTTPS-проверки)
# --------------------------------------------------------------------------- #

def _check_https(url: str, timeout: float = BUILTIN_REQUEST_TIMEOUT) -> bool:
    """Доступен ли URL по HTTPS (любой HTTP-ответ < 500 считается успехом)."""
    try:
        with requests.get(
            url,
            timeout=timeout,
            stream=True,
            headers=_HTTPS_HEADERS,
            allow_redirects=True,
        ) as response:
            ok = response.status_code < 500
            response.close()
            return ok
    except requests.RequestException:
        return False


def run_builtin_test(progress=None, startup_wait: float = BUILTIN_STARTUP_WAIT,
                     request_timeout: float = BUILTIN_REQUEST_TIMEOUT) -> dict:
    """Проверить каждый general*.bat напрямую через winws2.exe и HTTPS-цели."""
    emit = _make_emitter(progress)
    profiles = config.find_profiles()
    if not profiles:
        raise AutotestError("Не найдено ни одного профиля general*.bat для встроенного тестера.")
    if not os.path.isfile(config.WINWS_EXE):
        raise AutotestError(f"Не найден исполняемый файл: {config.WINWS_EXE}")

    total = len(profiles)
    emit(
        f"Встроенный фоллбэк-тестер: профилей — {total}, цели — YouTube, Discord, Google",
        "info",
    )

    scores = {}
    details = {}
    best_profile = None
    best_score = -1

    for index, name in enumerate(profiles, 1):
        emit(f"Тестирование: {name} ({index}/{total})…", "diag")
        bat_path = os.path.join(config.ROOT_DIR, name)
        proc = None
        started = False
        hits = []
        ok_count = 0
        try:
            args = bat_parser.parse_profile_args(bat_path)
            cmdline = f'"{config.WINWS_EXE}" {args}'
            cwd = config.BIN_DIR if os.path.isdir(config.BIN_DIR) else config.ROOT_DIR
            proc = subprocess.Popen(
                cmdline,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                startupinfo=_startupinfo(),
            )
            time.sleep(startup_wait)
            if proc.poll() is None:
                started = True
                for label, url in HTTPS_TARGETS:
                    if _check_https(url, timeout=request_timeout):
                        ok_count += 1
                        hits.append(label)
            else:
                emit(f"  {name}: winws2.exe завершился сразу (код {proc.returncode})", "warn")
        except (OSError, ValueError) as exc:
            emit(f"  {name}: ошибка запуска — {exc}", "warn")
        finally:
            if proc is not None:
                _terminate_process_tree(proc)
            try:
                services.kill_winws()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.25)

        scores[name] = ok_count
        details[name] = {"started": started, "ok": ok_count, "hits": hits}
        hit_text = f" ({', '.join(hits)})" if hits else ""
        emit(
            f"  {name}: {ok_count}/{len(HTTPS_TARGETS)} OK{hit_text}",
            "ok" if ok_count > 0 else "warn",
        )
        if ok_count > best_score:
            best_score = ok_count
            best_profile = name

    if best_profile is None or best_score <= 0:
        raise AutotestError(
            "Встроенный тестер: ни один профиль не обеспечил HTTPS-доступность "
            "YouTube, Discord и Google. Проверьте интернет и права администратора."
        )

    emit(
        f"Встроенный тестер завершён: лучший профиль {best_profile} — "
        f"{best_score}/{len(HTTPS_TARGETS)} успешных HTTPS-проверок.",
        "ok",
    )
    return {
        "profile": best_profile,
        "best": best_profile,
        "scores": scores,
        "report": "",
        "details": details,
        "fallback": True,
    }


# --------------------------------------------------------------------------- #
#  Полный цикл
# --------------------------------------------------------------------------- #

def run_autotest(progress=None, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """Остановка службы -> test zapret.ps1 -> (при сбое) встроенный тестер -> применение."""
    emit = _make_emitter(progress)
    emit("Автонастройка: подготовка…", "info")
    emit("Остановка службы zapret перед тестированием…", "service")

    try:
        if services.service_exists():
            services.stop_and_delete()
        else:
            services.kill_winws()
    except services.ServiceError as exc:
        raise AutotestError(f"Не удалось освободить ресурсы: {exc}") from exc
    emit("Служба остановлена, процессы winws завершены.", "ok")

    result = None
    script_result = None
    try:
        script_result = _run_script_tests(emit, timeout)
    except Exception as exc:  # noqa: BLE001 — любой сбой скрипта ведёт на фоллбэк
        emit(f"Сбой запуска test zapret.ps1: {exc}. Перехожу на встроенный тестер.", "warn")
        script_result = None

    if script_result is not None:
        best, scores, report_path = script_result
        try:
            profile = _resolve_profile(best, scores)
            result = {
                "profile": profile,
                "best": best or profile,
                "scores": scores,
                "report": report_path,
                "fallback": False,
            }
        except AutotestError as exc:
            emit(f"{exc} Перехожу на встроенный тестер.", "warn")

    if result is None:
        result = run_builtin_test(progress)

    profile = result["profile"]
    scores = result.get("scores", {})
    score = scores.get(profile, 0)
    emit(f"Лучший профиль: {profile} (OK: {score}). Применяю…", "info")

    try:
        services.install_and_start(os.path.join(config.ROOT_DIR, profile))
    except services.ServiceError as exc:
        raise AutotestError(f"Не удалось применить профиль {profile}: {exc}") from exc

    emit(f"Профиль {profile} применён, служба zapret запущена.", "ok")
    return result
