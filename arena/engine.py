"""In-process Python authority. Only detached seat observations cross the boundary."""
from collections import deque
from station import Sim, Command, D, Vector2, Rect2


def wire(x):
    if isinstance(x, Rect2):
        return [*x.position,*x.size]
    if isinstance(x, dict):
        return {("items" if k=="contents_list" else str(k)):wire(v) for k,v in x.items()}
    if isinstance(x, list):
        return [wire(v) for v in x]
    return x


class Engine:
    def __init__(self, init, lag, replay=None):
        self.replay=replay
        self.sim = Sim()
        self.lag = lag
        self.history = deque(maxlen=lag+1)
        self.seats = D(enumerate(init["names"],1))
        self.seq = dict.fromkeys(self.seats,0)
        self.stride = init["stride"]
        if not self.sim.start(self.seats,False,D(init["rules"])):
            raise ValueError("Match configuration rejected")
        self.state = self.sim._state
        self.map = wire(self.sim._map.data.public_view())
        self.snapshot({})

    def submit(self, seat, action):
        self.seq[seat] += 1
        raw = D(action,seq=self.seq[seat],match_id=1)
        for key in ("move","look"):
            if key in raw:
                v=raw[key]
                if isinstance(v,list) and len(v)==2 and all(type(n) in (int,float) and -2<=n<=2 for n in v):
                    raw[key]=Vector2(*v)
        moving=raw.type=="move"
        if moving:
            raw.setdefault("sprint",False)
        if self.state.phase=="meeting":
            raw.setdefault("window_id",self.state.meeting._window_id)
        cmd=Command.decode(raw,1,moving)
        if not cmd:
            return dict(ok=False,reason="invalid_command",seq=raw.seq)
        return self.sim.submit(seat,cmd)

    def ballot(self,seat,target):
        ack=self.submit(seat,dict(type="vote",target=target))
        if ack.ok:
            self.submit(seat,dict(type="confirm_vote"))

    def advance(self,packet):
        phase=self.state.phase
        receipts={i:[self.submit(i,a) for a in packet.get(str(i),[])] for i in self.seats}
        if phase=="meeting":
            meeting=self.state.meeting
            for key,vote in packet.get("lock",{}).items():
                self.ballot(int(key),vote)
            if "resolve" not in packet:
                return self.snapshot(receipts)
            while meeting._current:
                self.submit(meeting._current.seat,dict(type="confirm_identify"))
            for i in meeting._eligible:
                if i not in meeting._confirmed:
                    self.ballot(i,packet["resolve"].get(str(i),0))
        for n in range(self.stride):
            self.sim.step()
            for seat,count in packet.get("hold_ticks",{}).items():
                if n+1==count:
                    self.sim.stop_input(int(seat))
            boundary=self.state.phase!=phase
            if boundary or n==self.stride-1:
                return self.snapshot(receipts)
            if self.lag or self.replay:
                self.snapshot(receipts)

    def snapshot(self,receipts):
        views={}
        for i in self.seats:
            v=self.sim.view_for(i,True)
            v.pop("map")
            v.receipts=receipts.get(i,[])
            views[str(i)]=wire(v)
            if v.tick==0:
                views[str(i)]["map"]=self.map
        if self.replay:
            exploration=self.sim._exploration
            world=wire(dict(combat=self.sim._combat,players=self.state.players,beds=self.state.beds,overlooks=self.state.overlooks,
                            slots=exploration._slots,owners=exploration._owners,clues=exploration._clue_archive))
            self.replay.frame(views,world)
        if self.state.phase in ("meeting","ended"):
            self.history.clear()
        else:
            self.history.append(views)
        self.current=views
        return views

    def observed(self):
        if not self.lag:
            return self.current
        # Clamp to the opening snapshot before enough history exists.
        out={}
        for k,old in self.history[0].items():
            v=old.copy()
            if self.state.tick:
                v.pop("map",None)
            out[k]=v
        return out
