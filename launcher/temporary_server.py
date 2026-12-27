"""Run an ephemeral Cloudflare tunnel to a dedicated loopback game relay."""
from pathlib import Path
import os
import re
import signal
import sys
from PyQt6.QtCore import QCoreApplication, QProcess, QTimer
from relay import Relay

app = QCoreApplication(sys.argv)
relay = Relay(port=0)
endpoint = Path(__file__).parent / 'assets' / 'temporary-server.txt'
pidfile = endpoint.with_suffix('.pid')
if pidfile.exists():
    try:
        os.kill(int(pidfile.read_text()),0)
    except (ValueError,ProcessLookupError):
        pass
    else:
        sys.exit('Server already running.')
tunnel = QProcess()
tunnel.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
address = ''
buffer = b''


def output():
    global buffer, address
    buffer += bytes(tunnel.readAllStandardOutput())
    while b'\n' in buffer:
        line, buffer = buffer.split(b'\n',1)
        message = line.decode(errors='replace')
        print(message,flush=True)
        match = re.search(r'https://([a-z0-9-]+\.trycloudflare\.com)\b',message)
        if match:
            address = 'wss://' + match[1]
        if address and 'Registered tunnel connection' in message:
            tmp = endpoint.with_suffix('.tmp')
            tmp.write_text(address+'\n')
            tmp.replace(endpoint)
            print('Shuffle relay ready',flush=True)


def stop():
    relay.stop()
    if pidfile.exists() and pidfile.read_text().strip()==str(os.getpid()):
        pidfile.unlink()
    if tunnel.state() != QProcess.ProcessState.NotRunning:
        tunnel.terminate()
        if not tunnel.waitForFinished(4000):
            tunnel.kill()
            tunnel.waitForFinished(1000)
    if address and endpoint.is_file() and endpoint.read_text().strip()==address:
        endpoint.unlink()


for sig in (signal.SIGINT,signal.SIGTERM):
    signal.signal(sig,lambda *_: app.quit())
heartbeat = QTimer()
heartbeat.timeout.connect(lambda:None)
heartbeat.start(500)
tunnel.readyReadStandardOutput.connect(output)
tunnel.finished.connect(lambda code,*_: app.exit(code))
app.aboutToQuit.connect(stop)
tunnel.start(sys.argv[1],['tunnel','--no-autoupdate','--protocol','http2',
                          '--url',f'http://127.0.0.1:{relay.server.serverPort()}'])
if not tunnel.waitForStarted():
    sys.exit(tunnel.errorString())
pidfile.write_text(str(os.getpid()))
sys.exit(app.exec())
