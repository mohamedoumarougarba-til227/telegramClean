import asyncio, calendar, csv, os, queue, threading, time
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from telethon import TelegramClient, types, functions, errors
import qrcode

ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'TIL-TelegramCleaner'
ROOT.mkdir(parents=True, exist_ok=True)
REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)

def cutoff(months):
    now = datetime.now(timezone.utc)
    y, m = divmod(now.year * 12 + now.month - 1 - months, 12)
    return now.replace(year=y, month=m+1, day=min(now.day, calendar.monthrange(y,m+1)[1]))

def old(date, threshold):
    return bool(date and (date if date.tzinfo else date.replace(tzinfo=timezone.utc)) <= threshold)

def display_date(date):
    return date.astimezone().strftime('%Y-%m-%d') if date else 'Inconnue'

def tokens(s):
    return {x.strip().casefold().lstrip('@') for x in s.replace(';', '\n').replace(',', '\n').splitlines() if x.strip()}

def csv_safe(value):
    return "'"+value if value.lstrip().startswith(('=','+','-','@')) else value

class App:
    def __init__(self, root):
        self.root=root; root.title('TIL — Telegram Cleaner 1.2'); root.geometry('1180x740'); root.minsize(980,590)
        self.q=queue.Queue(); self.stop=threading.Event(); self.busy=False; self.rows={}; self.selected=set(); self.client=None; self.qr_window=None; self.qr_canvas=None; self.account=None; self.scan_settings=None; self.sort_col=None; self.sort_reverse=False
        self.loop=asyncio.new_event_loop(); threading.Thread(target=self.loop.run_forever, daemon=True).start()
        f=ttk.Frame(root,padding=12); f.pack(fill='both',expand=True)
        ttk.Label(f,text='Nettoyage Telegram — inventaire avant suppression',font=('Segoe UI',17,'bold')).pack(anchor='w')
        cred=ttk.Frame(f); cred.pack(fill='x',pady=8)
        self.api=tk.StringVar(); self.hash=tk.StringVar(); self.phone=tk.StringVar(); self.cred_widgets=[]
        for i,(label,var,mask) in enumerate([('API ID',self.api,''),('API HASH',self.hash,'*'),('Téléphone (international)',self.phone,'')]):
            ttk.Label(cred,text=label).grid(row=0,column=i,sticky='w'); entry=ttk.Entry(cred,textvariable=var,show=mask,width=32); entry.grid(row=1,column=i,sticky='ew',padx=(0,8)); self.cred_widgets.append(entry); cred.columnconfigure(i,weight=1)
        auth=ttk.Frame(f); auth.pack(fill='x',pady=(0,8))
        ttk.Label(auth,text='Connexion :').pack(side='left')
        self.auth_mode=tk.StringVar(value='QR code (recommandé)')
        self.auth_box=ttk.Combobox(auth,textvariable=self.auth_mode,state='readonly',width=28,values=['QR code (recommandé)','Code de connexion']); self.auth_box.pack(side='left',padx=6)
        ttk.Label(auth,text='QR : le numéro de téléphone est facultatif.').pack(side='left',padx=5)
        opts=ttk.Frame(f); opts.pack(fill='x')
        ttk.Label(opts,text='Ancienneté groupes / comptes (mois) :').pack(side='left'); self.months=tk.StringVar(value='6'); ttk.Spinbox(opts,from_=1,to=120,textvariable=self.months,width=5).pack(side='left',padx=5)
        self.hidden=tk.BooleanVar(value=False); ttk.Checkbutton(opts,text='Autoriser le choix manuel des anciens dialogues à statut inconnu',variable=self.hidden).pack(side='left',padx=8)
        ttk.Label(f,text='Exceptions : @username, nom exact ou ID affiché (séparés par virgules).').pack(anchor='w',pady=(8,0))
        self.keep=tk.StringVar(); ttk.Entry(f,textvariable=self.keep).pack(fill='x',pady=(0,8))
        toolbar=ttk.Frame(f); toolbar.pack(fill='x')
        self.connect_btn=ttk.Button(toolbar,text='1. Connecter',command=self.start_connect); self.connect_btn.pack(side='left')
        self.scan_btn=ttk.Button(toolbar,text='2. Analyser / Actualiser',command=self.scan); self.scan_btn.pack(side='left',padx=4)
        self.account_label=tk.StringVar(value='Non connecté'); ttk.Label(auth,textvariable=self.account_label).pack(side='right')
        self.all_btn=ttk.Button(toolbar,text='Suggestions visibles',command=lambda:self.select_all(True)); self.all_btn.pack(side='left',padx=5)
        self.none_btn=ttk.Button(toolbar,text='Tout désélectionner',command=lambda:self.select_all(False)); self.none_btn.pack(side='left')
        self.run_btn=ttk.Button(toolbar,text='3. Nettoyer',command=self.execute); self.run_btn.pack(side='left',padx=8)
        self.stop_btn=ttk.Button(toolbar,text='Arrêter',command=self.stop.set); self.stop_btn.pack(side='left')
        self.logout_btn=ttk.Button(toolbar,text='Révoquer la session',command=self.logout); self.logout_btn.pack(side='right')
        actions=ttk.Frame(f); actions.pack(fill='x',pady=(5,0))
        self.visible_btn=ttk.Button(actions,text='Cocher les lignes éligibles visibles',command=lambda:self.select_all(True,False)); self.visible_btn.pack(side='left')
        self.export_btn=ttk.Button(actions,text='Exporter la simulation',command=self.export_plan); self.export_btn.pack(side='left',padx=5)
        self.report_btn=ttk.Button(actions,text='Ouvrir les rapports',command=self.open_reports); self.report_btn.pack(side='left')
        self.recent=tk.BooleanVar(value=False); ttk.Checkbutton(actions,text='Autoriser les groupes récents (manuel)',variable=self.recent).pack(side='left',padx=8)
        self.stats=tk.StringVar(value='Aucun inventaire'); ttk.Label(f,textvariable=self.stats,wraplength=1050).pack(anchor='w',pady=(5,0))
        self.progress=ttk.Progressbar(f,mode='determinate'); self.progress.pack(fill='x',pady=(4,0))
        filters=ttk.Frame(f); filters.pack(fill='x',pady=6)
        self.search=tk.StringVar(); self.search.trace_add('write',lambda *_:self.refresh()); ttk.Label(filters,text='Rechercher :').pack(side='left'); ttk.Entry(filters,textvariable=self.search).pack(side='left',fill='x',expand=True)
        self.cat=tk.StringVar(value='Tous'); c=ttk.Combobox(filters,textvariable=self.cat,state='readonly',values=['Tous','Bot','Groupe','Canal','Compte supprimé','Compte inactif','Notification','À vérifier','Protégé','Autre'],width=20); c.pack(side='left',padx=5); c.bind('<<ComboboxSelected>>',lambda _:self.refresh())
        tframe=ttk.Frame(f); tframe.pack(fill='both',expand=True)
        cols=('sel','name','type','date','reason','id'); self.tree=ttk.Treeview(tframe,columns=cols,show='headings',selectmode='browse')
        for col,title,w in zip(cols,['Choix','Conversation','Catégorie','Dernier message','Motif / dernière connexion','ID'],[55,240,130,115,320,105]): self.tree.heading(col,text=title,command=lambda c=col:self.sort(c)); self.tree.column(col,width=w,minwidth=50)
        self.tree.pack(side='left',fill='both',expand=True); sb=ttk.Scrollbar(tframe,orient='vertical',command=self.tree.yview); sb.pack(side='right',fill='y'); self.tree.configure(yscrollcommand=sb.set); self.tree.bind('<Button-1>',self.click); self.tree.bind('<space>',self.space)
        self.status=tk.StringVar(value='Connectez-vous, puis analysez. Aucune suppression sans confirmation.'); ttk.Label(f,textvariable=self.status,wraplength=1000).pack(anchor='w',pady=8)
        root.protocol('WM_DELETE_WINDOW',self.close); self.controls(); root.after(100,self.poll)
    def controls(self):
        self.connect_btn.configure(state='normal' if not self.busy and self.account is None else 'disabled')
        for b in (self.scan_btn,self.logout_btn): b.configure(state='normal' if not self.busy and self.account is not None else 'disabled')
        for b in (self.all_btn,self.none_btn,self.run_btn,self.visible_btn,self.export_btn): b.configure(state='normal' if not self.busy and self.account is not None and self.rows else 'disabled')
        for entry in self.cred_widgets: entry.configure(state='disabled' if self.busy or self.account is not None else 'normal')
        self.auth_box.configure(state='disabled' if self.busy or self.account is not None else 'readonly')
        self.stop_btn.configure(state='normal' if self.busy else 'disabled')
    def post(self,kind,*args): self.q.put((kind,args))
    def poll(self):
        try:
            while True:
                kind,args=self.q.get_nowait()
                if kind=='status': self.status.set(args[0])
                elif kind=='ask':
                    prompt,secret,answer=args; answer.put(simpledialog.askstring('Connexion Telegram',prompt,show='*' if secret else None,parent=self.root))
                elif kind=='qr': self.show_qr(args[0],args[1])
                elif kind=='qr_close': self.hide_qr()
                elif kind=='account':
                    self.account=args[0]; self.account_label.set(args[1]); self.controls()
                elif kind=='progress': self.progress.configure(maximum=max(1,args[1]),value=args[0])
                elif kind=='rows':
                    self.rows={str(r['id']):r for r in args[0]}; self.selected={k for k,r in self.rows.items() if r['auto']}; self.refresh(); self.count()
                elif kind=='done': self.hide_qr(); self.busy=False; self.controls(); self.status.set(args[0]); self.refresh()
                elif kind=='error': self.hide_qr(); messagebox.showerror('Telegram Cleaner',args[0]); self.busy=False; self.controls()
                elif kind=='removed':
                    self.rows.pop(args[0],None); self.selected.discard(args[0]); self.refresh(); self.update_stats()
        except queue.Empty: pass
        self.root.after(100,self.poll)
    def hide_qr(self):
        if self.qr_window is not None:
            self.qr_window.destroy(); self.qr_window=None; self.qr_canvas=None
    def cancel_qr(self):
        self.stop.set(); self.hide_qr()
    def show_qr(self,url,attempt):
        if self.stop.is_set(): return
        if self.qr_window is None:
            win=tk.Toplevel(self.root); self.qr_window=win
            win.title('Connexion Telegram par QR code'); win.transient(self.root)
            win.protocol('WM_DELETE_WINDOW',self.cancel_qr)
            ttk.Label(win,text='Sur votre téléphone : Paramètres > Appareils > Connecter un appareil',wraplength=400,justify='center',padding=12).pack()
            ttk.Label(win,text='Scannez ce QR code uniquement avec votre application Telegram.',wraplength=400,justify='center').pack()
            self.qr_canvas=tk.Canvas(win,background='white',highlightthickness=0); self.qr_canvas.pack(padx=15,pady=12)
            self.qr_info=ttk.Label(win); self.qr_info.pack()
            ttk.Button(win,text='Annuler',command=self.cancel_qr).pack(pady=12)
        matrix=qrcode.QRCode(border=4,error_correction=qrcode.constants.ERROR_CORRECT_M)
        matrix.add_data(url); matrix.make(fit=True); pixels=matrix.get_matrix()
        step=max(3,320//len(pixels)); size=len(pixels)*step
        c=self.qr_canvas; c.configure(width=size,height=size); c.delete('all')
        for y,row in enumerate(pixels):
            for x,black in enumerate(row):
                if black: c.create_rectangle(x*step,y*step,(x+1)*step,(y+1)*step,fill='black',outline='')
        self.qr_info.configure(text=f'QR temporaire — tentative {attempt}/3 (renouvellement automatique)')
        self.qr_window.lift()
    async def qr_auth(self):
        qr=await self.api_call(self.client.qr_login)
        try:
            for attempt in range(1,4):
                if self.stop.is_set(): raise InterruptedError('Connexion annulée.')
                task=asyncio.create_task(qr.wait())
                try:
                    await asyncio.sleep(0)
                    self.post('qr',qr.url,attempt)
                    while not task.done():
                        if self.stop.is_set(): raise InterruptedError('Connexion annulée.')
                        await asyncio.wait({task},timeout=0.25)
                    await task
                    return
                except asyncio.TimeoutError:
                    if attempt==3: raise RuntimeError('QR expiré. Relancez la connexion lorsque le téléphone est prêt.') from None
                finally:
                    if not task.done():
                        task.cancel()
                        try: await task
                        except asyncio.CancelledError: pass
                await self.api_call(qr.recreate)
        finally:
            self.post('qr_close')
    async def code_auth(self,phone):
        if not phone: phone=await self.ask('Numéro international :')
        sent=await self.api_call(lambda:self.client.send_code_request(phone))
        delivery=type(getattr(sent,'type',None)).__name__
        prompts={'SentCodeTypeApp':'Code envoyé à votre conversation officielle Telegram sur un autre appareil.',
                 'SentCodeTypeSms':'Code envoyé par SMS.',
                 'SentCodeTypeEmailCode':'Code envoyé à votre adresse e-mail de connexion Telegram.',
                 'SentCodeTypeCall':'Code communiqué par appel téléphonique.'}
        if delivery not in prompts:
            raise RuntimeError(f'Mode retourné par Telegram : {delivery}. Utilisez la connexion QR code ou une application officielle pour cette méthode de vérification.')
        self.post('status',prompts[delivery])
        code=await self.ask(prompts[delivery]+'\nSaisissez le code ici :',True)
        await self.api_call(lambda:self.client.sign_in(phone,code,phone_code_hash=sent.phone_code_hash))
    async def ask(self,prompt,secret=False):
        answer=queue.Queue(); self.post('ask',prompt,secret,answer); v=await asyncio.to_thread(answer.get)
        if not v: raise RuntimeError('Connexion annulée.')
        return v
    def launch(self,coro):
        self.busy=True; self.stop.clear(); self.controls(); asyncio.run_coroutine_threadsafe(self.guard(coro),self.loop)
    async def guard(self,coro):
        try: await coro
        except Exception as e: self.post('error',f'{type(e).__name__}: {e}')
    async def api_call(self,fn):
        while not self.stop.is_set():
            try: return await fn()
            except errors.FloodWaitError as e:
                end=time.monotonic()+e.seconds+1
                while time.monotonic()<end:
                    if self.stop.is_set(): raise InterruptedError('Arrêt demandé')
                    self.post('status',f'Limite Telegram : attente de {max(0,int(end-time.monotonic()))} s.'); await asyncio.sleep(min(1,max(0,end-time.monotonic())))
        raise InterruptedError('Arrêt demandé')
    def start_connect(self):
        try:
            api=int(self.api.get()); h=self.hash.get().strip(); assert api>0 and h
        except Exception: messagebox.showerror('Paramètres','API ID et API HASH valides requis.'); return
        self.launch(self.connect_only(api,h,self.phone.get().strip(),self.auth_mode.get()))
    async def connect_only(self,api,h,phone,mode):
        try:
            me=await self.connect(api,h,phone,mode)
        except Exception:
            if self.client: await self.client.disconnect()
            self.client=None
            raise
        self.post('account',me.id,f'Connecté : {me.first_name} (ID {me.id})')
        self.post('done','Connexion réussie. Cliquez sur Analyser / Actualiser.')
    def scan(self):
        if self.account is None: return
        try:
            months=int(self.months.get()); assert 1<=months<=120
        except Exception: messagebox.showerror('Paramètres','Nombre de mois invalide.'); return
        self.rows={}; self.selected.clear(); self.refresh(); self.update_stats(); self.progress.configure(value=0)
        self.scan_settings=(self.months.get(),self.hidden.get(),self.recent.get())
        self.launch(self.scan_async(self.account,months,self.hidden.get(),tokens(self.keep.get()),self.recent.get()))
    async def connect(self,api,h,phone,mode):
        if self.client: await self.client.disconnect()
        self.client=TelegramClient(str(ROOT/'session'),api,h,flood_sleep_threshold=0)
        await self.api_call(self.client.connect)
        if not await self.client.is_user_authorized():
            try:
                if mode.startswith('QR'): await self.qr_auth()
                else: await self.code_auth(phone)
            except errors.SessionPasswordNeededError:
                password=await self.ask('Mot de passe de double authentification :',True)
                await self.api_call(lambda:self.client.sign_in(password=password))
        me=await self.client.get_me()
        if me.bot: raise RuntimeError('Connectez un compte utilisateur et non un bot.')
        return me
    async def scan_async(self,me,months,hidden,keep,recent):
        threshold=cutoff(months); rows=[]; seen=set()
        dialogs=await self.api_call(lambda:self.client.get_dialogs(limit=None,ignore_migrated=True))
        for n,d in enumerate(dialogs,1):
            if self.stop.is_set(): break
            e=d.entity; ident=str(d.id); name=d.name or '(Sans nom)'; username=getattr(e,'username',None) or ''; date=d.date; cat='Autre'; reason='Conversation conservée'; auto=False; allowed=False
            keys={ident,str(e.id),name.casefold(),username.casefold()}-{''}; protected=bool(keys & keep) or d.id==me or bool(getattr(e,'creator',False)) or (isinstance(e,types.User) and e.id in (777000,42777))
            if protected: cat='Protégé'; reason='Exception, propriétaire ou compte système'
            elif isinstance(e,types.User):
                if e.deleted: cat='Compte supprimé'; reason='Compte marqué supprimé par Telegram'; auto=allowed=True
                elif e.bot: cat='Bot'; reason='Bloquer puis supprimer'; auto=allowed=True
                else:
                    status=getattr(e,'status',None); last=getattr(status,'was_online',None)
                    if old(last,threshold): cat='Compte inactif'; reason='Dernière connexion : '+display_date(last); auto=allowed=True
                    elif isinstance(status,types.UserStatusLastMonth) or isinstance(status,types.UserStatusRecently) or isinstance(status,types.UserStatusLastWeek) or isinstance(status,types.UserStatusOnline): pass
                    elif isinstance(status,types.UserStatusOffline): pass
                    elif isinstance(status,types.UserStatusEmpty) or isinstance(status,type(None)): cat='À vérifier'; reason='Statut inconnu / masqué'
                    else: cat='À vérifier'; reason='Statut non interprété'
                    if isinstance(status,types.UserStatusOffline) and not last: cat='À vérifier'; reason='Date de connexion inconnue'
                    # Empty/absent statuses cannot establish an exact last connection.
                    if hidden and cat=='À vérifier' and old(date,threshold): reason+=' ; ancien dialogue'; allowed=True  # never auto-select uncertain inactivity
                    if not auto and isinstance(getattr(d,'message',None),types.MessageService) and isinstance(d.message.action,types.MessageActionContactSignUp):
                        try:
                            history=await self.api_call(lambda:self.client.get_messages(d.input_entity,limit=2))
                            if len(history)==1 and isinstance(history[0],types.MessageService) and isinstance(history[0].action,types.MessageActionContactSignUp): cat='Notification'; reason='Unique événement : a rejoint Telegram'; auto=allowed=True
                            elif len(history)==2 and all(isinstance(m,types.MessageService) and isinstance(m.action,types.MessageActionContactSignUp) for m in history):
                                # Full history required before claiming all messages are signup notices.
                                full=await self.api_call(lambda:self.client.get_messages(d.input_entity,limit=None))
                                if full and all(isinstance(m,types.MessageService) and isinstance(m.action,types.MessageActionContactSignUp) for m in full): cat='Notification'; reason='Uniquement notifications d’inscription'; auto=allowed=True
                        except InterruptedError: break
                        except Exception: pass
            elif isinstance(e,types.Channel) and e.broadcast: cat='Canal'; reason='Se désabonner'; auto=allowed=True
            elif isinstance(e,(types.Chat,types.Channel)) and d.is_group:
                cat='Groupe'; auto=old(date,threshold); allowed=auto or (recent and bool(date)); reason='Dernier message ancien' if auto else 'Groupe récent ou date inconnue'
            if d.pinned and auto: auto=False; reason+=' — épinglé : choix manuel'
            if ident not in seen:
                seen.add(ident); rows.append(dict(id=d.id,name=name,username=username,cat=cat,date=display_date(date),reason=reason,auto=auto,allowed=allowed,peer=d.input_entity,keys=keys,rawdate=date,lastid=getattr(d.message,'id',None),threshold=threshold,bot=isinstance(e,types.User) and bool(e.bot)))
            if n%10==0 or n==len(dialogs):
                self.post('status',f'Analyse : {n}/{len(dialogs)} conversations'); self.post('progress',n,len(dialogs))
        self.post('rows',[] if self.stop.is_set() else rows); self.post('done',f'{len(rows)} conversations analysées ; seuil : {threshold:%d/%m/%Y}. '+('Analyse interrompue : relancer avant nettoyage.' if self.stop.is_set() else 'Vérifiez les sélections.'))
    def update_stats(self):
        cats={}
        for r in self.rows.values(): cats[r['cat']]=cats.get(r['cat'],0)+1
        self.stats.set(f'{len(self.rows)} conversations | {len(self.selected)} sélectionnées | '+ ' · '.join(f'{k}: {v}' for k,v in sorted(cats.items())))
    def count(self):
        self.update_stats(); self.status.set(f'{len(self.rows)} conversations inventoriées ; {len(self.selected)} sélectionnées.')
    def sort(self,col):
        self.sort_reverse=not self.sort_reverse if self.sort_col==col else False; self.sort_col=col; self.refresh()
    def open_reports(self):
        if os.name=='nt': os.startfile(str(REPORTS))
        else: messagebox.showinfo('Rapports',str(REPORTS))
    def export_plan(self):
        keep=tokens(self.keep.get()); chosen=[r for k,r in self.rows.items() if k in self.selected and r['allowed'] and not r['keys'] & keep]
        path=REPORTS/('simulation_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.csv')
        with path.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';'); w.writerow(['ID','Catégorie','Conversation','Dernier message','Motif'])
            for r in chosen: w.writerow([csv_safe(str(r['id'])),csv_safe(r['cat']),csv_safe(r['name']),csv_safe(r['date']),csv_safe(r['reason'])])
        messagebox.showinfo('Simulation',f'{len(chosen)} opérations envisagées. Aucune suppression.\n{path}')
    def refresh(self):
        self.tree.delete(*self.tree.get_children()); s=self.search.get().casefold(); cat=self.cat.get()
        items=list(self.rows.items())
        if self.sort_col:
            col=self.sort_col; items.sort(key=lambda kv: (kv[0] in self.selected) if col=='sel' else str(kv[1].get({'type':'cat','id':'id'}.get(col,col),'' )).casefold(),reverse=self.sort_reverse)
        for k,r in items:
            if cat!='Tous' and cat!=r['cat']: continue
            if s and s not in (r['name']+' '+r['username']+' '+k).casefold(): continue
            self.tree.insert('', 'end',iid=k,values=('☑' if k in self.selected else '☐' if r['allowed'] else '—',r['name']+(' @'+r['username'] if r['username'] else ''),r['cat'],r['date'],r['reason'],k))
    def toggle(self,k):
        if self.busy or not k or not self.rows[k]['allowed']: return
        if self.rows[k]['keys'] & tokens(self.keep.get()): return
        self.selected.symmetric_difference_update({k}); self.refresh(); self.count()
    def click(self,event):
        if self.tree.identify_column(event.x)=='#1': self.toggle(self.tree.identify_row(event.y)); return 'break'
    def space(self,event): self.toggle(self.tree.focus()); return 'break'
    def select_all(self,yes,suggestions=True):
        if self.busy:return
        if not yes: self.selected.clear()
        else:
            for k in self.tree.get_children():
                r=self.rows[k]
                if r['allowed'] and (r['auto'] or not suggestions) and not r['keys'] & tokens(self.keep.get()): self.selected.add(k)
        self.refresh(); self.count()
    def execute(self):
        if self.scan_settings!=(self.months.get(),self.hidden.get(),self.recent.get()):
            messagebox.showinfo('Actualisation','Les critères ont changé. Actualisez avant de nettoyer.'); return
        keep=tokens(self.keep.get()); chosen=[r for k,r in self.rows.items() if k in self.selected and r['allowed'] and not r['keys'] & keep]
        if not chosen: messagebox.showinfo('Sélection','Aucune conversation éligible sélectionnée.'); return
        summary='\n'.join(f'{cat}: {sum(r["cat"]==cat for r in chosen)}' for cat in sorted({r['cat'] for r in chosen}))
        if not messagebox.askyesno('Suppression irréversible',f'{len(chosen)} conversations :\n{summary}\n\nLes historiques peuvent être perdus. Les groupes/canaux seront quittés. Continuer ?'): return
        if simpledialog.askstring('Confirmation','Saisissez SUPPRIMER pour exécuter :',parent=self.root)!='SUPPRIMER': return
        self.progress.configure(maximum=len(chosen),value=0); self.launch(self.clean(chosen))
    async def clean(self,chosen):
        me=await self.api_call(self.client.get_me)
        if not me or me.id!=self.account: raise RuntimeError('Compte différent : reconnecter avant nettoyage')
        report=REPORTS/('rapport_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.csv'); ok=fail=0
        with report.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';'); w.writerow(['ID','Catégorie','Résultat','Détail']); f.flush()
            for i,r in enumerate(chosen,1):
                if self.stop.is_set(): break
                self.post('status',f'Nettoyage {i}/{len(chosen)} : {r["name"]}')
                blocked=False
                try:
                    # Recheck ownership and account identity before mutation.
                    current=await self.api_call(lambda:self.client.get_entity(r['peer']))
                    if getattr(current,'creator',False) or getattr(current,'is_self',False) or getattr(current,'self',False): raise RuntimeError('Conversation désormais protégée')
                    if r['cat'] in ('Groupe','Notification','À vérifier','Compte inactif'):
                        latest=await self.api_call(lambda:self.client.get_messages(r['peer'],limit=1))
                        if (getattr(latest[0],'id',None) if latest else None)!=r['lastid'] or (getattr(latest[0],'date',None) if latest else None)!=r['rawdate']: raise RuntimeError('Historique modifié depuis l’analyse : rescanner')
                    if r['cat']=='Notification':
                        history=await self.api_call(lambda:self.client.get_messages(r['peer'],limit=None))
                        if not history or not all(isinstance(m,types.MessageService) and isinstance(m.action,types.MessageActionContactSignUp) for m in history): raise RuntimeError('Notification seule non confirmée : rescanner')
                    if r['cat']=='Compte inactif' and not old(getattr(getattr(current,'status',None),'was_online',None),r['threshold']): raise RuntimeError('Inactivité non confirmée : rescanner')
                    if r['cat']=='Bot':
                        if not getattr(current,'bot',False): raise RuntimeError('Ce compte n’est plus identifié comme bot')
                        await self.api_call(lambda:self.client(functions.contacts.BlockRequest(id=r['peer']))); blocked=True
                    if r['cat']=='Compte supprimé' and not getattr(current,'deleted',False): raise RuntimeError('Compte non supprimé lors du contrôle')
                    await self.api_call(lambda:self.client.delete_dialog(r['peer'],revoke=False))
                    ok+=1; w.writerow([r['id'],r['cat'],'OK','Bloqué et supprimé' if blocked else 'Supprimé / quitté']); self.post('removed',str(r['id']))
                except InterruptedError:
                    w.writerow([r['id'],r['cat'],'INTERROMPU','Bot déjà bloqué' if blocked else 'Action non confirmée']); f.flush(); break
                except Exception as e:
                    fail+=1; w.writerow([r['id'],r['cat'],'ERREUR',('Bot bloqué ; ' if blocked else '')+csv_safe(type(e).__name__+': '+str(e))])
                f.flush(); self.post('progress',i,len(chosen)); await asyncio.sleep(1.2)
        self.post('done',f'{ok} réussites, {fail} erreurs, {len(chosen)-ok-fail} non terminées. Rapport : {report}. Relancez une analyse pour reprendre.')
    def logout(self):
        if not self.client: messagebox.showinfo('Session','Connectez-vous d’abord pour révoquer cette session.'); return
        if messagebox.askyesno('Session','Révoquer uniquement la session de cet outil ?'): self.launch(self.logout_async())
    async def logout_async(self):
        if not await self.client.log_out(): raise RuntimeError('Révocation non confirmée')
        self.client=None; self.post('account',None,'Non connecté'); self.post('rows',[]); self.post('done','Session de cet outil révoquée. Les autres appareils restent connectés.')
    def close(self):
        if self.busy: self.stop.set(); messagebox.showinfo('Arrêt','Attendez la fin de l’opération en cours avant de fermer.'); return
        if self.client:
            try: asyncio.run_coroutine_threadsafe(self.client.disconnect(),self.loop).result(timeout=5)
            except Exception: pass
        self.root.destroy()

if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
