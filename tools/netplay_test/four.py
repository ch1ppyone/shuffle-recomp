"""Public relay endurance run for a diagnostic build. Use isolated HOME and TMPDIR."""
import os,sys,time,shutil,traceback
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'launcher'))
from test_online import OnlineTest,launcher,online
from PyQt6.QtWidgets import QMessageBox
root=Path(os.environ['ONLINE_PREVIEW'])
OnlineTest.setUpClass()
t=OnlineTest()
t.setUp()
t.url=None
clients=[]
children=[]
real_launch=launcher.subprocess.Popen
real_send=online.Online.send
control='auto'
anchor=0

def launch(cmd,**kw):
    if '--window' in cmd:
        i=len(children)
        path=root/str(i)
        path.mkdir()
        kw['cwd']=path
        if not i:kw['env']['SS_CAPTURE_HOST']='1'
        kw['env']['DREAM_NO_INTERPOLATE']='1'
        cmd[cmd.index('--scale')+1]='1'
        cmd[cmd.index('--msaa')+1]='1'
        cmd += ['--no-audio']
        kw['stdout']=(path/'game.log').open('wb')
    p=real_launch(cmd,**kw)
    if '--window' in cmd:children.append(p)
    return p

def send(o,op,*args):
    if op=='pad':
        f,_=args
        i=o.index
        value=0
        if f<1650:
            if any(start<=f<start+8 for start in range(450+12*i,1650,65)):
                value=4
        elif control=='auto':
            k=f+13*i
            if k%(28+i*3)<7:value=4
            if f>3500 and k%150<42:value|=(16,128,32,64)[(k//150+i)%4]
        elif control!='idle':
            seq=control.split(',')
            value=int(seq[((f-anchor)//9)%len(seq)])
        args=f,0x808080800000FFFF ^ value
    real_send(o,op,*args)

def alert(*args):
    print('ALERT',str(args[1:])[:300],flush=True)

def tick():
    t.app.processEvents()
    time.sleep(.001)

def main():
    global control,anchor
    for i,name in enumerate(('Sonic','Tails','Knuckles','Amy')):
        o=t.player(name)
        clients.append(o)
        if i:
            o.key.setText(clients[0].code)
            o.join.click()
        else:o.create.click()
        t.wait(lambda:bool(o.code),20)
    host=clients[0]
    t.wait(lambda:all(len(o.rows)==4 and all(r[1] is not None for r in o.rows) for o in clients),25)
    for o in clients:o.ready.click()
    t.wait(lambda:host.start.isEnabled(),20)
    print('READY',host.rows,flush=True)
    t.snapshot(host,'lobby')
    host.start.click()
    t.wait(lambda:len(children)==4,20)
    start=last=time.monotonic()
    report=0
    while True:
        tick()
        if any(c.poll()!=None for c in children) or not all(o.match for o in clients):
            raise RuntimeError([(c.poll(),o.status.text(),o.match and o.match.frame) for c,o in zip(children,clients)])
        now=time.monotonic()
        if now-last<.25:continue
        last=now
        frames=[o.match.frame for o in clients]
        if (root/'control').exists():
            s=(root/'control').read_text().strip()
            if s and s!=control:
                if s=='finish':break
                if s in ('auto','idle') or all(x.isdigit() and int(x)<=65535 for x in s.split(',')):
                    control=s
                    anchor=frames[0]
                    print('INPUT',anchor,s,flush=True)
        if min(frames)>=report:
            print(round(now-start,1),frames,'depth',[round(o.match.clock.depth,1) for o in clients],flush=True)
            report+=600
    print('Stopped after result',frames,flush=True)
    host.window._stop_game()
    t.wait(lambda:all(w.process is None for w in t.windows),10)

try:
    with patch.object(launcher.LauncherModel,'executable',return_value=Path(os.environ['ONLINE_GAME'])),patch.object(launcher.subprocess,'Popen',side_effect=launch),patch.object(online.Online,'send',send),patch.object(QMessageBox,'critical',alert):
        main()
finally:
    if (t.root/'logs').exists():shutil.copytree(t.root/'logs',root/'logs',dirs_exist_ok=True)
    t.tearDown()
