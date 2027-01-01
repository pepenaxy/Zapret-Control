# -*- coding: utf-8 -*-
"""Современный стеклянный диалог обновления оболочки Zapret Control (v2.2.2)."""

import html
import re
import time

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
)

import config
import icons
import theme
import updater
import visuals
from widgets import NeonProgressBar, TitleBar

_IMAGE_MD_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_IMAGE_HTML_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def clean_release_markdown(text: str) -> str:
    """Убрать markdown-картинки из тела релиза и лишние пустые строки."""
    cleaned = _IMAGE_MD_RE.sub("", text or "")
    cleaned = _IMAGE_HTML_RE.sub("", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _inline_markdown(text: str) -> str:
    """Экранировать и аккуратно преобразовать инлайн-markdown в безопасный HTML."""
    value = html.escape(text or "", quote=False)
    value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
    value = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", value)
    value = re.sub(r"__([^_]+)__", r"<b>\1</b>", value)
    value = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", value)
    # Убираем оставшиеся сырые маркеры, чтобы в окне не было «**» и «#».
    value = value.replace("**", "").replace("__", "").replace("*", "")
    return value


def release_notes_html(text: str, accent: str = None, accent2: str = None) -> str:
    """Превратить markdown-описание релиза в оформленный HTML без сырых # и *."""
    accent = accent or theme.DEFAULT_ACCENT
    accent2 = accent2 or theme.DEFAULT_ACCENT2
    cleaned = clean_release_markdown(text or "")
    lines = cleaned.splitlines()
    out = []
    open_list = None

    def close_list():
        nonlocal open_list
        if open_list:
            out.append(f"</{open_list}>")
            open_list = None

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            close_list()
            continue
        # Горизонтальные линии и остатки markdown-таблиц галереи пропускаем.
        if re.fullmatch(r"[-*_]{3,}", stripped):
            close_list()
            continue
        if stripped.startswith("|") and stripped.count("|") >= 2:
            close_list()
            continue
        heading = re.match(r"^(#{1,6})\s*(.+?)\s*#*$", stripped)
        if heading:
            close_list()
            level = len(heading.group(1))
            title = _inline_markdown(heading.group(2).strip())
            if level <= 2:
                out.append(
                    f'<div style="color:{accent}; font-size:12pt; font-weight:800; '
                    f'margin-top:11px; margin-bottom:4px;">{title}</div>'
                )
            else:
                out.append(
                    f'<div style="color:{accent2}; font-size:10.5pt; font-weight:700; '
                    f'margin-top:8px; margin-bottom:3px;">{title}</div>'
                )
            continue
        bullet = re.match(r"^(\s*)[-*•]\s+(.+)$", line)
        if bullet:
            indent = len(bullet.group(1)) >= 2
            if open_list != "ul":
                close_list()
                out.append(
                    '<ul style="margin-top:2px; margin-bottom:6px; margin-left:2px;">'
                )
                open_list = "ul"
            style = ' style="margin-left:16px; margin-bottom:4px;"' if indent else ' style="margin-bottom:4px;"'
            out.append(f"<li{style}>{_inline_markdown(bullet.group(2).strip())}</li>")
            continue
        numbered = re.match(r"^\s*\d+[.)]\s+(.+)$", stripped)
        if numbered:
            if open_list != "ol":
                close_list()
                out.append(
                    '<ol style="margin-top:2px; margin-bottom:6px; margin-left:2px;">'
                )
                open_list = "ol"
            out.append(
                f'<li style="margin-bottom:4px;">{_inline_markdown(numbered.group(1).strip())}</li>'
            )
            continue
        close_list()
        out.append(
            f'<p style="margin:4px 0; line-height:135%;">{_inline_markdown(stripped)}</p>'
        )

    close_list()
    if not out:
        out = [
            f'<div style="color:{accent}; font-size:12pt; font-weight:800; margin-bottom:4px;">Что нового</div>',
            '<ul style="margin-top:2px;"><li>Доступно новое обновление приложения.</li></ul>',
        ]
    body = "\n".join(out)
    return (
        "<html><body style=\"color:#E8EAF0; font-family:'Segoe UI'; font-size:10pt;\">"
        + body
        + "</body></html>"
    )


def format_megabytes(value) -> str:
    try:
        size = float(value or 0)
    except (TypeError, ValueError):
        return "0,0 МБ"
    return f"{size / (1024 * 1024):.1f} МБ".replace(".", ",")


class ShellUpdateThread(QThread):
    stage = Signal(str)
    progress = Signal(int, int, int)
    succeeded = Signal()
    failed = Signal(str)

    def __init__(self, info, parent=None):
        super().__init__(parent)
        self._info = info

    def run(self):
        try:
            updater.apply_shell_update(
                self._info,
                progress=self.stage.emit,
                progress_info=self.progress.emit,
            )
        except Exception as exc:  # noqa: BLE001 — ошибка показывается в диалоге
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit()


class UpdateDialog(QDialog):
    """Кибер-Glassmorphism окно обновления с ракетой, HTML-описанием и shimmer-прогрессом."""

    def __init__(self, info: updater.ShellUpdateInfo, parent=None):
        super().__init__(parent)
        self._info = info
        self._worker = None
        self._busy = False
        self._speed_t0 = None
        self._speed_last_done = 0
        self._speed_ema = 0.0
        self._last_done = 0

        settings = visuals.load_settings()
        colors = visuals.theme_colors(settings["theme"], settings.get("accent", ""))
        self._accent = colors["accent"]
        self._accent2 = colors["accent2"]

        self.setObjectName("updateDialog")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(660, 650)
        self.setWindowTitle("Обновление Zapret Control")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(0)

        card = QFrame()
        card.setObjectName("updateCard")
        glow = QGraphicsDropShadowEffect(card)
        glow.setBlurRadius(38)
        glow.setOffset(0, 0)
        glow_color = QColor(self._accent)
        glow_color.setAlpha(130)
        glow.setColor(glow_color)
        card.setGraphicsEffect(glow)
        outer.addWidget(card)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        self.title_bar = TitleBar("Обновление Zapret Control", "", with_gear=False, with_diag=False)
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.close_clicked.connect(self.reject)
        card_layout.addWidget(self.title_bar)

        content = QVBoxLayout()
        content.setContentsMargins(22, 8, 22, 20)
        content.setSpacing(11)

        # --- Hero: ракета + заголовок + плашка версии ---------------------------
        hero = QHBoxLayout()
        hero.setSpacing(14)

        icon_badge = QFrame()
        icon_badge.setObjectName("updateIconBadge")
        icon_badge.setFixedSize(68, 68)
        badge_layout = QVBoxLayout(icon_badge)
        badge_layout.setContentsMargins(0, 0, 0, 0)
        self.rocket_label = QLabel()
        self.rocket_label.setAlignment(Qt.AlignCenter)
        rocket_pix = icons.pixmap("rocket", self._accent, 38)
        if not rocket_pix.isNull():
            self.rocket_label.setPixmap(rocket_pix)
        badge_layout.addWidget(self.rocket_label)
        hero.addWidget(icon_badge, 0, Qt.AlignTop)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(5)
        self.title_label = QLabel("Доступно обновление")
        self.title_label.setObjectName("updateTitle")
        hero_text.addWidget(self.title_label)

        current = (getattr(config, "SHELL_VERSION", "") or "").strip()
        if current and current != info.version:
            version_text = f"v{current}   →   v{info.version}"
        else:
            version_text = f"v{info.version}"
        self.version_chip = QLabel(version_text)
        self.version_chip.setObjectName("updateVersion")
        self.version_chip.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        hero_text.addWidget(self.version_chip, 0, Qt.AlignLeft)

        subtitle = QLabel(
            "Новая версия оболочки Zapret Control. Приложение закроется, "
            "заменит исполняемый файл и перезапустится автоматически."
        )
        subtitle.setObjectName("hintText")
        subtitle.setWordWrap(True)
        hero_text.addWidget(subtitle)
        hero.addLayout(hero_text, 1)
        content.addLayout(hero)

        section_label = QLabel("ЧТО НОВОГО")
        section_label.setObjectName("updateSectionLabel")
        content.addWidget(section_label)

        self.notes_view = QTextBrowser()
        self.notes_view.setObjectName("releaseNotes")
        self.notes_view.setOpenExternalLinks(True)
        self.notes_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.notes_view.setMinimumHeight(236)
        self.notes_view.document().setDefaultStyleSheet(
            "body { color: #E8EAF0; font-family: 'Segoe UI'; font-size: 10pt; }"
            f"a {{ color: {self._accent}; }}"
            f"code {{ color: {self._accent2}; background-color: #171B24; }}"
            "li { margin-bottom: 4px; }"
        )
        self.notes_view.setHtml(
            release_notes_html(info.notes, self._accent, self._accent2)
        )
        content.addWidget(self.notes_view, 1)

        # --- Анимированный неоновый прогресс и статус ---------------------------
        self.progress_bar = NeonProgressBar(self._accent, self._accent2)
        self.progress_bar.setObjectName("updateProgress")
        self.progress_bar.setFixedHeight(24)
        self.progress_bar.setVisible(True)
        self.progress_bar.set_target(0, animate=False)
        content.addWidget(self.progress_bar)

        info_bits = []
        if info.asset_size:
            info_bits.append(f"размер {format_megabytes(info.asset_size)}")
        if getattr(info, "digest", ""):
            info_bits.append("SHA-256 проверяется")
        hint_suffix = (" · " + " · ".join(info_bits)) if info_bits else ""
        self.status_label = QLabel("Готово к загрузке" + hint_suffix)
        self.status_label.setObjectName("updateStatus")
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(20)
        content.addWidget(self.status_label)

        # --- Кнопки ------------------------------------------------------------
        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)
        buttons_row.addStretch(1)

        self.later_btn = QPushButton("Позже")
        self.later_btn.setObjectName("updateLater")
        self.later_btn.setCursor(Qt.PointingHandCursor)
        self.later_btn.setFocusPolicy(Qt.NoFocus)
        self.later_btn.setFixedHeight(40)
        self.later_btn.setMinimumWidth(110)
        self.later_btn.clicked.connect(self.reject)
        buttons_row.addWidget(self.later_btn)

        self.install_btn = QPushButton("Обновить сейчас")
        self.install_btn.setObjectName("updateInstall")
        self.install_btn.setCursor(Qt.PointingHandCursor)
        self.install_btn.setFocusPolicy(Qt.NoFocus)
        self.install_btn.setFixedHeight(40)
        self.install_btn.setMinimumWidth(190)
        self.install_btn.clicked.connect(self._start_install)
        buttons_row.addWidget(self.install_btn)
        content.addLayout(buttons_row)

        card_layout.addLayout(content, 1)

    def _start_install(self):
        if self._busy:
            return
        self._busy = True
        self._speed_t0 = None
        self._speed_last_done = 0
        self._speed_ema = 0.0
        self._last_done = 0
        self._set_buttons_enabled(False)
        self.progress_bar.set_target(0, animate=False)
        self._set_status("Подготовка к загрузке…")
        self._worker = ShellUpdateThread(self._info, self)
        self._worker.stage.connect(self._on_stage)
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(self._on_succeeded)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.install_btn.setEnabled(enabled)
        self.later_btn.setEnabled(enabled)

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.status_label.setText(text)

    def _on_stage(self, text: str) -> None:
        if not text:
            return
        # Во время байтового прогресса статус с мегабайтами и скоростью информативнее.
        if text.startswith("Скачивание оболочки…") and self._last_done > 0:
            return
        self._set_status(text)

    def _on_progress(self, pct: int, done: int, total: int) -> None:
        total = int(total or getattr(self._info, "asset_size", 0) or 0)
        pct = max(0, min(100, int(pct)))
        done = int(done or 0)
        self._last_done = done
        self.progress_bar.set_target(pct)
        now = time.monotonic()
        if self._speed_t0 is None:
            self._speed_t0 = now
            self._speed_last_done = done
        else:
            elapsed = now - self._speed_t0
            if elapsed >= 0.2:
                inst = max(0.0, (done - self._speed_last_done) / elapsed)
                if self._speed_ema <= 0:
                    self._speed_ema = inst
                else:
                    self._speed_ema = 0.7 * self._speed_ema + 0.3 * inst
                self._speed_t0 = now
                self._speed_last_done = done
        done_mb = format_megabytes(done)
        if total:
            size_part = f"{done_mb} / {format_megabytes(total)}"
        else:
            size_part = done_mb
        speed_part = f" · {format_megabytes(self._speed_ema)}/с" if self._speed_ema > 0 else ""
        self._set_status(f"Загрузка обновления… {pct}% · {size_part}{speed_part}")

    def _on_succeeded(self) -> None:
        self.progress_bar.set_target(100)
        self._set_status("Обновление скачано. Перезапуск приложения…")
        QTimer.singleShot(700, self.accept)

    def _on_failed(self, message: str) -> None:
        self._busy = False
        self._set_buttons_enabled(True)
        self._set_status(f"Ошибка обновления: {message}", error=True)
        self._worker = None

    def reject(self) -> None:
        if self._busy:
            return
        super().reject()
