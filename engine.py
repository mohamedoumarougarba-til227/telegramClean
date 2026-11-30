import asyncio, calendar, csv, inspect, os, queue, threading, time
from datetime import datetime, timezone
from pathlib import Path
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

class Engine:
    """Telegram transport; all calls run in one worker event loop."""
    def __init__(self, post):
        self.post=post
        self.client=None
        self.stop=threading.Event()
        self.loop=asyncio.new_event_loop()
        self.active=None
        self.closing=False
        self.thread=threading.Thread(target=self.loop.run_forever,daemon=True)
        self.thread.start()
        self.loop.call_soon_threadsafe(self.watch_transport)

    def connected(self):
        return bool(self.client and self.client.is_connected())

    def watch_transport(self):
        if self.closing:
            return
        self.post("transport",self.connected())
        self.loop.call_later(1,self.watch_transport)

    async def ensure_account(self,account):
        if self.client is None:
            raise RuntimeError("Connect before scanning.")
        if not self.connected():
            self.post("status","Reconnecting saved Telegram session...")
            await asyncio.wait_for(self.client.connect(),timeout=25)
        if not await self.api_call(self.client.is_user_authorized):
            await self.client.disconnect()
            self.client=None
            self.post("account",None,"Session expired; sign in again.")
            raise RuntimeError("Session expired; sign in again.")
        me=await self.api_call(self.client.get_me)
        if not me or me.id!=account:
            await self.client.disconnect()
            self.client=None
            self.post("account",None,"Account mismatch")
            raise RuntimeError("Account mismatch; reconnect before proceeding.")
        self.post("transport",True)

    async def shutdown(self):
        # Executed on the worker loop, including the disconnect invocation.
        self.closing=True
        self.stop.set()
        task=self.active
        if task and not task.done():
            task.cancel()
            await asyncio.wait({task},timeout=3)
        if self.client is not None:
            res=self.client.disconnect()
            if inspect.isawaitable(res):
                await asyncio.wait_for(res,timeout=4)
            self.client=None

    def request_shutdown(self):
        return asyncio.run_coroutine_threadsafe(self.shutdown(),self.loop)

    def start(self,coro):
        self.stop.clear()
        return asyncio.run_coroutine_threadsafe(self.guard(coro),self.loop)

    async def guard(self,coro):
        self.active=asyncio.current_task()
        try:
            await coro
        except asyncio.CancelledError:
            self.post("error","Operation interrupted; review uncertain requests.")
            raise
        except Exception as exc:
            self.post("error",type(exc).__name__+": "+str(exc))
        finally:
            self.active=None
            self.post("transport",self.connected())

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
        answer=queue.Queue()
        self.post('ask',prompt,secret,answer)
        while not self.stop.is_set():
            try:
                v=answer.get_nowait()
            except queue.Empty:
                await asyncio.sleep(.1)
                continue
            if v:
                return v
            break
        raise InterruptedError('Connexion annulée.')
    async def api_call(self,fn):
        while not self.stop.is_set():
            try: return await asyncio.wait_for(fn(),timeout=90)
            except errors.FloodWaitError as e:
                end=time.monotonic()+e.seconds+1
                while time.monotonic()<end:
                    if self.stop.is_set(): raise InterruptedError('Arrêt demandé')
                    self.post('status',f'Limite Telegram : attente de {max(0,int(end-time.monotonic()))} s.'); await asyncio.sleep(min(1,max(0,end-time.monotonic())))
        raise InterruptedError('Arrêt demandé')
    async def connect_only(self,api,h,phone,mode):
        try:
            me=await self.connect(api,h,phone,mode)
        except Exception:
            if self.client:
                try: await asyncio.wait_for(self.client.disconnect(),timeout=5)
                except Exception: pass
            self.client=None
            raise
        self.post('account',me.id,f'Connecté : {me.first_name} (ID {me.id})')
        self.post('done','Connexion réussie. Cliquez sur Analyser / Actualiser.')
    async def connect(self,api,h,phone,mode):
        if self.client: await self.client.disconnect()
        self.client=TelegramClient(str(ROOT/'session'),api,h,flood_sleep_threshold=0,request_retries=0,auto_reconnect=False,raise_last_call_error=True)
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
        await self.ensure_account(me)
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
                        except (ConnectionError,OSError,asyncio.TimeoutError): raise
                        except errors.RPCError: pass
            elif isinstance(e,types.Channel) and e.broadcast: cat='Canal'; reason='Se désabonner'; auto=allowed=True
            elif isinstance(e,(types.Chat,types.Channel)) and d.is_group:
                cat='Groupe'; auto=old(date,threshold); allowed=auto or (recent and bool(date)); reason='Dernier message ancien' if auto else 'Groupe récent ou date inconnue'
            if d.pinned and auto: auto=False; reason+=' — épinglé : choix manuel'
            if ident not in seen:
                seen.add(ident); rows.append(dict(id=d.id,name=name,username=username,cat=cat,date=display_date(date),reason=reason,auto=auto,allowed=allowed,peer=d.input_entity,keys=keys,rawdate=date,lastid=getattr(d.message,'id',None),threshold=threshold,bot=isinstance(e,types.User) and bool(e.bot),archived=bool(getattr(d,'archived',False))))
            if n%10==0 or n==len(dialogs):
                self.post('status',f'Analyse : {n}/{len(dialogs)} conversations'); self.post('progress',n,len(dialogs))
        self.post('rows',[] if self.stop.is_set() else rows); self.post('done',f'{len(rows)} conversations analysées ; seuil : {threshold:%d/%m/%Y}. '+('Analyse interrompue : relancer avant nettoyage.' if self.stop.is_set() else 'Vérifiez les sélections.'))

    async def disconnect(self,revoke=False):
        if self.client:
            if revoke and not await self.client.log_out():
                raise RuntimeError("Session revocation not confirmed")
            if not revoke:
                await self.client.disconnect()
            self.client=None
        self.post("account",None,"Disconnected")
        self.post("done","Disconnected")

    async def dialog_present(self,ident):
        dialogs=await self.api_call(lambda:self.client.get_dialogs(limit=None,ignore_migrated=True))
        target=str(ident)
        for d in dialogs:
            if str(getattr(d,"id",None))==target:
                return True,bool(getattr(getattr(d,"entity",None),"left",False))
        return False,True

    async def run_job(self,job,rows,account):
        await self.ensure_account(account)
        report=REPORTS/("job_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".csv")
        try:
            with report.open("w",encoding="utf-8-sig",newline="") as f:
                writer=csv.writer(f)
                writer.writerow(["ID","Category","Action","Result","Detail"])
                while True:
                    if job.stopped():
                        break
                    if job.paused():
                        await asyncio.sleep(.25)
                        continue
                    item=job.take()
                    if item is None:
                        if job.paused() and not job.stopped():
                            await asyncio.sleep(.25)
                            continue
                        break
                    ident=item["id"]
                    r=rows.get(ident)
                    self.post("job_changed")
                    self.post("status",f"Processing {item['name']}")
                    blocked=False
                    mutation_started=False
                    try:
                        if not r or not r["allowed"] or r["cat"]=="Protégé":
                            raise RuntimeError("Fresh eligible conversation required")
                        current=await self.api_call(lambda:self.client.get_entity(r["peer"]))
                        if getattr(current,"creator",False) or getattr(current,"is_self",False) or getattr(current,"self",False) or getattr(current,"id",None) in (777000,42777):
                            raise RuntimeError("Protected conversation")
                        if r["cat"] in ("Groupe","Notification","À vérifier","Compte inactif"):
                            latest=await self.api_call(lambda:self.client.get_messages(r["peer"],limit=1))
                            if (getattr(latest[0],"id",None) if latest else None)!=r["lastid"] or (getattr(latest[0],"date",None) if latest else None)!=r["rawdate"]:
                                raise RuntimeError("History changed; refresh required")
                        if r["cat"]=="Notification":
                            history=await self.api_call(lambda:self.client.get_messages(r["peer"],limit=None))
                            if not history or not all(isinstance(m,types.MessageService) and isinstance(m.action,types.MessageActionContactSignUp) for m in history):
                                raise RuntimeError("Not a signup-only history")
                        if r["cat"]=="Compte inactif" and not old(getattr(getattr(current,"status",None),"was_online",None),r["threshold"]):
                            raise RuntimeError("Inactivity not confirmed")
                        if r["cat"]=="Compte supprimé" and not getattr(current,"deleted",False):
                            raise RuntimeError("Deleted account no longer confirmed")
                        if r["cat"]=="Bot" and not getattr(current,"bot",False):
                            raise RuntimeError("Bot identity no longer confirmed")
                        if r["cat"]=="Canal" and not getattr(current,"broadcast",False):
                            raise RuntimeError("Channel identity no longer confirmed")
                        if item["action"]=="archive":
                            mutation_started=True
                            await self.api_call(lambda:self.client.edit_folder(r["peer"],folder=1))
                        else:
                            if r["cat"]=="Bot":
                                mutation_started=True
                                await self.api_call(lambda:self.client(functions.contacts.BlockRequest(id=r["peer"])))
                                blocked=True
                            mutation_started=True
                            await self.api_call(lambda:self.client.delete_dialog(r["peer"],revoke=False))
                        job.finish(ident,"done","Archived" if item["action"]=="archive" else "Removed from own dialogs")
                        self.post("removed",ident,item["action"])
                    except asyncio.CancelledError:
                        job.finish(ident,"uncertain" if mutation_started else "pending","Interrupted; verify Telegram before retrying." if mutation_started else "Stopped before mutation")
                        raise
                    except errors.UserNotParticipantError as exc:
                        prefix="Bot blocked; " if blocked else ""
                        if item["action"]!="delete":
                            detail=prefix+type(exc).__name__+": "+str(exc)
                            job.finish(ident,"failed",detail)
                            self.post("item_error",ident,detail)
                        else:
                            try:
                                present,left=await self.dialog_present(ident)
                            except asyncio.CancelledError:
                                job.finish(ident,"uncertain",prefix+"Not a member (UserNotParticipantError); read-only verification interrupted — verify in Telegram.")
                                raise
                            except Exception as check_exc:
                                detail=prefix+f"Not a member (UserNotParticipantError); read-only refresh failed ({type(check_exc).__name__}: {check_exc}) — verify in Telegram."
                                job.finish(ident,"uncertain",detail)
                                self.post("item_error",ident,detail)
                            else:
                                if not present:
                                    detail=prefix+"Already not a member; dialog confirmed absent after read-only refresh."
                                    job.finish(ident,"already_absent",detail)
                                    self.post("removed",ident,"already_absent")
                                else:
                                    detail=prefix+("Already not a member (left), but dialog is still present — verify in Telegram; not retried automatically." if left else "Telegram reported not a member (UserNotParticipantError), but dialog is still present — verify in Telegram; not retried automatically.")
                                    job.finish(ident,"uncertain",detail)
                                    self.post("item_error",ident,detail)
                    except Exception as exc:
                        detail=("Bot blocked; " if blocked else "")+type(exc).__name__+": "+str(exc)
                        uncertain=mutation_started and (blocked or not isinstance(exc,errors.RPCError) or isinstance(exc,errors.ServerError))
                        job.finish(ident,"uncertain" if uncertain else "failed",detail)
                        self.post("item_error",ident,detail)
                    result=job.get(ident)
                    writer.writerow([csv_safe(str(v)) for v in (ident,r["cat"] if r else "",item["action"],result["status"],result["detail"])])
                    f.flush()
                    self.post("job_changed")
                    if not self.connected() or isinstance(result["detail"],str) and result["status"]=="uncertain":
                        break  # Never continue a destructive batch after an ambiguous result.
                    await asyncio.sleep(1.2)
        finally:
            self.post("job_changed")
        self.post("job_done",str(report))
        self.post("done","Batch finished. Refresh before another operation.")
