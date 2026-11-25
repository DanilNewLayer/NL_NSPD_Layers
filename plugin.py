"""Плагин NL_NSPD_Layers: локальный WMS-мост и слои НСПД."""

from __future__ import annotations

import os

from qgis.core import QgsSettings
from qgis.PyQt.QtGui import QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:  # Qt5: QAction находится в QtWidgets
    from qgis.PyQt.QtWidgets import QAction

from . import config
from .bridge import BridgeServer, _free_port
from .dialog import NspdLayersDialog


class NspdLayersPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.bridge = None
        self.dialog = None
        self.plugin_dir = os.path.dirname(__file__)

    # ------------------------------------------------------------ lifecycle
    def initGui(self):  # noqa: N802
        icon_path = os.path.join(self.plugin_dir, "icon.png")
        icon = QIcon(icon_path) if os.path.exists(icon_path) else QIcon()
        if icon.isNull():
            icon = QIcon(":/images/themes/default/mActionAddWmsLayer.svg")
        self.action = QAction(icon, config.PLUGIN_NAME, self.iface.mainWindow())
        self.action.setToolTip("Слои НСПД (nspd.gov.ru) через локальный мост")
        self.action.triggered.connect(self.run)
        self.iface.addPluginToMenu(config.MENU_NAME, self.action)
        self.iface.addToolBarIcon(self.action)
        self.bridge = self._start_bridge()

    def unload(self):
        if self.action is not None:
            self.iface.removePluginMenu(config.MENU_NAME, self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None
        if self.dialog is not None:
            self.dialog.close()
            self.dialog = None
        if self.bridge is not None:
            try:
                self.bridge.stop()
            except (OSError, RuntimeError):
                self.bridge = None
            self.bridge = None

    # ------------------------------------------------------------------ UI
    def run(self):
        if self.bridge is None:
            self.bridge = self._start_bridge()
        if self.bridge is None:
            return
        if self.dialog is None:
            self.dialog = NspdLayersDialog(self.iface, self.bridge)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    # --------------------------------------------------------------- bridge
    def _start_bridge(self):
        settings = QgsSettings()
        port = int(settings.value(f"{config.PREFIX}/port", config.DEFAULT_PORT)
                   or config.DEFAULT_PORT)
        for candidate in (port, _free_port(port)):
            try:
                bridge = BridgeServer(port=candidate).start()
                settings.setValue(f"{config.PREFIX}/port", bridge.port)
                return bridge
            except OSError:
                continue
        if self.iface is not None:
            self.iface.messageBar().pushWarning(
                config.PLUGIN_NAME,
                "Не удалось запустить локальный мост: свободные порты заняты.",
            )
        return None
