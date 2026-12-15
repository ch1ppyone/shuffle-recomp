"""Local HUD artwork for the game. Nothing here enters the input stream."""
import time
from PyQt6.QtCore import Qt, QRectF, QTimer, QSaveFile, QIODevice
from PyQt6.QtGui import QColor, QFont, QPainter, QImage

# Shared layout with shuffle_status.h. The first four rows are indexed by port.
WIDTH, BADGE, ROW, SCALE = 320, 160, 20, 3
GREEN, GOLD, RED, BLUE = '#65edaf', '#ffd269', '#ff8185', '#71d9ff'


def status(ping, state):
    if state != 'online':
        return {'away': ('Offline', RED), 'cpu': ('CPU', GOLD),
                'sync': ('Syncing', BLUE), 'waiting': ('Next turn', BLUE)}[state]
    if ping is None:
        return '…', BLUE
    return f'{ping} ms', GREEN if ping < 100 else GOLD if ping < 180 else RED


def artwork(players, notices):
    image = QImage(WIDTH*SCALE, 7*ROW*SCALE, QImage.Format.Format_RGBA8888_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(SCALE, SCALE)
    font = QFont('Arial')
    font.setPixelSize(12)
    font.setBold(True)
    p.setFont(font)
    align = Qt.AlignmentFlag
    for port, (name, ping, state) in enumerate(players):
        y = ROW*port
        label, color = status(ping, state)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(9, 20, 54, 233))
        p.drawRoundedRect(QRectF(1,y+1,BADGE-2,ROW-2),9,9)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(7,y+7,6,6))
        split = BADGE-8-p.fontMetrics().horizontalAdvance(label)
        p.setPen(QColor(color))
        p.drawText(QRectF(split-2,y,BADGE-split-6,ROW), align.AlignRight|align.AlignVCenter,label)
        p.setPen(QColor('white'))
        nick = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, split-22)
        p.drawText(QRectF(17,y,split-21,ROW),align.AlignLeft|align.AlignVCenter,nick)
    for i, (text,color) in enumerate(notices):
        y = ROW*(4+i)
        w = min(WIDTH-2,p.fontMetrics().horizontalAdvance(text)+24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(9,20,54,242))
        p.drawRoundedRect(QRectF((WIDTH-w)/2,y+1,w,ROW-2),9,9)
        p.setPen(QColor(color))
        p.drawText(QRectF(0,y,WIDTH,ROW),align.AlignCenter,text)
    p.end()
    return image


class OnlineHud:
    def __init__(self, owner):
        self.timer = QTimer(owner)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.publish)
        self.reset()

    def reset(self):
        self.timer.stop()
        self.players = []
        self.events = []
        self.path = self.last = None

    def update(self, directory, rows, presence, waiting, local, offline):
        self.path = directory/'online-hud.png' if directory else None
        players = []
        for port, (ping,state) in enumerate(presence):
            name = rows[port][0]
            if port == local and offline:
                state = 'away'
            elif state == 'online' and waiting & (1 << port):
                state = 'waiting'
            if port < len(self.players):
                previous = self.players[port][2]
                if previous != state:
                    message, color = {
                        'away': ('disconnected', RED),
                        'cpu': ('is now controlled by CPU', GOLD),
                        'sync': ('reconnected · syncing', BLUE),
                        'waiting': ('returns next turn', BLUE),
                        'online': ('is back in control' if previous == 'waiting' else 'reconnected', GREEN)
                    }[state]
                    self.events.append((time.monotonic()+4,f'{name} {message}',color))
            players.append((name,ping,state))
        self.players = players
        return self.publish()

    def publish(self):
        now = time.monotonic()
        self.events = [e for e in self.events[-3:] if e[0] > now]
        if self.events:
            self.timer.start(max(1, int(1000*(self.events[0][0]-now))+1))
        if not self.path:
            return False
        key = self.path, self.players, self.events
        if key != self.last:
            # Commit atomically so a render frame never reads a partial atlas.
            file = QSaveFile(str(self.path))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly):
                return False
            image = artwork(self.players,[(text,color) for _,text,color in self.events])
            if not image.save(file, 'PNG') or not file.commit():
                return False
            self.last = key
        return True
