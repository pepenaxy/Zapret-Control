# -*- coding: utf-8 -*-
"""Управление локальным прокси-клиентом tglock-cli.exe для Telegram.

Модуль отвечает за:
  * поиск бинарника tools\\tglock-cli.exe рядом с приложением (или .exe);
  * запуск процесса через subprocess.Popen с флагом CREATE_NO_WINDOW;
  * чтение stdout в отдельном QThread и разбор ссылки tg://proxy?..;
  * формирование локальной (127.0.0.1) и LAN-ссылки (локальный IPv4);
  * хранение настроек в tools\\tglock_config.json;
  * автоскачивание Windows x64 сборки из последнего релиза GitHub.
"""

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

import config

TGLOCK_RELEASES_API = "https://api.github.com/repos/by-sonic/tglock/releases/latest"
USER_AGENT = f"ZapretControl/{getattr(config, 'SHELL_VERSION', '2.1.0')}"


def get_base_dir() -> Path:
    """Возвращает папку, где лежит ZapretControl.exe или исходники приложения."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_local_ipv4() -> str:
    """Определяет локальный IPv4-адрес ПК в сети (для --lan)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


class DownloadWorker(QThread):
    """Фоновая загрузка tglock-cli.exe из последнего релиза GitHub."""

    log_signal = Signal(str)
    finished_signal = Signal(bool, str)

    def __init__(self, target_path: Path):
        super().__init__()
        self.target_path = target_path

    @staticmethod
    def _pick_asset(assets: list) -> dict | None:
        """Выбрать Windows x64 CLI-сборку tglock-cli-*.exe."""
        candidates = []
        for asset in assets:
            name = str(asset.get("name", "")).lower()
            if not name.endswith(".exe"):
                continue
            if not name.startswith("tglock-cli"):
                continue
            if "windows" not in name:
                continue
            # Приоритет сборке x86_64; остальные Windows .exe — как запасной вариант.
            score = 1 if "x86_64" in name or "amd64" in name else 0
            if "installer" in name or "setup" in name:
                continue
            candidates.append((score, asset))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    def run(self):
        tmp_path = self.target_path.with_suffix(self.target_path.suffix + ".part")
        try:
            self.log_signal.emit("[INFO] Запрос последнего релиза by-sonic/tglock...")
            req = urllib.request.Request(
                TGLOCK_RELEASES_API,
                headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            asset = self._pick_asset(data.get("assets", []))
            if not asset:
                self.finished_signal.emit(False, "В последнем релизе не найден Windows x64 бинарник tglock-cli.")
                return

            download_url = asset.get("browser_download_url")
            asset_name = asset.get("name", "tglock-cli.exe")
            if not download_url:
                self.finished_signal.emit(False, "У выбранного файла релиза нет ссылки на скачивание.")
                return

            self.target_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_signal.emit(f"[INFO] Скачивание {asset_name}...")
            dl_req = urllib.request.Request(
                download_url,
                headers={"User-Agent": USER_AGENT},
            )
            digest = hashlib.sha256()
            with urllib.request.urlopen(dl_req, timeout=60) as resp, open(tmp_path, "wb") as f:
                while True:
                    chunk = resp.read(64 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    digest.update(chunk)

            expected_digest = str(asset.get("digest") or "")
            if expected_digest.lower().startswith("sha256:"):
                expected = expected_digest.split(":", 1)[1].strip().lower()
                actual = digest.hexdigest().lower()
                if expected and actual != expected:
                    tmp_path.unlink(missing_ok=True)
                    self.finished_signal.emit(False, "Контрольная сумма SHA-256 загруженного файла не совпала.")
                    return

            os.replace(tmp_path, self.target_path)
            self.finished_signal.emit(True, f"tglock-cli.exe успешно загружен ({asset_name}).")
        except Exception as e:  # noqa: BLE001 — текст ошибки показывается в UI
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            self.finished_signal.emit(False, f"Ошибка загрузки tglock-cli: {e}")


class ProcessReaderThread(QThread):
    """Чтение stdout процесса tglock-cli в отдельном потоке."""

    line_received = Signal(str)
    process_ended = Signal(int)

    def __init__(self, process: subprocess.Popen):
        super().__init__()
        self.process = process

    def run(self):
        try:
            if self.process.stdout:
                for raw_line in iter(self.process.stdout.readline, ""):
                    line = raw_line.strip()
                    if line:
                        self.line_received.emit(line)
        except Exception as e:  # noqa: BLE001
            self.line_received.emit(f"[ERR] Ошибка чтения потока: {e}")
        finally:
            code = self.process.wait()
            self.process_ended.emit(code)


class TglockManager(QObject):
    status_changed = Signal(bool)          # True = запущен, False = остановлен
    link_updated = Signal(str, str)        # (local_tg_link, lan_tg_link)
    log_received = Signal(str)
    download_finished = Signal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.base_dir = get_base_dir()
        self.tools_dir = self.base_dir / "tools"
        self.exe_path = self.tools_dir / "tglock-cli.exe"
        self.secret_path = self.tools_dir / "tglock.secret"
        self.settings_path = self.tools_dir / "tglock_config.json"

        self.process: subprocess.Popen | None = None
        self.reader_thread: ProcessReaderThread | None = None
        self.download_worker: DownloadWorker | None = None

        self.port = 1080
        self.lan_enabled = False
        self.autostart = False
        self.local_link = ""
        self.lan_link = ""
        self._pending_start = False

        self._load_settings()

    # ------------------------------------------------------------ настройки ---
    def _load_settings(self):
        if self.settings_path.exists():
            try:
                data = json.loads(self.settings_path.read_text(encoding="utf-8"))
                self.port = int(data.get("port", 1080))
                self.lan_enabled = bool(data.get("lan_enabled", False))
                self.autostart = bool(data.get("autostart", False))
            except Exception:
                pass

    def save_settings(self, port: int, lan_enabled: bool, autostart: bool):
        self.port = int(port)
        self.lan_enabled = bool(lan_enabled)
        self.autostart = bool(autostart)
        self.tools_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "port": self.port,
            "lan_enabled": self.lan_enabled,
            "autostart": self.autostart,
        }
        try:
            self.settings_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError as e:
            self.log_received.emit(f"[ERR] Не удалось сохранить настройки: {e}")

    # ------------------------------------------------------------- состояние ---
    def is_binary_ready(self) -> bool:
        return self.exe_path.exists() and self.exe_path.stat().st_size > 0

    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def is_downloading(self) -> bool:
        return self.download_worker is not None and self.download_worker.isRunning()

    # ------------------------------------------------------------ скачивание ---
    def download_binary(self):
        if self.is_downloading():
            return
        if self.is_running():
            self.stop()
        self.download_worker = DownloadWorker(self.exe_path)
        self.download_worker.log_signal.connect(self.log_received)
        self.download_worker.finished_signal.connect(self._on_download_finished)
        self.download_worker.start()

    def _on_download_finished(self, success: bool, message: str):
        self.log_received.emit(f"[{'OK' if success else 'ERR'}] {message}")
        if success and self._pending_start:
            self._pending_start = False
            self.log_received.emit("[INFO] Бинарник загружен, запускаю прокси...")
            self.start()
        elif not success:
            self._pending_start = False
        self.download_finished.emit(success, message)

    # ---------------------------------------------------------------- запуск ---
    def start(self, port: int | None = None, lan_enabled: bool | None = None):
        if self.is_running():
            return

        if port is not None:
            self.port = int(port)
        if lan_enabled is not None:
            self.lan_enabled = bool(lan_enabled)

        if not self.is_binary_ready():
            self.log_received.emit("[WARN] tools/tglock-cli.exe не найден. Начинаю скачивание...")
            self._pending_start = True
            self.download_binary()
            return

        self.tools_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(self.exe_path),
            "--port", str(self.port),
            "--secret-file", str(self.secret_path.resolve()),
        ]
        if self.lan_enabled:
            cmd.append("--lan")

        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.CREATE_NO_WINDOW

        self.local_link = ""
        self.lan_link = ""
        self.link_updated.emit("", "")

        try:
            self.log_received.emit(f"[CMD] Запуск: {' '.join(cmd)}")
            self.process = subprocess.Popen(
                cmd,
                cwd=str(self.base_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
            )
            self.reader_thread = ProcessReaderThread(self.process)
            self.reader_thread.line_received.connect(self._handle_output_line)
            self.reader_thread.process_ended.connect(self._handle_process_exit)
            self.reader_thread.start()
            self.status_changed.emit(True)
        except Exception as e:  # noqa: BLE001
            self.log_received.emit(f"[ERR] Не удалось запустить tglock-cli: {e}")
            self.process = None
            self.status_changed.emit(False)

    def stop(self):
        self._pending_start = False
        if self.process and self.process.poll() is None:
            self.log_received.emit("[INFO] Остановка tglock-cli...")
            try:
                self.process.terminate()
                self.process.wait(timeout=3)
            except Exception:
                try:
                    self.process.kill()
                    self.process.wait(timeout=2)
                except Exception:
                    pass
        thread = self.reader_thread
        self.process = None
        if thread is not None and thread.isRunning():
            thread.wait(1500)
        self.reader_thread = None
        self.local_link = ""
        self.lan_link = ""
        self.link_updated.emit("", "")
        self.status_changed.emit(False)

    # ---------------------------------------------------------- разбор вывода ---
    def _handle_output_line(self, line: str):
        self.log_received.emit(line)
        match = re.search(r"(tg://proxy\?[^\s\"']+)", line)
        if not match:
            return
        raw_link = match.group(1).rstrip(".,;)")
        local_ip = get_local_ipv4()
        self.local_link = re.sub(r"server=[^&]+", "server=127.0.0.1", raw_link)
        self.lan_link = re.sub(r"server=[^&]+", f"server={local_ip}", raw_link)
        self.link_updated.emit(self.local_link, self.lan_link)

    def _handle_process_exit(self, code: int):
        if self.sender() is not self.reader_thread:
            return
        self.log_received.emit(f"[INFO] Процесс tglock-cli завершён (код {code}).")
        self.process = None
        self.reader_thread = None
        self.local_link = ""
        self.lan_link = ""
        self.link_updated.emit("", "")
        self.status_changed.emit(False)
