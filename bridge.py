import sys,sqlite3,time,json,os,signal,threading,urllib.request,urllib.error,re,uuid,datetime,subprocess,logging,fcntl
from pathlib import Path
os.umask(0o077)
os.chdir(Path(__file__).resolve().parent)
logging.basicConfig(format='%(asctime)s %(message)s',level=logging.INFO)
log=logging.info
stop=threading.Event()
def db():
    c=sqlite3.connect('queue.db',timeout=20,isolation_level=None)
    c.execute('pragma journal_mode=WAL')
    c.execute('create table if not exists q(seq integer primary key,id text unique,data text)')
    c.execute("create index if not exists pending on q(seq) where data is not null")
    c.execute('create table if not exists state(k text primary key,v text)')
    return c

def put(c,i,s):
    c.execute('insert or ignore into q(id,data) values(?,?)',(i,s))

def ingest():
    c=db()
    for line in sys.stdin:
        i,s=json.loads(line)
        c.execute("replace into state values('last',datetime('now')||' UTC')")
        if i=='ping':
            print(i,flush=True)
            continue
        uuid.UUID(i)
        if isinstance(s,list):
            msg,app,title=s
            assert isinstance(msg,str) and isinstance(app,int) and isinstance(title,int)
            s='\x01'+json.dumps(s)
        assert isinstance(s,str)
        put(c,i,s)
        print(i,flush=True)

def chunks(s):
    while len(s)>4000:
        n=s.rfind('\n',2000,4000)+1 or 4000
        yield s[:n]
        s=s[n:]
    if s: yield s

class Retry(Exception):
    pass

def api(method,**params):
    req=urllib.request.Request('https://api.telegram.org/bot'+token+'/'+method,json.dumps(params).encode(),{'Content-Type':'application/json'})
    try:
        with opener.open(req,timeout=35) as r:
            return json.load(r)['result']
    except urllib.error.HTTPError as e:
        log('%s HTTP %d',method,e.code)
        if e.code==429:
            raise Retry(json.load(e)['parameters']['retry_after']) from None
        if e.code==400 and params.get('entities'):
            del params['entities']
            return api(method,**params)
        raise Retry(10) from None

def poll():
    c=db()
    offset=int((c.execute("select v from state where k='offset'").fetchone() or [0])[0])
    updates=api('getUpdates',offset=offset,timeout=20,allowed_updates=['message'])
    for u in updates:
        m=u.get('message',{})
        chat=m.get('chat',{})
        if chat.get('type')=='private' and chat.get('id')==owner==m.get('from',{}).get('id'):
            cmd=m.get('text','').split('@')[0]
            if cmd in ('/start','/status'):
                count=c.execute('select count(*) from q where data is not null').fetchone()[0]
                last=(c.execute("select v from state where k='last'").fetchone() or ['none'])[0]
                put(c,'cmd'+str(u['update_id']),f'Bridge online · pending {count}\nLast desktop contact {last}')
        c.execute("replace into state values('offset',?)",(str(u['update_id']+1),))

def send():
    c=db()
    row=c.execute('select id,data from q where data is not null order by seq limit 1').fetchone()
    if not row:
        stop.wait(1)
        return
    i,s=row
    entities=[]
    if s.startswith('\x01'):
        s,app,title=json.loads(s[1:])
        start=s.index(' ')+1
        def units(t): return len(t.encode('utf-16-le'))//2
        for pos,size in [(start,app),(start+app+2,title)]:
            span=s[pos:min(pos+size,4000)]
            if span:
                entities.append(dict(type='bold',offset=units(s[:pos]),length=units(span)))
    part=next(chunks(s))
    if len(part)<4000 and len(part)<len(s):
        entities=[e for e in entities if e['offset']+e['length']<=len(part.encode('utf-16-le'))//2]
    api('sendMessage',chat_id=owner,text=part if part.strip() else "…",entities=entities,link_preview_options={'is_disabled':True})
    c.execute('update q set data=? where id=?',(s[len(part):] or None,i))
    stop.wait(1.1)

def loop(fn):
    delay=1
    while not stop.is_set():
        try:
            fn()
            delay=1
        except Exception as e:
            wait=max(delay,int(e.args[0]) if isinstance(e,Retry) else 0)
            log('%s %s retry in %ds',fn.__name__,type(e).__name__,wait)
            stop.wait(wait)
            delay=min(delay*2,180)

def bot():
    global token,owner,opener
    env=dict(l.strip().split('=',1) for l in Path('.env').read_text().splitlines() if '=' in l and not l.startswith('#'))
    token=env['BOT_TOKEN'].strip().strip('"')
    owner=int(env['USER_ID'])
    if not re.fullmatch(r'[0-9]+:[\w-]+',token) or owner<=0: raise ValueError()
    opener=urllib.request.build_opener(NoRedirect)
    api('getMe')
    log('bot connected')
    t=threading.Thread(target=loop,args=(poll,))
    t.start()
    loop(send)
    t.join()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None

if __name__=='__main__':
    try:
        mode=sys.argv[1]
        if mode=='ingest': ingest()
        elif mode=='status':
            c=db()
            print('pending',c.execute('select count(*) from q where data is not null').fetchone()[0],c.execute("select v from state where k='last'").fetchone())
        elif mode=='bot':
            lock=open('bot.lock','w')
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            signal.signal(signal.SIGTERM,lambda *_:stop.set())
            signal.signal(signal.SIGINT,lambda *_:stop.set())
            bot()
    except Exception as e:
        log('bridge stopped %s',type(e).__name__)
        sys.exit(1)
