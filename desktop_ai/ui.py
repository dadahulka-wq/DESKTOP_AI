from __future__ import annotations
import logging
from PySide6.QtCore import QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import (QMainWindow,QWidget,QHBoxLayout,QVBoxLayout,QFrame,QLabel,
    QListWidget,QStackedWidget,QComboBox,QLineEdit,QTextEdit,QPushButton,QMessageBox,
    QProgressBar)
from desktop_ai.core import Settings, PermissionManager
from desktop_ai.ai import OllamaClient, LocalAIError
from desktop_ai.system import snapshot

LOG=logging.getLogger(__name__)
PETS={"meerkat":"🦦 Surikata","monkey":"🐒 Opice","cat":"🐈 Kočka",
      "dog":"🐕 Pes","fox":"🦊 Liška","penguin":"🐧 Tučňák"}
PERMS={"launch_apps":"Spouštění aplikací","read_user_files":"Čtení osobních souborů",
"organize_desktop":"Organizace plochy","delete_files":"Mazání souborů",
"install_software":"Instalace programů","change_system_settings":"Změny systémového nastavení"}
STYLE="""QWidget{background:#101827;color:#e5e7eb;font-family:Segoe UI;font-size:10pt}
QFrame#panel{background:#192438;border:1px solid #2d3b52;border-radius:13px}
QPushButton{background:#2b3d58;border:0;border-radius:8px;padding:9px}
QPushButton:hover{background:#3a5275}
QLineEdit,QTextEdit,QComboBox{background:#0d1522;border:1px solid #35445c;border-radius:8px;padding:8px}
QListWidget{background:transparent;border:0}
QListWidget::item{padding:12px;border-radius:7px}
QListWidget::item:selected{background:#344968}
QProgressBar{background:#0d1522;border:0;border-radius:5px;height:10px;text-align:center}
QProgressBar::chunk{background:#38bdf8;border-radius:5px}"""

