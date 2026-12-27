"""Mac lockstep probe. Run with the path to the dedicated probe binary."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
from buffered import BufferedPad
from adaptive import AdaptivePad, SessionClock
from statistics import median, quantiles
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

repo = Path(__file__).resolve().parents[2]
probe = Path(sys.argv[1]).resolve()
route = sys.argv[2]
_, label, env, buttons = json.loads((repo/'launcher/assets/routes.json').read_text())[route]
assert route in ('board1','MG001','menu0')
bots = '--bots' in sys.argv
sweep = '--ping-sweep' in sys.argv
buffered = '--buffered-ms' in sys.argv
adaptive = '--adaptive' in sys.argv
if adaptive and not buffered:
    raise SystemExit('--adaptive requires --buffered-ms')
rtt = int(sys.argv[sys.argv.index('--buffered-ms')+1]) if buffered else 0
if buffered and (sweep or route != 'menu0' or not bots or not 0 <= rtt <= 500):
    raise SystemExit('--buffered-ms requires menu0 --bots and 0..500 ms without sweep')
delay = math.ceil(rtt * 60 / 1000) + 2 if buffered else 0
metrics = [None,None]
if sweep and not (bots and route == 'menu0'):
    raise SystemExit('--ping-sweep requires menu0 --bots')
# Repeat each condition in setup, loading and the card game.
windows = [(start + 90*i, ms) for start,order in [
    (1900,(0,50,100,150)), (2750,(150,100,50,0)), (4660,(50,150,0,100))
] for i,ms in enumerate(order)]
delays = {f:ms for start,ms in windows for f in range(start,start+90)} if sweep else {}
samples = [[],[]]
frames = (5400 if route == "menu0" else 4500) if bots else 2400
folder = Path(tempfile.mkdtemp(prefix=route+'-',dir=probe.parent))
print(folder, flush=True)
events = [[(1000+50*i,32) for i in range(len(buttons))]+[(1350,4),(1800,4),(2090,128),(2200,4)],
          [(1700,16),(1950,4),(2040,64),(2260,2)]]


def mask(player, tick):
    if bots and route == 'menu0':
        setup = ([(1750,128),(1850,4),(1990,4),(2110,4),(2200,4),(2290,4)],
                 [(1995,128),(2070,4)])
        if tick < 1600:
            return sum(b for n,b in events[player] if n <= tick < n+8)
        if tick < 2500:
            return sum(b for n,b in setup[player] if n <= tick < n+8)
        phase = (tick-2500) % (65 if player == 0 else 81)
        return 4 if phase < 8 else 0
    if bots and tick >= 1600:
        t = tick - 1600
        directions = ((128,32,64,16),(64,16,128,32))[player]
        move = directions[(t // (75+player*9)) % 4]
        return move | (4 if t % (17+player*4) < 6 else 0)
    return sum(bit for start, bit in events[player] if start <= tick < start+8)


def game(name, exchange=None):
    work = folder/name
    work.mkdir()
    cmd = [probe,'--config',repo/'game/sonicshuffle.toml','--disc',
           repo.parent/'workspace/runtime/iso/Sonic Shuffle (USA).chd',
           '--no-audio','--unthrottled','--save-file',work/'Slot-1.sav',
           '--rtc-seed','123456789','--max-frames',str(frames)]
    config = dict(os.environ, HOME=str(work), XDG_CONFIG_HOME=str(work),
                  SS_SKIP_BOOT='1', SS_DEBUG_MENU='1', SS_QUICK_FRAMES='1375',
                  SS_ORIGINAL='1', **env)
    if bots:
        config.pop('SS_TEST_CLOCK', None)
        if adaptive:
            config['SS_TEST_CLOCK'] = '1'
        config['BOT_SLOT'] = name[-1]
        cmd.extend(['--window','--scale','1','--wide-view','--present-mode','immediate',
                    '--hide-until-frame','1550','--screenshot-at',
                    ','.join(str(i) for i in range(60,frames-1550,60 if route=='menu0' else 150))])
    trace = []
    with (work/'game.log').open('wb') as log, (work/'trace.tsv').open('w') as output, \
         subprocess.Popen(cmd,cwd=work,env=config,stdin=subprocess.PIPE,
                          stdout=log,stderr=subprocess.PIPE) as child:
        try:
            for line in child.stderr:
                if not line.startswith(b'NETFRAME '):
                    log.write(line)
                    continue
                _, tick, *state = line.decode().split()
                f = int(tick)
                if f != len(trace):
                    raise ValueError((name,f,len(trace)))
                pair = exchange(f) if exchange else [mask(0,f),mask(1,f)]
                if name == 'control' and 1700 <= f < 1708:
                    pair[1] = 0
                print(f,*state,*pair,sep='\t',file=output)
                trace.append(state)
                child.stdin.write(f'{f} {pair[0]} {pair[1]}\n'.encode())
                child.stdin.flush()
            if child.wait() or len(trace) != frames:
                raise RuntimeError((name,child.returncode,len(trace)))
        finally:
            if child.poll() is None:
                child.kill()
    return trace


def diff(a,b):
    return next((i for i in range(frames) if a[i] != b[i]),None)


def baseline():
    with ThreadPoolExecutor(3) as pool:
        a,b,c = pool.map(game,['local1','local2','control'])
    print('local difference',diff(a,b),'control difference',diff(a,c),flush=True)
    return a,b,c


def network():
    from flask import Flask, request
    from flask_socketio import SocketIO
    from socketio import SimpleClient
    from threading import Lock, Thread
    from werkzeug.serving import make_server, WSGIRequestHandler

    app = Flask(__name__)
    io = SocketIO(app,async_mode='threading',async_handlers=False)
    lock = Lock()
    players = {}
    pending = {}
    clock = SessionClock() if adaptive else None
    tick = delay
    expected = [delay, delay]

    @io.on('join')
    def join(player):
        with lock:
            if player in (0,1) and player not in players.values():
                players[request.sid] = player
                return True
            return False

    @io.on('buttons')
    def buttons(packet):
        nonlocal tick
        with lock:
            player = players[request.sid]
            f, value = packet
            if f != expected[player] or f >= frames or f > tick + (64 if adaptive else delay):
                raise ValueError(packet)
            expected[player] += 1
            pair = pending.setdefault(f,{})
            pair[player] = value
            if len(pair) == 2:
                if f != tick:
                    raise RuntimeError('unordered pair')
                io.emit('inputs',[tick,pair[0],pair[1]])
                del pending[tick]
                tick += 1

    class UpgradeHandler(WSGIRequestHandler):
        def run_wsgi(self):
            try:
                super().run_wsgi()
            finally:
                # A WebSocket upgrade consumes this connection. The HTTP loop
                # must not parse trailing close frames as another request.
                if self.headers.get('Upgrade','').lower() == 'websocket':
                    self.close_connection = True

    server = make_server('127.0.0.1',0,app,threaded=True,request_handler=UpgradeHandler)
    Thread(target=server.serve_forever,daemon=True).start()

    def client(player):
        with SimpleClient() as sock:
            sock.connect(f'http://127.0.0.1:{server.server_port}',transports=['websocket'])
            if not sock.call('join',player,timeout=10):
                raise RuntimeError('slot unavailable')

            if buffered:
                args = (sock,player,frames,delay,rtt,mask)
                pad = AdaptivePad(*args,clock=clock) if adaptive else BufferedPad(*args)
                name = f'net{player+1}'
                trace = game(name,pad.exchange)
                metrics[player] = pad.finish(folder/name)
                return trace

            def exchange(f):
                before = time.perf_counter()
                half = delays.get(f,0) / 2000
                if half:
                    time.sleep(half)
                sock.emit('buttons',[f,mask(player,f)])
                event, data = sock.receive(timeout=15)
                if half:
                    time.sleep(half)
                if sweep:
                    samples[player].append((before, (time.perf_counter()-before)*1000))
                    if player == 0 and f in delays and delays.get(f+1) != delays[f]:
                        print('tick',f,'added ms',delays[f],flush=True)
                if event != 'inputs' or data != [f,mask(0,f),mask(1,f)]:
                    raise RuntimeError((event,data))
                return data[1:]

            return game(f'net{player+1}',exchange)

    try:
        with ThreadPoolExecutor(2) as pool:
            a,b = pool.map(client,[0,1])
        if tick != frames:
            raise RuntimeError(tick)
        return a,b
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    if bots:
        import hashlib
        x,y = network()
        def shots(name):
            return [hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted((folder/name).glob('screenshot-*.ppm'))]
        left,right = shots('net1'),shots('net2')
        count = len(range(60,frames-1550,60 if route=='menu0' else 150))
        if len(left) != count or len(right) != count:
            raise RuntimeError(('missing captures',count,len(left),len(right)))
        result = dict(route=route,frames=frames,network_diff=diff(x,y),
                      screenshots=[len(left),len(right)],unique=len(set(left)),
                      images_match=bool(left) and left == right)
        if buffered:
            result.update(adaptive=adaptive,rtt_ms=rtt,delay_ticks=delay,players=metrics,
                          deferred_shots='SS_TEST_DEFER_SHOTS' in os.environ)
        if sweep:
            stats = {}
            with (folder/'ping.tsv').open('w') as stream:
                print('frame','added_ms','p1_wait_ms','p2_wait_ms','frame_ms',sep='\t',file=stream)
                for f,ms in delays.items():
                    duration = (samples[0][f+1][0]-samples[0][f][0])*1000
                    print(f,ms,samples[0][f][1],samples[1][f][1],duration,sep='\t',file=stream)
                    waits, durations = stats.setdefault(ms,([],[]))
                    waits.extend(client[f][1] for client in samples)
                    durations.append(duration)
            result['sweep'] = {ms:dict(frames=len(d),median_ms=round(median(w),2),
                p95_ms=round(quantiles(w,n=100,method='inclusive')[94],2),
                ticks_per_second=round(len(d)*1000/sum(d),2)) for ms,(w,d) in stats.items()}
        print(result)
        (folder/'result.json').write_text(json.dumps(result,indent=2))
        sys.exit(int(x != y or not left or left != right))
    a,b,c = baseline()
    start = time.monotonic()
    x,y = network()
    result = dict(route=route,label=label,frames=frames,network_seconds=round(time.monotonic()-start,2),
                  local_diff=diff(a,b),network_diff=diff(x,y),baseline_diff=diff(a,x),
                  changed_p2_diff=diff(a,c))
    report = json.dumps(result,indent=2)
    print(report)
    (folder/'result.json').write_text(report+'\n')
    if a != b or a != x or x != y or diff(a,c) not in range(1701,1710):
        sys.exit(1)
