# -*- coding: utf-8 -*-
"""Страница «Клавиши» — настройка глобальных горячих клавиш Apex.

Позволяет включить/выключить регистрацию комбинаций, назначить свои
сочетания для действий «Включить / выключить службу» и «Перезапустить
текущий профиль», сбросить их по умолчанию и видеть статус регистрации.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import config
import hotkeys as hotkeys_mod
import theme
from logger import log_event
from widgets import SegmentedControl

OK_COLOR = "#34D399"
ERR_COLOR = theme.DANGER


class HotkeysPage(QWidget):
    """Вкладка «Клавиши»: переключатель регистрации, поля сочетаний, сброс и статус."""

    settings_changed = Signal(dict)   # {"hotkeys_enabled", "hotkey_toggle", "hotkey_restart"}

    def __init__(self, settings: dict = None, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._settings = dict(settings or {})
        self._toggle_seq = (
            hotkeys_mod.normalize_hotkey(self._settings.get("hotkey_toggle", ""))
            or hotkeys_mod.DEFAULT_TOGGLE_SEQUENCE
        )
        self._restart_seq = (
            hotkeys_mod.normalize_hotkey(self._settings.get("hotkey_restart", ""))
            or hotkeys_mod.DEFAULT_RESTART_SEQUENCE
        )
        self._enabled = bool(self._settings.get("hotkeys_enabled", True))
        self._status_error = False

        self._build_ui()
        self.set_settings(dict(self._settings))

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea(self)
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)

        container = QWidget()
        container.setObjectName("pageScrollContent")
        container.setAttribute(Qt.WA_TranslucentBackground, True)
        content = QVBoxLayout(container)
        content.setContentsMargins(22, 8, 22, 14)
        content.setSpacing(10)
        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

        # --- Карточка регистрации ------------------------------------------------
        reg_card = QFrame()
        reg_card.setObjectName("card")
        reg_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        reg_layout = QVBoxLayout(reg_card)
        reg_layout.setContentsMargins(14, 12, 14, 12)
        reg_layout.setSpacing(10)

        reg_title = QLabel("Глобальные горячие клавиши")
        reg_title.setObjectName("cardTitle")
        reg_layout.addWidget(reg_title)

        reg_row = QHBoxLayout()
        reg_row.setSpacing(10)
        reg_label = QLabel("Регистрировать глобальные горячие клавиши")
        reg_label.setObjectName("rowTitle")
        reg_label.setWordWrap(True)
        self.enabled_seg = SegmentedControl([("off", "ВЫКЛ"), ("on", "ВКЛ")])
        self.enabled_seg.setMinimumWidth(150)
        self.enabled_seg.changed.connect(self._on_enabled_seg_changed)
        reg_row.addWidget(reg_label, 1)
        reg_row.addWidget(self.enabled_seg)
        reg_layout.addLayout(reg_row)

        reg_hint = QLabel(
            "Комбинации работают в любой программе, пока Apex запущен. Изменения применяются сразу."
        )
        reg_hint.setObjectName("hintText")
        reg_hint.setWordWrap(True)
        reg_layout.addWidget(reg_hint)
        content.addWidget(reg_card)

        # --- Карточка назначения клавиш -------------------------------------------
        actions_card = QFrame()
        actions_card.setObjectName("card")
        actions_layout = QVBoxLayout(actions_card)
        actions_layout.setContentsMargins(14, 12, 14, 12)
        actions_layout.setSpacing(10)

        actions_title = QLabel("Назначение клавиш")
        actions_title.setObjectName("cardTitle")
        actions_layout.addWidget(actions_title)

        toggle_row = QHBoxLayout()
        toggle_row.setSpacing(10)
        toggle_label = QLabel("Включить / выключить службу")
        toggle_label.setObjectName("rowTitle")
        toggle_label.setWordWrap(True)
        self.toggle_edit = self._make_sequence_edit(
            "Нажмите поле и введите желаемое сочетание клавиш"
        )
        self.toggle_edit.editingFinished.connect(lambda: self._on_sequence_edited("toggle"))
        toggle_row.addWidget(toggle_label, 1)
        toggle_row.addWidget(self.toggle_edit, 0, Qt.AlignVCenter)
        actions_layout.addLayout(toggle_row)

        restart_row = QHBoxLayout()
        restart_row.setSpacing(10)
        restart_label = QLabel("Перезапустить текущий профиль")
        restart_label.setObjectName("rowTitle")
        restart_label.setWordWrap(True)
        self.restart_edit = self._make_sequence_edit(
            "Нажмите поле и введите желаемое сочетание клавиш"
        )
        self.restart_edit.editingFinished.connect(lambda: self._on_sequence_edited("restart"))
        restart_row.addWidget(restart_label, 1)
        restart_row.addWidget(self.restart_edit, 0, Qt.AlignVCenter)
        actions_layout.addLayout(restart_row)

        seq_hint = QLabel(
            "Кликните в поле и нажмите нужное сочетание на клавиатуре. Допустимы комбинации "
            "с Ctrl / Alt / Shift / Win, а также одиночные F1–F12 и Pause; "
            "одиночные буквы и цифры без модификатора запрещены."
        )
        seq_hint.setObjectName("hintText")
        seq_hint.setWordWrap(True)
        actions_layout.addWidget(seq_hint)

        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)
        self.reset_btn = QPushButton("Сбросить по умолчанию")
        self.reset_btn.setObjectName("secondary")
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        self.reset_btn.setFocusPolicy(Qt.NoFocus)
        self.reset_btn.clicked.connect(self._on_reset_clicked)
        buttons_row.addWidget(self.reset_btn, 0, Qt.AlignLeft)
        buttons_row.addStretch(1)
        actions_layout.addLayout(buttons_row)

        self.status_label = QLabel("")
        self.status_label.setObjectName("hintText")
        self.status_label.setWordWrap(True)
        actions_layout.addWidget(self.status_label)
        content.addWidget(actions_card)
        content.addStretch(1)

    # ------------------------------------------------------------ элементы ---
    def _make_sequence_edit(self, tooltip: str) -> QKeySequenceEdit:
        """Поле ввода комбинации: видимый кликабельный прямоугольник 184×36."""
        edit = QKeySequenceEdit()
        edit.setObjectName("hotkeyField")
        edit.setAttribute(Qt.WA_StyledBackground, True)
        edit.setMinimumWidth(184)
        edit.setFixedHeight(36)
        edit.setCursor(Qt.PointingHandCursor)
        edit.setToolTip(tooltip)
        layout = edit.layout()
        if layout is not None:
            layout.setContentsMargins(0, 0, 0, 0)
        inner = edit.findChild(QLineEdit)
        if inner is not None:
            inner.setAlignment(Qt.AlignCenter)
            inner.setCursor(Qt.IBeamCursor)
            inner.setFixedHeight(36)
        return edit

    # ------------------------------------------------------------------ API ---
    def set_settings(self, data: dict) -> None:
        """Обновить поля страницы из настроек без эмита сигналов."""
        self._settings = dict(data or {})
        self._toggle_seq = (
            hotkeys_mod.normalize_hotkey(self._settings.get("hotkey_toggle", ""))
            or hotkeys_mod.DEFAULT_TOGGLE_SEQUENCE
        )
        self._restart_seq = (
            hotkeys_mod.normalize_hotkey(self._settings.get("hotkey_restart", ""))
            or hotkeys_mod.DEFAULT_RESTART_SEQUENCE
        )
        self._enabled = bool(self._settings.get("hotkeys_enabled", True))
        self.enabled_seg.blockSignals(True)
        self.enabled_seg.set_value("on" if self._enabled else "off", emit=False)
        self.enabled_seg.blockSignals(False)
        self._set_edit_sequence(self.toggle_edit, self._toggle_seq)
        self._set_edit_sequence(self.restart_edit, self._restart_seq)

    def set_registration_result(self, enabled: bool, errors: dict) -> None:
        """Показать статус регистрации: зелёный при активных, красный при занятых."""
        errors = dict(errors or {})
        if not enabled:
            self._set_status("Глобальные горячие клавиши выключены", error=False, muted=True)
            return
        if errors:
            parts = [str(msg) for msg in errors.values() if msg]
            text = " · ".join(parts) if parts else "Не удалось зарегистрировать горячие клавиши"
            self._set_status(text, error=True)
            return
        text = (
            f"Активны: {self._toggle_seq} — включить/выключить службу · "
            f"{self._restart_seq} — перезапустить текущий профиль"
        )
        self._set_status(text, error=False)

    def current_settings(self) -> dict:
        return {
            "hotkeys_enabled": bool(self._enabled),
            "hotkey_toggle": self._toggle_seq,
            "hotkey_restart": self._restart_seq,
        }

    # -------------------------------------------------------------- внутреннее ---
    @staticmethod
    def _set_edit_sequence(edit: QKeySequenceEdit, seq_text: str) -> None:
        edit.blockSignals(True)
        try:
            edit.setKeySequence(
                QKeySequence(seq_text, QKeySequence.SequenceFormat.PortableText)
            )
        finally:
            edit.blockSignals(False)

    @staticmethod
    def _edit_sequence_text(edit: QKeySequenceEdit) -> str:
        seq = edit.keySequence()
        return seq.toString(QKeySequence.SequenceFormat.PortableText).strip()

    def _set_status(self, text: str, error: bool = False, muted: bool = False) -> None:
        self._status_error = bool(error)
        color = ERR_COLOR if error else (theme.MUTED if muted else OK_COLOR)
        self.status_label.setStyleSheet(f"color: {color};")
        self.status_label.setText(text)

    def _emit_changed(self) -> None:
        self.settings_changed.emit(self.current_settings())

    def _on_enabled_seg_changed(self, value: str) -> None:
        enabled = value == "on"
        if enabled == self._enabled:
            return
        self._enabled = enabled
        log_event("Глобальные горячие клавиши: " + ("включены" if enabled else "выключены"), "info")
        self._emit_changed()

    def _on_sequence_edited(self, action: str) -> None:
        edit = self.toggle_edit if action == "toggle" else self.restart_edit
        current = self._toggle_seq if action == "toggle" else self._restart_seq
        raw = self._edit_sequence_text(edit)
        if not raw:
            # Пустое поле — вернуть текущую комбинацию.
            self._set_edit_sequence(edit, current)
            return
        canonical, err = hotkeys_mod.validate_hotkey(raw)
        if err:
            self._set_edit_sequence(edit, current)
            self._set_status(
                f"{err}. Возвращено: {current}", error=True
            )
            return
        other = self._restart_seq if action == "toggle" else self._toggle_seq
        other_name = "«Перезапустить текущий профиль»" if action == "toggle" else "«Включить / выключить службу»"
        if canonical == other:
            self._set_edit_sequence(edit, current)
            self._set_status(
                f"Сочетание [{canonical}] уже назначено для действия {other_name}. Выберите другое",
                error=True,
            )
            return
        if canonical == current:
            return
        if action == "toggle":
            self._toggle_seq = canonical
        else:
            self._restart_seq = canonical
        self._set_edit_sequence(edit, canonical)
        log_event(f"Горячая клавиша назначена: {canonical}", "info")
        self._emit_changed()

    def _on_reset_clicked(self) -> None:
        self._toggle_seq = hotkeys_mod.DEFAULT_TOGGLE_SEQUENCE
        self._restart_seq = hotkeys_mod.DEFAULT_RESTART_SEQUENCE
        self._set_edit_sequence(self.toggle_edit, self._toggle_seq)
        self._set_edit_sequence(self.restart_edit, self._restart_seq)
        log_event("Горячие клавиши сброшены по умолчанию", "info")
        self._emit_changed()
