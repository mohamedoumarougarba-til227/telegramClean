"""Modern local desktop client. No Telegram operations occur without explicit confirmation."""
import csv
import json
import queue
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QLockFile,QUrl
from PySide6.QtGui import QColor,QIcon,QPixmap,QPainter,QDesktopServices
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QLineEdit,QComboBox,QCheckBox,QSpinBox,QTableWidget,QTableWidgetItem,
    QAbstractItemView,QHeaderView,QMessageBox,QInputDialog,QDialog,QPlainTextEdit,QProgressBar,
    QSystemTrayIcon,QStyle,QFrame,QFileDialog)
from engine import Engine,ROOT,REPORTS,csv_safe
from state import Store,Job
import qrcode

VERSION="2.0.0-rc.2"
CATEGORIES={"Bot":"Bot","Groupe":"Group","Canal":"Channel","Compte supprimé":"Deleted account",
            "Compte inactif":"Inactive account","Notification":"Signup notice","À vérifier":"Review",
            "Protégé":"Protected","Autre":"Other"}
STATUS_EN={"pending":"Pending","running":"Running","done":"Done","already_absent":"Already absent",
           "failed":"Failed","skipped":"Skipped","uncertain":"Uncertain"}
STATUS_FR={"pending":"En attente","running":"En cours","done":"Réussi","already_absent":"Déjà absent",
           "failed":"Échec","skipped":"Ignoré","uncertain":"Incertain"}
REASONS={"Conversation conservée":"Conversation retained","Exception, propriétaire ou compte système":"Owner, system account or exception",
    "Compte marqué supprimé par Telegram":"Account marked deleted by Telegram","Bloquer puis supprimer":"Block and remove",
    "Dernière connexion : ":"Last seen: ","Statut inconnu / masqué":"Unknown / hidden status",
    "Statut non interprété":"Unrecognized status","Date de connexion inconnue":"Unknown last seen",
    " ; ancien dialogue":"; old dialog","Unique événement : a rejoint Telegram":"Only event: joined Telegram",
    "Uniquement notifications d’inscription":"Only signup notices","Se désabonner":"Leave channel",
    "Dernier message ancien":"Old last message","Groupe récent ou date inconnue":"Recent group or unknown date",
    " — épinglé : choix manuel":" — pinned: manual selection","Inconnue":"Unknown"}
def icon():
    pix=QPixmap(64,64);pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#168bd2"));p.setPen(Qt.PenStyle.NoPen);p.drawRoundedRect(2,2,60,60,15,15)
    p.setPen(QColor("#ffffff"));f=p.font();f.setPixelSize(34);f.setBold(True);p.setFont(f)
    p.drawText(pix.rect(),Qt.AlignmentFlag.AlignCenter,"✓");p.end()
    return QIcon(pix)
