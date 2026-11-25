"""Small dialog for mirroring preferences."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)

from screenify.scrcpy_manager import (
    PRESETS,
    MirroringSettings,
    ScrcpyCapabilities,
)


class MirroringSettingsDialog(QDialog):
    def __init__(
        self,
        settings: MirroringSettings,
        capabilities: ScrcpyCapabilities,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Mirroring settings")
        self.setMinimumWidth(380)
        self._capabilities = capabilities
        supported = capabilities.supported

        self._preset = QComboBox()
        self._preset.addItems(list(PRESETS))
        self._preset.setCurrentText(
            settings.preset if settings.preset in PRESETS else "Balanced"
        )
        self._preset.currentTextChanged.connect(self._apply_preset)

        self._size = QComboBox()
        self._size.addItem("Native (no limit)", 0)
        self._size.addItem("720p", 720)
        self._size.addItem("1080p", 1080)
        self._size.addItem("1920p", 1920)
        self._set_data(self._size, settings.max_size or 0)

        self._fps = QComboBox()
        self._fps.addItem("Device default", 0)
        self._fps.addItem("30 FPS", 30)
        self._fps.addItem("60 FPS", 60)
        self._set_data(self._fps, settings.max_fps or 0)

        self._bitrate = QSpinBox()
        self._bitrate.setRange(0, 40)
        self._bitrate.setSuffix(" Mbps")
        self._bitrate.setValue(self._mbps(settings.video_bit_rate))

        self._title = QLineEdit(settings.window_title)
        self._fullscreen = QCheckBox("Fullscreen")
        self._fullscreen.setChecked(settings.fullscreen)
        self._stay_awake = QCheckBox("Keep phone awake")
        self._stay_awake.setChecked(settings.stay_awake)
        self._screen_off = QCheckBox("Turn off phone display")
        self._screen_off.setChecked(settings.turn_screen_off)
        self._audio = QCheckBox("Forward audio")
        self._audio.setChecked(settings.audio_enabled)

        self._audio_source = QComboBox()
        self._audio_source.addItem("Automatic", "")
        if capabilities.audio_sources_supported:
            self._audio_source.addItem("Device output", "output")
            self._audio_source.addItem("Microphone", "mic")
        self._set_data(self._audio_source, settings.audio_source or "")

        self._set_supported(self._size, "--max-size" in supported)
        self._set_supported(self._fps, "--max-fps" in supported)
        self._set_supported(
            self._bitrate,
            "--video-bit-rate" in supported or "--bit-rate" in supported,
        )
        self._set_supported(self._title, "--window-title" in supported)
        self._set_supported(self._fullscreen, "--fullscreen" in supported)
        self._set_supported(self._stay_awake, "--stay-awake" in supported)
        self._set_supported(self._screen_off, "--turn-screen-off" in supported)
        self._set_supported(self._audio, capabilities.audio_supported)
        self._set_supported(self._audio_source, capabilities.audio_sources_supported)

        form = QFormLayout()
        form.addRow("Preset", self._preset)
        form.addRow("Maximum resolution", self._size)
        form.addRow("FPS limit", self._fps)
        form.addRow("Video bitrate", self._bitrate)
        form.addRow("Window title", self._title)
        form.addRow("", self._fullscreen)
        form.addRow("", self._stay_awake)
        form.addRow("", self._screen_off)
        form.addRow("", self._audio)
        form.addRow("Audio source", self._audio_source)

        note = QLabel(
            "Unsupported options are ignored by the installed scrcpy version. "
            "Changes apply to new mirroring sessions."
        )
        note.setWordWrap(True)
        note.setObjectName("subtitle")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(buttons)

    @staticmethod
    def _set_data(combo: QComboBox, value: object) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    @staticmethod
    def _mbps(value: str | None) -> int:
        if not value:
            return 0
        digits = "".join(character for character in value if character.isdigit())
        return int(digits) if digits else 0

    @staticmethod
    def _set_supported(widget, supported: bool) -> None:  # noqa: ANN001 - Qt widgets
        widget.setEnabled(supported)
        if not supported:
            widget.setToolTip("Not supported by the installed scrcpy version")

    def _apply_preset(self, name: str) -> None:
        preset = PRESETS.get(name)
        if preset is None:
            return
        self._set_data(self._size, preset.max_size or 0)
        self._set_data(self._fps, preset.max_fps or 0)
        self._bitrate.setValue(self._mbps(preset.video_bit_rate))

    def values(self) -> MirroringSettings:
        return MirroringSettings(
            preset=self._preset.currentText(),
            max_size=self._size.currentData() or None,
            max_fps=self._fps.currentData() or None,
            video_bit_rate=f"{self._bitrate.value()}M" if self._bitrate.value() else None,
            fullscreen=self._fullscreen.isChecked() and self._fullscreen.isEnabled(),
            window_title=self._title.text().strip() or "Screenify Mirroring",
            stay_awake=self._stay_awake.isChecked() and self._stay_awake.isEnabled(),
            turn_screen_off=(
                self._screen_off.isChecked() and self._screen_off.isEnabled()
            ),
            audio_enabled=self._audio.isChecked() and self._audio.isEnabled(),
            audio_source=self._audio_source.currentData() or None,
        )
