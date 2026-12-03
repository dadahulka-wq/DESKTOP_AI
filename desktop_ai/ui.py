from __future__ import annotations

import logging
import os
import re

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from desktop_ai.actions import close_app, detect_app_action, launch_app
from desktop_ai.ai import LocalAIError, OllamaClient
from desktop_ai.automation import (
    calculate_expression,
    open_calculator_and_type,
    open_chrome_youtube_search,
)
from desktop_ai.core import PermissionManager, Settings
from desktop_ai.desktop_organizer import (
    organize_desktop,
    plan_desktop_organization,
    undo_last_organization,
)
from desktop_ai.desktop_icons import move_desktop_icon_near, plan_icon_move
from desktop_ai.hotkey import GlobalHotkey, HotkeyBridge
from desktop_ai.inventory import (
    disk_inventory,
    find_user_files,
    installed_apps,
    match_start_menu_app,
)
from desktop_ai.pet import PET_ART, PetOverlay
from desktop_ai.system import snapshot

LOG = logging.getLogger(__name__)

PETS = {
    "meerkat": "Surikata",
    "monkey": "Opice",
    "cat": "Kočka",
    "dog": "Pes",
    "fox": "Liška",
    "penguin": "Tučňák",
}
PERMS = {
    "launch_apps": "Spouštění aplikací",
    "inspect_apps": "Přehled nainstalovaných aplikací",
    "close_apps": "Zavírání aplikací",
    "read_user_files": "Čtení osobních souborů",
    "organize_desktop": "Organizace plochy",
    "delete_files": "Mazání souborů",
    "install_software": "Instalace programů",
    "change_system_settings": "Změny systémového nastavení",
}

STYLE = """
QWidget { background: #101827; color: #e5e7eb; font-family: Segoe UI; font-size: 10pt; }
QFrame#panel { background: #192438; border: 1px solid #2d3b52; border-radius: 13px; }
QPushButton { background: #2b3d58; border: 0; border-radius: 8px; padding: 9px 13px; }
QPushButton:hover { background: #3a5275; }
QPushButton:disabled { background: #263246; color: #8793a5; }
QLineEdit, QTextEdit, QComboBox {
    background: #0d1522; border: 1px solid #35445c; border-radius: 8px; padding: 8px;
}
QListWidget { background: transparent; border: 0; outline: 0; }
QListWidget::item { padding: 12px; border-radius: 7px; }
QListWidget::item:selected { background: #344968; }
QProgressBar { background: #0d1522; border: 0; border-radius: 5px; height: 10px; }
QProgressBar::chunk { background: #38bdf8; border-radius: 5px; }
QCheckBox { spacing: 8px; padding: 7px; }
"""

