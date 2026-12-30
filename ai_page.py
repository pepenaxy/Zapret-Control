# -*- coding: utf-8 -*-
"""Страница «ИИ-Агент» единого окна Zapret Control.

Возможности:
  * OpenRouter API (по умолчанию) и Google Gemini API, редактируемая модель;
  * браузерные заголовки для OpenRouter (обход Cloudflare 403);
  * агентский режим: разбор JSON-действий из ответа модели и выполнение
    PowerShell/Python/cmd-команд, запуск программ, сайтов и настроек Windows.
"""

import html

from PySide6.QtCore import QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import icons
import theme
import visuals
from agent_runner import (
    action_preview,
    clean_text_without_actions,
    execute_action,
    extract_actions,
    format_results_summary,
)
from ai_api import (
    DEFAULT_PROVIDER,
    PROVIDER_ORDER,
    PROVIDERS,
    SYSTEM_PROMPT,
    request_gemini,
    request_groq,
    request_mistral,
    request_openai_compatible,
    request_openrouter,
    request_pollinations,
)
from logger import log_event

MAX_AGENT_STEPS = 4
HISTORY_LIMIT = 16


class RequestWorker(QThread):
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, provider: str, api_key: str, model: str, messages: list, parent=None):
        super().__init__(parent)
        self._provider = provider
        self._api_key = api_key
        self._model = model
        self._messages = messages

    def run(self):
        try:
            if self._provider == "gemini":
                answer = request_gemini(
                    self._api_key, self._model, messages=self._messages
                )
            elif self._provider == "openrouter":
                answer = request_openrouter(
                    self._api_key, self._model, messages=self._messages
                )
            else:
                answer = request_openai_compatible(
                    self._provider, self._api_key, self._model, messages=self._messages
                )
            self.succeeded.emit(answer)
        except Exception as exc:  # noqa: BLE001 — текст ошибки показывается в чате
            self.failed.emit(str(exc))


class ActionWorker(QThread):
    finished_actions = Signal(list)

    def __init__(self, actions: list, parent=None):
        super().__init__(parent)
        self._actions = actions

    def run(self):
        results = []
        for action in self._actions:
            try:
                results.append(execute_action(action))
            except Exception as exc:  # noqa: BLE001
                results.append({
                    "action": str(action.get("action") or "action"),
                    "description": str(action.get("description") or action.get("action") or "Действие"),
                    "ok": False,
                    "output": f"Ошибка выполнения: {exc}",
                })
        self.finished_actions.emit(results)


class DevOverlay(QWidget):
    """Прозрачный для кликов оверлей с диагональным штампом «В РАЗРАБОТКЕ»."""

    TITLE = "В РАЗРАБОТКЕ"
    SUBTITLE = "Модуль ПК-агента готовится к обновлению"

    def __init__(self, accent: str = theme.DEFAULT_ACCENT, parent=None):
        super().__init__(parent)
        self._accent = QColor(accent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.NoFocus)

    def set_accent(self, accent: str) -> None:
        color = QColor(accent)
        if color.isValid():
            self._accent = color
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        w = float(self.width())
        h = float(self.height())
        if w < 40 or h < 40:
            painter.end()
            return

        accent = self._accent
        r, g, b = accent.red(), accent.green(), accent.blue()
        painter.translate(w / 2.0, h / 2.0)
        painter.rotate(45)

        band_w = max(360.0, min(float(max(w, h)) * 0.96, 680.0))
        band_h = max(108.0, min(h * 0.24, 148.0))
        rect = QRectF(-band_w / 2.0, -band_h / 2.0, band_w, band_h)

        # Лёгкое неоновое свечение вокруг ленты
        painter.setBrush(Qt.NoBrush)
        for width, alpha in ((28, 16), (18, 28), (10, 46)):
            pen = QPen(QColor(r, g, b, alpha), float(width))
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawRoundedRect(rect, 14.0, 14.0)

        # Полупрозрачная тёмная лента
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(7, 9, 16, 212))
        painter.drawRoundedRect(rect, 14.0, 14.0)

        # Двойная неоновая рамка в цвет акцента
        painter.setPen(QPen(QColor(r, g, b, 235), 2.4))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(rect, 14.0, 14.0)
        inner = rect.adjusted(7.0, 7.0, -7.0, -7.0)
        painter.setPen(QPen(QColor(r, g, b, 125), 1.2))
        painter.drawRoundedRect(inner, 9.0, 9.0)

        # Крупный жирный заголовок с разрядкой букв и свечением
        title_size = max(24, int(band_h * 0.33))
        title_font = QFont(self.font())
        title_font.setBold(True)
        title_font.setPixelSize(title_size)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, title_size * 0.12)
        painter.setFont(title_font)
        title_rect = QRectF(-band_w / 2.0, -band_h / 2.0 + band_h * 0.08, band_w, band_h * 0.52)
        for dx, dy in ((-1.2, 0.0), (1.2, 0.0), (0.0, 1.2), (0.0, -1.2)):
            painter.setPen(QColor(min(255, r + 40), min(255, g + 40), min(255, b + 40), 70))
            painter.drawText(title_rect.translated(dx, dy), Qt.AlignCenter, self.TITLE)
        painter.setPen(QColor(min(255, r + 95), min(255, g + 95), min(255, b + 95)))
        painter.drawText(title_rect, Qt.AlignCenter, self.TITLE)

        # Мелкая подпись под заголовком
        sub_size = max(10, int(title_size * 0.34))
        sub_font = QFont(self.font())
        sub_font.setPixelSize(sub_size)
        sub_font.setBold(False)
        sub_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        painter.setFont(sub_font)
        painter.setPen(QColor(226, 232, 240, 205))
        sub_rect = QRectF(-band_w / 2.0, band_h * 0.06, band_w, band_h * 0.36)
        painter.drawText(sub_rect, Qt.AlignCenter, self.SUBTITLE)
        painter.end()


