"""Optional human seats. Server uses only Python sockets and the same game commands."""
import json
import socket


class Gateway:
    def __init__(self,init,record):
        self.server=socket.socket()
        self.server.bind(("",init["port"]))
        self.server.listen(12)
        self.server.setblocking(False)
        self.names={init["names"][i-1]:i for i in init["humans"]}
        self.external=init["external"]
        self.record=record
        self.clients={}
        self.started=False
        self.revision=0

    def drop(self,sock):
        self.clients.pop(sock,None)
        sock.close()

    def messages(self,sock):
        c=self.clients[sock]
        try:
            data=sock.recv(32768)
        except BlockingIOError:
            return []
        if not data or len(c["buf"])+len(data)>65536:
            raise ConnectionError()
        *lines,c["buf"]=(c["buf"]+data).split(b"\n")
        rows=[json.loads(line.decode("utf8")) for line in lines[:128]]
        if not all(isinstance(r,dict) for r in rows):
            raise ValueError("Invalid packet")
        return rows

    def admit(self):
        try:
            sock,_=self.server.accept()
            sock.setblocking(False)
            sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            self.clients[sock]=dict(buf=b"",seat=None,acks=[])
        except BlockingIOError:
            pass
        taken={c["seat"] for c in self.clients.values() if c["seat"]}
        for sock,c in list(self.clients.items()):
            try:
                rows=self.messages(sock)
                if rows and not c["seat"]:
                    seat=self.names.get(rows[0].get("name"))
                    if not seat or seat in taken:
                        raise ValueError("Seat unavailable")
                    c["seat"]=seat
                    taken.add(seat)
            except (ValueError,TypeError,OSError,RecursionError):
                self.drop(sock)
        return sum(bool(c["seat"]) for c in self.clients.values())

    def receive(self,engine):
        for sock,c in list(self.clients.items()):
            try:
                rows=self.messages(sock)
            except (ValueError,TypeError,OSError,RecursionError):
                self.drop(sock)
                continue
            seat=c["seat"]
            motion=None
            for raw in rows:
                kind=raw.get("type")
                if not isinstance(kind,str):
                    continue
                if kind=="move":
                    motion=raw
                    continue
                if self.external and kind in ("vote","confirm_vote"):
                    continue
                if kind in ("vote","chat","confirm_vote","identify","confirm_identify","present_clue") and type(raw.get("window_id")) is not int:
                    continue
                ack=engine.submit(seat,raw)
                if kind=="vote" and ack["ok"]:
                    engine.submit(seat,dict(type="confirm_vote"))
                c["acks"].append(dict(ack,action=kind))
                self.record("human",seat=seat,command=raw,receipt=ack)
            if motion and engine.state.phase in ("day","night"):
                ack=engine.submit(seat,motion)
                self.record("human",seat=seat,command=motion,receipt=ack)

    def publish(self,views,packet):
        if not self.started:
            n=self.admit()
            if n<len(self.names):
                return {"waiting":n}
            self.started=True
            self.server.close()
            for sock,c in list(self.clients.items()):
                if not c["seat"]:
                    self.drop(sock)
        self.revision+=1
        for sock,c in list(self.clients.items()):
            v=dict(views[str(c["seat"])],arena_revision=self.revision,receipts=c["acks"])
            if "meeting" in v:
                remaining=packet.get("remaining",v["remaining_ticks"])
                v["meeting"]=dict(v["meeting"],arena_mode="external" if self.external else "timed")
                if not self.external:
                    v["remaining_ticks"]=v["meeting"]["base_remaining_ticks"]=remaining
            try:
                sock.settimeout(.1)
                sock.sendall(json.dumps(v,ensure_ascii=False,separators=(",",":")).encode()+b"\n")
                sock.setblocking(False)
                c["acks"].clear()
            except OSError:
                self.drop(sock)
        return views

    def close(self):
        self.server.close()
        for sock in list(self.clients):
            self.drop(sock)
