"""Цветовая палитра и базовая тема приложения."""

BACKGROUND = "#202124"
PANEL = "#292A2D"
PANEL_ALT = "#323438"
TEXT = "#F1F1F1"
MUTED_TEXT = "#A7A9AC"
ACCENT = "#E3B341"
BORDER = "#414348"

DARK_STYLESHEET = f"""
QWidget {{
    background-color: {BACKGROUND};
    color: {TEXT};
    font-family: "Segoe UI";
    font-size: 10pt;
}}
QMainWindow, QDialog {{
    background-color: {BACKGROUND};
}}
QFrame#sidebar {{
    background-color: {PANEL};
    border-right: 1px solid {BORDER};
}}
QFrame#workspace {{
    background-color: {BACKGROUND};
}}
QLabel#appTitle {{
    color: {ACCENT};
    font-size: 17pt;
    font-weight: 700;
}}
QLabel#sectionTitle {{
    font-size: 13pt;
    font-weight: 600;
}}
QLabel#muted {{
    color: {MUTED_TEXT};
}}
QListWidget {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 4px;
    outline: 0;
}}
QListWidget::item {{
    padding: 9px 7px;
    border-radius: 4px;
}}
QListWidget::item:selected {{
    background-color: {PANEL_ALT};
    border-left: 3px solid {ACCENT};
}}
QPushButton {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 8px 12px;
}}
QPushButton:hover {{
    border-color: {ACCENT};
}}
QPushButton:disabled {{
    color: {MUTED_TEXT};
}}
QPushButton#primaryButton {{
    background-color: {ACCENT};
    color: #202124;
    border: 0;
    font-weight: 700;
}}
QPushButton#primaryButton:hover {{
    background-color: #F0C65B;
}}
QStatusBar {{
    background-color: {PANEL};
    color: {MUTED_TEXT};
}}
"""