class Worker(QThread):
    ok = Signal(str)
    fail = Signal(str)

    def __init__(self, client: OllamaClient, prompt: str, context: str = "", history: list[dict[str, str]] | None = None):
        super().__init__()
        self.client = client
        self.prompt = prompt
        self.context = context
        self.history = list(history or [])

    def run(self) -> None:
        try:
            self.ok.emit(self.client.chat(self.prompt, self.context, self.history))
        except LocalAIError as exc:
            self.fail.emit(str(exc))
        except Exception as exc:
            self.fail.emit(f"Neočekávaná chyba: {exc}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.policy = PermissionManager(self.settings.permissions)
        self.worker: Worker | None = None
        self.chat_history: list[dict[str, str]] = []
        self._allow_exit = False

        self.setWindowTitle("DESKTOP AI")
        self.resize(1120, 740)
        self.setMinimumSize(900, 600)
        self.setStyleSheet(STYLE)
        self.build()

        self.hotkey_bridge = HotkeyBridge(self)
        self.hotkey_bridge.open_requested.connect(self.show_main)
        self.global_hotkey = GlobalHotkey(self.hotkey_bridge)
        self.global_hotkey.start()

        self.pet_overlay = PetOverlay()
        self.pet_overlay.set_pet(self.settings.pet)
        self.pet_overlay.open_requested.connect(self.show_main)
        self.pet_overlay.hide_requested.connect(lambda: self.set_pet_visible(False))
        self.pet_overlay.quit_requested.connect(self.request_exit)
        if self.settings.pet_visible:
            self.pet_overlay.move_to_default_position()
            self.pet_overlay.show()

        self.setup_tray()
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(6000)

    def panel(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("panel")
        return frame

    def build(self) -> None:
        root = QWidget()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(16)

        side = self.panel()
        side.setFixedWidth(220)
        side_layout = QVBoxLayout(side)
        logo = QLabel("DESKTOP AI")
        logo.setStyleSheet("font-size: 21pt; font-weight: 800; letter-spacing: 1px;")
        side_layout.addWidget(logo)
        side_layout.addWidget(QLabel("Tvůj lokální desktopový parťák"))

        self.nav = QListWidget()
        self.nav.addItems(["Domů", "AI asistent", "Můj počítač", "Oprávnění", "Nastavení"])
        side_layout.addWidget(self.nav, 1)

        footer = QLabel("BĚŽÍ NA TOMTO POČÍTAČI")
        footer.setStyleSheet("color: #7dd3fc; font-size: 8pt; font-weight: 700;")
        side_layout.addWidget(footer)

        self.pages = QStackedWidget()
        for page in (
            self.home(),
            self.chat_page(),
            self.pc_page(),
            self.perm_page(),
            self.settings_page(),
        ):
            self.pages.addWidget(page)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)

        outer.addWidget(side)
        outer.addWidget(self.pages, 1)
        self.setCentralWidget(root)

    def home(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(16)

        heading = QLabel("Vítej v DESKTOP AI")
        heading.setStyleSheet("font-size: 23pt; font-weight: 750;")
        subtitle = QLabel(
            "Osobní asistent, který zůstává na ploše a pracuje pod tvou kontrolou."
        )
        subtitle.setStyleSheet("color: #9ca3af;")
        layout.addWidget(heading)
        layout.addWidget(subtitle)

        card = self.panel()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 22, 24, 22)
        card_layout.setSpacing(12)

        self.pet = QLabel(PET_ART.get(self.settings.pet, "🦦"))
        self.pet.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pet.setStyleSheet("font-size: 76pt; background: transparent;")
        card_layout.addWidget(self.pet)

        self.pet_pick = QComboBox()
        for key, label in PETS.items():
            self.pet_pick.addItem(f"{PET_ART[key]}  {label}", key)
        self.pet_pick.setCurrentIndex(max(0, self.pet_pick.findData(self.settings.pet)))
        self.pet_pick.currentIndexChanged.connect(self.save_pet)
        card_layout.addWidget(self.pet_pick)

        self.pet_status = QLabel("Mazlíček je zobrazený na ploše.")
        self.pet_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pet_status.setStyleSheet("color: #7dd3fc;")
        card_layout.addWidget(self.pet_status)
        layout.addWidget(card)

        info = QHBoxLayout()
        for title, detail in (
            ("LOKÁLNÍ AI", "Ollama bez cloud API"),
            ("NA POZADÍ", "Běží i po zavření okna"),
            ("TVÁ KONTROLA", "Oprávnění a potvrzení"),
        ):
            tile = self.panel()
            tile_layout = QVBoxLayout(tile)
            label = QLabel(title)
            label.setStyleSheet("color: #7dd3fc; font-size: 8pt; font-weight: 700;")
            tile_layout.addWidget(label)
            tile_layout.addWidget(QLabel(detail))
            info.addWidget(tile)
        layout.addLayout(info)
        layout.addStretch()
        return page

    def chat_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("AI asistent")
        title.setStyleSheet("font-size: 22pt; font-weight: 750;")
        layout.addWidget(title)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("Zde se zobrazí konverzace s lokálním modelem Ollama.")
        layout.addWidget(self.output, 1)

        row = QHBoxLayout()
        self.prompt = QLineEdit()
        self.prompt.setPlaceholderText("Napiš zprávu lokálnímu AI modelu…")
        self.prompt.returnPressed.connect(self.send)
        self.send_btn = QPushButton("Odeslat")
        self.send_btn.clicked.connect(self.send)
        row.addWidget(self.prompt, 1)
        row.addWidget(self.send_btn)
        layout.addLayout(row)

        note = QLabel(
            "Umí bezpečně spustit vybrané aplikace po potvrzení. Další akce přidáme postupně."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #9ca3af;")
        layout.addWidget(note)
        return page

    def pc_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Stav počítače")
        title.setStyleSheet("font-size: 22pt; font-weight: 750;")
        layout.addWidget(title)
        self.metrics = {}

        for key, name in (
            ("cpu", "Procesor"),
            ("ram", "Operační paměť"),
            ("disk", "Disk C:"),
        ):
            frame = self.panel()
            box = QVBoxLayout(frame)
            box.addWidget(QLabel(name))
            label = QLabel("Načítání…")
            bar = QProgressBar()
            bar.setRange(0, 100)
            box.addWidget(label)
            box.addWidget(bar)
            layout.addWidget(frame)
            self.metrics[key] = (label, bar)

        self.apps_label = QLabel("Aplikace: načítání…")
        self.apps_label.setWordWrap(True)
        self.apps_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.apps_label)
        self.drives_label = QLabel("Disky: načítání…")
        self.drives_label.setWordWrap(True)
        layout.addWidget(self.drives_label)
        layout.addStretch()
        return page

    def perm_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Oprávnění AI")
        title.setStyleSheet("font-size: 22pt; font-weight: 750;")
        layout.addWidget(title)
        description = QLabel(
            "Rozhoduješ, co bude AI smět dělat. Neznámé schopnosti jsou vždy zakázané."
        )
        description.setWordWrap(True)
        layout.addWidget(description)
        self.perm_boxes = {}

        for key, name in PERMS.items():
            frame = self.panel()
            row = QHBoxLayout(frame)
            row.addWidget(QLabel(name), 1)
            combo = QComboBox()
            for label, value in (
                ("Automaticky", "auto"),
                ("Vždy se zeptat", "ask"),
                ("Zakázat", "off"),
            ):
                combo.addItem(label, value)
            combo.setCurrentIndex(combo.findData(self.settings.permissions[key]))
            combo.currentIndexChanged.connect(self.save_permissions)
            row.addWidget(combo)
            layout.addWidget(frame)
            self.perm_boxes[key] = combo

        layout.addStretch()
        return page

    def settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Nastavení")
        title.setStyleSheet("font-size: 22pt; font-weight: 750;")
        layout.addWidget(title)

        layout.addWidget(QLabel("Lokální Ollama adresa"))
        self.url = QLineEdit(self.settings.ollama_url)
        layout.addWidget(self.url)
        layout.addWidget(QLabel("Název staženého modelu"))
        self.model = QLineEdit(self.settings.ollama_model)
        layout.addWidget(self.model)

        self.pet_visible_check = QCheckBox("Zobrazovat mazlíčka na ploše")
        self.pet_visible_check.setChecked(self.settings.pet_visible)
        self.pet_visible_check.toggled.connect(self.set_pet_visible)
        layout.addWidget(self.pet_visible_check)

        save = QPushButton("Uložit nastavení AI")
        save.clicked.connect(self.save_settings)
        layout.addWidget(save)

        hint = QLabel(
            "Doporučený model pro tento notebook: qwen3.5:4b. Pokud ještě není stažený, spusť v PowerShellu: ollama pull qwen3.5:4b. "
            "Zavření hlavního okna aplikaci pouze skryje do oznamovací oblasti. "
            "DESKTOP AI otevřeš globální zkratkou Alt + ;."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #9ca3af;")
        layout.addWidget(hint)
        layout.addStretch()
        return page

    def setup_tray(self) -> None:
        icon = QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("DESKTOP AI – běží na pozadí")

        menu = QMenu()
        open_action = QAction("Otevřít DESKTOP AI", self)
        open_action.triggered.connect(self.show_main)
        menu.addAction(open_action)

        self.tray_pet_action = QAction("Zobrazovat mazlíčka", self)
        self.tray_pet_action.setCheckable(True)
        self.tray_pet_action.setChecked(self.settings.pet_visible)
        self.tray_pet_action.toggled.connect(self.set_pet_visible)
        menu.addAction(self.tray_pet_action)

        menu.addSeparator()
        exit_action = QAction("Ukončit DESKTOP AI", self)
        exit_action.triggered.connect(self.request_exit)
        menu.addAction(exit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.tray_activated)
        self.tray.show()

    def tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_main()

    def show_main(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def set_pet_visible(self, visible: bool) -> None:
        self.settings.pet_visible = visible
        if visible:
            self.pet_overlay.move_to_default_position()
            self.pet_overlay.show()
            self.pet_status.setText("Mazlíček je zobrazený na ploše.")
        else:
            self.pet_overlay.hide()
            self.pet_status.setText("Mazlíček je momentálně skrytý.")
        if hasattr(self, "tray_pet_action"):
            self.tray_pet_action.blockSignals(True)
            self.tray_pet_action.setChecked(visible)
            self.tray_pet_action.blockSignals(False)
        if hasattr(self, "pet_visible_check"):
            self.pet_visible_check.blockSignals(True)
            self.pet_visible_check.setChecked(visible)
            self.pet_visible_check.blockSignals(False)
        self.settings.save()

    def save_pet(self) -> None:
        key = self.pet_pick.currentData()
        self.settings.pet = key
        self.pet.setText(PET_ART.get(key, "🦦"))
        self.pet_overlay.set_pet(key)
        self.settings.save()

    def save_permissions(self) -> None:
        for key, combo in self.perm_boxes.items():
            self.settings.permissions[key] = combo.currentData()
        self.settings.save()
        self.policy = PermissionManager(self.settings.permissions)

    def save_settings(self) -> None:
        self.settings.ollama_url = self.url.text().strip().rstrip("/")
        self.settings.ollama_model = self.model.text().strip()
        self.settings.save()
        QMessageBox.information(self, "Uloženo", "Nastavení bylo uloženo.")

    def send(self) -> None:
        prompt = self.prompt.text().strip()
        if not prompt or (self.worker and self.worker.isRunning()):
            return
        self.prompt.clear()
        self.output.append(f"<b>Ty:</b> {prompt}")

        normalized = prompt.casefold()
        if ("youtube" in normalized and any(
            term in normalized for term in ("chrome", "chrom", "youtube")
        ) and any(term in normalized for term in ("otevři", "otevri", "spusť", "spust", "najdi", "vyhledej"))):
            allowed, ask = self.policy.decide("launch_apps")
            if not allowed:
                self.output.append("<b>DESKTOP AI:</b> Spouštění aplikací je zakázané.")
                return
            query_match = re.search(r"(?:vyhledej|najdi)\s+(?:tam\s+|na\s+youtube\s+)?(.+?)(?:\s+(?:nejnovější|nejnovejsi|poslední|posledni)\s+video)?$", prompt, re.IGNORECASE)
            query = query_match.group(1).strip() if query_match else ""
            newest = any(word in normalized for word in ("nejnovější", "nejnovejsi", "poslední video", "posledni video"))
            if not query or query.casefold() in {"youtube", "video"}:
                query = "Housebox" if "housebox" in normalized else "YouTube"
            if ask and QMessageBox.question(
                self, "Potvrdit spuštění",
                f"Otevřít Google Chrome a vyhledat na YouTube: {query}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return
            try:
                open_chrome_youtube_search(query, newest=newest)
                suffix = " (výsledky seřazené podle data nahrání)" if newest else ""
                self.output.append(f"<b>DESKTOP AI:</b> Otevřel jsem Chrome a hledání „{query}“ na YouTube{suffix}.")
            except (OSError, ValueError) as exc:
                self.output.append(f"<b>DESKTOP AI:</b> Chrome se nepodařilo spustit: {exc}")
            return

        calc_match = re.search(
            r"(?:zadej|spočítej|spocitej|vypočítej|vypocitej)\s+(?:tam\s+)?([0-9+\-*/().,: x×÷ ]+)",
            normalized,
        )
        if calc_match and any(term in normalized for term in ("kalkula", "calc")):
            expression = calc_match.group(1).strip().rstrip(" .")
            try:
                calculate_expression(expression)
                allowed, ask = self.policy.decide("launch_apps")
                if not allowed:
                    self.output.append("<b>DESKTOP AI:</b> Spouštění aplikací je zakázané.")
                    return
                if ask and QMessageBox.question(
                    self, "Potvrdit akci", f"Otevřít Kalkulačku a zadat výraz {expression}?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
                actual_result = open_calculator_and_type(expression)
                self.output.append(
                    f"<b>DESKTOP AI:</b> Zadal jsem {expression}. Výsledek podle výpočtu: <b>{actual_result:g}</b>."
                )
            except Exception as exc:
                self.output.append(f"<b>DESKTOP AI:</b> Výpočet se nepodařil: {exc}")
            return

        if any(term in normalized for term in ("najdi soubor", "vyhledej soubor", "najdi složku", "vyhledej složku")):
            allowed, ask = self.policy.decide("read_user_files")
            if not allowed:
                self.output.append("<b>DESKTOP AI:</b> Vyhledávání souborů je zakázané v oprávněních.")
                return
            query = re.sub(r".*?(?:najdi|vyhledej)\s+(?:soubor|složku|souboru|složky)\s*", "", normalized).strip()
            if ask and QMessageBox.question(
                self, "Povolit vyhledávání",
                "Prohledat názvy pouze ve složkách Plocha, Dokumenty a Stažené soubory?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                self.output.append("<b>DESKTOP AI:</b> Vyhledávání bylo zrušeno.")
                return
            results = find_user_files(query)
            if results:
                self.output.append("<b>DESKTOP AI:</b> Nalezené položky (hledají se pouze názvy):<br>" + "<br>".join(str(p) for p in results[:30]))
            else:
                self.output.append("<b>DESKTOP AI:</b> V běžných uživatelských složkách jsem nic nenašel.")
            return

        action = detect_app_action(prompt)
        if action is None and normalized.startswith(("otevři ", "otevri ", "spusť ", "spust ", "zapni ")):
            app_query = re.sub(r"^(otevři|otevri|spusť|spust|zapni)\\s+", "", normalized).strip()
            app_match = match_start_menu_app(app_query)
            if app_match is not None:
                allowed, ask = self.policy.decide("launch_apps")
                if not allowed:
                    self.output.append("<b>DESKTOP AI:</b> Spouštění aplikací je zakázané.")
                    return
                if ask and QMessageBox.question(
                    self, "Potvrdit spuštění", f"Otevřít aplikaci {app_match.name}?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
                try:
                    os.startfile(app_match.target)
                    self.output.append(f"<b>DESKTOP AI:</b> Otevřel jsem {app_match.name}.")
                except OSError as exc:
                    self.output.append(f"<b>DESKTOP AI:</b> Aplikaci se nepodařilo spustit: {exc}")
                return
        if action is not None:
            capability = "close_apps" if action.operation == "close" else "launch_apps"
            allowed, confirmation_required = self.policy.decide(capability)
            if not allowed:
                self.output.append(
                    f"<b>DESKTOP AI:</b> {action.label}: tato funkce je v Nastavení oprávnění zakázaná."
                )
                return
            verb = "zavření" if action.operation == "close" else "spuštění"
            if confirmation_required:
                answer = QMessageBox.question(
                    self,
                    f"Potvrdit {verb} aplikace",
                    f"Povolit {verb}: {action.label}?\n\n"
                    "Akce se týká pouze konkrétní aplikace ze seznamu DESKTOP AI.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    self.output.append(f"<b>DESKTOP AI:</b> {verb.capitalize()} bylo zrušeno.")
                    return
            try:
                if action.operation == "close":
                    closed = close_app(action)
                    if closed:
                        self.output.append(
                            f"<b>DESKTOP AI:</b> Windows dostal požadavek na zavření aplikace "
                            f"{action.label}."
                        )
                    else:
                        self.output.append(
                            f"<b>DESKTOP AI:</b> Nenašel jsem otevřené okno aplikace "
                            f"{action.label}. Pokud běží na pozadí nebo nemá běžné okno, "
                            "zavření zatím není podporováno."
                        )
                else:
                    launch_app(action)
                    self.output.append(
                        f"<b>DESKTOP AI:</b> Požadavek na spuštění aplikace "
                        f"{action.label} byl předán Windows."
                    )
            except (OSError, FileNotFoundError, ValueError) as exc:
                self.output.append(
                    f"<b>DESKTOP AI:</b> Akci pro {action.label} se nepodařilo provést: {exc}"
                )
            return

        normalized = prompt.casefold()
        icon_match = re.search(
            r"(?:přesuň|presun|přemísti|premisti|dej)\\s+(.+?)\\s+(?:k|ke|vedle|blízko|blizko)\\s+(.+?)(?:\\s+na plochu)?[.!?]*$",
            prompt,
            re.IGNORECASE,
        )
        if icon_match:
            allowed, _ = self.policy.decide("organize_desktop")
            if not allowed:
                self.output.append("<b>DESKTOP AI:</b> Přesouvání ikon je zakázané v oprávněních Organizace plochy.")
                return
            source_name = icon_match.group(1).strip(" .!?")
            target_name = icon_match.group(2).strip(" .!?")
            try:
                plan = plan_icon_move(source_name, target_name)
                preview = (
                    f"Přesunout ikonu „{plan.source.name}“ vedle „{plan.target.name}“?\\n\\n"
                    "Přesune se pouze pozice zástupce na ploše. Hra ani její soubory se nepřesouvají."
                )
                answer = QMessageBox.question(
                    self, "Potvrdit přesun ikony", preview,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    self.output.append("<b>DESKTOP AI:</b> Přesun ikony byl zrušen.")
                    return
                moved = move_desktop_icon_near(source_name, target_name)
                self.output.append(
                    f"<b>DESKTOP AI:</b> Ikonu „{moved.source.name}“ jsem přesunul vedle „{moved.target.name}“."
                )
            except (OSError, ValueError, LookupError, RuntimeError) as exc:
                self.output.append(f"<b>DESKTOP AI:</b> Ikonu se nepodařilo přesunout: {exc}")
            return

        if any(phrase in normalized for phrase in (
            "vrať poslední organizaci", "vrat posledni organizaci",
            "vrať organizaci plochy", "vrat organizaci plochy",
            "undo organizace plochy",
        )):
            allowed, _ = self.policy.decide("organize_desktop")
            if not allowed:
                self.output.append("<b>DESKTOP AI:</b> Organizace plochy je zakázaná v oprávněních.")
                return
            answer = QMessageBox.question(
                self, "Vrátit organizaci plochy",
                "Obnovit soubory do původních umístění podle posledního záznamu? "
                "Pokud původní soubor už existuje, nebude přepsán.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.output.append("<b>DESKTOP AI:</b> Vrácení organizace bylo zrušeno.")
                return
            try:
                restored, remaining = undo_last_organization()
                self.output.append(
                    f"<b>DESKTOP AI:</b> Obnoveno {restored} souborů. "
                    f"Položek čekajících na vyřešení konfliktu: {remaining}."
                )
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.output.append(f"<b>DESKTOP AI:</b> Organizaci se nepodařilo vrátit: {exc}")
            return

        if "plochu" in normalized and any(
            term in normalized for term in ("organizuj", "uspořádej", "usporadej", "ukliď", "uklid")
        ):
            allowed, ask = self.policy.decide("organize_desktop")
            if not allowed:
                self.output.append("<b>DESKTOP AI:</b> Organizace plochy je zakázaná v oprávněních.")
                return
            try:
                plan = plan_desktop_organization()
                if not plan:
                    self.output.append("<b>DESKTOP AI:</b> Na ploše nejsou soubory k roztřídění. Složky a zástupci aplikací zůstávají na místě.")
                    return
                preview = "\n".join(
                    f"• {item.source.name} → {item.destination.parent.name}/"
                    for item in plan[:25]
                )
                extra = f"\n… a dalších {len(plan) - 25} položek." if len(plan) > 25 else ""
                message = (
                    f"Navrhuji roztřídit {len(plan)} souborů do tematických složek.\n\n"
                    f"{preview}{extra}\n\n"
                    "Stávající složky a zástupci (.lnk/.url) zůstávají. Nic se nemaže ani nepřepisuje."
                )
                answer = QMessageBox.question(
                    self, "Náhled organizace plochy", message,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    self.output.append("<b>DESKTOP AI:</b> Organizaci plochy jsem neprovedl.")
                    return
                moved = organize_desktop(plan)
                self.output.append(
                    f"<b>DESKTOP AI:</b> Hotovo. Přesunul jsem {moved} souborů do tematických složek. Nic nebylo smazáno."
                )
            except (OSError, ValueError) as exc:
                self.output.append(f"<b>DESKTOP AI:</b> Plochu se nepodařilo uspořádat: {exc}")
            return

        self.send_btn.setEnabled(False)
        context_lines = []
        try:
            pc = snapshot()
            context_lines.append(
                f"CPU: {pc.cpu:.0f} %. RAM: {pc.ram_used:.1f}/{pc.ram_total:.1f} GB."
            )
            for drive in disk_inventory():
                context_lines.append(
                    f"Disk {drive['drive']}: used {drive['used_gb']:.1f} GB, "
                    f"free {drive['free_gb']:.1f} GB, total {drive['total_gb']:.1f} GB."
                )
            if self.settings.permissions.get("inspect_apps", "ask") == "auto":
                app_names = [app.name for app in installed_apps()]
                context_lines.append(
                    "Installed app names from Start Menu/Windows uninstall registry: "
                    + ", ".join(app_names[:500])
                )
        except Exception:
            LOG.exception("Could not build local PC context")
        self.worker = Worker(
            OllamaClient(self.settings.ollama_url, self.settings.ollama_model),
            prompt,
            "\n".join(context_lines),
            self.chat_history[-12:],
        )
        self.worker.ok.connect(lambda answer: self.handle_ai_answer(prompt, answer))
        self.worker.fail.connect(self.chat_error)
        self.worker.finished.connect(lambda: self.send_btn.setEnabled(True))
        self.worker.start()

    def handle_ai_answer(self, prompt: str, answer: str) -> None:
        self.chat_history.extend((
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": answer},
        ))
        self.chat_history = self.chat_history[-12:]
        self.output.append(f"<b>Asistent:</b> {answer}")

    def chat_error(self, error: str) -> None:
        LOG.warning("Ollama request failed: %s", error)
        self.output.append(f"<b>Chyba:</b> {error}")

    def refresh(self) -> None:
        try:
            data = snapshot()
            values = {
                "cpu": (data.cpu, f"Využití {data.cpu:.0f} %"),
                "ram": (
                    data.ram_percent,
                    f"{data.ram_used:.1f} / {data.ram_total:.1f} GB ({data.ram_percent:.0f} %)",
                ),
                "disk": (
                    100 * (1 - data.disk_free / max(data.disk_total, 0.01)),
                    f"Volné {data.disk_free:.1f} / {data.disk_total:.1f} GB",
                ),
            }
            for key, (percent, value) in values.items():
                label, bar = self.metrics[key]
                label.setText(value)
                bar.setValue(max(0, min(100, round(percent))))
            if hasattr(self, "drives_label"):
                drives = disk_inventory()
                details = [
                    f"{d['drive']} {d['used_gb']:.1f}/{d['total_gb']:.1f} GB využito"
                    for d in drives
                ]
                self.drives_label.setText("Disky: " + (" | ".join(details) if details else "nedostupné"))
            if hasattr(self, "apps_label"):
                if self.settings.permissions.get("inspect_apps", "ask") == "auto":
                    apps = installed_apps()
                    self.apps_label.setText(
                        f"Nalezeno aplikací: {len(apps)}\n" + ", ".join(app.name for app in apps[:80])
                    )
                else:
                    self.apps_label.setText(
                        "Přehled aplikací povol v Oprávněních nastavením na Automaticky."
                    )
        except Exception:
            LOG.exception("System metrics unavailable")

    def request_exit(self) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(
                self,
                "AI právě pracuje",
                "Počkej, až se dokončí aktuální odpověď, a potom aplikaci ukonči.",
            )
            return
        self._allow_exit = True
        self.settings.save()
        self.global_hotkey.stop()
        self.pet_overlay.close()
        self.tray.hide()
        self.close()
        QApplication.quit()

    def closeEvent(self, event) -> None:
        self.settings.save()
        if self._allow_exit:
            event.accept()
        else:
            event.ignore()
            self.hide()
            if self.tray.isVisible():
                self.tray.showMessage(
                    "DESKTOP AI běží na pozadí",
                    "Aplikaci znovu otevřeš kliknutím na ikonu v oznamovací oblasti.",
                    QSystemTrayIcon.MessageIcon.Information,
                    3500,
                )