class Window(QMainWindow):
    def __init__(self,store):
        super().__init__()
        self.store=store;self.settings=store.settings();self.fr=self.settings.get("language")=="fr"
        self.events=queue.Queue();self.engine=Engine(lambda *args:self.events.put(args))
        self.account=None;self.transport=False;self.rows={};self.selected=set();self.excluded=set();self.job=None
        self.busy=None;self.fresh=False;self.rendering=False;self.qr=None;self.qr_label=None;self.close_requested=False;self.shutdown_future=None;self.shutdown_ticks=0;self.allow_close=False
        self.last_account=store.data.get("last_account");self.loading=True
        self.setWindowTitle("telegramClean • TIL | "+VERSION);self.setWindowIcon(icon());self.resize(1350,810);self.setMinimumSize(980,650)
        self.labels=[];self.buttons=[];self.build();self.load_settings()
        if self.last_account:
            self.load_cache(self.last_account)
        self.tray=QSystemTrayIcon(icon(),self)
        if QSystemTrayIcon.isSystemTrayAvailable(): self.tray.show()
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(75)
        self.loading=False;self.update_language();self.apply_theme();self.refresh();self.controls();self.save_settings()
    def tr(self,en,fr): return fr if self.fr else en
    def reason(self,text):
        if self.fr:return text
        for a,b in REASONS.items():text=text.replace(a,b)
        return text
    def label(self,en,fr):
        w=QLabel();self.labels.append((w,en,fr));return w
    def button(self,en,fr,fn,standard=None,primary=False):
        b=QPushButton();self.buttons.append((b,en,fr));b.clicked.connect(fn)
        if standard is not None:b.setIcon(self.style().standardIcon(standard))
        if primary:b.setProperty("primary",True)
        return b
    def build(self):
        root=QWidget();self.setCentralWidget(root);layout=QVBoxLayout(root);layout.setContentsMargins(22,18,22,14);layout.setSpacing(10)
        head=QHBoxLayout();title=QLabel("telegramClean");title.setObjectName("title");head.addWidget(title)
        head.addWidget(self.label("LOCAL • OPEN SOURCE","LOCAL • OPEN SOURCE"));head.addStretch()
        self.account_label=QLabel();head.addWidget(self.account_label)
        self.language=QComboBox();self.language.addItems(["English","Français"]);head.addWidget(self.language)
        self.theme=QComboBox();self.theme.addItem("Light","light");self.theme.addItem("Dark","dark");head.addWidget(self.theme)
        layout.addLayout(head)
        self.language.currentIndexChanged.connect(self.language_changed);self.theme.currentIndexChanged.connect(self.theme_changed)
        auth=QFrame();auth.setObjectName("panel");grid=QGridLayout(auth)
        self.api=QLineEdit();self.api.setPlaceholderText("API ID");self.secret=QLineEdit();self.secret.setPlaceholderText("API hash");self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.phone=QLineEdit();self.phone.setPlaceholderText("+ country code");self.mode=QComboBox();self.mode.addItem("QR code","QR");self.mode.addItem("Code","code")
        self.remember=QCheckBox();self.labels.append((self.remember,"Remember credentials securely","Mémoriser les identifiants de façon sécurisée"))
        for i,(label,w) in enumerate([(self.label("API ID","API ID"),self.api),(self.label("API hash","API hash"),self.secret),(self.label("Phone (optional for QR)","Téléphone (facultatif pour QR)"),self.phone),(self.label("Login method","Connexion"),self.mode)]):
            grid.addWidget(label,0,i);grid.addWidget(w,1,i)
        sp=QStyle.StandardPixmap
        self.connect_btn=self.button("Connect","Connecter",self.connect,sp.SP_DialogYesButton,True)
        self.disconnect_btn=self.button("Disconnect","Déconnecter",lambda:self.disconnect(False),sp.SP_DialogCloseButton)
        self.revoke_btn=self.button("Revoke session","Révoquer la session",lambda:self.disconnect(True))
        grid.addWidget(self.connect_btn,1,4);grid.addWidget(self.disconnect_btn,1,5);grid.addWidget(self.revoke_btn,1,6);grid.addWidget(self.remember,2,0,1,4)
        self.docs=self.button("Get API credentials","Obtenir les identifiants API",lambda:QDesktopServices.openUrl(QUrl("https://my.telegram.org/")))
        grid.addWidget(self.docs,2,5,1,2);layout.addWidget(auth)
        options=QHBoxLayout()
        options.addWidget(self.label("Inactivity (months)","Inactivité (mois)"));self.months=QSpinBox();self.months.setRange(1,120);options.addWidget(self.months)
        self.unknown=QCheckBox();self.labels.append((self.unknown,"Allow old hidden-status dialogs","Autoriser anciens statuts masqués"));options.addWidget(self.unknown)
        self.recent=QCheckBox();self.labels.append((self.recent,"Allow recent groups","Autoriser groupes récents"));options.addWidget(self.recent)
        self.notify_end=QCheckBox();self.labels.append((self.notify_end,"Finish alerts","Alertes de fin"));options.addWidget(self.notify_end)
        self.notify_errors=QCheckBox();self.labels.append((self.notify_errors,"Error alerts","Alertes d'erreur"));options.addWidget(self.notify_errors)
        options.addStretch();layout.addLayout(options)
        for w in (self.months,self.unknown,self.recent):
            (w.valueChanged if w is self.months else w.toggled).connect(self.criteria_changed)
        for w in (self.notify_end,self.notify_errors):w.toggled.connect(self.save_settings)
        self.remember.toggled.connect(self.remember_changed)
        toolbar=QHBoxLayout()
        self.scan_btn=self.button("Scan / refresh","Analyser / actualiser",self.scan,sp.SP_BrowserReload,True)
        self.suggest_btn=self.button("Select suggestions","Cocher suggestions",self.suggest)
        self.check_btn=self.button("Check highlighted","Cocher surbrillance",lambda:self.mark(self.highlighted(),True))
        self.uncheck_btn=self.button("Uncheck highlighted","Décocher surbrillance",lambda:self.mark(self.highlighted(),False))
        self.visible_btn=self.button("Check visible","Cocher visibles",lambda:self.mark(self.visible(),True))
        self.clear_btn=self.button("Clear all","Tout décocher",lambda:self.mark(set(self.selected),False))
        for b in (self.scan_btn,self.suggest_btn,self.check_btn,self.uncheck_btn,self.visible_btn,self.clear_btn):toolbar.addWidget(b)
        toolbar.addStretch();layout.addLayout(toolbar)
        filters=QHBoxLayout();self.search=QLineEdit();self.search.setClearButtonEnabled(True);self.search.textChanged.connect(self.filter)
        filters.addWidget(self.search,1);self.category=QComboBox();self.category.currentIndexChanged.connect(self.filter);filters.addWidget(self.category)
        self.protect_btn=self.button("Exclude highlighted","Exclure surbrillance",lambda:self.protect(True),sp.SP_DialogApplyButton)
        self.unprotect_btn=self.button("Remove exclusions","Retirer exclusions",lambda:self.protect(False))
        self.exclusions_btn=self.button("Exclusions","Exclusions",self.exclusions)
        for b in (self.protect_btn,self.unprotect_btn,self.exclusions_btn):filters.addWidget(b)
        layout.addLayout(filters)
        self.stats=QLabel();self.stats.setObjectName("stats");layout.addWidget(self.stats)
        self.table=QTableWidget(0,8);self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True);self.table.verticalHeader().hide();self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5,QHeaderView.ResizeMode.Stretch)
        for i,w in [(0,48),(2,125),(3,100),(4,85),(6,105),(7,120)]:self.table.setColumnWidth(i,w)
        self.table.itemChanged.connect(self.item_changed);self.table.setSortingEnabled(True);layout.addWidget(self.table,1)
        action=QHBoxLayout();self.delete_btn=self.button("Clean selected","Nettoyer sélection",lambda:self.execute("delete"),sp.SP_TrashIcon,True)
        self.archive_btn=self.button("Archive selected","Archiver sélection",lambda:self.execute("archive"),sp.SP_DirIcon)
        self.pause_btn=self.button("Pause","Pause",self.pause);self.resume_btn=self.button("Resume","Reprendre",self.resume,sp.SP_MediaPlay)
        self.stop_btn=self.button("Stop after current","Arrêter après tâche",self.stop,sp.SP_MediaStop)
        self.retry_btn=self.button("Retry / restore queue","Réessayer / restaurer",self.retry)
        self.export_btn=self.button("Export plan","Exporter simulation",self.export)
        self.history_btn=self.button("History","Historique",self.history)
        self.reports_btn=self.button("Reports","Rapports",lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT))))
        for b in (self.delete_btn,self.archive_btn,self.pause_btn,self.resume_btn,self.stop_btn):action.addWidget(b)
        action.addStretch()
        layout.addLayout(action)
        tools=QHBoxLayout()
        self.licenses_btn=self.button("Licenses / sources","Licences / sources",self.show_licenses)
        for b in (self.retry_btn,self.export_btn,self.history_btn,self.reports_btn,self.licenses_btn):tools.addWidget(b)
        tools.addStretch();layout.addLayout(tools)
        self.progress=QProgressBar();self.progress.setRange(0,1);self.progress.setValue(0);layout.addWidget(self.progress)
        self.status=QLabel();self.status.setTextFormat(Qt.TextFormat.PlainText);self.status.setWordWrap(True);layout.addWidget(self.status)
    def load_settings(self):
        self.language.setCurrentIndex(1 if self.fr else 0);self.theme.setCurrentIndex(1 if self.settings.get("theme")=="dark" else 0)
        self.months.setValue(int(self.settings.get("months",6)));self.unknown.setChecked(bool(self.settings.get("unknown",False)));self.recent.setChecked(bool(self.settings.get("recent",False)))
        self.notify_end.setChecked(self.settings.get("finish_alerts",True));self.notify_errors.setChecked(self.settings.get("error_alerts",False))
        self.remember.setChecked(self.settings.get("remember",False))
        if self.remember.isChecked():
            try:
                from keyring.backends.Windows import WinVaultKeyring
                keyring=WinVaultKeyring()
                saved=json.loads(keyring.get_password("TIL-telegramClean","api") or "{}")
                self.api.setText(saved.get("api",""));self.secret.setText(saved.get("hash",""));self.phone.setText(saved.get("phone",""))
            except Exception:pass
    def save_settings(self,*_):
        if not hasattr(self,"status") or self.loading:return
        self.store.set_settings(dict(language="fr" if self.fr else "en",theme=self.theme.currentData(),months=self.months.value(),unknown=self.unknown.isChecked(),recent=self.recent.isChecked(),finish_alerts=self.notify_end.isChecked(),error_alerts=self.notify_errors.isChecked(),remember=self.remember.isChecked()))
    def remember_changed(self,value):
        if not self.loading and not value:
            try:
                from keyring.backends.Windows import WinVaultKeyring
                keyring=WinVaultKeyring()
                keyring.delete_password("TIL-telegramClean","api")
            except Exception:pass
        self.save_settings()
    def language_changed(self,*_):
        self.fr=self.language.currentIndex()==1
        if hasattr(self,"table"):self.update_language();self.refresh();self.save_settings()
    def theme_changed(self,*_):
        if hasattr(self,"table"):self.apply_theme();self.save_settings()
    def update_language(self):
        for w,en,fr in self.labels+self.buttons:w.setText(self.tr(en,fr))
        self.search.setPlaceholderText(self.tr("Search name, username or ID…","Rechercher nom, pseudo ou ID…"))
        self.table.setHorizontalHeaderLabels(self.tr(["✓","Conversation","Category","Last message","Archived","Reason / last seen","Queue state","ID"],["✓","Conversation","Catégorie","Dernier msg","Archivée","Motif / connexion","État file","ID"]))
        val=self.category.currentData();self.category.blockSignals(True);self.category.clear()
        for key,en,fr in [("all","All dialogs","Toutes"),("selected","Checked","Cochées"),("excluded","Excluded","Exclues"),("failed","Failed / uncertain","Échecs / incertains"),("archived","Archived","Archivées")]:
            self.category.addItem(self.tr(en,fr),key)
        for fr,en in CATEGORIES.items():self.category.addItem(self.tr(en,fr),fr)
        self.category.setCurrentIndex(max(0,self.category.findData(val)));self.category.blockSignals(False)
        self.theme.setItemText(0,self.tr("Light","Clair"));self.theme.setItemText(1,self.tr("Dark","Sombre"))
        self.update_account_label()

    def update_account_label(self):
        if self.account is not None:
            status=self.tr("Connected","Connecté") if self.transport else self.tr("Offline — scan to reconnect","Hors ligne — analyser pour reconnecter")
            self.account_label.setText(status+" · "+str(self.account))
        else:
            self.account_label.setText(self.tr("Offline / cached review","Hors ligne / aperçu local"))
        self.controls()
    def apply_theme(self):
        dark=self.theme.currentData()=="dark"
        bg,card,fg,border,alt,accent=("#111827","#1d2939","#edf4ff","#36465c","#172334","#267cc7") if dark else ("#edf3f9","#ffffff","#17283d","#cbd8e6","#f5f8fc","#0879bc")
        self.setStyleSheet(f"""QWidget{{background:{bg};color:{fg};font-family:'Segoe UI';font-size:13px;}}
QFrame#panel,QTableWidget,QLineEdit,QComboBox,QSpinBox{{background:{card};border:1px solid {border};border-radius:7px;}}
QLabel#title{{font-size:29px;font-weight:700;color:{accent};}} QLabel#stats{{font-weight:600;padding:7px;}}
QPushButton{{background:{card};border:1px solid {border};border-radius:7px;padding:7px 9px;}}
QPushButton:hover{{border-color:{accent};}} QPushButton[primary="true"]{{background:{accent};color:white;font-weight:600;border-color:{accent};}}
QPushButton:disabled{{color:#8894a2;background:{alt};border-color:{border};}}
QLineEdit,QComboBox,QSpinBox{{padding:6px;}} QTableWidget{{alternate-background-color:{alt};gridline-color:{border};selection-background-color:{accent};selection-color:white;}}
QHeaderView::section{{background:{card};color:{fg};border:0;border-bottom:1px solid {border};padding:8px;font-weight:600;}}
QProgressBar{{border:1px solid {border};border-radius:6px;background:{card};text-align:center;}} QProgressBar::chunk{{background:{accent};border-radius:5px;}}""")
    def criteria_changed(self,*_):
        self.fresh=False;self.save_settings()
        if hasattr(self,"scan_btn"):self.controls()
    def load_cache(self,account):
        state=self.store.account(account);self.rows={str(r["id"]):r for r in state.get("inventory",[])}
        self.selected=set(state.get("selected",[]));self.excluded=set(state.get("excluded",[]))
        self.job=Job(self.store,account);self.fresh=False
    def persist_review(self):
        if self.account is None:return
        cached=[{k:r.get(k) for k in ("id","name","username","cat","date","reason","auto","allowed","archived")} for r in self.rows.values()]
        self.store.update(self.account,inventory=cached,selected=sorted(self.selected),excluded=sorted(self.excluded))
    def status_text(self,text):self.status.setText(self.translate_status(str(text)))
    def translate_status(self,s):
        if self.fr:
            for en,fr in [("Processing ","Traitement : "),("Disconnected","Déconnecté"),("Batch finished. Refresh before another operation.","Lot terminé. Actualisez avant une autre opération.")]:s=s.replace(en,fr)
        else:
            for fr,en in [("Limite Telegram : attente de ","Telegram rate limit: waiting "),("Analyse : ","Scanning: "),("conversations analysées ; seuil : ","dialogs scanned; cutoff: "),("Vérifiez les sélections.","Review your selection."),("Analyse interrompue : relancer avant nettoyage.","Scan interrupted; refresh before cleaning."),("Connexion réussie. Cliquez sur Analyser / Actualiser.","Connected. Click Scan / refresh."),("Code envoyé à votre conversation officielle Telegram sur un autre appareil.","Code sent to your official Telegram chat on another device."),("Code envoyé par SMS.","Code sent by SMS."),("Code envoyé à votre adresse e-mail de connexion Telegram.","Code sent to your Telegram login email."),("Code communiqué par appel téléphonique.","Code delivered by phone call."),("Saisissez le code ici :","Enter the code:"),("Mot de passe de double authentification :","Two-step verification password:"),("Numéro international :","International phone number:")]:s=s.replace(fr,en)
        return self.reason(s)
    def controls(self):
        if not hasattr(self,"table"):return
        idle=self.busy is None and not self.close_requested;ready=idle and self.account is not None and self.fresh
        self.connect_btn.setEnabled(idle and self.account is None)
        for w in (self.api,self.secret,self.phone,self.mode,self.remember):w.setEnabled(idle and self.account is None)
        for b in (self.disconnect_btn,self.revoke_btn,self.scan_btn):b.setEnabled(idle and self.account is not None)
        for w in (self.months,self.unknown,self.recent):w.setEnabled(idle)
        for b in (self.suggest_btn,self.check_btn,self.visible_btn,self.delete_btn,self.archive_btn,self.retry_btn,self.export_btn):b.setEnabled(ready)
        for b in (self.uncheck_btn,self.clear_btn):b.setEnabled(ready or self.busy=="job")
        for b in (self.protect_btn,self.unprotect_btn,self.exclusions_btn):b.setEnabled(idle and self.account is not None)
        self.pause_btn.setEnabled(self.busy=="job" and self.job is not None and not self.job.paused())
        self.resume_btn.setEnabled(self.busy=="job" and self.job is not None and self.job.paused())
        self.stop_btn.setEnabled(self.busy is not None)
    def begin(self,kind,coro):
        self.busy=kind;self.controls();self.engine.start(coro)
    def connect(self):
        try:
            api=int(self.api.text());secret=self.secret.text().strip()
            if api<=0 or not secret:raise ValueError()
        except ValueError:self.alert("Valid API ID and hash required.","API ID et hash valides requis.");return
        if self.remember.isChecked():
            try:
                from keyring.backends.Windows import WinVaultKeyring
                keyring=WinVaultKeyring()
                keyring.set_password("TIL-telegramClean","api",json.dumps({"api":str(api),"hash":secret,"phone":self.phone.text()}))
            except Exception:self.alert("Credential vault unavailable; not saved.","Coffre indisponible ; identifiants non enregistrés.")
        else:
            try:
                from keyring.backends.Windows import WinVaultKeyring
                keyring=WinVaultKeyring()
                keyring.delete_password("TIL-telegramClean","api")
            except Exception:pass
        self.begin("connect",self.engine.connect_only(api,secret,self.phone.text().strip(),self.mode.currentData()))
    def disconnect(self,revoke):
        if not self.confirm("Revoke only this tool's session?" if revoke else "Disconnect and keep the local session?","Révoquer uniquement cette session ?" if revoke else "Déconnecter et conserver la session locale ?"):return
        self.persist_review();self.begin("disconnect",self.engine.disconnect(revoke))
    def scan(self):
        if self.account is None:return
        self.fresh=False;self.progress.setRange(0,0)
        self.begin("scan",self.engine.scan_async(self.account,self.months.value(),self.unknown.isChecked(),set(),self.recent.isChecked()))
    def eligible(self,k):
        r=self.rows.get(k,{})
        return bool(r.get("allowed") and r.get("cat")!="Protégé" and k not in self.excluded)
    def queue_states(self):return {r["id"]:r for r in self.job.snapshot()} if self.job else {}
    def refresh(self):
        self.rendering=True;highlighted=self.highlighted();self.table.setSortingEnabled(False);self.table.setRowCount(0)
        states=self.queue_states()
        for k,r in self.rows.items():
            i=self.table.rowCount();self.table.insertRow(i);qstate=states.get(k,{}).get("status","")
            check=QTableWidgetItem();check.setData(Qt.ItemDataRole.UserRole,k)
            can_toggle=(self.fresh and self.busy is None and self.eligible(k)) or (self.busy=="job" and qstate=="pending" and k in self.selected)
            check.setFlags(Qt.ItemFlag.ItemIsSelectable|Qt.ItemFlag.ItemIsEnabled|(Qt.ItemFlag.ItemIsUserCheckable if can_toggle else Qt.ItemFlag.NoItemFlags))
            check.setCheckState(Qt.CheckState.Checked if k in self.selected else Qt.CheckState.Unchecked);self.table.setItem(i,0,check)
            cat=r.get("cat","Autre");shown=self.tr("Excluded","Exclue") if k in self.excluded else self.tr(CATEGORIES.get(cat,cat),cat)
            vals=[r.get("name","")+(" @"+r["username"] if r.get("username") else ""),shown,self.reason(r.get("date","") or ""),self.tr("Yes","Oui") if r.get("archived") else "—",self.reason(r.get("reason","") or ""),STATUS_FR.get(qstate,qstate) if self.fr else STATUS_EN.get(qstate,qstate),k]
            for j,v in enumerate(vals,1):
                item=QTableWidgetItem(str(v));item.setFlags(Qt.ItemFlag.ItemIsSelectable|Qt.ItemFlag.ItemIsEnabled);self.table.setItem(i,j,item)
                if j==6 and qstate:item.setToolTip(states[k].get("detail",""))
            if k in highlighted:
                from PySide6.QtCore import QItemSelectionModel
                self.table.selectionModel().select(self.table.model().index(i,0),QItemSelectionModel.SelectionFlag.Select|QItemSelectionModel.SelectionFlag.Rows)
        self.table.setSortingEnabled(True);self.rendering=False;self.filter();self.update_stats()
    def highlighted(self):
        return {str(self.table.item(index.row(),0).data(Qt.ItemDataRole.UserRole)) for index in self.table.selectionModel().selectedRows() if self.table.item(index.row(),0)}
    def visible(self):
        return {str(self.table.item(i,0).data(Qt.ItemDataRole.UserRole)) for i in range(self.table.rowCount()) if not self.table.isRowHidden(i)}
    def filter(self,*_):
        if not hasattr(self,"table") or self.rendering:return
        term=self.search.text().casefold();cat=self.category.currentData();states=self.queue_states()
        for i in range(self.table.rowCount()):
            k=str(self.table.item(i,0).data(Qt.ItemDataRole.UserRole));r=self.rows[k]
            match=(cat in (None,"all") or cat==r.get("cat") or (cat=="selected" and k in self.selected) or (cat=="excluded" and k in self.excluded) or (cat=="archived" and r.get("archived")) or (cat=="failed" and states.get(k,{}).get("status") in ("failed","uncertain")))
            self.table.setRowHidden(i,not (match and term in (r.get("name","")+" "+r.get("username","")+" "+k).casefold()))
    def item_changed(self,item):
        if self.rendering or item.column()!=0:return
        k=str(item.data(Qt.ItemDataRole.UserRole));checked=item.checkState()==Qt.CheckState.Checked
        # Defer rebuilding until the Qt itemChanged signal returns.
        QTimer.singleShot(0,lambda:self.mark({k},checked))
    def mark(self,ids,value):
        if self.busy=="job":
            if not value:
                self.selected.difference_update(self.job.skip(ids))
        elif self.busy is None and self.fresh:
            if value:self.selected.update(k for k in ids if self.eligible(k))
            else:self.selected.difference_update(ids)
        self.persist_review();self.refresh();self.controls()
    def suggest(self):self.mark({k for k,r in self.rows.items() if r.get("auto")},True)
    def protect(self,add):
        ids=self.highlighted()
        if add:self.excluded.update(ids);self.selected.difference_update(ids)
        else:self.excluded.difference_update(ids)
        self.persist_review();self.refresh()
    def exclusions(self):
        d=QDialog(self);d.setWindowTitle(self.tr("Persistent exclusions","Exclusions persistantes"));d.resize(600,420);l=QVBoxLayout(d)
        t=QTableWidget(0,2);t.setHorizontalHeaderLabels(["ID",self.tr("Conversation","Conversation")]);t.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);t.horizontalHeader().setStretchLastSection(True)
        for k in sorted(self.excluded):
            n=t.rowCount();t.insertRow(n);item=QTableWidgetItem(k);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable);item.setCheckState(Qt.CheckState.Unchecked);t.setItem(n,0,item);t.setItem(n,1,QTableWidgetItem(self.rows.get(k,{}).get("name","—")))
        l.addWidget(t)
        b=QPushButton(self.tr("Remove highlighted exclusions","Retirer les exclusions sélectionnées"))
        def remove():
            ids={t.item(i.row(),0).text() for i in t.selectionModel().selectedRows()}|{t.item(i,0).text() for i in range(t.rowCount()) if t.item(i,0).checkState()==Qt.CheckState.Checked};self.excluded.difference_update(ids);self.persist_review();self.refresh();d.accept()
        b.clicked.connect(remove);l.addWidget(b)
        add=QPushButton(self.tr("Add by exact name, username or ID","Ajouter par nom exact, pseudo ou ID"))
        def add_exact():
            value,ok=QInputDialog.getText(d,"telegramClean",self.tr("Exact name, @username or ID","Nom exact, @pseudo ou ID"))
            if not ok:return
            value=value.strip().casefold().lstrip("@")
            matches={k for k,r in self.rows.items() if value and value in {k,r.get("username","").casefold(),r.get("name","").casefold()}}
            if not matches:self.alert("No match in current inventory.","Aucun résultat dans l’inventaire.");return
            self.excluded.update(matches);self.selected.difference_update(matches);self.persist_review();self.refresh();d.accept()
        add.clicked.connect(add_exact);l.addWidget(add);d.exec()
    def update_stats(self):
        c=Counter(r.get("cat") for r in self.rows.values());states=Counter(x["status"] for x in self.queue_states().values())
        self.stats.setText(f"{len(self.rows)} "+self.tr("dialogs","conversations")+f"  •  {len(self.selected)} "+self.tr("checked","cochées")+f"  •  {len(self.excluded)} "+self.tr("excluded","exclues")+"  |  "+"  ·  ".join(self.tr(CATEGORIES.get(k,k),k)+": "+str(v) for k,v in sorted(c.items())))
        if self.busy=="job" or states:
            total=sum(states.values());processed=states["done"]+states["already_absent"]+states["failed"]+states["skipped"]+states["uncertain"]
            if self.busy=="job" or self.busy is None:self.progress.setRange(0,max(1,total));self.progress.setValue(processed)
    def confirm(self,en,fr):return QMessageBox.question(self,"telegramClean",self.tr(en,fr))==QMessageBox.StandardButton.Yes
    def alert(self,en,fr):QMessageBox.information(self,"telegramClean",self.tr(en,fr))
    def execute(self,action,ids=None,retry=False):
        if not self.fresh or self.busy or self.account is None:return
        rows=[r for k,r in self.rows.items() if k in (self.selected if ids is None else ids) and self.eligible(k)]
        if not rows:self.alert("No eligible dialogs.","Aucune conversation éligible.");return
        summary="\n".join(self.tr(CATEGORIES.get(k,k),k)+": "+str(v) for k,v in Counter(r["cat"] for r in rows).items())
        if not self.confirm(f"{action.upper()} {len(rows)} dialogs?\n{summary}\nDeletion is irreversible; groups/channels will be left. Archive only moves dialogs.",f"{action.upper()} {len(rows)} conversations ?\n{summary}\nLa suppression est irréversible ; les groupes/canaux seront quittés. L'archivage déplace seulement."):return
        if any(str(r["id"]) in self.uncertain_ids() for r in rows) and not self.confirm("Some prior outcomes are uncertain. Verify them in Telegram first. Continue?","Certains résultats précédents sont incertains. Vérifiez-les dans Telegram. Continuer ?"):return
        if action=="delete":
            word=self.tr("DELETE","SUPPRIMER");v,ok=QInputDialog.getText(self,"telegramClean",self.tr("Type ","Saisissez ")+word)
            if not ok or v!=word:return
        self.selected={str(r["id"]) for r in rows};self.persist_review()
        if retry:
            self.job.retry_pending({str(r["id"]) for r in rows})
        else:
            self.job.prepare(rows,action)
        self.begin("job",self.engine.run_job(self.job,dict(self.rows),self.account));self.refresh()

    def uncertain_ids(self):
        account=self.account or self.last_account
        if account is None:
            return set()
        data=self.store.account(account)
        unresolved=set()
        for item in [x for h in data.get("history",[]) for x in h.get("items",[])]+data.get("queue",[]):
            if item["status"]=="uncertain":unresolved.add(item["id"])
            elif item["status"] in ("done","already_absent"):unresolved.discard(item["id"])
        return unresolved
    def pause(self):self.job.pause(True);self.status_text(self.tr("Paused after current request.","Pause après la requête en cours."));self.controls()
    def resume(self):self.job.pause(False);self.controls()
    def stop(self):
        if self.busy=="job":self.job.stop();self.job.pause(False);self.status_text(self.tr("Stopping after current request…","Arrêt après la requête en cours…"))
        elif self.busy:self.engine.stop.set()
        self.controls()
    def retry(self):
        if not self.job:return
        items=[x for x in self.job.snapshot() if x["status"] in ("failed","pending") and x["id"] not in self.uncertain_ids()]
        if not items:self.alert("No pending or failed items.","Aucune tâche en attente ou échouée.");return
        actions={x["action"] for x in items}
        if len(actions)!=1:self.alert("Mixed actions; select a new plan.","Actions mixtes ; créez une nouvelle sélection.");return
        self.execute(next(iter(actions)),{x["id"] for x in items},retry=True)
    def export(self):
        path=REPORTS/("plan_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".csv")
        with path.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f);w.writerow(["ID","Name","Category","Last message","Reason"])
            for k in sorted(self.selected):
                if self.eligible(k):
                    r=self.rows[k];w.writerow([csv_safe(str(v)) for v in (k,r["name"],r["cat"],r["date"],r["reason"])])
        self.alert("Preview saved: "+str(path),"Simulation enregistrée : "+str(path))
    def history(self):
        account=self.account or self.last_account
        state=self.store.account(account) if account else {};entries=state.get("history",[])+[{"at":"Current","items":state.get("queue",[])}]
        dialog=QDialog(self);dialog.setWindowTitle(self.tr("Local operation history","Historique local"));dialog.resize(820,480);layout=QVBoxLayout(dialog)
        view=QPlainTextEdit();view.setReadOnly(True)
        view.setPlainText("\n\n".join(str(e["at"])+"\n"+"\n".join(x["status"]+" | "+x["action"]+" | "+x["name"]+" | "+x["detail"] for x in e["items"]) for e in entries));layout.addWidget(view);dialog.exec()
    def show_licenses(self):
        import shutil
        root=Path(getattr(sys,"_MEIPASS",Path(__file__).parent))
        bundle=root/"legal-materials.zip"
        text=self.tr("Original application: MIT. Qt/PySide/Shiboken: LGPLv3 and applicable third-party licenses. Modified compatible libraries may be used to rebuild this application; reverse engineering for debugging those modifications is permitted. Source and build materials: https://github.com/mohamedoumarougarba-til227/telegramClean/releases","Application originale : MIT. Qt/PySide/Shiboken : LGPLv3 et licences tierces applicables. Vous pouvez reconstruire avec des bibliothèques compatibles modifiées ; leur rétro-ingénierie pour débogage est autorisée. Sources et éléments de compilation : https://github.com/mohamedoumarougarba-til227/telegramClean/releases")
        QMessageBox.information(self,"telegramClean — Licenses",text)
        if bundle.is_file():
            target,_=QFileDialog.getSaveFileName(self,self.tr("Save complete license materials","Enregistrer les licences complètes"),"telegramClean-legal-materials.zip","ZIP (*.zip)")
            if target:shutil.copyfile(bundle,target)
        else:
            QDesktopServices.openUrl(QUrl("https://github.com/mohamedoumarougarba-til227/telegramClean/blob/main/THIRD_PARTY_NOTICES.md"))
    def notify(self,text,error=False,each=False):
        if not (self.notify_errors.isChecked() if each else self.notify_end.isChecked()):return
        if self.tray.isVisible() and QSystemTrayIcon.supportsMessages():
            self.tray.showMessage("telegramClean",text,QSystemTrayIcon.MessageIcon.Critical if error else QSystemTrayIcon.MessageIcon.Information,7000)
        self.status_text(text)
    def show_qr(self,url,attempt):
        if self.engine.stop.is_set():return
        if self.qr is None:
            self.qr=QDialog(self);self.qr.setWindowTitle("Telegram QR");l=QVBoxLayout(self.qr)
            l.addWidget(QLabel(self.tr("Telegram mobile → Settings → Devices → Link Desktop Device","Telegram mobile → Paramètres → Appareils → Connecter un appareil")))
            self.qr_label=QLabel();l.addWidget(self.qr_label,alignment=Qt.AlignmentFlag.AlignCenter)
            self.qr.rejected.connect(self.engine.stop.set)
        qr=qrcode.QRCode(border=4);qr.add_data(url);qr.make(fit=True);matrix=qr.get_matrix();step=max(3,330//len(matrix))
        pix=QPixmap(step*len(matrix),step*len(matrix));pix.fill(Qt.GlobalColor.white);p=QPainter(pix)
        for y,row in enumerate(matrix):
            for x,black in enumerate(row):
                if black:p.fillRect(x*step,y*step,step,step,Qt.GlobalColor.black)
        p.end();self.qr_label.setPixmap(pix);self.qr.show()
    def hide_qr(self):
        if self.qr:self.qr.blockSignals(True);self.qr.close();self.qr.deleteLater();self.qr=None
    def poll(self):
        try:
            while True:
                kind,*a=self.events.get_nowait()
                if kind=="status":self.status_text(a[0])
                elif kind=="progress":self.progress.setRange(0,max(1,a[1]));self.progress.setValue(a[0])
                elif kind=="ask":
                    prompt,secret,answer=a;v,ok=QInputDialog.getText(self,"Telegram",self.translate_status(prompt),QLineEdit.EchoMode.Password if secret else QLineEdit.EchoMode.Normal);answer.put(v if ok else None)
                elif kind=="qr":self.show_qr(*a)
                elif kind=="qr_close":self.hide_qr()
                elif kind=="transport":
                    was_connected=self.transport
                    self.transport=a[0]
                    if was_connected and not self.transport:
                        self.fresh=False
                    self.update_account_label();self.controls()
                elif kind=="account":
                    self.account=a[0]
                    if self.account is not None:self.last_account=str(self.account);self.load_cache(self.account)
                    else:self.fresh=False;self.transport=False
                    self.update_language();self.refresh()
                elif kind=="rows":
                    if not self.engine.stop.is_set():
                        previously=set(self.rows);self.rows={str(r["id"]):r for r in a[0]};self.fresh=True
                        states=self.queue_states()
                        uncertain=self.uncertain_ids()
                        self.selected={k for k in self.rows if self.eligible(k) and states.get(k,{}).get("status") not in ("uncertain","done","already_absent") and k not in uncertain and (k in self.selected or (k not in previously and self.rows[k]["auto"]))}
                        self.persist_review();self.refresh()
                elif kind=="job_changed":self.refresh()
                elif kind=="removed":
                    k,action=a
                    if action=="archive":
                        if k in self.rows:self.rows[k]["archived"]=True
                    else:self.rows.pop(k,None)
                    self.selected.discard(k);self.persist_review();self.refresh()
                elif kind=="item_error":self.notify(self.tr("Operation failed: ","Échec : ")+a[1],True,True)
                elif kind=="job_done":
                    c=Counter(x["status"] for x in self.job.snapshot())
                    msg=self.tr(f"Finished: {c['done']} successful, {c['already_absent']} already absent, {c['failed']} failed, {c['uncertain']} uncertain, {c['skipped']} skipped, {c['pending']} pending.",f"Terminé : {c['done']} réussites, {c['already_absent']} déjà absentes, {c['failed']} échecs, {c['uncertain']} incertaines, {c['skipped']} ignorées, {c['pending']} en attente.")
                    self.notify(msg,bool(c["failed"] or c["uncertain"]));self.status_text(msg);self.fresh=False
                    if self.notify_end.isChecked() and not self.close_requested:QMessageBox.information(self,"telegramClean",msg+"\n"+a[0])
                elif kind in ("done","error"):
                    was=self.busy;self.busy=None;self.hide_qr()
                    if kind=="error":
                        if was in ("scan","job"):self.fresh=False
                        self.notify(a[0],True)
                        if not self.close_requested:QMessageBox.warning(self,"telegramClean",a[0])
                    elif was!="job":self.status_text(a[0])
                    self.controls();self.refresh()
                    if self.progress.maximum()==0:self.progress.setRange(0,1);self.progress.setValue(0)
                    if self.close_requested:QTimer.singleShot(0,self.close)
        except queue.Empty:pass
        except Exception as exc:
            self.status_text(str(exc));self.fresh=False
            if self.engine.active is None:self.busy=None
            self.controls()
            QMessageBox.warning(self,"telegramClean",str(exc))
    def closeEvent(self,event):
        if self.allow_close:
            self.tray.hide();event.accept();return
        event.ignore()
        if self.shutdown_future is not None:
            return
        if not self.close_requested:
            if not self.confirm("Stop any active operation and close? Local session and review will be retained.","Arrêter toute opération en cours et fermer ? La session et la sélection seront conservées."):
                return
            self.close_requested=True
            self.stop()
            self.controls()
            if self.busy:
                QTimer.singleShot(8000,self.finish_close)
                return
        self.finish_close()

    def finish_close(self):
        if self.shutdown_future is not None or self.allow_close:
            return
        try:
            self.persist_review();self.save_settings()
        except Exception as exc:
            self.close_requested=False;self.controls()
            QMessageBox.warning(self,"telegramClean",str(exc))
            return
        try:
            self.shutdown_future=self.engine.request_shutdown()
        except RuntimeError:
            self.allow_close=True;self.close();return
        self.shutdown_ticks=0
        self.check_shutdown()

    def check_shutdown(self):
        self.shutdown_ticks+=1
        if not self.shutdown_future.done() and self.shutdown_ticks<90:
            QTimer.singleShot(100,self.check_shutdown)
            return
        if self.shutdown_future.done():
            try:self.shutdown_future.result()
            except Exception as exc:self.status_text(str(exc))
        else:
            self.shutdown_future.cancel()
        self.timer.stop()
        self.engine.loop.call_soon_threadsafe(self.engine.loop.stop)
        self.allow_close=True
        self.close()

def main():
    smoke="--smoke-test" in sys.argv
    if smoke:
        import tempfile
        from PySide6.QtGui import QFont
        # An explicit test-only store, no authenticated session or production actions.
        with tempfile.TemporaryDirectory(prefix="telegramclean-smoke-") as directory:
            app=QApplication([sys.argv[0]])
            app.setStyle("Fusion");app.setFont(QFont("Segoe UI",10))
            window=Window(Store(Path(directory)/"review.json"))
            window.show()
            def verify():
                if not window.isVisible() or window.grab().isNull():
                    app.exit(2);return
                window.close_requested=True;window.close()
            QTimer.singleShot(1200,verify)
            QTimer.singleShot(20000,lambda:app.exit(3))
            result=app.exec()
            return result if result else (0 if window.allow_close else 4)
    app=QApplication(sys.argv);app.setStyle("Fusion");app.setApplicationName("telegramClean");app.setWindowIcon(icon())
    lock=QLockFile(str(ROOT/"modern.lock"));lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.warning(None,"telegramClean","Another instance is running. Close it first.");return 1
    try:
        store=Store(ROOT/"review-v2.json")
        window=Window(store);window.show()
        return app.exec()
    except Exception as e:
        QMessageBox.critical(None,"telegramClean",str(e));return 1
    finally:lock.unlock()

if __name__=="__main__":sys.exit(main())