class AiPage(QWidget):
    def __init__(self, settings: dict = None, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._busy = False
        self._loading = False
        self._under_development = True
        self._workers = []
        self._theme_id = visuals.DEFAULT_THEME
        self._accent_override = ""
        self._history = []
        self._agent_steps = 0
        self._connection = None

        # Вся вёрстка страницы остаётся на месте, но приглушается эффектом прозрачности
        self._content = QWidget(self)
        self._content.setObjectName("aiContent")
        self._content.setAttribute(Qt.WA_TranslucentBackground, True)
        self._dim_effect = QGraphicsOpacityEffect(self._content)
        self._dim_effect.setOpacity(0.35)
        self._content.setGraphicsEffect(self._dim_effect)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._content)

        self._build_ui()

        # Оверлей-штамп поверх содержимого, не перехватывает клики
        self._overlay = DevOverlay(theme.DEFAULT_ACCENT, self)
        self._overlay.setGeometry(self.rect())
        self._overlay.raise_()

        self._apply_development_lock()
        self.set_data(settings if settings is not None else visuals.load_settings())
        self._overlay.set_accent(self._accent_hex())
        self._append_message(
            "assistant",
            "ИИ-Агент готов к работе. По умолчанию выбран Pollinations AI — API Key не нужен, "
            "можно сразу писать запрос. Я могу открывать программы и сайты, выполнять скрипты "
            "PowerShell/Python и управлять настройками Windows на этом ПК. Опишите задачу.",
        )

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self._content)
        outer.setContentsMargins(22, 8, 22, 16)
        outer.setSpacing(10)

        # --- Карточка настроек подключения ------------------------------------
        settings_card = QFrame()
        settings_card.setObjectName("card")
        settings_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        settings_layout = QVBoxLayout(settings_card)
        settings_layout.setContentsMargins(14, 12, 14, 12)
        settings_layout.setSpacing(10)

        title = QLabel("Подключение к ИИ")
        title.setObjectName("cardTitle")
        settings_layout.addWidget(title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)

        provider_label = QLabel("Провайдер")
        provider_label.setObjectName("rowTitle")
        provider_label.setMinimumWidth(84)
        self.provider_combo = QComboBox()
        self.provider_combo.setObjectName("aiCombo")
        self.provider_combo.setCursor(Qt.PointingHandCursor)
        self.provider_combo.setMinimumWidth(300)
        self.provider_combo.setMaximumWidth(420)
        for pid in PROVIDER_ORDER:
            self.provider_combo.addItem(PROVIDERS[pid]["label"], pid)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        grid.addWidget(provider_label, 0, 0)
        grid.addWidget(self.provider_combo, 0, 1, Qt.AlignLeft)

        key_label = QLabel("API Key")
        key_label.setObjectName("rowTitle")
        self.key_edit = QLineEdit()
        self.key_edit.setObjectName("field")
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("Вставьте API Key выбранного провайдера")
        self.key_edit.setClearButtonEnabled(False)
        self.key_edit.textChanged.connect(lambda _text: self._key_timer.start())
        self.key_edit.editingFinished.connect(self._save_connection)
        grid.addWidget(key_label, 1, 0)
        grid.addWidget(self.key_edit, 1, 1)

        model_label = QLabel("Модель")
        model_label.setObjectName("rowTitle")
        self.model_combo = QComboBox()
        self.model_combo.setObjectName("aiCombo")
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model_combo.setCursor(Qt.PointingHandCursor)
        self.model_combo.setMinimumWidth(260)
        self.model_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.model_combo.currentTextChanged.connect(self._on_model_changed)
        if self.model_combo.lineEdit() is not None:
            self.model_combo.lineEdit().setAlignment(Qt.AlignLeft)
            self.model_combo.lineEdit().editingFinished.connect(self._save_connection)
        grid.addWidget(model_label, 2, 0)
        grid.addWidget(self.model_combo, 2, 1)

        settings_layout.addLayout(grid)
        outer.addWidget(settings_card)

        self._key_timer = QTimer(self)
        self._key_timer.setSingleShot(True)
        self._key_timer.setInterval(600)
        self._key_timer.timeout.connect(self._save_connection)

        # --- Центральное окно истории диалога ----------------------------------
        chat_box = QFrame()
        chat_box.setObjectName("chatBox")
        chat_layout = QVBoxLayout(chat_box)
        chat_layout.setContentsMargins(0, 0, 0, 0)
        self.chat_view = QTextBrowser()
        self.chat_view.setObjectName("chatView")
        self.chat_view.setOpenExternalLinks(False)
        self.chat_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.chat_view.setMinimumHeight(170)
        chat_layout.addWidget(self.chat_view)
        outer.addWidget(chat_box, 1)

        # --- Нижняя панель ввода запроса ---------------------------------------
        self.status_label = QLabel("")
        self.status_label.setObjectName("message")
        self.status_label.setWordWrap(True)
        outer.addWidget(self.status_label)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.input_edit = QLineEdit()
        self.input_edit.setObjectName("field")
        self.input_edit.setPlaceholderText("Введите задачу для ИИ-Агента…")
        self.input_edit.returnPressed.connect(self._on_send)
        input_row.addWidget(self.input_edit, 1)

        self.send_btn = QPushButton("Отправить")
        self.send_btn.setObjectName("accent")
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.setIcon(icons.icon("send", "#FFFFFF", 16))
        self.send_btn.setIconSize(QSize(16, 16))
        self.send_btn.setMinimumWidth(132)
        self.send_btn.clicked.connect(self._on_send)
        input_row.addWidget(self.send_btn, 0)
        outer.addLayout(input_row)

    # ------------------------------------------------------------- данные ---
    def set_data(self, settings: dict) -> None:
        self._loading = True
        try:
            data = dict(settings or {})
            provider = data.get("ai_provider") or visuals.DEFAULT_AI_PROVIDER or DEFAULT_PROVIDER
            if provider not in PROVIDERS:
                provider = DEFAULT_PROVIDER
            index = self.provider_combo.findData(provider)
            self.provider_combo.setCurrentIndex(index if index >= 0 else 0)
            model = (data.get("ai_model") or "").strip() or PROVIDERS[provider]["default_model"]
            self._populate_models(provider, model)
            self._update_key_placeholder(provider)
            self.key_edit.setText(data.get("ai_api_key", "") or "")
            self._theme_id = data.get("theme", visuals.DEFAULT_THEME)
            self._accent_override = data.get("accent", "") or ""
        finally:
            self._loading = False
        overlay = getattr(self, "_overlay", None)
        if overlay is not None:
            overlay.set_accent(self._accent_hex())
        if self._under_development:
            self._apply_development_lock()

    def set_visual(self, theme_id: str, accent_override: str = "") -> None:
        self._theme_id = theme_id
        self._accent_override = accent_override or ""
        overlay = getattr(self, "_overlay", None)
        if overlay is not None:
            overlay.set_accent(self._accent_hex())

    def _apply_development_lock(self) -> None:
        """Временно блокирует все поля и кнопки страницы «ИИ-Агент»."""
        for widget in (
            self.provider_combo,
            self.key_edit,
            self.model_combo,
            self.input_edit,
            self.send_btn,
        ):
            widget.setEnabled(False)
        timer = getattr(self, "_key_timer", None)
        if timer is not None:
            timer.stop()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        overlay = getattr(self, "_overlay", None)
        if overlay is not None:
            overlay.setGeometry(self.rect())
            overlay.raise_()

    def showEvent(self, event):
        super().showEvent(event)
        overlay = getattr(self, "_overlay", None)
        if overlay is not None:
            overlay.setGeometry(self.rect())
            overlay.raise_()

    def _update_key_placeholder(self, provider: str) -> None:
        if provider == "pollinations":
            self.key_edit.setPlaceholderText("Ключ не требуется — можно сразу писать запрос")
        else:
            self.key_edit.setPlaceholderText("Вставьте API Key выбранного провайдера")

    def _populate_models(self, provider: str, model: str = "") -> None:
        info = PROVIDERS.get(provider) or PROVIDERS[DEFAULT_PROVIDER]
        model = (model or info["default_model"]).strip() or info["default_model"]
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(info["models"])
        if self.model_combo.findText(model) < 0:
            self.model_combo.addItem(model)
        self.model_combo.setCurrentText(model)
        self.model_combo.blockSignals(False)

    def _on_provider_changed(self, _index: int) -> None:
        if self._loading:
            return
        provider = self.provider_combo.currentData() or DEFAULT_PROVIDER
        info = PROVIDERS.get(provider, PROVIDERS[DEFAULT_PROVIDER])
        # При смене провайдера всегда подставляем первую рекомендуемую модель
        models = info.get("models") or []
        model = models[0] if models else info["default_model"]
        self._loading = True
        try:
            self._populate_models(provider, model)
            self._update_key_placeholder(provider)
        finally:
            self._loading = False
        self._save_connection()
        log_event(f"ИИ-Агент: выбран провайдер {info['label']}", "info")

    def _on_model_changed(self, _text: str) -> None:
        if self._loading:
            return
        self._save_connection()

    def _save_connection(self) -> None:
        if self._loading or not hasattr(self, "key_edit"):
            return
        provider = self.provider_combo.currentData() or DEFAULT_PROVIDER
        info = PROVIDERS.get(provider, PROVIDERS[DEFAULT_PROVIDER])
        model = self.model_combo.currentText().strip() or info["default_model"]
        data = visuals.load_settings()
        data["ai_provider"] = provider
        data["ai_api_key"] = self.key_edit.text().strip()
        data["ai_model"] = model
        visuals.save_settings(data)

    # --------------------------------------------------------------- чат ---
    def _accent_hex(self) -> str:
        try:
            return visuals.theme_colors(self._theme_id, self._accent_override)["accent"]
        except Exception:  # noqa: BLE001
            return theme.DEFAULT_ACCENT

    def _append_message(self, role: str, text: str) -> None:
        accent = self._accent_hex()
        if role == "user":
            label, color = "Вы", accent
        elif role == "error":
            label, color = "Ошибка", theme.DANGER
        elif role == "action":
            label, color = "Действие", "#FBBF24"
        elif role == "result_ok":
            label, color = "Результат", "#34D399"
        elif role == "result_error":
            label, color = "Ошибка действия", theme.DANGER
        elif role == "system":
            label, color = "Система", theme.MUTED
        else:
            label, color = "ИИ-Агент", "#34D399"
        body = html.escape(text).replace("\n", "<br>")
        block = (
            f'<div style="margin-top: 10px;">'
            f'<span style="color: {color}; font-weight: 700;">{label}</span><br>'
            f'<span style="color: #E8EAF0;">{body}</span>'
            f'</div>'
        )
        cursor = self.chat_view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if not self.chat_view.document().isEmpty():
            cursor.insertBlock()
        cursor.insertHtml(block)
        self.chat_view.setTextCursor(cursor)
        scrollbar = self.chat_view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.status_label.setText(text)

    def _set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self.send_btn.setEnabled(False if self._under_development else not busy)
        self.send_btn.setText("Работаю…" if busy else "Отправить")
        self.input_edit.setEnabled(False if self._under_development else not busy)

    def _finish_busy(self, status_text: str, error: bool = False) -> None:
        self._set_busy(False)
        self._connection = None
        self._agent_steps = 0
        self._set_status(status_text, error=error)

    def _on_send(self) -> None:
        if self._busy:
            return
        prompt = self.input_edit.text().strip()
        if not prompt:
            self._set_status("Введите запрос.", error=True)
            return

        provider = self.provider_combo.currentData() or DEFAULT_PROVIDER
        info = PROVIDERS.get(provider, PROVIDERS[DEFAULT_PROVIDER])
        model = self.model_combo.currentText().strip() or info["default_model"]
        api_key = self.key_edit.text().strip()
        self._save_connection()
        if provider == "pollinations":
            # Pollinations не требует ключа; не отправляем сохранённый ключ другого провайдера
            api_key = ""

        self._append_message("user", prompt)
        self.input_edit.clear()

        if not api_key and provider != "pollinations":
            self._append_message(
                "error",
                "API Key не указан. Введите ключ в карточке подключения выше и повторите отправку.",
            )
            self._set_status("API Key не указан.", error=True)
            return

        self._history.append({"role": "user", "content": prompt})
        self._agent_steps = 0
        self._connection = (provider, api_key, model, info["label"])
        self._set_busy(True)
        self._set_status(f"Запрос к {info['label']} · {model}…")
        log_event(f"ИИ-Агент: запрос к {info['label']} ({model})", "info")
        self._start_model_request()

    def _start_model_request(self) -> None:
        if not self._connection:
            return
        provider, api_key, model, _label = self._connection
        recent = self._history[-HISTORY_LIMIT:]
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + [
            {"role": item["role"], "content": item["content"]} for item in recent
        ]
        worker = RequestWorker(provider, api_key, model, messages, self)
        worker.succeeded.connect(self._on_reply)
        worker.failed.connect(self._on_request_failed)
        self._track(worker)
        worker.start()

    def _on_reply(self, answer: str) -> None:
        actions, spans = extract_actions(answer)
        cleaned = clean_text_without_actions(answer, spans)

        if actions:
            if self._agent_steps >= MAX_AGENT_STEPS:
                self._history.append({"role": "assistant", "content": answer})
                if cleaned:
                    self._append_message("assistant", cleaned)
                self._append_message(
                    "error",
                    "Достигнут лимит автоматических шагов агента. Уточните задачу.",
                )
                self._finish_busy("Лимит шагов агента исчерпан.", error=True)
                return

            self._history.append({"role": "assistant", "content": answer})
            if cleaned:
                self._append_message("assistant", cleaned)
            for action in actions:
                self._append_message("action", action_preview(action))
                log_event(
                    f"ИИ-Агент: действие {action.get('action')} — "
                    f"{action.get('description') or 'без описания'}",
                    "info",
                )
            self._agent_steps += 1
            first = actions[0]
            desc = first.get("description") or first.get("action") or "действие"
            self._set_status(f"Выполняю действие ({self._agent_steps}): {desc}…")
            worker = ActionWorker(actions, self)
            worker.finished_actions.connect(self._on_actions_done)
            self._track(worker)
            worker.start()
            return

        self._history.append({"role": "assistant", "content": answer})
        self._append_message("assistant", answer)
        self._finish_busy("Ответ получен.")
        log_event("ИИ-Агент: ответ получен", "info")

    def _on_actions_done(self, results: list) -> None:
        for result in results:
            role = "result_ok" if result.get("ok") else "result_error"
            header = result.get("description") or result.get("action") or "Действие"
            action_name = result.get("action") or "action"
            self._append_message(role, f"{header} [{action_name}]\n{result.get('output', '')}")
            if result.get("ok"):
                log_event(f"ИИ-Агент: действие «{header}» выполнено", "ok")
            else:
                log_event(f"ИИ-Агент: ошибка действия «{header}»: {result.get('output', '')}", "error")

        summary = format_results_summary(results)
        self._history.append({
            "role": "user",
            "content": "Результат выполнения действий на ПК:\n" + summary,
        })
        self._set_status("Агент анализирует результат…")
        self._start_model_request()

    def _on_request_failed(self, message: str) -> None:
        self._append_message("error", message)
        self._finish_busy("Не удалось получить ответ.", error=True)
        log_event(f"ИИ-Агент: ошибка запроса — {message}", "error")

    # ------------------------------------------------------------ утилиты ---
    def _track(self, worker: QThread) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)
