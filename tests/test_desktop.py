import json
import queue
import tempfile
import time
import unittest
from pathlib import Path

from meshhalla.core import Core
from meshhalla.demo import DemoRadio, PEERS
from meshhalla.model import (
    world, geographic, nodes, located, conversation_identity, safe_diagnostics, distance, observed_advert_segments,
)
from meshhalla.storage import Archive
from meshhalla.transport import Worker


def drive(core, demo):
    for _ in range(100):
        frame=core.poll()
        if frame is None:return
        for response in demo.respond(frame):core.frame(response)
    raise AssertionError("Fake-radio command loop did not terminate")


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.core=Core("a"*64)
        self.demo=DemoRadio()
        self.addCleanup(self.core.close)

    def connect(self):
        self.core.connect("Demo")
        drive(self.core,self.demo)
        return self.core.snapshot()

    def test_full_sync_and_packet_parsing(self):
        s=self.connect()
        self.assertEqual(s["state"],5)
        self.assertTrue(s["radioConfig"]["channelsReady"])
        self.assertEqual(len(s["contacts"]),5)
        self.assertEqual(len(s["channels"]),2)
        self.assertEqual(s["batteryMv"],4183)
        self.assertEqual(len(s["conversations"]),3)
        for p in self.demo.packets():self.core.frame(p)
        s=self.core.snapshot()
        self.assertEqual(len(s["heardPackets"]),4)
        self.assertEqual([p["receptionSequence"] for p in s["heardPackets"]],[1,2,3,4])
        self.assertEqual(len([p for p in nodes(s) if located(p)]),5)
        self.assertNotIn("a1"*16,json.dumps(s))  # channel secret omitted

    def test_latest_advert_resolves_only_adjacent_known_hops(self):
        s=self.connect()
        self.core.frame(next(self.demo.packets()))
        s=self.core.snapshot()
        self.assertEqual(len(observed_advert_segments(s,nodes(s))),2)
        # Unknown prefix makes both segments across it unavailable.
        s["heardPackets"][-1]["hops"]=["99"]
        self.assertEqual(observed_advert_segments(s,nodes(s)),[])

    def test_send_target_and_limits(self):
        s=self.connect()
        token=s["channels"][0]["historyToken"]
        self.assertFalse(self.core.send("c:0","f"*64,"wrong token"))
        self.assertFalse(self.core.send("c:0",token,"é"*76))
        self.assertFalse(self.core.send("c:0",token," "))
        self.assertTrue(self.core.send("c:0",token,"Hæ!"))
        drive(self.core,self.demo)
        c=next(x for x in self.core.snapshot()["conversations"] if x["id"]=="c:0")
        self.assertEqual(c["messages"][-1]["status"],2)
        peer=PEERS[0][0].hex()
        self.assertTrue(self.core.open_dm(peer))
        self.assertFalse(self.core.open_dm(PEERS[1][0].hex())) # repeater
        self.assertTrue(self.core.send("d:"+peer[:12],peer,"Direct test"))
        drive(self.core,self.demo)
        c=next(x for x in self.core.snapshot()["conversations"] if x["id"]=="d:"+peer[:12])
        self.assertEqual(c["messages"][-1]["status"],3)
        self.core.disconnect()
        self.assertFalse(self.core.send("c:0",token,"Offline"))

    def test_advert_explicit_and_serial(self):
        self.assertFalse(self.core.advert(True))
        self.connect()
        self.assertTrue(self.core.advert(False))
        self.assertFalse(self.core.advert(True))
        self.assertEqual(self.core.poll(),b"\x07\x00")
        self.core.frame(b"\x00")
        self.assertEqual(self.core.snapshot()["advertState"],2)
        self.assertTrue(self.core.advert(True))
        self.assertEqual(self.core.poll(),b"\x07\x01")
        self.core.disconnect()
        self.assertEqual(self.core.snapshot()["advertState"],5)
        self.assertIsNone(self.core.poll())


