"""Centralized dark theme definitions."""

from screenify.devices import DeviceStatus

COLORS = {
    "background": "#111417",
    "surface": "#1a1f24",
    "surface_alt": "#242b32",
    "border": "#2c343d",
    "text": "#e7ebef",
    "muted": "#96a1ac",
    "accent": "#6aa5f2",
    "success": "#63d29a",
    "warning": "#e8b866",
    "error": "#ef8080",
}

STATUS_COLORS = {
    DeviceStatus.CONNECTED: COLORS["success"],
    DeviceStatus.UNAUTHORIZED: COLORS["warning"],
    DeviceStatus.OFFLINE: COLORS["error"],
    DeviceStatus.UNKNOWN: COLORS["muted"],
}

APP_STYLESHEET = f"""
QWidget {{
    font-family: 'Noto Sans', 'Segoe UI', sans-serif;
    font-size: 13px;
    color: {COLORS['text']};
    background-color: {COLORS['background']};
}}
QMainWindow {{ background-color: {COLORS['background']}; }}
QFrame#header, QFrame#footer {{
    background-color: transparent;
    border: none;
}}
QLabel#brand {{ font-size: 19px; font-weight: 700; letter-spacing: 0.4px; }}
QLabel#heading {{ font-size: 20px; font-weight: 600; }}
QLabel#subtitle, QLabel#deviceDetail, QLabel#footerText {{ color: {COLORS['muted']}; }}
QLabel#emptyTitle {{ font-size: 15px; font-weight: 600; }}
QLabel#emptyDescription {{ color: {COLORS['muted']}; }}
QLabel#errorLabel {{ color: {COLORS['error']}; }}
QLabel#authLabel {{ color: {COLORS['warning']}; }}
QLabel#mirrorLabel {{ color: {COLORS['accent']}; }}
QPushButton {{
    background-color: {COLORS['surface_alt']};
    color: {COLORS['text']};
    border: 1px solid {COLORS['border']};
    border-radius: 8px;
    padding: 7px 14px;
}}
QPushButton:hover:!disabled {{ background-color: {COLORS['border']}; }}
QPushButton:disabled {{ color: {COLORS['muted']}; }}
QPushButton#mirrorButton {{
    background-color: {COLORS['accent']};
    color: #0d1115;
    border: none;
    font-weight: 600;
}}
QPushButton#mirrorButton:hover:!disabled {{ background-color: #8ab8f7; }}
QPushButton#secondaryButton {{ padding: 6px 10px; font-size: 12px; }}
QLabel#mirroringLabel {{ color: {COLORS['accent']}; font-weight: 600; }}
QScrollArea {{ border: none; background: transparent; }}
QFrame#deviceCard {{
    background-color: {COLORS['surface']};
    border: 1px solid {COLORS['border']};
    border-radius: 10px;
}}
QLabel#deviceTitle {{ font-size: 14px; font-weight: 600; }}
QLabel#statusDot {{ border-radius: 4px; background-color: {COLORS['muted']}; }}
"""
