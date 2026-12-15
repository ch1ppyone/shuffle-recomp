"""Private, local-only hand window. No hand data goes to the relay."""
import re
from pathlib import Path
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QImage, QPainter, QColor, QFont, QPen, QLinearGradient
from PyQt6.QtWidgets import QWidget, QPushButton

ATLAS = '512x512_4444_75ee23d994e9f84b.png'


class HandWindow(QWidget):
    def __init__(self, owner):
        super().__init__(owner,Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.CustomizeWindowHint | Qt.WindowType.WindowTitleHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setMinimumSize(366,144)
        self.resize(490,176)
        self.faces = QImage()
        self.cards = ''
        self.private = False
        self.seat = 0
        self.toggle = QPushButton('Hide',self)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.setStyleSheet('QPushButton{background:#203b6a;color:white;border:1px solid #4770a3;'
                                  'border-radius:11px;padding:0;font:600 12px Arial;}'
                                  'QPushButton:hover{background:#32578b;}')
        self.toggle.clicked.connect(self.flip)

    def start(self, seat, pack):
        self.seat = seat
        self.setWindowTitle(f'Sonic Shuffle  ·  Player {seat+1}')
        self.cards = ''
        self.faces = QImage()
        if pack:
            hd = QImage(str(Path(pack)/ATLAS))
            if not hd.isNull() and hd.width()==hd.height() and hd.width()%512==0:
                scale = hd.width()//512
                self.faces = hd.copy(0,0,480*scale,72*scale)
        area = self.parentWidget().screen().availableGeometry()
        self.move(area.right()-self.width()-18,area.bottom()-self.height()-52)

    def load_strip(self, data):
        if self.faces.isNull() and len(data)==480*72*2:
            # Convert big-endian ARGB4444 to portable RGBA8888.
            rgba = bytearray(len(data)*2)
            for i in range(0,len(data),2):
                ar,gb = data[i:i+2]
                rgba[2*i:2*i+4] = bytes(((ar&15)*17,(gb>>4)*17,(gb&15)*17,(ar>>4)*17))
            self.faces = QImage(bytes(rgba),480,72,QImage.Format.Format_RGBA8888).copy()
            self.update()

    def flip(self):
        self.private = not self.private
        self.toggle.setText('Show' if self.private else 'Hide')
        self.update()

    def display(self, cards):
        self.cards = cards if re.fullmatch('[1-8X]{1,7}',cards) else ''
        self.setVisible(bool(self.cards))
        self.update()

    def resizeEvent(self, event):
        self.toggle.setGeometry(self.width()-78,12,62,24)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        w,h = self.width(),self.height()
        bg = QLinearGradient(0,0,w,h)
        bg.setColorAt(0,QColor('#153363'))
        bg.setColorAt(1,QColor('#080f24'))
        p.fillRect(self.rect(),bg)
        p.fillRect(0,0,w,3,QColor('#43d5ff'))
        p.setPen(QColor('#ffd349'))
        p.setFont(QFont('Arial',14,QFont.Weight.Bold))
        p.drawText(16,30,f'P{self.seat+1}')
        p.setPen(QColor('#ffffff'))
        p.drawText(52,30,'MY CARDS')
        p.setPen(QColor('#a5c7f5'))
        p.setFont(QFont('Arial',12))
        p.drawText(w-136,29,f'{len(self.cards)} / 7')
        width = min((w-32-6*7)/7,(h-61)/1.5)
        height = width*1.5
        left = (w-7*width-6*7)/2
        for i in range(7):
            rect = QRectF(left+i*(width+7),47+(h-61-height)/2,width,height)
            p.setBrush(QColor('#0b1936'))
            p.setPen(QPen(QColor('#345583'),1,Qt.PenStyle.DashLine))
            p.drawRoundedRect(rect,6,6)
            if i>=len(self.cards):
                continue
            card = self.cards[i]
            hidden = self.private or card=='X'
            if not self.faces.isNull():
                unit = self.faces.width()/10
                index = 9 if hidden else int(card)-1
                p.drawImage(rect,self.faces,QRectF(index*unit,0,unit,unit*1.5))
            else:
                p.setPen(QColor('#fff2ae'))
                p.setFont(QFont('Arial',22,QFont.Weight.Bold))
                p.drawText(rect,Qt.AlignmentFlag.AlignCenter,'?' if hidden else ' 123456SE'[int(card)])
        p.end()
