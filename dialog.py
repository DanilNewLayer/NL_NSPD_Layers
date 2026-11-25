# -*- coding: utf-8 -*-
"""Фирменное окно NL_NSPD_Layers."""

from __future__ import annotations

import os
import urllib.error
import urllib.request

from qgis.core import QgsProject, QgsRasterLayer, QgsSettings
from qgis.PyQt.QtCore import QSize, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon, QPixmap
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from . import config
from .catalog import GROUPS
from .certs import find_certificates, install_certificates
from .ui import ClickableLabel, apply_theme_text, build_stylesheet, theme_icon

ID_ROLE = Qt.ItemDataRole.UserRole


class NspdLayersDialog(QDialog):
    def __init__(self, iface, bridge, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.bridge = bridge
        self._style_refreshed = False
        self.setWindowTitle(f"{config.PLUGIN_NAME} — {config.PLUGIN_TITLE}")
        self.resize(1000, 820)
        self.setMinimumSize(880, 700)
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self._build_ui()
        self.setStyleSheet(build_stylesheet(self.palette()))
        apply_theme_text(self)
        self._restore_window_state()
        self._update_actions()
        self._log(f"Мост запущен: {self.bridge.mount_url}")
        self._log(
            "Слои идут через локальный мост: User-Agent без «QGIS», "
            "Referer добавлен."
        )

    # ------------------------------------------------------------------ UI
    def _build_header(self):
        header = QFrame()
        header.setObjectName("Header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(16, 12, 16, 12)
        logo_path = os.path.join(
            os.path.dirname(__file__), "assets", "newlayer_logo.png"
        )
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            if not pixmap.isNull():
                pixmap = pixmap.scaledToHeight(48, Qt.TransformationMode.SmoothTransformation)
                logo = ClickableLabel()
                logo.setObjectName("Logo")
                logo.setPixmap(pixmap)
                logo.setFixedSize(pixmap.size())
                logo.setCursor(Qt.CursorShape.PointingHandCursor)
                logo.setToolTip("newlayer.ru — градостроительная мастерская «Новый слой»")
                logo.clicked.connect(
                    lambda: QDesktopServices.openUrl(QUrl(config.HOMEPAGE))
                )
                layout.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel(config.PLUGIN_NAME)
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Слои НСПД (nspd.gov.ru) через локальный WMS-мост")
        subtitle.setObjectName("HeaderSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        layout.addLayout(titles, 1)
        link = QLabel(
            f"<a style='color:#ffffff;text-decoration:none;' "
            f"href='{config.NSPD_URL}'>nspd.gov.ru</a>"
        )
        link.setObjectName("HeaderLink")
        link.setOpenExternalLinks(True)
        link.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(link, 0, Qt.AlignmentFlag.AlignTop)
        return header

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)
        root.addWidget(self._build_header())

        intro = QLabel(
            "Отметьте нужные разделы и слои. Карты-основы находятся "
            "в первой группе; готовые WMS-слои добавляются в группу "
            f"«{config.GROUP_NAME}»."
        )
        intro.setObjectName("Hint")
        intro.setWordWrap(True)
        root.addWidget(intro)

        tree_group = QGroupBox("Слои НСПД")
        tree_layout = QVBoxLayout(tree_group)
        tree_layout.setContentsMargins(8, 8, 8, 8)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Слой", "ID"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setColumnWidth(0, 650)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.header().resizeSection(1, 72)
        for group_name, items in GROUPS:
            group = QTreeWidgetItem([group_name, ""])
            group.setFlags(
                group.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsAutoTristate
            )
            group.setCheckState(0, Qt.CheckState.Unchecked)
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            self.tree.addTopLevelItem(group)
            for lid, name in items:
                child = QTreeWidgetItem([name, str(lid)])
                child.setFlags(child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                child.setCheckState(0, Qt.CheckState.Unchecked)
                child.setData(0, ID_ROLE, lid)
                group.addChild(child)
            group.setExpanded(group_name.startswith("Карты-основы"))
        self.tree.itemChanged.connect(self._update_actions)
        self.tree.setMinimumHeight(390)
        tree_layout.addWidget(self.tree)
        tree_group.setMinimumHeight(430)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.select_all_btn = QToolButton()
        self.select_all_btn.setIcon(theme_icon("mActionSelectAll.svg") or QIcon())
        self.select_all_btn.setText("Все")
        self.select_all_btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.select_all_btn.setToolTip("Отметить все слои")
        self.select_all_btn.clicked.connect(lambda: self._set_all(True))
        self.select_none_btn = QToolButton()
        self.select_none_btn.setIcon(theme_icon("mActionDeselectAll.svg") or QIcon())
        self.select_none_btn.setText("Ничего")
        self.select_none_btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.select_none_btn.setToolTip("Снять все отметки")
        self.select_none_btn.clicked.connect(lambda: self._set_all(False))
        self.expand_btn = QToolButton()
        self.expand_btn.setIcon(theme_icon("mActionExpandTree.svg") or QIcon())
        self.expand_btn.setText("Развернуть")
        self.expand_btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.expand_btn.setToolTip("Развернуть все разделы дерева")
        self.expand_btn.clicked.connect(self._expand_all)
        self.collapse_btn = QToolButton()
        self.collapse_btn.setIcon(theme_icon("mActionCollapseTree.svg") or QIcon())
        self.collapse_btn.setText("Свернуть")
        self.collapse_btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.collapse_btn.setToolTip("Свернуть все разделы дерева")
        self.collapse_btn.clicked.connect(self._collapse_all)
        row.addWidget(self.select_all_btn)
        row.addWidget(self.select_none_btn)
        row.addWidget(self.expand_btn)
        row.addWidget(self.collapse_btn)
        row.addStretch(1)

        cert_icon = theme_icon("mActionCertificate.svg")
        if cert_icon is None or cert_icon.isNull():
            cert_icon = theme_icon("mActionFileSave.svg")
        self.certs_btn = QPushButton("Сертификаты Минцифры")
        self.certs_btn.setIcon(cert_icon or QIcon())
        self.certs_btn.setToolTip("Установить сертификаты из комплекта плагина")
        self.certs_btn.clicked.connect(self._install_bundled_certs)
        self.certs_folder_btn = QPushButton("Из папки…")
        self.certs_folder_btn.setIcon(theme_icon("mActionFileOpen.svg") or QIcon())
        self.certs_folder_btn.setToolTip("Установить сертификаты из выбранной папки")
        self.certs_folder_btn.clicked.connect(self._install_certs_from_folder)
        self.probe_btn = QPushButton("Проверить доступ")
        self.probe_btn.setIcon(theme_icon("mActionRefresh.svg") or QIcon())
        self.probe_btn.setToolTip("Запросить GetCapabilities через локальный мост")
        self.probe_btn.clicked.connect(self._probe)
        row.addWidget(self.certs_btn)
        row.addWidget(self.certs_folder_btn)
        row.addWidget(self.probe_btn)
        root.addLayout(row)

        add_row = QHBoxLayout()
        add_row.addStretch(1)
        self.add_btn = QPushButton("Добавить отмеченные слои")
        self.add_btn.setObjectName("Primary")
        self.add_btn.setIcon(theme_icon("mActionAddLayer.svg") or QIcon())
        self.add_btn.setDefault(True)
        self.add_btn.clicked.connect(self._add_selected)
        add_row.addWidget(self.add_btn)
        root.addLayout(add_row)

        log_group = QGroupBox("Журнал")
        log_layout = QVBoxLayout(log_group)
        log_layout.setContentsMargins(8, 8, 8, 8)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(800)
        self.log.setMinimumHeight(72)
        self.log.setMaximumHeight(110)
        log_layout.addWidget(self.log)
        log_group.setMinimumHeight(105)
        log_group.setMaximumHeight(145)

        self.vertical_splitter = QSplitter(Qt.Orientation.Vertical)
        self.vertical_splitter.setChildrenCollapsible(False)
        self.vertical_splitter.addWidget(tree_group)
        self.vertical_splitter.addWidget(log_group)
        self.vertical_splitter.setStretchFactor(0, 5)
        self.vertical_splitter.setStretchFactor(1, 1)
        self.vertical_splitter.setSizes([470, 110])
        root.addWidget(self.vertical_splitter, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        signature = QLabel(config.FOOTER_TEXT)
        signature.setObjectName("Footer")
        footer.addWidget(signature)
        root.addLayout(footer)

    # -------------------------------------------------------------- helpers
    def _log(self, text: str):
        self.log.appendPlainText(text)

    def _set_all(self, checked: bool):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.tree.blockSignals(True)
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            for j in range(group.childCount()):
                group.child(j).setCheckState(0, state)
        self.tree.blockSignals(False)
        self._update_actions()

    def _expand_all(self):
        self.tree.expandAll()

    def _collapse_all(self):
        self.tree.collapseAll()

    def _checked_count(self) -> int:
        count = 0
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            for j in range(group.childCount()):
                if group.child(j).checkState(0) == Qt.CheckState.Checked:
                    count += 1
        return count

    def _update_actions(self, *_args):
        count = self._checked_count()
        self.add_btn.setEnabled(count > 0)
        self.add_btn.setText(
            f"Добавить отмеченные слои ({count})" if count else
            "Добавить отмеченные слои"
        )

    def _layer_uri(self, layer_id: int) -> str:
        url = self.bridge.mount(f"/api/aeggis/v4/{layer_id}/wms")
        return (
            f"url={url}&layers={layer_id}&styles&format=image/png"
            "&crs=EPSG:3857&dpiMode=7&featureCount=10"
        )

    def _group(self):
        root = QgsProject.instance().layerTreeRoot()
        group = root.findGroup(config.GROUP_NAME)
        if group is None:
            group = root.insertGroup(0, config.GROUP_NAME)
        return group

    # ------------------------------------------------------------- actions
    def _add_selected(self):
        chosen = []
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            for j in range(group.childCount()):
                child = group.child(j)
                if child.checkState(0) == Qt.CheckState.Checked:
                    chosen.append((child.data(0, ID_ROLE), child.text(0)))
        if not chosen:
            self._log("Ни один слой не отмечен.")
            return

        group = self._group()
        added, failed = 0, []
        for layer_id, name in chosen:
            layer = QgsRasterLayer(self._layer_uri(layer_id), name, "wms")
            if not layer.isValid():
                failed.append(name)
                continue
            QgsProject.instance().addMapLayer(layer, False)
            group.addLayer(layer)
            added += 1
        self._log(f"Добавлено: {added} из {len(chosen)}")
        for name in failed:
            self._log(
                f"  ✗ {name} — слой не создался "
                "(нет доступа или id снят с сервера)"
            )
        self.iface.mapCanvas().refresh()

    def _install_bundled_certs(self):
        folder = os.path.join(os.path.dirname(__file__), "certs")
        files = find_certificates(folder)
        self._log(f"Комплект сертификатов: {len(files)} файл(ов) в {folder}")
        for line in install_certificates(files):
            self._log("  " + line)

    def _install_certs_from_folder(self):
        settings = QgsSettings()
        start = settings.value(
            f"{config.PREFIX}/cert_dir",
            os.path.join(os.path.expanduser("~"), "Downloads"),
        )
        folder = QFileDialog.getExistingDirectory(
            self, "Папка с сертификатами", start
        )
        if not folder:
            return
        settings.setValue(f"{config.PREFIX}/cert_dir", folder)
        files = find_certificates(folder)
        if not files:
            self._log(f"В папке {folder} нет .cer/.crt/.pem")
            return
        for line in install_certificates(files):
            self._log("  " + line)

    def _probe(self):
        url = self.bridge.mount(
            "/api/aeggis/v4/36048/wms?SERVICE=WMS&REQUEST=GetCapabilities"
        )
        try:
            with urllib.request.urlopen(url, timeout=25) as response:
                body = response.read(160).decode("utf-8", "replace")
                status = response.status
        except (OSError, urllib.error.URLError) as exc:
            self._log(f"Проверка не удалась: {exc}")
            return
        self._log(f"Проверка: HTTP {status}; {body[:100]}…")

    # -------------------------------------------------------------- window
    def _restore_window_state(self):
        geometry = QgsSettings().value(
            f"{config.PREFIX}/window_geometry_v2"
        )
        if geometry is not None:
            try:
                self.restoreGeometry(geometry)
            except (TypeError, ValueError, RuntimeError):
                return

    def _save_window_state(self):
        QgsSettings().setValue(
            f"{config.PREFIX}/window_geometry_v2", self.saveGeometry()
        )

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not self._style_refreshed:
            self.setStyleSheet(build_stylesheet(self.palette()))
            self._style_refreshed = True
        apply_theme_text(self)

    def closeEvent(self, event):  # noqa: N802
        self._save_window_state()
        super().closeEvent(event)
