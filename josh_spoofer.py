"""JoshSpoofer helper window. Run:  python josh_spoofer.py"""
import json
import os
import shutil
import struct
import sys
import threading
import time

if sys.stderr is None:  # pythonw has no console: keep startup errors and crashes in a file instead of losing them
    import faulthandler
    sys.stdout = sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "error.log"), "a",
                                   buffering=1, encoding="utf-8")
    faulthandler.enable(sys.stderr)
    print(time.strftime("--- start %Y-%m-%d %H:%M:%S"))

from PySide6.QtCore import QObject, QProcess, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox,
                               QSizePolicy, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from PySide6.QtWebEngineWidgets import QWebEngineView  # imported before QApplication exists, as WebEngine needs

import anim
import core
import updater

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "config.json")
OLD = os.path.join(os.path.dirname(HERE), "spoofer")  # the old Colossium folder, reused for login files
PLUGIN_SRC = os.path.join(HERE, "plugin", "JoshSpoofer.server.lua")
PLUGIN_DST = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "Plugins", "JoshSpoofer.lua")


def _existing(path):
    return path if os.path.isfile(path) else ""


# ------------------------------------------------------------------ themes
COLOR_KEYS = [("bg", "Background"), ("side", "Sidebar"), ("card", "Cards"), ("border", "Borders"),
              ("text", "Text"), ("dim", "Dimmed text"), ("accent", "Accent"), ("ok", "Success"), ("bad", "Error")]
PRESETS = {
    "Midnight": {"bg": "#16171d", "side": "#1d1f27", "card": "#1f2129", "border": "#2c2f3a", "text": "#eceef4",
                 "dim": "#8d92a5", "accent": "#5b5ff0", "ok": "#46c878", "bad": "#eb5a5a"},
    "Graphite": {"bg": "#181818", "side": "#202020", "card": "#222222", "border": "#323232", "text": "#f0f0f0",
                 "dim": "#9a9a9a", "accent": "#6c63ff", "ok": "#4cc38a", "bad": "#e5534b"},
    "Emerald": {"bg": "#0f1713", "side": "#14201a", "card": "#17241d", "border": "#24382d", "text": "#e5f8ee",
                "dim": "#8fb5a0", "accent": "#2fbf71", "ok": "#5ee59a", "bad": "#ef6b6b"},
    "Sunset": {"bg": "#1a1412", "side": "#231a17", "card": "#271d19", "border": "#3d2d27", "text": "#f6ece5",
               "dim": "#b39e92", "accent": "#f1844f", "ok": "#7bd389", "bad": "#ff6b6b"},
    "Ice": {"bg": "#eef2f8", "side": "#e2e8f2", "card": "#ffffff", "border": "#cfd7e6", "text": "#1c2333",
            "dim": "#5f6b82", "accent": "#3d6bff", "ok": "#1f9d55", "bad": "#d64545"},
}


