"""Verified local input journals. The relay sees checkpoint identifiers only."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
import struct
import time

if __package__:
    from .relay import CHECK_INTERVAL, GAME_VERSION
else:
    from relay import CHECK_INTERVAL, GAME_VERSION


def fingerprint(previous, frame, block):
    h = sha256(previous.encode('ascii') + struct.pack('<Q',frame))
    h.update(block)
    return h.hexdigest()[:32]


class Saves:
    def __init__(self, root, names, seat):
        roster = json.dumps([GAME_VERSION,*names],separators=(',',':')).encode()
        self.group = sha256(roster).hexdigest()
        self.path = root / f'{self.group}-{seat}.sqlite3'
        self.stride = 1+8*len(names)
        self.head = None

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db = sqlite3.connect(self.path,timeout=.1)
        db.execute('''CREATE TABLE IF NOT EXISTS checkpoints(
            id TEXT PRIMARY KEY, game TEXT, frame INTEGER, prev TEXT,
            digest TEXT, data BLOB, saved INTEGER)''')
        db.execute('CREATE INDEX IF NOT EXISTS by_date ON checkpoints(saved DESC)')
        return db

    def catalog(self):
        if not self.path.exists():
            return {}
        # Offer two points per game so an interrupted final write can fall back.
        result, counts = {}, {}
        with closing(self.connect()) as db:
            for game,frame,key,stamp in db.execute(
                    'SELECT game,frame,id,saved FROM checkpoints WHERE saved>0 ORDER BY saved DESC,rowid DESC'):
                if game not in counts and len(counts)==4:
                    continue
                if counts.get(game,0)<2:
                    result[key] = (game,frame,stamp)
                    counts[game] = counts.get(game,0)+1
                if len(result)==8:
                    break
        return result

    def start(self, game, selection):
        self.game = game
        self.frame = 0
        self.head = self.group+game
        if not selection:
            return bytearray(),None
        _,frame,key = selection
        blocks = []
        with closing(self.connect()) as db:
            cursor = key
            for end in range(frame,0,-CHECK_INTERVAL):
                row = db.execute('SELECT prev,digest,data FROM checkpoints WHERE game=? AND id=? AND frame=?',
                                 (game,cursor,end)).fetchone()
                if not row:
                    raise ValueError('Missing checkpoint')
                prev,digest,data = row
                if (len(data)!=self.stride*CHECK_INTERVAL or
                        fingerprint(prev,end,data)!=cursor):
                    raise ValueError('Damaged checkpoint')
                if end==frame:
                    expected = int(digest)
                blocks.append(data)
                cursor = prev
        if cursor!=self.head:
            raise ValueError('Wrong roster')
        self.frame,self.head = frame,key
        return bytearray().join(reversed(blocks)),expected

    def commit(self, frame, digest, journal):
        # Catch-up can cross multiple checks. The whole prefix is verified
        # at the barrier, but earlier intermediate digests are unavailable.
        if frame<=self.frame or frame%CHECK_INTERVAL or len(journal)!=frame*self.stride:
            raise ValueError('Invalid journal boundary')
        prev = self.head
        with closing(self.connect()) as db, db:
            for end in range(self.frame+CHECK_INTERVAL,frame+1,CHECK_INTERVAL):
                data = journal[(end-CHECK_INTERVAL)*self.stride:end*self.stride]
                value = digest if end==frame else 0
                key = fingerprint(prev,end,data)
                # Restore the journal even if an old block was damaged. An intermediate
                # block must retain any timestamp and digest verified before the resume.
                db.execute('''INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?)
                              ON CONFLICT(id) DO UPDATE SET
                                  game=excluded.game, frame=excluded.frame,
                                  prev=excluded.prev, data=excluded.data,
                                  digest=CASE WHEN excluded.saved>0 THEN excluded.digest ELSE digest END,
                                  saved=CASE WHEN excluded.saved>0 THEN excluded.saved ELSE saved END''',
                           (key,self.game,end,prev,str(value),data,time.time_ns() if end==frame else 0))
                prev = key
        self.head,self.frame = prev,frame