class ModelTests(unittest.TestCase):
    def test_projection_and_sentinel(self):
        for la,lo in [(64.12,-21.9),(-28,115),(0,180),(85,0)]:
            a,b=geographic(*world(la,lo))
            self.assertAlmostEqual(a,la,places=6); self.assertAlmostEqual(b,lo,places=6)
        self.assertFalse(located({"hasLocation":True,"lat":0,"lon":0}))
        self.assertFalse(located({"hasLocation":True,"lat":100,"lon":2}))
        self.assertFalse(located({"hasLocation":True,"lat":float("nan"),"lon":2}))
        self.assertAlmostEqual(distance({"hasLocation":True,"lat":0,"lon":1},
                                       {"hasLocation":True,"lat":0,"lon":2}),111.195,places=2)

    def test_contact_advert_merge(self):
        key="ab"*32
        s={"contacts":[{"key":key,"name":"Node","type":1,"hasLocation":True,"lat":64,"lon":-21}],
           "heardPackets":[{"key":key,"type":4,"role":1,"hasLocation":False,"receivedAt":2}]}
        self.assertTrue(located(nodes(s)[0]))
        s["heardPackets"].append({"key":key,"type":4,"role":1,"hasLocation":True,"lat":65,"lon":-20,"receivedAt":3})
        self.assertEqual(nodes(s)[0]["lat"],65)

    def test_export_metadata_only(self):
        secret="DO-NOT-EXPORT"
        s={"selfKey":secret,"selfName":secret,"conversations":[{"text":secret}],
           "contacts":[{"name":secret}],"heardPackets":[{"name":secret,"key":secret,"lat":64,"type":4}]}
        e=json.dumps(safe_diagnostics(s))
        self.assertNotIn(secret,e);self.assertNotIn('"lat"',e)

    def test_archive_separates_radio_and_channel(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Archive(Path(tmp));self.addCleanup(a.close)
            key="ee"*32;token="aa"*32
            def snap(radio, tok, msgs):
                return {"selfKey":radio,"channels":[{"index":0,"historyToken":tok}],
                        "conversations":[{"channel":True,"id":"c:0","messages":msgs}]}
            msg={"nativeSequence":1,"timestamp":123,"text":"Test","mine":True,"status":2}
            a.attach(snap(key,token,[msg]),"one")
            x=snap(key,token,[]);a.attach(x,"two")
            self.assertEqual(len(x["conversations"][0]["history"]),1)
            y=snap("ff"*32,token,[]);a.attach(y,"three")
            self.assertEqual(y["conversations"][0]["history"],[])
            z=snap(key,"bb"*32,[]);a.attach(z,"four")
            self.assertEqual(z["conversations"][0]["history"],[])
            self.assertEqual(conversation_identity(z,z["conversations"][0]),"bb"*32)

    def test_demo_not_archived(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Archive(Path(tmp));self.addCleanup(a.close)
            a.attach({"demo":True,"selfKey":"ee"*32},"demo")
            self.assertEqual(a.db.execute("SELECT COUNT(*) FROM messages").fetchone()[0],0)


class WorkerTests(unittest.TestCase):
    def test_demo_worker_lifecycle_and_fence(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Worker(Path(tmp),"a"*64)
            def wait_for(kind,pred=lambda _:True):
                end=time.monotonic()+8
                while time.monotonic()<end:
                    try:k,v=w.events.get(timeout=.2)
                    except queue.Empty:continue
                    if k==kind and pred(v):return v
                self.fail("Timed out waiting for "+kind)
            try:
                self.assertTrue(w.command("demo"))
                s=wait_for("snapshot",lambda v:v.get("state")==5 and v.get("heardPackets"))
                self.assertTrue(s["demo"])
                token=s["channels"][0]["historyToken"]
                self.assertTrue(w.command("send","other-link","c:0",token,"Never send"))
                wait_for("notice",lambda v:"ignored" in v)
                self.assertFalse(wait_for("send_result")[0])
                w.command("send",s["link"],"c:0",token,"Demo only")
                res=wait_for("send_result")
                self.assertTrue(res[0])
                s2=wait_for("snapshot",lambda v:any(m.get("text")=="Demo only" and m.get("status")==2
                                for c in v.get("conversations",[]) for m in c.get("messages",[])))
                self.assertEqual(s2["link"],s["link"])
                w.command("disconnect")
                wait_for("snapshot",lambda v:v["state"]==0)
            finally:
                w.close();w.thread.join(timeout=8)
                self.assertFalse(w.thread.is_alive())


if __name__=="__main__":unittest.main()
