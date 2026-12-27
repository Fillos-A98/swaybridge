import bridge as b,relay as r,sqlite3,tempfile,os,json,uuid,subprocess
from pathlib import Path
root=Path.cwd()
for app in ['Discord','Discord Canary','telegram-desktop','org.telegram.desktop','com.discordapp.Discord']:
    assert not r.render([app,0,'','','',[],{},0])
    assert not r.render(['Browser',0,'','','',[],{'desktop-entry':{'data':app}},0])
for title,body in [('',''),('','<&>\n⭐'*3000),('Discord','Telegram')]:
    text=r.render(['Firefox',0,'',title,body,[],{'urgency':{'data':2}},0])
    assert '🔴 Критичний' in text and body in text
    assert ''.join(b.chunks(text))==text
with tempfile.TemporaryDirectory(dir=root) as d:
    os.chdir(d)
    Path('bridge.py').write_bytes((root/'bridge.py').read_bytes())
    i=uuid.uuid4().hex
    for _ in range(2):
        assert subprocess.check_output(['python','bridge.py','ingest'],input=json.dumps([i,'test'])+'\n',text=True).strip()==i
    c=b.db()
    assert c.execute('select count(*) from q').fetchone()==(1,)
    def fail(*args,**kw): raise OSError()
    b.owner=123
    b.api=fail
    try: b.send()
    except OSError: pass
    assert c.execute('select data from q').fetchone()==('test',)
    b.api=lambda *a,**kw:None
    b.send()
    assert c.execute('select data from q').fetchone()==(None,)
    b.api=lambda *a,**kw:[dict(update_id=n,message={'chat':{'id':n,'type':'private'},'from':{'id':n},'text':'/status'}) for n in [122,123]]
    b.poll()
    assert c.execute('select id from q where data is not null').fetchall()==[('cmd123',)]
    os.chdir(root)
print('PASS')
sample='Approval requested: swaync-client --help |grep -Ei history; echo test'
expected='🔐 Codex\n\nПотрібен дозвіл\nswaync-client --help …\n\n🟡 Очікує на підтвердження'
for t,d in [(sample,''),('',sample),('Approval requested:',sample.split(': ',1)[1])]:
    assert r.render(['kitty',0,'',t,d,[],{},0],True)==[expected,5,len('Потрібен дозвіл')]
assert 'ordinary' in r.render(['kitty',0,'','ordinary','',[],{},0])
assert sample in r.render(['Firefox',0,'',sample,'',[],{},0])
assert 'private' not in r.render(['kitty',0,'','Approval requested: tool --key=private','',[],{},0])
print('Approval tests passed')
example='✅ Формат змінено. Тепер запити на дозвіл виглядатимуть так: > 🔐 **Codex** > > **Потрібен дозвіл** > swaync-client --help … > > 🟡 Очікує на підтвердження Довгі команди автоматично скорочуються. Інші...'
for t,d in [(example,''),('',example),('Codex',example)]:
    msg,a,n=r.render(['kitty',0,'',t,d,[],{'urgency':1},0],True)
    assert msg.startswith('🤖 Codex\n\nЗавдання завершено\n✅ Формат змінено.') and msg.endswith('\n\n🟢 Готово')
    assert a==5 and n==len('Завдання завершено')
    assert not any(x in msg for x in ['**','>','  '])
assert len(r.completion('Codex','a'*500))==200
assert r.completion('Codex',' **Тест**   [файл](url) ')== 'Тест файл'
assert r.completion('✅ Backup complete','') is None
assert example in r.render(['Browser',0,'',example,'',[],{},0])
print('Completion tests passed')