def stylesheet(t):
    return f"""
* {{ font-family: 'Segoe UI'; font-size: 10pt; color: {t['text']}; }}
QMainWindow, QWidget#page, QWidget#body, QStackedWidget {{ background: {t['bg']}; }}
QScrollArea {{ border: none; background: {t['bg']}; }}
QFrame#sidebar {{ background: {t['side']}; border-right: 1px solid {t['border']}; }}
QLabel#brand {{ font-size: 14pt; font-weight: 700; }}
QLabel#section {{ font-size: 8pt; font-weight: 700; color: {t['dim']}; padding: 18px 20px 6px 20px; }}
QPushButton#nav {{ text-align: left; padding: 11px 20px; border: none; border-radius: 0; background: transparent;
    font-size: 10.5pt; }}
QPushButton#nav:hover {{ background: {t['card']}; }}
QPushButton#nav:checked {{ background: {t['accent']}; color: #ffffff; font-weight: 600; }}
QPushButton#chip {{ border-radius: 15px; padding: 6px 18px; min-height: 18px; color: {t['dim']}; }}
QPushButton#chip:checked {{ background: {t['accent']}; border-color: {t['accent']}; color: #ffffff; font-weight: 600; }}
QLabel#title {{ font-size: 22pt; font-weight: 700; }}
QLabel#h2 {{ font-size: 14pt; font-weight: 600; }}
QLabel#dim {{ color: {t['dim']}; }}
QLabel#statnum {{ font-size: 20pt; font-weight: 700; }}
QFrame#line {{ background: {t['border']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#card {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; }}
QLineEdit, QSpinBox, QComboBox {{ background: {t['bg']}; border: 1px solid {t['border']}; border-radius: 6px;
    padding: 6px 8px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {t['accent']}; }}
QComboBox QAbstractItemView {{ background: {t['card']}; selection-background-color: {t['accent']}; }}
QPushButton {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {t['accent']}; }}
QPushButton:disabled {{ color: {t['dim']}; border-color: {t['border']}; }}
QPushButton#primary {{ background: {t['accent']}; color: #ffffff; border: none; font-weight: 600; padding: 10px 18px; }}
QPushButton#primary:hover {{ background: {QColor(t['accent']).lighter(115).name()}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {t['border']};
    background: {t['bg']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
QProgressBar {{ background: {t['card']}; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
QTableWidget {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 8px;
    gridline-color: {t['border']}; selection-background-color: {t['accent']}; }}
QHeaderView::section {{ background: {t['card']}; border: none; border-bottom: 1px solid {t['border']}; padding: 7px;
    color: {t['dim']}; font-weight: 600; }}
QPlainTextEdit {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 8px;
    font-family: Consolas; font-size: 9pt; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


DEFAULTS = {
    "port": 38073,
    "cookie_file": _existing(os.path.join(OLD, "cookie.txt")),
    "api_key_file": _existing(os.path.join(OLD, "api-key.txt")),
    "export_dir": os.path.join(HERE, "Exports"),
    "keep_hierarchy": True,
    "anim_format": "rbxm",  # how exported animations are saved: rbxm, json or both
    "save_map": True,
    "map_dir": os.path.join(HERE, "Exports", "_ID maps"),
    "theme": dict(PRESETS["Midnight"]),
    "theme_name": "Midnight",
    "presets": {},  # your own saved presets
    "download_id": "",  # which cookie downloads
    "try_all_cookies": True,  # when Roblox refuses one, try the others
    "auto_places": True,  # find my games automatically to download my own private assets
    "upload_id": "",  # which API key uploads
    # what the Studio plugin scans for (sent to it on every check-in)
    "options": {"Animation": True, "Sound": True, "Mesh": False, "Scripts": True, "StrVals": True, "NumVals": False},
}
ACCOUNTS = os.path.join(HERE, "accounts.json")  # cookies + API keys; stays on this PC


def load_accounts(cfg):
    try:
        with open(ACCOUNTS, encoding="utf-8") as f:
            acc = json.load(f)
        return {"cookies": acc.get("cookies", []), "keys": acc.get("keys", [])}
    except (OSError, ValueError):
        pass
    # first run on this version: bring over the single cookie / API key files used before
    acc = {"cookies": [], "keys": []}
    try:
        cookie = core.clean_cookie(open(cfg["cookie_file"], encoding="utf-8-sig").read())
        try:
            uid, name = core.whoami(cookie)
        except core.RobloxError:
            uid, name = "", "Imported cookie"
        acc["cookies"].append({"id": core.uuid.uuid4().hex[:8], "username": name, "user_id": str(uid),
                               "cookie": cookie})
    except OSError:
        pass
    try:
        key = open(cfg["api_key_file"], encoding="utf-8-sig").read().strip()
        if key:
            owner = core.key_owner(key)
            acc["keys"].append({"id": core.uuid.uuid4().hex[:8], "label": "Imported key", "api_key": key,
                                "owner_id": str(owner or ""), "target_type": "user", "target_id": str(owner or "")})
    except OSError:
        pass
    save_accounts(acc)
    return acc


def save_accounts(acc):
    with open(ACCOUNTS, "w", encoding="utf-8") as f:
        json.dump(acc, f, indent=2)


class KeyDialog(QDialog):
    """Add an Open Cloud API key and choose where its uploads go."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add API key")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        form.setSpacing(10)
        self.label = QLineEdit(placeholderText="e.g. Main uploads")
        self.key = QLineEdit(echoMode=QLineEdit.Password, placeholderText="Paste the key (stays hidden)")
        self.target = QComboBox()
        self.target.addItems(["My account (the key's owner)", "A group"])
        self.group = QLineEdit(placeholderText="Group ID", enabled=False)
        self.user = QLineEdit(placeholderText="Filled in automatically if Roblox allows")
        self.target.currentIndexChanged.connect(lambda i: self.group.setEnabled(i == 1))
        form.addRow("Label", self.label)
        form.addRow("API key", self.key)
        form.addRow("Upload to", self.target)
        form.addRow("Group ID", self.group)
        form.addRow("Your user ID", self.user)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.check)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def check(self):
        key = self.key.text().strip()
        if not key:
            return QMessageBox.warning(self, "JoshSpoofer", "Paste the API key.")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        owner = core.key_owner(key)
        QApplication.restoreOverrideCursor()
        if owner:
            self.user.setText(str(owner))
        uid, gid = self.user.text().strip(), self.group.text().strip()
        if self.target.currentIndex() == 1 and not gid.isdigit():
            return QMessageBox.warning(self, "JoshSpoofer", "Enter the group's ID (numbers only).")
        if self.target.currentIndex() == 0 and not uid.isdigit():
            return QMessageBox.warning(self, "JoshSpoofer", "Roblox didn't say who owns this key. "
                                       "Type your user ID (numbers only).")
        group = self.target.currentIndex() == 1
        self.result_key = {"id": core.uuid.uuid4().hex[:8], "label": self.label.text().strip() or "API key",
                           "api_key": key, "owner_id": uid, "target_type": "group" if group else "user",
                           "target_id": gid if group else uid}
        self.accept()


class Events(QObject):
    sig = Signal(str, tuple)  # worker threads -> GUI thread


