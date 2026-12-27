import json,queue,re,signal,subprocess,threading,time,uuid,select,sys
events=queue.Queue()
stop=threading.Event()
def excluded(name):
    parts=re.split('[^a-z0-9]+',str(name).casefold())
    return any(x in {'discord','discordcanary','discordptb','discorddevelopment','telegram','telegramdesktop','telegramdesktopbeta'} for x in parts)

def completion(title,body):
    raw=' '.join(' '.join((title,body)).split())
    label=re.match(r'^(?:🤖\s*)?Codex(?:\s*[:—-]\s*|\s+(?=✅)|$)',raw,re.I)
    if title.strip().casefold() in ('codex','🤖 codex'):
        raw=body.strip()
    elif label:
        raw=raw[label.end():]
    elif not (raw.startswith('✅') and ('Codex' in raw or '**' in raw or raw.endswith(('...','…')))):
        return None
    raw=re.sub(r'(?<!\S)(?:>+|&gt;|#{1,6})(?=\s|$)',' ',raw)
    raw=re.sub(r'!?\[([^\]]+)\]\([^)]+\)',r'\1',raw)
    raw=re.sub(r'(\*{1,2}|__|~~)(.+?)\1',r'\2',raw)
    raw=raw.replace(chr(96),'').replace('**','')
    raw=' '.join(raw.split())
    if not raw: return None
    if len(raw)>200:
        prefix=raw[:199]
        cut=prefix.rfind(' ')
        return (prefix[:cut] if cut>=160 else prefix).rstrip(' .…')+'…'
    return re.sub(r'\.{3,}$','…',raw)

def render(data,structured=False):
    app,_,_,title,body,_,hints,_=data
    def hint(k):
        v=hints.get(k)
        return v.get('data') if isinstance(v,dict) else v
    desktop=hint('desktop-entry')
    if excluded(app) or excluded(desktop): return
    urgency=hint('urgency')
    level={0:'🔵 Низький',1:'🟢 Звичайний',2:'🔴 Критичний'}.get(urgency)
    icon='⚠️' if urgency==2 else '🖥'
    header=icon+' '+(app or desktop or 'Невідомий застосунок')
    if (app or desktop or '').casefold() in ('kitty','kitty.desktop'):
        request=next((v.strip().partition(':')[2].strip() for v in (title,body)
                      if v.strip().startswith('Approval requested:')),None)
        if request is not None:
            cmd=request or (body.strip() if title.strip().startswith('Approval requested:') else '')
            match=re.match(r'([a-zA-Z0-9_.+-]{1,40})(?=\s|[|;&<>]|$)(?:[ \t]+(--?[a-zA-Z][a-zA-Z0-9-]{0,24})(?=\s|[|;&<>]|$))?',cmd)
            preview=' '.join(filter(None,match.groups())) if match else ''
            body=(preview+(' …' if match.end()<len(cmd) else '')) if preview else '…'
            icon,header='🔐','🔐 Codex'
            title='Потрібен дозвіл'
            level='🟡 Очікує на підтвердження'
        elif (summary:=completion(title,body)) is not None:
            icon,header='🤖','🤖 Codex'
            title='Завдання завершено'
            body=summary
            level='🟢 Готово'
    text='\n\n'.join(filter(None,[header,'\n'.join(filter(None,[title,body])),level]))
    return [text,len(header)-len(icon)-1,len(title)] if structured else text

def transmit():
    pending=None
    delay=1
    while not stop.is_set():
        p=None
        try:
            p=subprocess.Popen(['ssh','-T','-oBatchMode=yes','-oConnectTimeout=8','-oServerAliveInterval=10','-oServerAliveCountMax=2','arch-server','cd ~/swaybridge && exec python bridge.py ingest'],stdin=-1,stdout=-1,stderr=-3,text=True)
            while not stop.is_set():
                i,s=pending or ('ping','')
                print(json.dumps([i,s]),file=p.stdin,flush=True)
                if not select.select([p.stdout],[],[],35)[0] or p.stdout.readline().strip()!=i: raise OSError()
                delay=1
                pending=None
                try: pending=events.get(timeout=25)
                except queue.Empty: pass
        except Exception:
            stop.wait(delay)
            delay=min(delay*2,90)
        finally:
            if p:
                p.kill()
                p.wait()

def run():
    threading.Thread(target=transmit,daemon=True).start()
    seen={}
    while not stop.is_set():
        with subprocess.Popen(['busctl','--user','--json=short','monitor',"--match=type='method_call',interface='org.freedesktop.Notifications',member='Notify',path='/org/freedesktop/Notifications'"],stdout=-1,stderr=-3,text=True) as p:
            signal.signal(signal.SIGTERM,lambda *_:(stop.set(),p.terminate()))
            for line in p.stdout:
                try:
                    obj=json.loads(line)
                    data=obj['payload']['data']
                    msg=render(data,True)
                    if not msg: continue
                    now=time.monotonic()
                    key=json.dumps([data[0],data[1],data[3:5],data[6].get('desktop-entry'),data[6].get('urgency')],sort_keys=True)
                    seen={k:v for k,v in seen.items() if now-v<1.5}
                    if key in seen: continue
                    seen[key]=now
                    events.put((uuid.uuid4().hex,msg))
                except Exception:
                    print('event decoding error',file=sys.stderr)
        stop.wait(3)
if __name__=='__main__': run()
