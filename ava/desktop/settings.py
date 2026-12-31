import json
import threading
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..audio.devices import endpoints
from ..config import Settings
from ..permissions import normal
from ..registry import Failure
from .visual import button, label

FIELDS = {
    "Présence": [("orb_size", "Diamètre"), ("orb_screen", "Écran")],
    "Modèle": [
        ("model", "Modèle Ollama"),
        ("endpoint", "Adresse locale"),
        ("profile", "Performances"),
        ("context", "Fenêtre de contexte"),
        ("tokens", "Jetons de réponse"),
        ("temperature", "Température"),
        ("timeout", "Délai Ollama (s)"),
        ("keep_alive", "Garde en mémoire (5m, 0, -1)"),
        ("iterations", "Tours maximum"),
        ("tool_timeout", "Délai outil (s)"),
        ("startup", "Lancer à la connexion Windows"),
    ],
    "Audio": [
        ("mic", "Microphone"),
        ("speaker", "Sortie de la voix"),
        ("muted", "Couper complètement le micro"),
        ("raw_mic", "Mode brut du micro intégré"),
        ("wake", "Détection « OK Ava »"),
        ("threshold", "Seuil de détection"),
        ("verify_threshold", "Seuil acoustique"),
        ("cooldown", "Délai de reprise (s)"),
        ("noise", "Seuil de bruit (PCM)"),
        ("seconds", "Durée maximale (s)"),
        ("silence", "Silence de fin (s)"),
        ("whisper", "Modèle Whisper"),
        ("device", "Calcul Whisper"),
        ("speech", "Lire les réponses"),
        ("french", "Voix française"),
        ("rate", "Débit"),
        ("volume", "Volume vocal"),
    ],
    "Accès": [
        ("models", "Modèles locaux"),
        ("roots", "Dossiers autorisés"),
        ("bookmarks", "Favoris (JSON)"),
    ],
}

EXAMPLE = """[
  {"name":"ouvrir_application","arguments":{"nom":"Visual Studio Code"}},
  {"name":"web","arguments":{"adresse":"quow.fr"}},
  {"name":"volume","arguments":{"action":"set","valeur":30}},
  {"name":"rappel","arguments":{"texte":"Fin de la session","secondes":1500}}
]"""


def row(*items):
    layout = QHBoxLayout()
    for w in items:
        layout.addWidget(w)
    return layout


def confirm(parent, title, body):
    d = QMessageBox(QMessageBox.Question, title, "", QMessageBox.Yes | QMessageBox.No, parent)
    d.setTextFormat(Qt.PlainText)
    d.setText(body)
    d.setDefaultButton(QMessageBox.No)
    d.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    d.button(QMessageBox.Yes).setText("Autoriser")
    d.button(QMessageBox.No).setText("Refuser")
    QTimer.singleShot(60000, d.reject)
    return d.exec() == QMessageBox.Yes