def load_config():
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        with open(CONFIG, encoding="utf-8") as f:
            cfg.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    cfg["theme"] = {**PRESETS["Midnight"], **cfg["theme"]}  # fill any colour missing from an old config
    cfg["options"] = {**DEFAULTS["options"], **cfg["options"]}
    return cfg


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.accounts = load_accounts(self.cfg)
        self.events = Events()
        self.events.sig.connect(self.on_event, Qt.QueuedConnection)
        self.bridge = core.Bridge(self.bridge_settings, lambda kind, *a: self.events.sig.emit(kind, a))
        self.rows = {}  # (job_id, asset_id) -> table row
        self.stats = {"reuploaded": 0, "files": 0, "errors": 0}
        self.setWindowTitle("JoshSpoofer")
        self.resize(1280, 800)
        self.build()
        self.apply_theme()
        try:
            self.server = core.serve(self.bridge, self.cfg["port"])
            self.bridge_ok = True
            self.log(f"Bridge listening on 127.0.0.1:{self.cfg['port']}")
        except OSError as e:
            self.bridge_ok = False
            self.log(f"Could not open port {self.cfg['port']}: {e}. Is Colossium or another JoshSpoofer running?")
        self.timer = QTimer(self, interval=1000, timeout=self.refresh_status)
        self.timer.start()
        self.refresh_status()
        self.sync_plugin()
        # updates: check shortly after opening, then every 30 minutes
        self.update_prompted = False
        QTimer.singleShot(2000, self.check_updates)
        self.update_timer = QTimer(self, interval=30 * 60 * 1000, timeout=self.check_updates)
        self.update_timer.start()

    # ------------------------------------------------------------ updates
    def check_updates(self):
        def work():
            try:
                behind, msg = updater.check()
                self.events.sig.emit("update", (behind, msg, None))
            except RuntimeError as e:
                self.events.sig.emit("update", (0, "", str(e)))
        threading.Thread(target=work, daemon=True).start()
        self.update_label.setText("Checking GitHub for updates…")

    def on_update(self, behind, msg, err):
        if err:
            self.update_label.setText(f"Couldn't check for updates: {err}")
            return
        self.update_btn.setVisible(behind > 0)
        if not behind:
            self.update_label.setText(f"Up to date (commit {updater.current()}). Checked {time.strftime('%H:%M')}.")
            self.version_label.setText(f"v{core.VERSION}")
            return
        self.update_label.setText(f"{behind} new update{'s' if behind > 1 else ''} on GitHub. Latest: \"{msg}\"")
        self.version_label.setText(f"v{core.VERSION}  ·  update available")
        if not self.update_prompted:  # ask once per run; the Settings page keeps the button
            self.update_prompted = True
            if QMessageBox.question(self, "JoshSpoofer update",
                                    f"There {'are' if behind > 1 else 'is'} {behind} new update"
                                    f"{'s' if behind > 1 else ''} on GitHub.\n\nLatest: \"{msg}\"\n\n"
                                    "Update and restart now?") == QMessageBox.Yes:
                self.do_update()

    def do_update(self):
        if any(j.status == "running" for j in self.bridge.jobs.values()):
            QMessageBox.information(self, "JoshSpoofer", "A job is still running. Update once it finishes.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            updater.apply()
        except RuntimeError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "JoshSpoofer", f"The update didn't install:\n\n{e}")
            return
        QApplication.restoreOverrideCursor()
        # free the port before the new copy starts, then hand over
        if self.bridge_ok:
            self.server.shutdown()
            self.server.server_close()
        QProcess.startDetached(sys.executable, [os.path.abspath(__file__)])
        QApplication.quit()

    def sync_plugin(self):
        """After an update, keep the installed Studio plugin in step with this copy."""
        try:
            if os.path.isfile(PLUGIN_DST) and open(PLUGIN_DST, "rb").read() != open(PLUGIN_SRC, "rb").read():
                shutil.copyfile(PLUGIN_SRC, PLUGIN_DST)
                self.log("Studio plugin updated. Reopen the place in Studio to load it.")
        except OSError as e:
            self.log(f"Couldn't update the Studio plugin: {e}")

    # ------------------------------------------------------------ shell: sidebar + pages
    def build(self):
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QFrame(objectName="sidebar")
        side.setFixedWidth(240)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(0)
        brand = QHBoxLayout()
        brand.setContentsMargins(18, 20, 18, 18)
        logo = QLabel()
        logo.setPixmap(QPixmap(os.path.join(HERE, "icon.png")).scaled(44, 44, Qt.KeepAspectRatio,
                                                                       Qt.SmoothTransformation))
        brand.addWidget(logo)
        brand.addSpacing(8)
        brand.addWidget(QLabel("JoshSpoofer", objectName="brand"), 1)
        sv.addLayout(brand)
        sv.addWidget(QFrame(objectName="line"))

        self.stack = QStackedWidget()
        self.nav = QButtonGroup(self)
        sections = [
            ("DASHBOARD", [("🚀  Dashboard", self.page_dashboard), ("📁  Export", self.page_export),
                           ("👥  Accounts", self.page_accounts)]),
            ("APP", [("🎨  Appearance", self.page_appearance), ("⚙️  Settings", self.page_settings)]),
        ]
        for title, pages in sections:
            sv.addWidget(QLabel(title, objectName="section"))
            for text, make in pages:
                idx = self.stack.addWidget(make())
                b = QPushButton(text, objectName="nav", checkable=True)
                b.clicked.connect(lambda _=False, i=idx: self.stack.setCurrentIndex(i))
                self.nav.addButton(b, idx)
                sv.addWidget(b)
        self.nav.button(0).setChecked(True)
        sv.addStretch()

        # bottom-left: live status instead of a profile
        sv.addWidget(QFrame(objectName="line"))
        status = QVBoxLayout()
        status.setContentsMargins(20, 12, 20, 14)
        status.setSpacing(4)
        self.bridge_status = QLabel()
        self.studio_status = QLabel()
        status.addWidget(self.bridge_status)
        status.addWidget(self.studio_status)
        self.version_label = QLabel(f"v{core.VERSION}", objectName="dim")
        status.addWidget(self.version_label)
        sv.addLayout(status)

        h.addWidget(side)
        h.addWidget(self.stack, 1)

    def page(self, title, subtitle, scroll=True):
        """Big title + subtitle header, a divider, then a body layout to fill."""
        w = QWidget(objectName="page")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        head = QVBoxLayout()
        head.setContentsMargins(36, 30, 36, 22)
        head.setSpacing(4)
        head.addWidget(QLabel(title, objectName="title"))
        head.addWidget(QLabel(subtitle, objectName="dim"))
        v.addLayout(head)
        v.addWidget(QFrame(objectName="line"))
        body = QWidget(objectName="body")
        bv = QVBoxLayout(body)
        bv.setContentsMargins(36, 26, 36, 26)
        bv.setSpacing(14)
        if scroll:
            area = QScrollArea(widgetResizable=True)
            area.setWidget(body)
            v.addWidget(area, 1)
        else:
            v.addWidget(body, 1)
        return w, bv

    def heading(self, layout, title, subtitle=None):
        layout.addSpacing(6)
        layout.addWidget(QLabel(title, objectName="h2"))
        if subtitle:
            layout.addWidget(QLabel(subtitle, objectName="dim", wordWrap=True))

    # ------------------------------------------------------------ pages
    def page_dashboard(self):
        # scrolls only when the animation preview doesn't fit
        w, v = self.page("Dashboard", "Spoof and export assets straight from your Studio selection")

        tiles = QHBoxLayout()
        tiles.setSpacing(14)
        self.stat_labels = {}
        for key, text in (("reuploaded", "Reuploaded"), ("files", "Files saved"), ("errors", "Errors")):
            card = QFrame(objectName="card")
            cv = QVBoxLayout(card)
            cv.setContentsMargins(18, 14, 18, 14)
            num = QLabel("0", objectName="statnum")
            self.stat_labels[key] = num
            cv.addWidget(num)
            cv.addWidget(QLabel(text, objectName="dim"))
            tiles.addWidget(card, 1)
        v.addLayout(tiles)

        self.heading(v, "What to look for")
        chips = QHBoxLayout()
        chips.setSpacing(8)
        for group, keys in (("Asset types", (("Animation", "Animation"), ("Sound", "Sound"), ("Mesh", "Mesh"))),
                            ("Also look for IDs in", (("Scripts", "Scripts"), ("StringValues", "StrVals"),
                                                      ("Num/IntValues", "NumVals")))):
            chips.addWidget(QLabel(group, objectName="dim"))
            for text, key in keys:
                chip = QPushButton(text, objectName="chip", checkable=True, checked=self.cfg["options"][key])
                chip.setMinimumWidth(chip.fontMetrics().horizontalAdvance(text) + 52)  # room for bold when on
                chip.toggled.connect(lambda on, k=key: self.set_option(k, on))
                chips.addWidget(chip)
            chips.addSpacing(24)
        chips.addStretch()
        v.addLayout(chips)

        self.heading(v, "Studio", "Runs on whatever is selected in Studio, including everything inside it. "
                                  "Hotkeys: File > Advanced > Customize Shortcuts > \"JoshSpoofer\".")
        acts = QHBoxLayout()
        acts.setSpacing(10)
        acts.addWidget(QPushButton("Spoof selection", objectName="primary", clicked=lambda: self.send("reupload")))
        acts.addWidget(QPushButton("Export selection", objectName="primary", clicked=lambda: self.send("export")))
        acts.addWidget(QPushButton("Spoof + export", clicked=lambda: self.send("both")))
        acts.addStretch()
        v.addLayout(acts)

        top = QHBoxLayout()
        top.addWidget(QLabel("Activity", objectName="h2"))
        top.addStretch()
        self.progress_label = QLabel("Idle", objectName="dim")
        top.addWidget(self.progress_label)
        top.addWidget(QPushButton("Clear", clicked=self.clear))
        v.addSpacing(6)
        v.addLayout(top)
        self.bar = QProgressBar(textVisible=False)
        self.bar.setFixedHeight(6)
        v.addWidget(self.bar)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Name", "Studio path", "Type", "Old ID", "New ID", "Status"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for i, cw in enumerate([160, 0, 90, 130, 130, 180]):
            if cw:
                self.table.setColumnWidth(i, cw)
        self.table.cellClicked.connect(self.preview_row)
        self.logbox = QPlainTextEdit(readOnly=True, maximumBlockCount=2000)
        # animation preview: hidden until an animation row is clicked; the 3D page loads on first use
        self.preview_box = QFrame(objectName="card", visible=False, minimumHeight=340)
        self.table.setMinimumHeight(150)
        pv = QVBoxLayout(self.preview_box)
        pv.setContentsMargins(10, 8, 10, 10)
        head = QHBoxLayout()
        head.addWidget(QLabel("Animation preview", objectName="h2"))
        head.addStretch()
        head.addWidget(QPushButton("Close", clicked=lambda: (self.preview_box.hide(), self.split.setMinimumHeight(260))))
        pv.addLayout(head)
        self.preview = None
        self.preview_pending = None
        split = QSplitter(Qt.Vertical, childrenCollapsible=False)
        for wid in (self.table, self.preview_box, self.logbox):
            split.addWidget(wid)
        # size from explicit minimums only, so the page scrolls just when the preview really doesn't fit
        split.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        split.setMinimumHeight(260)
        v.addWidget(split, 1)
        self.split = split
        self.dash_scroll = w.findChild(QScrollArea)
        return w

    def preview_row(self, r, _col=0):
        if self.table.item(r, 2).text() != "Animation":
            return
        aid = int(self.table.item(r, 3).text())
        name = self.table.item(r, 0).text() or str(aid)
        data = self.bridge.anim_bytes.get(aid)
        if data is None:
            call = f"showError({json.dumps(name)}, {json.dumps('This animation was not downloaded, so there is nothing to preview.')})"
        else:
            try:
                call = f"loadAnim({json.dumps(name)}, {json.dumps(anim.decode(data))})"
            except (anim.AnimError, struct.error, IndexError, ValueError) as e:
                call = f"showError({json.dumps(name)}, {json.dumps(f'Can not preview this file: {e}')})"
        if self.preview is None:
            self.preview = QWebEngineView()
            self.preview.loadFinished.connect(self.preview_loaded)
            self.preview_box.layout().addWidget(self.preview, 1)
            self.preview_pending = call
            self.preview.load(QUrl.fromLocalFile(os.path.join(HERE, "viewer", "viewer.html")))
        elif self.preview_pending is not None:
            self.preview_pending = call  # page still loading: send the newest click once it's ready
        else:
            self.preview.page().runJavaScript(call)
        if self.preview_box.isHidden():
            self.preview_box.show()
            self.split.setMinimumHeight(150 + 70 + 340 + 10)
            self.split.setSizes([10_000, 360, 70])  # the table keeps the spare height
        bar = self.dash_scroll.verticalScrollBar()  # bring the preview into view on small windows
        QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    def preview_loaded(self, _ok):
        self.preview.page().runJavaScript(f"setTheme({json.dumps(self.cfg['theme'])})")
        if self.preview_pending:
            self.preview.page().runJavaScript(self.preview_pending)
        self.preview_pending = None

    def page_export(self):
        w, v = self.page("Export", "Where exported files and ID maps go, and how they're laid out")
        self.heading(v, "Export folder", "Files are saved here, e.g. RootFolder\\Folder2\\Anim3.rbxm")
        v.addLayout(self.path_row("export_dir"))
        self.heading(v, "Folder layout")
        box = QComboBox()
        box.addItems(["Keep the Studio hierarchy", "Flatten into one folder"])
        box.setCurrentIndex(0 if self.cfg["keep_hierarchy"] else 1)
        box.currentIndexChanged.connect(lambda i: self.set("keep_hierarchy", i == 0))
        box.setMaximumWidth(360)
        v.addWidget(box)
        self.heading(v, "Animation format", "JSON is the claude-vfx/1 format: the KeyframeSequence nested as in "
                                            "Studio (Keyframes > Poses with CFrame and easing). Spoofing always "
                                            "uploads the original file.")
        fmts = [("rbxm", "Roblox file (.rbxm)"), ("json", "JSON (.json)"), ("both", "Both (.rbxm + .json)")]
        anim_box = QComboBox()
        for key, text in fmts:
            anim_box.addItem(text, key)
        anim_box.setCurrentIndex(max(anim_box.findData(self.cfg["anim_format"]), 0))
        anim_box.currentIndexChanged.connect(lambda i: self.set("anim_format", anim_box.itemData(i)))
        anim_box.setMaximumWidth(360)
        v.addWidget(anim_box)
        self.heading(v, "ID map", "A JSON of old → new IDs with each asset's Studio path and saved file")
        save_map = QCheckBox("Save an ID map after every job")
        save_map.setChecked(self.cfg["save_map"])
        save_map.toggled.connect(lambda on: self.set("save_map", on))
        v.addWidget(save_map)
        v.addLayout(self.path_row("map_dir"))
        v.addStretch()
        return w

    def page_accounts(self):
        w, v = self.page("Accounts", "Cookies download assets, API keys upload them. Stored only on this PC.")

        def table(headers):
            t = QTableWidget(0, len(headers))
            t.setHorizontalHeaderLabels(headers)
            t.verticalHeader().hide()
            t.setShowGrid(False)
            t.setEditTriggers(QTableWidget.NoEditTriggers)
            t.setSelectionBehavior(QTableWidget.SelectRows)
            t.setSelectionMode(QTableWidget.SingleSelection)
            t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            t.setFixedHeight(170)
            return t

        self.heading(v, "My Cookies", "Accounts used to download assets")
        self.cookie_table = table(["Username", "User ID"])
        v.addWidget(self.cookie_table)
        row = QHBoxLayout()
        row.addWidget(QPushButton("Add cookie", objectName="primary", clicked=self.add_cookie))
        row.addWidget(QPushButton("Remove selected", clicked=lambda: self.remove_account("cookies")))
        row.addSpacing(20)
        row.addWidget(QLabel("Download with"))
        self.download_box = QComboBox(minimumWidth=200)
        self.download_box.activated.connect(
            lambda i: self.set("download_id", self.download_box.itemData(i) or ""))
        row.addWidget(self.download_box)
        try_all = QCheckBox("If Roblox refuses an asset, try my other cookies")
        try_all.setChecked(self.cfg["try_all_cookies"])
        try_all.toggled.connect(lambda on: self.set("try_all_cookies", on))
        row.addWidget(try_all)
        row.addStretch()
        v.addLayout(row)
        auto = QCheckBox("Find my games automatically to download my own private assets")
        auto.setChecked(self.cfg["auto_places"])
        auto.toggled.connect(lambda on: self.set("auto_places", on))
        v.addWidget(auto)

        v.addSpacing(10)
        v.addWidget(QFrame(objectName="line"))
        self.heading(v, "My API Keys", "Open Cloud keys used to upload. Each one uploads to your account or a group.")
        self.key_table = table(["Label", "Key owner", "Uploads to"])
        v.addWidget(self.key_table)
        row = QHBoxLayout()
        row.addWidget(QPushButton("Add API key", objectName="primary", clicked=self.add_key))
        row.addWidget(QPushButton("Remove selected", clicked=lambda: self.remove_account("keys")))
        row.addSpacing(20)
        row.addWidget(QLabel("Upload with"))
        self.upload_box = QComboBox(minimumWidth=200)
        self.upload_box.activated.connect(lambda i: self.set("upload_id", self.upload_box.itemData(i) or ""))
        row.addWidget(self.upload_box)
        row.addStretch()
        v.addLayout(row)
        v.addStretch()
        self.refresh_accounts()
        return w

    def page_appearance(self):
        w, v = self.page("Appearance", "Change the app's colours and save them as presets")
        self.heading(v, "Presets")
        row = QHBoxLayout()
        self.preset_box = QComboBox()
        self.preset_box.setMinimumWidth(240)
        row.addWidget(self.preset_box)
        row.addWidget(QPushButton("Apply", objectName="primary", clicked=self.apply_preset))
        row.addWidget(QPushButton("Save current as preset…", clicked=self.save_preset))
        self.delete_btn = QPushButton("Delete preset", clicked=self.delete_preset)
        row.addWidget(self.delete_btn)
        row.addStretch()
        v.addLayout(row)
        self.preset_box.currentTextChanged.connect(
            lambda n: self.delete_btn.setEnabled(n in self.cfg["presets"]))
        self.fill_presets()

        self.heading(v, "Colours", "Click a swatch to pick a colour, or type a hex code. Changes apply instantly.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        self.swatches = {}
        for i, (key, text) in enumerate(COLOR_KEYS):
            r, c = divmod(i, 3)
            cell = QHBoxLayout()
            sw = QPushButton()
            sw.setFixedSize(34, 30)
            sw.clicked.connect(lambda _=False, k=key: self.pick_color(k))
            hexbox = QLineEdit()
            hexbox.setFixedWidth(90)
            hexbox.editingFinished.connect(lambda k=key, hb=hexbox: self.set_color(k, hb.text()))
            self.swatches[key] = (sw, hexbox)
            cell.addWidget(sw)
            cell.addWidget(hexbox)
            cell.addWidget(QLabel(text))
            cell.addStretch()
            grid.addLayout(cell, r, c)
        v.addLayout(grid)
        v.addStretch()
        return w

    def page_settings(self):
        w, v = self.page("Settings", "Connection and Studio plugin")
        self.heading(v, "Studio plugin", "Copies the plugin into Studio's Plugins folder. Restart Studio afterwards.")
        row = QHBoxLayout()
        row.addWidget(QPushButton("Install / update Studio plugin", objectName="primary", clicked=self.install_plugin))
        row.addStretch()
        v.addLayout(row)
        self.heading(v, "Port", "Applies after restarting the app. Set the same port in the Studio panel.")
        port = QSpinBox(minimum=1024, maximum=49151, value=self.cfg["port"])
        port.setMaximumWidth(160)
        port.valueChanged.connect(lambda p: self.set("port", p))
        v.addWidget(port)
        self.heading(v, "Updates", "Checks GitHub for new commits when the app opens and every 30 minutes.")
        self.update_label = QLabel("", objectName="dim", wordWrap=True)
        v.addWidget(self.update_label)
        row = QHBoxLayout()
        row.addWidget(QPushButton("Check now", clicked=self.check_updates))
        self.update_btn = QPushButton("Update and restart", objectName="primary", clicked=self.do_update)
        self.update_btn.setVisible(False)
        row.addWidget(self.update_btn)
        row.addStretch()
        v.addLayout(row)
        v.addStretch()
        return w

    def path_row(self, key):
        h = QHBoxLayout()
        edit = QLineEdit(self.cfg[key])
        edit.editingFinished.connect(lambda: self.set(key, edit.text().strip()))

        def browse():
            p = QFileDialog.getExistingDirectory(self, "Choose folder", edit.text() or HERE)
            if p:
                edit.setText(os.path.normpath(p))
                self.set(key, edit.text())

        def open_dir():
            os.makedirs(self.cfg[key], exist_ok=True)
            os.startfile(self.cfg[key])
        h.addWidget(edit, 1)
        h.addWidget(QPushButton("Browse", clicked=browse))
        h.addWidget(QPushButton("Open", clicked=open_dir))
        return h

    # ------------------------------------------------------------ appearance
    def apply_theme(self):
        t = self.cfg["theme"]
        QApplication.instance().setStyleSheet(stylesheet(t))
        if getattr(self, "preview", None) and self.preview_pending is None:
            self.preview.page().runJavaScript(f"setTheme({json.dumps(t)})")
        for key, (sw, hexbox) in self.swatches.items():
            sw.setStyleSheet(f"background: {t[key]}; border: 1px solid {t['border']}; border-radius: 6px;")
            hexbox.setText(t[key])
        self.refresh_status()

    def set_color(self, key, value):
        c = QColor(value.strip())
        if not c.isValid():
            self.swatches[key][1].setText(self.cfg["theme"][key])
            return
        self.cfg["theme"][key] = c.name()
        self.set("theme", self.cfg["theme"])
        self.apply_theme()

    def pick_color(self, key):
        c = QColorDialog.getColor(QColor(self.cfg["theme"][key]), self, "Pick a colour")
        if c.isValid():
            self.set_color(key, c.name())

    def fill_presets(self, select=None):
        self.preset_box.blockSignals(True)
        self.preset_box.clear()
        self.preset_box.addItems([*PRESETS, *self.cfg["presets"]])
        self.preset_box.blockSignals(False)
        self.preset_box.setCurrentText(select or self.cfg.get("theme_name") or "Midnight")
        self.delete_btn.setEnabled(self.preset_box.currentText() in self.cfg["presets"])

    def apply_preset(self):
        name = self.preset_box.currentText()
        theme = self.cfg["presets"].get(name) or PRESETS.get(name)
        if theme:
            self.cfg["theme"] = {**PRESETS["Midnight"], **theme}
            self.cfg["theme_name"] = name
            self.set("theme", self.cfg["theme"])
            self.apply_theme()

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "Save preset", "Preset name:")
        name = name.strip()
        if not ok or not name:
            return
        if name in PRESETS:
            QMessageBox.information(self, "JoshSpoofer", "That name belongs to a built-in preset. Pick another.")
            return
        self.cfg["presets"][name] = dict(self.cfg["theme"])
        self.cfg["theme_name"] = name
        self.set("presets", self.cfg["presets"])
        self.fill_presets(name)

    def delete_preset(self):
        name = self.preset_box.currentText()
        if name in self.cfg["presets"] and QMessageBox.question(
                self, "JoshSpoofer", f"Delete the preset \"{name}\"?") == QMessageBox.Yes:
            del self.cfg["presets"][name]
            self.set("presets", self.cfg["presets"])
            self.fill_presets("Midnight")

    # ------------------------------------------------------------ actions
    def set(self, key, value):
        self.cfg[key] = value
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, indent=2)

    def set_option(self, key, on):
        self.cfg["options"][key] = on
        self.set("options", self.cfg["options"])

    # ------------------------------------------------------------ accounts
    def bridge_settings(self):
        """Called from worker threads when a job starts."""
        s = dict(self.cfg)
        cookies = self.accounts["cookies"]
        first = [c for c in cookies if c["id"] == self.cfg["download_id"]] or cookies[:1]
        s["cookies"] = first + ([c for c in cookies if c not in first] if self.cfg["try_all_cookies"] else [])
        keys = self.accounts["keys"]
        k = next((k for k in keys if k["id"] == self.cfg["upload_id"]), keys[0] if keys else None)
        s["upload"] = ({"api_key": k["api_key"], "creator_id": int(k["target_id"]),
                        "is_group": k["target_type"] == "group"} if k and k["target_id"].isdigit() else None)
        return s

    def refresh_accounts(self):
        def fill(table, rows):
            table.setRowCount(0)
            for r, vals in enumerate(rows):
                table.insertRow(r)
                for c, val in enumerate(vals):
                    table.setItem(r, c, QTableWidgetItem(val))

        def combo(box, items, current):
            box.clear()
            for item_id, text in items:
                box.addItem(text, item_id)
            i = box.findData(current)
            box.setCurrentIndex(max(i, 0))

        cookies, keys = self.accounts["cookies"], self.accounts["keys"]
        fill(self.cookie_table, [(c["username"] or "?", c["user_id"] or "?") for c in cookies])
        fill(self.key_table, [(k["label"], k["owner_id"] or "?",
                               (f"Group {k['target_id']}" if k["target_type"] == "group" else f"User {k['target_id']}")
                               if k["target_id"] else "needs a user ID: remove and re-add") for k in keys])
        combo(self.download_box, [(c["id"], c["username"] or c["user_id"] or "cookie") for c in cookies],
              self.cfg["download_id"])
        combo(self.upload_box, [(k["id"], k["label"]) for k in keys], self.cfg["upload_id"])

    def add_cookie(self):
        text, ok = QInputDialog.getText(self, "Add cookie", "Paste the account's .ROBLOSECURITY cookie "
                                        "(it stays hidden and only lives on this PC):", QLineEdit.Password)
        cookie = core.clean_cookie(text) if ok else ""
        if not cookie:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            uid, name = core.whoami(cookie)
        except core.RobloxError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "JoshSpoofer", f"That cookie didn't log in, so it wasn't saved.\n\n{e}")
            return
        QApplication.restoreOverrideCursor()
        # same account again = refresh its cookie instead of adding a duplicate
        self.accounts["cookies"] = [c for c in self.accounts["cookies"] if c["user_id"] != str(uid)]
        self.accounts["cookies"].append({"id": core.uuid.uuid4().hex[:8], "username": name, "user_id": str(uid),
                                         "cookie": cookie})
        save_accounts(self.accounts)
        self.refresh_accounts()
        self.log(f"Cookie added for {name} ({uid})")

    def add_key(self):
        dlg = KeyDialog(self)
        if dlg.exec():
            self.accounts["keys"].append(dlg.result_key)
            save_accounts(self.accounts)
            self.refresh_accounts()
            self.log(f"API key \"{dlg.result_key['label']}\" added")

    def remove_account(self, kind):
        table = self.cookie_table if kind == "cookies" else self.key_table
        r = table.currentRow()
        if r < 0:
            return
        item = self.accounts[kind][r]
        name = item.get("username") or item.get("label") or "this entry"
        if QMessageBox.question(self, "JoshSpoofer", f"Remove {name}?") == QMessageBox.Yes:
            del self.accounts[kind][r]
            save_accounts(self.accounts)
            self.refresh_accounts()

    def log(self, text):
        self.logbox.appendPlainText(time.strftime("%H:%M:%S  ") + text)

    def clear(self):
        self.table.setRowCount(0)
        self.rows.clear()
        self.logbox.clear()
        self.stats = dict.fromkeys(self.stats, 0)
        self.refresh_stats()

    def refresh_stats(self):
        for key, lbl in self.stat_labels.items():
            lbl.setText(str(self.stats[key]))

    def send(self, action):
        if not self.bridge.studio_connected():
            QMessageBox.information(self, "JoshSpoofer", "Studio isn't connected. Open the place in Studio and make "
                                    "sure the JoshSpoofer plugin is installed (Settings page).")
            return
        self.bridge.push_command({"cmd": "run", "action": action, "scope": "selection"})
        self.log(f"Asked Studio to {'spoof' if action == 'reupload' else action} the current selection")

    def install_plugin(self):
        try:
            os.makedirs(os.path.dirname(PLUGIN_DST), exist_ok=True)
            shutil.copyfile(PLUGIN_SRC, PLUGIN_DST)
        except OSError as e:
            QMessageBox.warning(self, "JoshSpoofer", f"Couldn't install the plugin: {e}")
            return
        self.log(f"Plugin installed to {PLUGIN_DST}. Restart Studio (or reopen the place) to load it.")

    def refresh_status(self):
        if not hasattr(self, "bridge_ok"):
            return
        t = self.cfg["theme"]

        def show(lbl, ok, text):
            lbl.setText(("●  " if ok else "○  ") + text)
            lbl.setStyleSheet(f"color: {t['ok'] if ok else t['bad']};")
        show(self.bridge_status, self.bridge_ok,
             f"Bridge on port {self.cfg['port']}" if self.bridge_ok else "Bridge offline")
        on = self.bridge.studio_connected()
        show(self.studio_status, on, "Studio connected" if on else "Studio not connected")

    # ------------------------------------------------------------ events from worker threads
    def on_event(self, kind, a):
        if kind == "update":
            return self.on_update(*a)
        t = self.cfg["theme"]
        if kind == "job":
            job_id, req = a
            first = {}
            for it in req["items"]:
                first.setdefault(it["id"], it)
            for aid, it in first.items():
                r = self.table.rowCount()
                self.table.insertRow(r)
                path = "/".join(it["path"])
                for c, val in enumerate([it["path"][-1] if it["path"] else "", path,
                                         it["kind"] if it["kind"] != "auto" else "(detect)", str(aid), "", "queued"]):
                    self.table.setItem(r, c, QTableWidgetItem(val))
                self.rows[(job_id, aid)] = r
            self.table.scrollToBottom()
            self.bar.setRange(0, len(first))
            self.bar.setValue(0)
            self.log(f"Job {job_id}: {req['action']} {len(first)} assets from \"{req['label']}\"")
        elif kind == "item":
            job_id, aid, akind, status, new_id = a
            r = self.rows.get((job_id, aid))
            if r is not None:
                self.table.item(r, 2).setText(akind)
                self.table.item(r, 4).setText(str(new_id or ""))
                cell = self.table.item(r, 5)
                cell.setText(status)
                cell.setForeground(QColor(t["ok"] if status == "ok" else t["dim"] if status == "skipped" else t["bad"]))
            if new_id:
                self.stats["reuploaded"] += 1
            if status.startswith("error"):
                self.stats["errors"] += 1
                self.log(f"{aid}: {status}")
            self.refresh_stats()
        elif kind == "progress":
            _, done, total = a
            self.bar.setMaximum(total)
            self.bar.setValue(done)
            self.progress_label.setText(f"{done} / {total}")
        elif kind == "done":
            job_id, st = a
            self.stats["files"] += st["files"]
            self.refresh_stats()
            self.progress_label.setText("Done" if st["status"] == "done" else "Failed")
            self.log(f"Job {job_id} {st['status']}: {len(self.bridge.jobs[job_id].pairs)} reuploaded, "
                     f"{st['files']} files saved, {len(st['errors'])} errors")
            for e in st["errors"]:
                self.log("   " + e)


def main():
    if sys.platform == "win32":  # own taskbar entry, so it shows our icon instead of Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Josh.JoshSpoofer")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(os.path.join(HERE, "icon.ico")))
    w = Window()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