class Worker(QThread):
    ok=Signal(str); fail=Signal(str)
    def __init__(self, client, prompt): super().__init__(); self.client=client; self.prompt=prompt
    def run(self):
        try: self.ok.emit(self.client.chat(self.prompt))
        except LocalAIError as exc: self.fail.emit(str(exc))
        except Exception as exc: self.fail.emit(f"Neočekávaná chyba: {exc}")

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings=Settings.load()
        self.policy=PermissionManager(self.settings.permissions)
        self.worker=None
        self.setWindowTitle("DESKTOP AI"); self.resize(1100,720); self.setMinimumSize(880,580)
        self.setStyleSheet(STYLE); self.build()
        self.refresh()
        self.timer=QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(6000)
    def panel(self):
        f=QFrame(); f.setObjectName("panel"); return f
    def build(self):
        root=QWidget(); outer=QHBoxLayout(root); outer.setContentsMargins(16,16,16,16)
        side=self.panel(); side.setFixedWidth(205); sv=QVBoxLayout(side)
        logo=QLabel("DESKTOP AI"); logo.setStyleSheet("font-size:20pt;font-weight:700")
        sv.addWidget(logo); sv.addWidget(QLabel("Lokální AI asistent"))
        self.nav=QListWidget(); self.nav.addItems(["Domů","AI asistent","Můj počítač","Oprávnění","Nastavení"]); sv.addWidget(self.nav,1)
        self.pages=QStackedWidget()
        for page in (self.home(),self.chat_page(),self.pc_page(),self.perm_page(),self.settings_page()):
            self.pages.addWidget(page)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex); self.nav.setCurrentRow(0)
        outer.addWidget(side); outer.addWidget(self.pages,1); self.setCentralWidget(root)
    def home(self):
        p=QWidget(); v=QVBoxLayout(p); card=self.panel(); c=QVBoxLayout(card)
        title=QLabel("Vítej ve svém osobním desktopovém asistentovi"); c.addWidget(title)
        self.pet=QLabel("🦦"); self.pet.setAlignment(Qt.AlignmentFlag.AlignCenter); self.pet.setStyleSheet("font-size:68pt"); c.addWidget(self.pet)
        self.pet_pick=QComboBox()
        for key,label in PETS.items(): self.pet_pick.addItem(label,key)
        self.pet_pick.setCurrentIndex(max(0,self.pet_pick.findData(self.settings.pet)))
        self.pet_pick.currentIndexChanged.connect(self.save_pet); c.addWidget(self.pet_pick)
        v.addWidget(card)
        info=QLabel("Jednoduché ovládání. Lokální AI. Oprávnění pod tvou kontrolou.")
        info.setAlignment(Qt.AlignmentFlag.AlignCenter); v.addWidget(info); v.addStretch()
        return p
    def chat_page(self):
        p=QWidget(); v=QVBoxLayout(p); v.addWidget(QLabel("Lokální AI asistent"))
        self.output=QTextEdit(); self.output.setReadOnly(True); self.output.setPlaceholderText("Konverzace s lokálním modelem Ollama."); v.addWidget(self.output,1)
        row=QHBoxLayout(); self.prompt=QLineEdit(); self.prompt.setPlaceholderText("Napiš zprávu…"); self.prompt.returnPressed.connect(self.send)
        self.send_btn=QPushButton("Odeslat"); self.send_btn.clicked.connect(self.send); row.addWidget(self.prompt,1); row.addWidget(self.send_btn); v.addLayout(row)
        note=QLabel("Tato první verze pouze odpovídá. AI zatím nemůže spouštět příkazy ani měnit Windows.")
        note.setStyleSheet("color:#9ca3af"); v.addWidget(note); return p
    def pc_page(self):
        p=QWidget(); v=QVBoxLayout(p); v.addWidget(QLabel("Přehled počítače")); self.metrics={}
        for key,name in [("cpu","Procesor"),("ram","Operační paměť"),("disk","Disk C:")]:
            f=self.panel(); box=QVBoxLayout(f); box.addWidget(QLabel(name))
            label=QLabel("Načítání…"); bar=QProgressBar(); bar.setRange(0,100)
            box.addWidget(label); box.addWidget(bar); v.addWidget(f); self.metrics[key]=(label,bar)
        v.addStretch(); return p
    def perm_page(self):
        p=QWidget(); v=QVBoxLayout(p); v.addWidget(QLabel("Oprávnění AI"))
        desc=QLabel("Nastav, co bude smět budoucí AI provádět. Neznámé schopnosti jsou vždy zakázané.")
        desc.setWordWrap(True); v.addWidget(desc); self.perm_boxes={}
        for key,name in PERMS.items():
            f=self.panel(); row=QHBoxLayout(f); row.addWidget(QLabel(name),1)
            combo=QComboBox()
            for label,value in [("Automaticky","auto"),("Vždy se zeptat","ask"),("Zakázat","off")]: combo.addItem(label,value)
            combo.setCurrentIndex(combo.findData(self.settings.permissions[key]))
            combo.currentIndexChanged.connect(self.save_permissions); row.addWidget(combo)
            v.addWidget(f); self.perm_boxes[key]=combo
        v.addStretch(); return p
    def settings_page(self):
        p=QWidget(); v=QVBoxLayout(p); v.addWidget(QLabel("Nastavení lokální AI"))
        v.addWidget(QLabel("Lokální Ollama adresa")); self.url=QLineEdit(self.settings.ollama_url); v.addWidget(self.url)
        v.addWidget(QLabel("Název staženého modelu")); self.model=QLineEdit(self.settings.ollama_model); v.addWidget(self.model)
        btn=QPushButton("Uložit"); btn.clicked.connect(self.save_settings); v.addWidget(btn)
        hint=QLabel("Nainstaluj Ollama a stáhni model. Například: ollama pull qwen2.5:3b")
        hint.setWordWrap(True); v.addWidget(hint); v.addStretch(); return p
    def save_pet(self):
        self.settings.pet=self.pet_pick.currentData(); self.settings.save()
    def save_permissions(self):
        for key,combo in self.perm_boxes.items(): self.settings.permissions[key]=combo.currentData()
        self.settings.save(); self.policy=PermissionManager(self.settings.permissions)
    def save_settings(self):
        self.settings.ollama_url=self.url.text().strip().rstrip("/")
        self.settings.ollama_model=self.model.text().strip(); self.settings.save()
        QMessageBox.information(self,"Uloženo","Nastavení bylo uloženo.")
    def send(self):
        prompt=self.prompt.text().strip()
        if not prompt or (self.worker and self.worker.isRunning()): return
        self.prompt.clear(); self.output.append(f"<b>Ty:</b> {prompt}"); self.send_btn.setEnabled(False)
        self.worker=Worker(OllamaClient(self.settings.ollama_url,self.settings.ollama_model),prompt)
        self.worker.ok.connect(lambda answer:self.output.append(f"<b>Asistent:</b> {answer}"))
        self.worker.fail.connect(self.chat_error)
        self.worker.finished.connect(lambda:self.send_btn.setEnabled(True)); self.worker.start()
    def chat_error(self,error):
        LOG.warning("Ollama request failed: %s",error); self.output.append(f"<b>Chyba:</b> {error}")
    def refresh(self):
        try:
            s=snapshot()
            vals={"cpu":(s.cpu,f"Využití {s.cpu:.0f} %"),
            "ram":(s.ram_percent,f"{s.ram_used:.1f} / {s.ram_total:.1f} GB ({s.ram_percent:.0f} %)"),
            "disk":(100*(1-s.disk_free/max(s.disk_total,.01)),f"Volné {s.disk_free:.1f} / {s.disk_total:.1f} GB")}
            for key,(pct,text) in vals.items():
                label,bar=self.metrics[key]; label.setText(text); bar.setValue(max(0,min(100,round(pct))))
        except Exception: logging.exception("System metrics unavailable")
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning(): self.worker.wait(1500)
        self.settings.save(); event.accept()
