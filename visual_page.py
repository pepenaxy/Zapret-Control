# -*- coding: utf-8 -*-
"""Страница «Оформление» единого окна Apex.

Только визуальные параметры:
  * Aurora Flow (переливающийся фон) и новогодний режим (снежинки);
  * пресеты темы фона и цвет акцента;
  * стиль кнопки включения (PowerButton);
  * шрифт, размер и цвет текста.
Системные настройки (автозапуск, трей, папка установки) находятся в отдельном
модальном окне «Системные настройки» под кнопкой с шестерёнкой.
"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import config
import sound_manager
import theme
import visuals
from logger import log_event
from widgets import AccentPicker, SegmentedControl, ThemePicker

POWER_STYLE_HINTS = {
    "neon": "Неоновое кольцо: вращающаяся дуга, искра и расходящиеся волны ripple.",
    "pulse": "Кибер-радар: концентрические пульсирующие кольца и плавное неоновое дыхание.",
    "reactor": "Энергоядро: двойные встречные дуги вращения и яркое пульсирующее ядро.",
    "anime": "Цензор-тян: живой анимированный спрайт и выпуклая кнопка на лампе — «БАН ВСЕХ» / «РАЗБАН».",
}


class VisualPage(QWidget):
    visual_changed = Signal(dict)

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._data = dict(settings)
        self._build_ui()
        self.set_data(self._data)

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
        self._scroll = scroll
        outer.addWidget(scroll, 1)

        # --- Карточка «Фон и эффекты» -----------------------------------------
        visual_card = QFrame()
        visual_card.setObjectName("card")
        visual_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        visual_layout = QVBoxLayout(visual_card)
        visual_layout.setContentsMargins(14, 12, 14, 12)
        visual_layout.setSpacing(10)

        visual_title = QLabel("Фон и эффекты")
        visual_title.setObjectName("cardTitle")
        visual_layout.addWidget(visual_title)

        self.anim_seg = self._add_row(
            visual_layout, "Живой фон (анимация)", [("off", "ВЫКЛ"), ("on", "ВКЛ")], width=150
        )
        self.anim_seg.changed.connect(self._on_animated)

        bg_row = QHBoxLayout()
        bg_row.setSpacing(10)
        bg_label = QLabel("Тип живого фона")
        bg_label.setObjectName("rowTitle")
        self.bg_combo = QComboBox()
        self.bg_combo.setObjectName("powerStyleCombo")
        self.bg_combo.setCursor(Qt.PointingHandCursor)
        for key, label in visuals.BACKGROUND_TYPES:
            self.bg_combo.addItem(label, key)
        self.bg_combo.setFixedWidth(280)
        self.bg_combo.currentIndexChanged.connect(self._on_background)
        bg_row.addWidget(bg_label)
        bg_row.addStretch(1)
        bg_row.addWidget(self.bg_combo)
        visual_layout.addLayout(bg_row)

        self.snow_seg = self._add_row(
            visual_layout, "Новогодние снежинки", [("off", "ВЫКЛ"), ("on", "ВКЛ")], width=150
        )
        self.snow_seg.changed.connect(self._on_snow)

        self.sounds_seg = self._add_row(
            visual_layout, "Звуковые эффекты интерфейса", [("off", "ВЫКЛ"), ("on", "ВКЛ")], width=150
        )
        self.sounds_seg.changed.connect(self._on_sounds)

        theme_label = QLabel("Тема оформления")
        theme_label.setObjectName("rowTitle")
        visual_layout.addWidget(theme_label)
        self.theme_picker = ThemePicker(self._data.get("theme"))
        self.theme_picker.changed.connect(self._on_theme)
        visual_layout.addWidget(self.theme_picker)

        accent_label = QLabel("Цвет акцента")
        accent_label.setObjectName("rowTitle")
        visual_layout.addWidget(accent_label)
        self.accent_picker = AccentPicker(visuals.ACCENT_PRESETS, "Свой цвет")
        self.accent_picker.changed.connect(self._on_accent)
        self.accent_picker.custom_clicked.connect(self._on_custom_accent)
        visual_layout.addWidget(self.accent_picker)
        content.addWidget(visual_card)

        # --- Карточка «Кнопка включения» ----------------------------------------
        power_card = QFrame()
        power_card.setObjectName("card")
        power_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        power_layout = QVBoxLayout(power_card)
        power_layout.setContentsMargins(14, 12, 14, 12)
        power_layout.setSpacing(8)

        power_title = QLabel("Кнопка включения")
        power_title.setObjectName("cardTitle")
        power_layout.addWidget(power_title)

        power_row = QHBoxLayout()
        power_row.setSpacing(10)
        power_label = QLabel("Стиль кнопки")
        power_label.setObjectName("rowTitle")
        self.power_combo = QComboBox()
        self.power_combo.setObjectName("powerStyleCombo")
        self.power_combo.setCursor(Qt.PointingHandCursor)
        for key, label in visuals.POWER_STYLES:
            self.power_combo.addItem(label, key)
        self.power_combo.setFixedWidth(310)
        self.power_combo.currentIndexChanged.connect(self._on_power_style)
        power_row.addWidget(power_label)
        power_row.addStretch(1)
        power_row.addWidget(self.power_combo)
        power_layout.addLayout(power_row)

        self.power_hint = QLabel("")
        self.power_hint.setObjectName("hintText")
        self.power_hint.setWordWrap(True)
        power_layout.addWidget(self.power_hint)
        content.addWidget(power_card)

        # --- Карточка «Шрифт и цвет текста» ------------------------------------
        font_card = QFrame()
        font_card.setObjectName("card")
        font_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        font_layout = QVBoxLayout(font_card)
        font_layout.setContentsMargins(14, 12, 14, 12)
        font_layout.setSpacing(10)

        font_title = QLabel("Шрифт и цвет текста")
        font_title.setObjectName("cardTitle")
        font_layout.addWidget(font_title)

        font_row = QHBoxLayout()
        font_row.setSpacing(10)
        font_label = QLabel("Шрифт")
        font_label.setObjectName("rowTitle")
        self.font_combo = QComboBox()
        self.font_combo.setObjectName("fontCombo")
        self.font_combo.setCursor(Qt.PointingHandCursor)
        self.font_combo.addItems(visuals.FONT_FAMILIES)
        self.font_combo.setFixedWidth(210)
        self.font_combo.currentTextChanged.connect(self._on_font)
        font_row.addWidget(font_label)
        font_row.addStretch(1)
        font_row.addWidget(self.font_combo)
        font_layout.addLayout(font_row)

        self.size_seg = self._add_row(
            font_layout, "Размер шрифта",
            [(key, label) for key, label in visuals.FONT_SIZE_OPTIONS], width=230
        )
        self.size_seg.changed.connect(self._on_font_size)

        text_color_label = QLabel("Цвет текста")
        text_color_label.setObjectName("rowTitle")
        font_layout.addWidget(text_color_label)
        self.text_picker = AccentPicker(visuals.TEXT_COLOR_PRESETS, "Свой цвет текста")
        self.text_picker.changed.connect(self._on_text_color)
        self.text_picker.custom_clicked.connect(self._on_custom_text_color)
        font_layout.addWidget(self.text_picker)
        content.addWidget(font_card)

        content.addStretch(1)

        self.message_label = QLabel("")
        self.message_label.setObjectName("message")
        self.message_label.setWordWrap(True)
        self.message_label.setContentsMargins(24, 2, 24, 10)
        outer.addWidget(self.message_label)

    def _add_row(self, parent_layout, title: str, options: list, width: int = 208) -> SegmentedControl:
        row = QHBoxLayout()
        row.setSpacing(10)
        label = QLabel(title)
        label.setObjectName("rowTitle")
        seg = SegmentedControl(options)
        seg.setMinimumWidth(width)
        seg.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(seg)
        parent_layout.addLayout(row)
        return seg

    # ------------------------------------------------------------- данные ---
    def set_data(self, settings: dict) -> None:
        """Синхронизировать контролы со словарём настроек."""
        data = dict(settings)
        self._data = {
            "theme": data.get("theme", visuals.DEFAULT_THEME),
            "animated": bool(data.get("animated", True)),
            "snow": bool(data.get("snow", False)),
            "background": data.get("background", visuals.DEFAULT_BACKGROUND),
            "power_style": data.get("power_style", visuals.DEFAULT_POWER_STYLE),
            "accent": data.get("accent", "") or "",
            "font": data.get("font", visuals.DEFAULT_FONT),
            "font_size": data.get("font_size", visuals.DEFAULT_FONT_SIZE),
            "text_color": data.get("text_color", "") or "",
            "sounds_enabled": bool(data.get("sounds_enabled", getattr(config, "DEFAULT_SOUNDS_ENABLED", True))),
        }
        self.anim_seg.set_value("on" if self._data["animated"] else "off", emit=False)
        self.snow_seg.set_value("on" if self._data["snow"] else "off", emit=False)
        self.sounds_seg.set_value("on" if self._data["sounds_enabled"] else "off", emit=False)
        self._sync_bg_combo()
        self.theme_picker.set_value(self._data["theme"], emit=False)
        self._sync_accent_picker()
        self._sync_power_style_combo()
        self.font_combo.blockSignals(True)
        self.font_combo.setCurrentText(self._data["font"])
        self.font_combo.blockSignals(False)
        self.size_seg.set_value(self._data["font_size"], emit=False)
        self._sync_text_picker()

    def _sync_bg_combo(self) -> None:
        key = self._data.get("background", visuals.DEFAULT_BACKGROUND)
        index = self.bg_combo.findData(key)
        if index < 0:
            index = 0
        self.bg_combo.blockSignals(True)
        self.bg_combo.setCurrentIndex(index)
        self.bg_combo.blockSignals(False)

    def _sync_power_style_combo(self) -> None:
        key = self._data.get("power_style", visuals.DEFAULT_POWER_STYLE)
        index = self.power_combo.findData(key)
        if index < 0:
            index = 0
        self.power_combo.blockSignals(True)
        self.power_combo.setCurrentIndex(index)
        self.power_combo.blockSignals(False)
        self.power_hint.setText(POWER_STYLE_HINTS.get(key, ""))

    def _effective_accent(self) -> str:
        return visuals.theme_colors(self._data["theme"], self._data.get("accent", ""))["accent"]

    def _sync_accent_picker(self) -> None:
        self.accent_picker.set_value(self._effective_accent())

    def _sync_text_picker(self) -> None:
        self.text_picker.set_value(visuals.effective_text_color(self._data))

    def _save(self) -> None:
        visuals.save_settings(self._data)
        self.visual_changed.emit(dict(self._data))

    def _show_message(self, text: str) -> None:
        self.message_label.setStyleSheet(f"color: {theme.MUTED};")
        self.message_label.setText(text)

    # ------------------------------------------------------- фон и эффекты ---
    def _on_animated(self, value: str) -> None:
        self._data["animated"] = value == "on"
        self._save()
        self._show_message("Живой фон: " + ("включён" if self._data["animated"] else "выключен"))

    def _on_background(self, index: int) -> None:
        key = self.bg_combo.itemData(index)
        if key not in {k for k, _l in visuals.BACKGROUND_TYPES}:
            return
        self._data["background"] = key
        self._save()
        label = self.bg_combo.itemText(index)
        log_event(f"Тип живого фона: {label}", "info")
        self._show_message(f"Тип живого фона: {label}")

    def _on_snow(self, value: str) -> None:
        self._data["snow"] = value == "on"
        self._save()
        msg = "Новогодние снежинки: " + ("включены" if self._data["snow"] else "выключены")
        log_event(msg, "info")
        self._show_message(msg)

    def _on_sounds(self, value: str) -> None:
        self._data["sounds_enabled"] = value == "on"
        sound_manager.set_enabled(self._data["sounds_enabled"])
        self._save()
        if self._data["sounds_enabled"]:
            # Мгновенная проба: пользователь сразу слышит звук при включении.
            sound_manager.play("success")
            msg = "Звуковые эффекты интерфейса: включены"
        else:
            msg = "Звуковые эффекты интерфейса: выключены"
        log_event(msg, "info")
        self._show_message(msg)

    def _on_theme(self, theme_id: str) -> None:
        if theme_id not in visuals.THEMES:
            return
        self._data["theme"] = theme_id
        self._sync_accent_picker()
        self._save()

    def _on_accent(self, color_hex: str) -> None:
        accent = (color_hex or "").strip().upper()
        if accent and not visuals.is_hex_color(accent):
            return
        self._data["accent"] = accent
        self._sync_accent_picker()
        self._save()
        log_event(f"Цвет акцента: {self._effective_accent()}", "info")

    def _on_custom_accent(self) -> None:
        color = visuals.pick_color(self, self._effective_accent(), "Свой цвет акцента")
        if color:
            self._on_accent(color)

    # ------------------------------------------------------- стиль кнопки ---
    def _on_power_style(self, index: int) -> None:
        key = self.power_combo.itemData(index)
        if key not in {k for k, _label in visuals.POWER_STYLES}:
            return
        self._data["power_style"] = key
        self.power_hint.setText(POWER_STYLE_HINTS.get(key, ""))
        self._save()
        label = self.power_combo.itemText(index)
        log_event(f"Стиль кнопки включения: {label}", "info")
        self._show_message(f"Стиль кнопки включения: {label}")

    # ----------------------------------------------------- шрифт/текст ---
    def _on_font(self, name: str) -> None:
        if name not in visuals.FONT_FAMILIES:
            return
        self._data["font"] = name
        self._save()
        log_event(f"Шрифт приложения: {name}", "info")

    def _on_font_size(self, key: str) -> None:
        if key not in ("small", "normal", "large"):
            return
        self._data["font_size"] = key
        self._save()
        log_event(f"Размер шрифта: {key}", "info")

    def _on_text_color(self, color_hex: str) -> None:
        color = (color_hex or "").strip().upper()
        if color and not visuals.is_hex_color(color):
            return
        self._data["text_color"] = color
        self._sync_text_picker()
        self._save()
        log_event(f"Цвет текста: {visuals.effective_text_color(self._data)}", "info")

    def _on_custom_text_color(self) -> None:
        current = visuals.effective_text_color(self._data)
        color = visuals.pick_color(self, current, "Свой цвет текста")
        if color:
            self._on_text_color(color)

    # ------------------------------------------------------------ события ---
    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, lambda: self._scroll.verticalScrollBar().setValue(0))