class Preferences(QDialog):
    models = Signal(list)
    connected = Signal(str)

    def __init__(self, c):
        super().__init__(None, Qt.Dialog | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.c = c
        self.setWindowTitle("Ava   /   Réglages")
        self.setWindowIcon(c.panel.windowIcon())
        area = QApplication.primaryScreen().availableGeometry()
        self.resize(min(834, area.width() - 32), min(606, area.height() - 36))
        self.fields = {}
        self.devices = {}
        self.store = c.store
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame()
        frame.setObjectName("preferences")
        outer.addWidget(frame)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(21, 23, 26, 23)
        layout.setSpacing(21)
        left = QVBoxLayout()
        logo = label("AVA", "brand")
        logo.setContentsMargins(13, 0, 0, 19)
        left.addWidget(logo)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(160)
        self.nav.setFocusPolicy(Qt.NoFocus)
        left.addWidget(self.nav)
        layout.addLayout(left)
        lay = QVBoxLayout()
        layout.addLayout(lay, 1)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        lay.addWidget(self.tabs)
        self.tabs.setDocumentMode(True)
        for tab, entries in FIELDS.items():
            w = QWidget()
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(w)
            self.tabs.addTab(scroll, tab)
            form = QFormLayout(w)
            form.setContentsMargins(7, 0, 13, 10)
            form.setSpacing(15)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            form.addRow(
                label(
                    {
                        "Présence": "Présence à l’écran",
                        "Audio": "Microphone et sortie audio",
                        "Modèle": "Intelligence locale",
                        "Accès": "Accès aux fichiers et au web",
                    }[tab],
                    "head",
                )
            )
            if tab == "Présence":
                description = label(
                    "Ava apparaît à la voix ou avec Ctrl + Alt + Espace. Elle flotte au-dessus de vos fenêtres sans prendre le contrôle du clavier.",
                    "sub",
                )
                description.setWordWrap(True)
                form.addRow(description)
            if tab == "Accès":
                form.addRow(
                    label(
                        "Un chemin local absolu par ligne. Tous ses sous-dossiers seront accessibles.",
                        "sub",
                    )
                )
            for key, caption in entries:
                field = self.field(key)
                self.fields[key] = field
                form.addRow(caption, field)
                if key == "mic":
                    self.mic_hint = label("", "sub")
                    self.mic_hint.setWordWrap(True)
                    form.addRow(self.mic_hint)
                if key == "speaker":
                    self.current_mic = label("", "status")
                    self.current_mic.setWordWrap(True)
                    form.addRow(self.current_mic)
                    form.addRow(
                        row(
                            button("Actualiser les appareils", self.refresh_audio, "quiet"),
                            button("Tester la sortie", self.test_output),
                        )
                    )
                    self.refresh_audio()
                    self.fields["mic"].currentIndexChanged.connect(self.mic_changed)
                    form.addRow(label("Activation et voix", "head"))
                if key == "threshold":
                    note = label(
                        "Dites « OK Ava » pendant la mesure. Comparez les deux scores à leurs seuils, puis répétez en bruit ambiant. Élever un seuil réduit les déclenchements. Appliquez les réglages avant de calibrer.",
                        "sub",
                    )
                    note.setWordWrap(True)
                    form.addRow(note)
                    self.calibrate = button("Calibrer pendant 8 s", self.calibration)
                    self.score = label("Mesure sans exécution", "sub")
                    form.addRow(self.calibrate, self.score)
            if tab == "Présence":
                self.preview_button = button("Afficher la sphère pendant 4 s", self.preview)
                form.addRow("", self.preview_button)
                spacer = QWidget()
                spacer.setFixedHeight(12)
                form.addRow(spacer)
                form.addRow(label("Accès rapides", "head"))
                for action, how in [
                    ("Parler ou interrompre", "Ctrl + Alt + Espace"),
                    ("Écrire à Ava", "Clic sur l’icône de la zone de notification"),
                    ("Micro et réglages", "Clic droit sur l’icône"),
                ]:
                    form.addRow(action, label(how, "sub"))
        self.services_tab()
        self.memory_tab()
        self.routine_tab()
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.tabs.addTab(self.logs, "Historique")
        debug = QWidget()
        layout = QVBoxLayout(debug)
        layout.addWidget(label("Diagnostic du microphone", "head"))
        self.testing = False
        self.clip = None
        self.signal_text = label("", "sub")
        self.signal_text.setWordWrap(True)
        layout.addWidget(self.signal_text)
        self.signal_bar = QProgressBar()
        self.signal_bar.setRange(0, 80)
        self.signal_bar.setTextVisible(False)
        self.signal_bar.setFixedHeight(7)
        self.signal_bar.setStyleSheet(
            "QProgressBar {background:#292c39;border:0;border-radius:3px;} QProgressBar::chunk {background:#96a7ff;border-radius:3px;}"
        )
        layout.addWidget(self.signal_bar)
        self.level_text = label("", "sub")
        self.level_text.setWordWrap(True)
        layout.addWidget(self.level_text)
        self.record_button = button("Tester le micro · 6 s", self.record_test)
        self.replay_button = button("Réécouter", self.replay_test)
        layout.addLayout(row(self.record_button, self.replay_button))
        hint = label(
            "Parlez sans « OK Ava ». Dictée seule, sans action. Le son reste en mémoire jusqu’à la fermeture des réglages.",
            "sub",
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.finished.connect(self.end_test)
        self.mic_timer = QTimer(self)
        self.mic_timer.timeout.connect(self.update_meter)
        self.tabs.currentChanged.connect(self.monitor)
        self.update_meter()
        self.trace = QPlainTextEdit()
        self.trace.setReadOnly(True)
        self.trace.setPlaceholderText("Dites une commande ou utilisez la saisie au clavier.")
        layout.addWidget(self.trace)
        layout.addWidget(button("Effacer le diagnostic", self.clear_trace))
        self.tabs.addTab(debug, "Diagnostic")
        self.metrics = QPlainTextEdit()
        self.metrics.setReadOnly(True)
        perf = QWidget()
        v = QVBoxLayout(perf)
        v.addWidget(label("Dernières mesures locales", "head"))
        v.addWidget(self.metrics)
        v.addWidget(button("Libérer les modèles", c.release))
        self.tabs.addTab(perf, "Mesures")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_status)
        self.timer.start(900)
        self.update_status()
        self.nav.addItems([self.tabs.tabText(i) for i in range(self.tabs.count())])
        self.nav.currentRowChanged.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.nav.setCurrentRow)
        self.nav.setCurrentRow(0)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(button("Fermer", self.reject, "quiet"))
        footer.addWidget(button("Appliquer", self.apply, "primary"))
        lay.addLayout(footer)
        self.models.connect(self.fill_models)

        def fetch():
            try:
                self.models.emit(c.agent.provider.models())
            except Exception:
                pass

        threading.Thread(target=fetch, daemon=True).start()

    def refresh_audio(self):
        for key, default, caption in (
            ("mic", "integrated", "Micro intégré uniquement"),
            ("speaker", "default", "Sortie par défaut de Windows"),
        ):
            box = self.fields[key]
            selected = box.currentData() or getattr(self.c.cfg, key)
            previous = box.currentText() or getattr(self.c.cfg, key + "_name")
            try:
                devices = endpoints(key == "mic")
            except Exception:
                devices = []
            self.devices[key] = {d.id: d for d in devices}
            box.blockSignals(True)
            box.clear()
            box.addItem(caption, default)
            for device in devices:
                box.addItem(device.label, device.id)
            if box.findData(selected) < 0:
                box.addItem(
                    "Déconnecté · " + (previous.removeprefix("Déconnecté · ") or "appareil enregistré"),
                    selected,
                )
            box.setCurrentIndex(box.findData(selected))
            box.blockSignals(False)
        self.mic_changed()

    def mic_changed(self):
        key = self.fields["mic"].currentData()
        device = self.devices["mic"].get(key)
        self.mic_hint.setStyleSheet("")
        if key == "integrated":
            msg = "« OK Ava » et la dictée utilisent le micro intégré. Aucun basculement vers le casque en cas de déconnexion."
            if not any(d.integrated for d in self.devices["mic"].values()):
                msg = "Aucun micro intégré identifié. Choisissez un appareil pour activer l’écoute."
        elif not device:
            msg = "Écoute suspendue jusqu’au retour du microphone sélectionné."
        elif device.needs_consent:
            msg = "Micro Bluetooth ou type non identifié · Le mode mains libres peut réduire la qualité de la musique et désactiver la stéréo. Préférez le micro intégré."
            self.mic_hint.setStyleSheet("color:#ffc991")
        else:
            msg = "Ce microphone sert à « OK Ava » et à la dictée. La sortie audio reste indépendante."
        self.mic_hint.setText(msg)

    def test_output(self):
        self.c.test_voice(self.fields["speaker"].currentData())

    def approve_input(self, data):
        key = data["mic"]
        if key == "integrated":
            data["bluetooth_consent"] = ""
            data["mic_name"] = ""
            return True
        device = self.devices["mic"].get(key)
        if not device:
            if key != self.c.cfg.mic:
                raise Failure("Micro déconnecté. Actualisez les appareils.")
            return True
        if device.needs_consent and self.c.cfg.bluetooth_consent != key:
            if not confirm(
                self,
                "Utiliser ce micro malgré le risque Bluetooth ?",
                f"Le microphone « {device.name} » peut faire passer le casque en mode mains libres et dégrader la stéréo pendant toute l’écoute. Ce choix sera conservé après redémarrage.",
            ):
                return False
        data["bluetooth_consent"] = key if device.needs_consent else ""
        data["mic_name"] = device.name
        return True

    def preview(self):
        if self.c.busy.is_set() or self.c.listener and self.c.listener.recording:
            return
        self.c.panel.orb.preview(self.fields["orb_size"].value(), self.fields["orb_screen"].currentData())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()

    def calibration(self):
        if not self.c.ready or self.c.busy.is_set() or self.c.listener.recording or not self.c.cfg.wake:
            self.score.setText("Activez le micro et la détection, puis attendez.")
            return
        self.calibrate.setEnabled(False)
        self.score.setText("Dites « OK Ava ».")
        self.c.listener.calibration.set()
        QTimer.singleShot(10000, lambda: self.calibrate.setEnabled(True))

    def fill_models(self, names):
        box = self.fields["model"]
        for n in names:
            if box.findText(n) < 0:
                box.addItem(n)

    def monitor(self, index):
        if self.tabs.tabText(index) == "Diagnostic":
            self.update_meter()
            self.mic_timer.start(100)
        else:
            self.mic_timer.stop()

    def record_test(self):
        listener = self.c.listener
        if listener and not (
            self.c.cfg.muted or self.c.busy.is_set() or listener.recording or listener.manual()
        ):
            self.clip = None
            self.testing = True
            listener.test.set()
            self.update_meter()

    def end_test(self, result):
        self.mic_timer.stop()
        self.timer.stop()
        if self.testing and self.c.listener:
            self.c.listener.interrupt()
            self.c.panel.change("idle")
        self.testing = False
        self.clip = None

    def replay_test(self):
        if self.clip is not None and not self.c.cfg.muted:
            self.c.start_job("", replay=self.clip)

    def update_meter(self):
        import math

        listener = self.c.listener
        device = listener.active_mic if listener else None
        enabled = bool(
            listener
            and not self.c.cfg.muted
            and not self.c.busy.is_set()
            and not listener.recording
            and not listener.manual()
            and not self.testing
        )
        self.record_button.setEnabled(enabled)
        self.replay_button.setEnabled(enabled and self.clip is not None)
        meter = listener.meter if device and not self.c.cfg.muted else None
        if device:
            mode = "brut filtré" if listener.raw else "standard"
            self.signal_text.setText(
                f"{device.label}\nWASAPI {mode} · mono 16 000 Hz · PCM 16 bits → float32"
            )
        else:
            selected = self.fields["mic"].currentText()
            status = "coupé" if self.c.cfg.muted else "flux fermé"
            self.signal_text.setText(f"{selected} · {status}")
        if meter and not self.c.busy.is_set():
            peak, rms, threshold, seconds = meter
            db = round(20 * math.log10(max(1, peak) / 32768))
            self.signal_bar.setValue(max(0, min(80, 80 + db)))
            activity = "signal actif" if rms >= threshold else "sous le seuil"
            self.level_text.setText(
                f"Pic {peak:.0f} ({db} dBFS) · RMS {rms:.1f} · seuil {threshold:.0f} PCM\n{activity} · capture {seconds:.2f} s"
            )
        else:
            self.signal_bar.setValue(0)
            self.level_text.setText(
                "Traitement en cours…" if self.c.busy.is_set() else "En attente de signal"
            )
        self.record_button.setText("Parlez maintenant…" if self.testing else "Tester le micro · 6 s")

    def clear_trace(self):
        self.clip = None
        self.c.trace.items.clear()
        self.trace.clear()

    def update_status(self):
        import psutil

        device = self.c.listener.active_mic if self.c.listener else None
        if self.c.cfg.muted:
            status = "Arrêt du microphone en cours" if device else "Micro coupé"
        elif device:
            status = "Micro actif · " + device.label
        elif not self.c.cfg.wake:
            status = "Écoute sur demande uniquement"
        else:
            status = "En attente du microphone configuré"
        self.current_mic.setText(status)
        metrics = {
            "wake_frame": "Calcul de la trame d’activation",
            "stt": "Transcription",
            "planning": "Choix des capacités",
            "perception": "Décision sur l’interface",
            "validation": "Contrôle de la réponse",
            "llm": "Appel Ollama",
            "tool": "Outil",
            "tts": "Premier son généré",
            "total": "Fin de saisie → réponse",
            "complete": "Activation → fin de lecture",
        }
        text = [
            f"Mémoire Ava    {psutil.Process().memory_info().rss / 2**20:.0f} Mio",
            f"RAM système    {psutil.virtual_memory().percent} %",
            "",
        ]
        for k, title in metrics.items():
            if k in self.c.metrics:
                text.append(f"{title}    {self.c.metrics[k]:.1f} ms")
        self.metrics.setPlainText("\n".join(text))
        trace = self.c.trace.text()
        if self.trace.toPlainText() != trace:
            self.trace.setPlainText(trace)
        hist = "\n\n".join(reversed(self.c.log))
        if self.logs.toPlainText() != hist:
            self.logs.setPlainText(hist)

    def field(self, k):
        cfg = self.c.cfg
        v = getattr(cfg, k)
        choices = Settings.model_json_schema()["properties"][k]
        if k == "orb_screen":
            w = QComboBox()
            w.addItem("Écran du pointeur", "cursor")
            w.addItem("Écran principal", "primary")
            for i, screen in enumerate(QApplication.screens(), 1):
                dim = screen.geometry()
                w.addItem(f"Écran {i}  ·  {dim.width()} × {dim.height()}", screen.name())
            w.setCurrentIndex(max(0, w.findData(v)))
        elif k in ("mic", "speaker"):
            w = QComboBox()
            w.setAccessibleName(
                "Microphone pour OK Ava et la dictée" if k == "mic" else "Sortie pour la voix d’Ava"
            )
        elif k in ("roots", "bookmarks"):
            w = QPlainTextEdit(
                "\n".join(v) if k == "roots" else json.dumps(v, indent=2, ensure_ascii=False)
            )
            w.setFixedHeight(165)
        elif "enum" in choices or k in ("model", "whisper", "french"):
            w = QComboBox()
            w.setEditable(k not in ("french", "whisper") and "enum" not in choices)
            names = choices.get("enum", [v])
            if k == "whisper":
                names = [
                    p.name[8:]
                    for p in cfg.models.glob("whisper-*")
                    if p.is_dir() and not p.name.endswith(".en")
                ]
            if k == "french":
                names = ["SAPI"] + [p.stem for p in (cfg.models / "voices").glob("fr_*.onnx")]
            w.addItems(names)
            w.setCurrentText(v)
        elif isinstance(v, bool):
            w = QCheckBox()
            w.setChecked(v)
        elif isinstance(v, (float, int)):
            w = QDoubleSpinBox() if isinstance(v, float) else QSpinBox()
            w.setRange(choices["minimum"], choices["maximum"])
            w.setSingleStep(0.05 if isinstance(v, float) else 1)
            w.setValue(v)
            if k == "orb_size":
                w.setSuffix(" px")
                w.setSingleStep(4)
        else:
            w = QLineEdit(str(v))
        if isinstance(w, QComboBox):
            w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            w.setMinimumContentsLength(10)
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        return w

    def apply(self):
        try:
            data = self.c.cfg.model_dump()
            for k, w in self.fields.items():
                if k in ("mic", "speaker", "orb_screen"):
                    data[k] = w.currentData()
                elif k == "roots":
                    from pathlib import Path

                    roots = [s.strip() for s in w.toPlainText().splitlines() if s.strip()]
                    if any(
                        s.startswith(("\\", "/")) or not Path(s).is_absolute() or not Path(s).is_dir()
                        for s in roots
                    ):
                        raise Failure("Un dossier est absent ou non local.")
                    data[k] = roots
                elif k == "bookmarks":
                    from ..tools.files import website

                    data[k] = {normal(n): website(url) for n, url in json.loads(w.toPlainText()).items()}
                elif isinstance(w, QComboBox):
                    data[k] = w.currentText()
                elif isinstance(w, QCheckBox):
                    data[k] = w.isChecked()
                elif isinstance(w, QLineEdit):
                    data[k] = w.text()
                else:
                    data[k] = w.value()
            if not self.approve_input(data):
                return
            output = self.devices["speaker"].get(data["speaker"])
            if output or data["speaker"] == "default":
                data["speaker_name"] = output.name if output else ""
            self.c.configure(Settings.model_validate(data))
            self.accept()
        except Exception as e:
            QMessageBox.warning(self, "Réglages", str(e)[:400])

    def services_tab(self):
        from ..integrations import SERVICES

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(label("Services facultatifs", "head"))
        note = label(
            "Utilisez un fichier OAuth Google pour application de bureau. Activez les API choisies dans Google Cloud. "
            "Les accès sont conservés par Windows. Chaque lecture, envoi ou modification demande votre accord.",
            "sub",
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.service_buttons = {}
        self.oauth_cancel = threading.Event()
        self.finished.connect(lambda: self.oauth_cancel.set())
        self.connected.connect(self.service_result)
        for service in SERVICES:
            b = button("", lambda checked=False, s=service: self.toggle_service(s))
            self.service_buttons[service] = b
            layout.addLayout(row(label(service.title, "status"), b))
        self.service_note = label("", "sub")
        self.service_note.setWordWrap(True)
        layout.addWidget(self.service_note)
        layout.addStretch()
        self.tabs.addTab(page, "Services")
        self.update_services()

    def update_services(self):
        for service, b in self.service_buttons.items():
            account = service.account()
            b.setText("Déconnecter · " + account if account else "Connecter")
            b.setEnabled(True)

    def toggle_service(self, service):
        if self.c.busy.is_set():
            self.service_note.setText("Attendez la fin de la demande.")
            return
        if service.account():
            if confirm(
                self,
                "Déconnexion",
                f"Retirer l’accès local à {service.title} ? Vous pouvez aussi le révoquer dans votre compte Google.",
            ):
                try:
                    service.disconnect()
                    self.service_result("")
                except Exception:
                    self.service_note.setText(
                        "Déconnexion impossible. Vérifiez le Gestionnaire d’identifiants."
                    )
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Client Google pour ordinateur", "", "Client OAuth (*.json)"
        )
        if not path:
            return
        for b in self.service_buttons.values():
            b.setEnabled(False)
        self.service_note.setText(
            "Terminez la connexion dans votre navigateur. Gardez cette fenêtre ouverte."
        )

        def authorize():
            try:
                service.connect(path, self.oauth_cancel)
                message = ""
            except Failure as exc:
                message = str(exc)
            except Exception:
                message = "Connexion impossible. Vérifiez votre client OAuth et les accès Google."
            if not self.oauth_cancel.is_set():
                self.connected.emit(message)

        threading.Thread(target=authorize, daemon=True).start()

    def service_result(self, message):
        if not message:
            if self.c.busy.is_set():
                QTimer.singleShot(500, lambda: self.service_result(message))
                return
            from ..runtime import build

            self.c.agent = build(self.c.cfg, self.c.store, self.c.confirm, self.c.emit)
        self.update_services()
        self.service_note.setText(message or "Accès mis à jour.")

    def memory_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(label("Souvenirs enregistrés sur ce PC", "head"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher…")
        self.search.textChanged.connect(self.refresh)
        v.addWidget(self.search)
        self.facts = QListWidget()
        v.addWidget(self.facts)
        v.addWidget(button("Oublier la sélection", lambda: self.delete(True)))
        v.addWidget(label("Rappels à venir", "head"))
        self.alerts = QListWidget()
        v.addWidget(self.alerts)
        v.addWidget(button("Supprimer le rappel", lambda: self.delete(False)))
        self.tabs.addTab(w, "Mémoire")

    def refresh(self):
        self.facts.clear()
        self.alerts.clear()
        for i, s in self.store.facts(self.search.text()):
            self.facts.addItem(f"{i} · {s}")
        for i, s, t in self.store.alerts():
            self.alerts.addItem(f"{i} · {datetime.fromtimestamp(t):%d/%m/%Y %H:%M} · {s}")
        self.names.clear()
        self.names.addItems(self.store.routines().keys())

    def delete(self, fact):
        item = (self.facts if fact else self.alerts).currentItem()
        if item and confirm(self, "Supprimer ?", item.text()):
            i = int(item.text().split(" · ")[0])
            if fact:
                self.store.forget(i)
            else:
                self.store.query("DELETE FROM alerts WHERE id=?", (i,))
            self.refresh()

    def routine_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.names = QComboBox()
        self.names.activated.connect(self.select)
        v.addLayout(row(self.names, button("Charger", self.select), button("Nouvelle routine", self.new)))
        self.name = QLineEdit()
        self.name.setPlaceholderText("Phrase de déclenchement")
        v.addWidget(self.name)
        self.steps = QPlainTextEdit()
        v.addWidget(self.steps)
        tools = QComboBox()
        tools.addItem("Consulter les paramètres d’un outil…")
        self.help = label("Les étapes sont exécutées dans l’ordre. Le test réalise les actions.", "sub")
        self.help.setWordWrap(True)
        tools.addItems(sorted(self.c.agent.reg.tools))

        def info(k):
            if k in self.c.agent.reg.tools:
                spec = self.c.agent.reg.tools[k].spec()["function"]
                self.help.setText(
                    spec["description"]
                    + "   "
                    + json.dumps(spec["parameters"]["properties"], ensure_ascii=False)
                )

        tools.currentTextChanged.connect(info)
        v.addWidget(tools)
        v.addWidget(self.help)
        v.addLayout(
            row(
                button("Supprimer", self.remove),
                button("Tester", self.run),
                button("Enregistrer", self.save),
            )
        )
        self.tabs.addTab(w, "Routines")
        self.refresh()
        self.new()

    def new(self):
        self.old = None
        self.name.setText("mode travail")
        self.steps.setPlainText(EXAMPLE)

    def select(self):
        if self.names.currentText():
            self.old = self.names.currentText()
            self.name.setText(self.old)
            self.steps.setPlainText(self.store.routines()[self.old])

    def save(self):
        try:
            self.store.save_routine(self.name.text(), self.steps.toPlainText(), self.c.agent.reg, self.old)
            self.old = normal(self.name.text())
            self.refresh()
            self.names.setCurrentText(self.old)
            return True
        except Exception as e:
            QMessageBox.warning(self, "Routine invalide", str(e)[:350])

    def run(self):
        if confirm(self, "Test réel", "Enregistrer puis exécuter ces actions ?") and self.save():
            self.accept()
            self.c.start_job(self.old, steps=self.store.routine_steps(self.old))

    def remove(self):
        if self.old and confirm(self, "Supprimer ?", self.old):
            self.store.remove_routine(self.old)
            self.refresh()
            self.new()
