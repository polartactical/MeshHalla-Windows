"""Synthetic radio using the actual companion byte-frame interface. Never uses BLE."""
import struct
import time
from collections import deque

SELF = bytes.fromhex("f0" * 32)
PEERS = [
    (bytes.fromhex("11"*32), "Demo Valley", 1, 1, 64.115, -21.91),
    (bytes.fromhex("22"*32), "Demo Ridge", 2, 0, 64.175, -21.84),
    (bytes.fromhex("33"*32), "Demo Room", 3, 0, 64.145, -21.76),
    (bytes.fromhex("44"*32), "Demo Sensor", 4, 0, 64.082, -21.79),
    (bytes.fromhex("55"*32), "Demo No GPS", 1, 0, 0, 0),
]
CHANNELS = [("Public", bytes.fromhex("a1"*16)), ("#demo", bytes.fromhex("b2"*16))]
def u32(n): return struct.pack("<I", n)
def position(lat, lon): return struct.pack("<ii", round(lat*1e6), round(lon*1e6))
def fixed(s, n): return s.encode("utf-8")[:n].ljust(n, b"\0")
def epoch(): return int(time.time())

class DemoRadio:
    name = "MeshHalla simulated radio"
    def __init__(self):
        t = epoch()
        self.messages = deque([
            bytes([8,0,0,0]) + u32(t-120) + b"Demo Valley: Windows companion test. No RF traffic.",
            bytes([8,1,1,0]) + u32(t-60) + b"Demo Ridge: All example nodes are synthetic.",
            bytes([7]) + PEERS[0][0][:6] + bytes([255,0]) + u32(t-30) + b"Hello from the demo radio.",
        ])
    def respond(self, f):
        cmd = f[0]
        if cmd == 22:
            r = bytearray(82); r[0:4] = bytes([13,10,0,len(CHANNELS)])
            r[20:60] = fixed("Virtual companion",40); r[60:80] = fixed("demo-1.17",20)
            return [bytes(r)]
        if cmd == 1:
            r = bytes([5,1,10,22]) + SELF + position(64.126,-21.817) + bytes([0,1,0,0])
            r += u32(869618) + u32(62500) + bytes([8,8]) + b"MeshHalla Demo"
            return [r]
        if cmd == 4:
            result = [bytes([2])]
            for key,name,role,fav,lat,lon in PEERS:
                result.append(bytes([3])+key+bytes([role,fav,255])+bytes(64)+fixed(name,32)+
                              u32(epoch()-90)+position(lat,lon)+u32(epoch()))
            return result + [bytes([4])+u32(epoch())]
        if cmd == 31:
            i = f[1]; name,key = CHANNELS[i]
            return [bytes([18,i])+fixed(name,32)+key]
        if cmd == 20:
            return [bytes([12])+struct.pack("<H",4183)+bytes(8)]
        if cmd == 10:
            return [self.messages.popleft() if self.messages else bytes([10])]
        if cmd == 2:
            token = 0x12345678
            return [bytes([6,0])+u32(token)+u32(5000), bytes([0x82])+u32(token)]
        if cmd in (3,7):
            return [bytes([0])]
        return [bytes([1,2])]

    def packets(self):
        for i,(key,name,role,fav,lat,lon) in enumerate(PEERS[:4]):
            # Synthetic decoded advert: no signing/transmission occurs in demo.
            path = bytes([0x22]) if i == 0 else b""
            payload = key + u32(epoch()) + bytes(64) + bytes([0x90|role]) + position(lat,lon) + name.encode()
            yield bytes([0x88, 20+i*4, (180-i*6)&255, (4<<2)|1, len(path)]) + path + payload
