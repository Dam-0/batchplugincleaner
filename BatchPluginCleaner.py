# by Damo
# use at your own risk.
# Licensed under GPL3

# Original attribution
# by bluebuiy
# for mo 2.5.0+
# use at your own risk.
# Licensed under GPL3

import json
import os
import re
import tempfile

import mobase
from PyQt6.QtCore import Qt, pyqtSignal, QAbstractListModel, QModelIndex
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QMessageBox, QDialog, QVBoxLayout, QHBoxLayout, QWidget,
    QPushButton, QListView
)


class PluginListModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._data)

    def data(self, index, role):
        if not index.isValid() or not (0 <= index.row() < len(self._data)):
            return None
        checked, name, priority = self._data[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return name
        if role == Qt.ItemDataRole.CheckStateRole:
            return Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable

    def setData(self, index, value, role):
        if role != Qt.ItemDataRole.CheckStateRole or not index.isValid():
            return False
        if value not in (0, 2):
            return False
        checked, name, priority = self._data[index.row()]
        self._data[index.row()] = (value == 2, name, priority)
        self.dataChanged.emit(index, index, [role])
        return True

    def addPlugin(self, name, priority, checked):
        row = len(self._data)
        self.beginInsertRows(QModelIndex(), row, row)
        self._data.append((checked, name, priority))
        self.endInsertRows()

    def sortData(self, key):
        self.beginResetModel()
        self._data.sort(key=key)
        self.endResetModel()

    def selected(self):
        return [name for checked, name, priority in self._data if checked]

    def setAll(self, checked):
        self.beginResetModel()
        self._data = [(checked, name, priority) for _, name, priority in self._data]
        self.endResetModel()


class PluginSelectWindow(QDialog):
    startAction = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Batch Plugin Cleaner")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.model = PluginListModel(self)
        self.view = QListView(self)
        self.view.setModel(self.model)

        buttons = QWidget(self)
        button_layout = QVBoxLayout(buttons)
        select_all = QPushButton("Select All")
        select_none = QPushButton("Select None")
        clean = QPushButton("Clean")
        button_layout.addWidget(select_all)
        button_layout.addWidget(select_none)
        button_layout.addWidget(clean)
        button_layout.addStretch(1)

        layout = QHBoxLayout(self)
        layout.addWidget(self.view)
        layout.addWidget(buttons)

        select_all.clicked.connect(lambda: self.model.setAll(True))
        select_none.clicked.connect(lambda: self.model.setAll(False))
        clean.clicked.connect(self.startAction.emit)

    def addPlugin(self, name, priority, checked):
        self.model.addPlugin(name, priority, checked)

    def selectedPlugins(self):
        return self.model.selected()

    def sortPlugins(self, key):
        self.model.sortData(key)


class CleanerPlugin(mobase.IPluginTool):
    def __init__(self):
        super().__init__()
        self.__canceled = False
        self.__cleaning = False

    def init(self, organizer: mobase.IOrganizer) -> bool:
        self.__organizer = organizer
        return True

    def name(self):
        return "Batch Plugin Cleaner"

    def author(self):
        return "bluebuiy, modified by Damo"

    def displayName(self):
        return "Clean Plugins"

    def description(self):
        return ("Clean all plugins with one button. Requres SSEEdit.")

    def version(self):
        return mobase.VersionInfo(0, 8, 0, mobase.ReleaseType.CANDIDATE)

    def isActive(self):
        return self._organizer.pluginSetting(self.name(), "enabled")

    def tooltip(self):
        return "Clean all plugins at once"

    def settings(self):
        return [
            mobase.PluginSetting("enabled", "Enable this plugin", True),
            mobase.PluginSetting("clean_cc", "Clean Creation Club plugins", True),
            mobase.PluginSetting("clean_beth", "Clean base game plugins", False),
            mobase.PluginSetting("clean_else", "Clean mod plugins", True),
            mobase.PluginSetting("sort_by_priority", "If plugins should be ordered by priority instead of alphabetically", True),
            mobase.PluginSetting("xedit_path", "Full path to SSEEdit.exe / xEdit.exe", ""),
            mobase.PluginSetting("python_tool", "MO2 executable name for python.exe", "Batch Cleaner Python"),
            mobase.PluginSetting("exe_name_xedit", "Invoke xEdit as xEdit, not SSEEdit. You probably need explicit_game_arg too.", False)
        ]

    def icon(self):
        return QIcon()

    def setParentWidget(self, widget):
        self._parent = widget

    def display(self):
        self._dialog = PluginSelectWindow(self._parent)
        self._dialog.startAction.connect(self._start)

        plugins = self._organizer.pluginList()
        names = plugins.pluginNames()
        bethesda = {"Update.esm", "Dawnguard.esm", "HearthFires.esm", "Dragonborn.esm"}
        cc_matcher = re.compile(r"cc\w{6}[0-9]{3}-", re.IGNORECASE)

        clean_cc = self._organizer.pluginSetting(self.name(), "clean_cc")
        clean_beth = self._organizer.pluginSetting(self.name(), "clean_beth")
        clean_else = self._organizer.pluginSetting(self.name(), "clean_else")

        for name in names:
            if name == "Skyrim.esm":
                continue
            is_cc = bool(cc_matcher.match(name))
            is_beth = name in bethesda
            checked = ((clean_cc and is_cc) or (clean_beth and is_beth)
                       or (clean_else and not is_beth and not is_cc))
            self._dialog.addPlugin(name, plugins.priority(name), checked)

        if self._organizer.pluginSetting(self.name(), "sort_by_priority"):
            self._dialog.sortPlugins(key=lambda item: item[2])
        else:
            self._dialog.sortPlugins(key=lambda item: item[1])

        self._dialog.open()

    def _start(self):
        selected = self._dialog.selectedPlugins()
        if not selected:
            QMessageBox.information(self._parent, "Batch Plugin Cleaner", "No plugins selected.")
            return

        xedit_path = str(self._organizer.pluginSetting(self.name(), "xedit_path")).strip()
        python_tool = str(self._organizer.pluginSetting(self.name(), "python_tool")).strip()

        if not xedit_path or not os.path.isfile(xedit_path):
            QMessageBox.critical(
                self._parent, "xEdit path not configured",
                "Set the full path to SSEEdit.exe (or xEdit.exe) in the plugin settings."
            )
            return
        if not python_tool:
            QMessageBox.critical(self._parent, "Python tool not configured",
                                 "Set the name of the MO2-registered Python executable.")
            return

        # Preserve the original descending-priority cleaning order.
        plugin_list = self._organizer.pluginList()
        selected.sort(key=lambda name: -plugin_list.priority(name))

        profile = self._organizer.profile()
        game = self._organizer.managedGame()
        use_xedit_mode = self._organizer.pluginSetting(self.name(), "exe_name_xedit")

        config = {
            "plugins": selected,
            "xedit_path": xedit_path,
            "exe_mode": "xEdit" if use_xedit_mode else "SSEEdit",
            "profile_path": profile.absolutePath(),
            "plugins_txt": profile.absoluteIniFilePath("plugins.txt"),
            "ini_path": profile.absoluteIniFilePath("skyrim.ini"),
            "data_path": game.dataDirectory().absolutePath(),
            "log_path": os.path.join(tempfile.gettempdir(), "BatchPluginCleaner.log"),
        }

        runner = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "BatchPluginCleanerRunner.run")
        if not os.path.isfile(runner):
            QMessageBox.critical(
                self._parent, "Runner missing",
                "BatchPluginCleanerRunner.run must be installed beside BatchPluginCleaner.py."
            )
            return

        config_path = None
        try:
            fd, config_path = tempfile.mkstemp(prefix="mo2_batch_cleaner_", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(config, stream, indent=2)

            # This launches Python through MO2's configured executable/VFS.
            # The runner then starts each xEdit process sequentially.
            args = [runner, config_path]
            process = self._organizer.startApplication(python_tool, args)
            if process == 0:
                QMessageBox.critical(
                    self._parent, "Could not start runner",
                    f"Could not start '{python_tool}'. Register python.exe as an MO2 executable "
                    "with that exact name."
                )
                return

            wait_ok, exit_code = self._organizer.waitForApplication(process, False)
            if not wait_ok:
                QMessageBox.warning(
                    self._parent, "Runner stopped",
                    "The runner was interrupted or could not be monitored. Check the cleaner log."
                )
                return

            if exit_code != 0:
                QMessageBox.critical(
                    self._parent, "Batch cleaning failed",
                    "The runner reported an error. Check the log at:\n" + config["log_path"]
                )
                return

            QMessageBox.information(
                self._parent, "Batch cleaning finished",
                f"Runner completed the selected batch.\nLog:\n{config['log_path']}"
            )
        except Exception as exc:
            QMessageBox.critical(self._parent, "Batch Plugin Cleaner error", str(exc))
        finally:
            if config_path and os.path.exists(config_path):
                try:
                    os.remove(config_path)
                except OSError:
                    pass


def createPlugin() -> mobase.IPlugin:
    return CleanerPlugin()
