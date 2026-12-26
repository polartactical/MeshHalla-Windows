"""BLE and native protocol lifecycle on one dedicated asyncio worker thread."""
import asyncio
import queue
import threading
import time
import uuid
from .core import Core
from .demo import DemoRadio
from .storage import Archive
from .model import valid_key

NUS = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # host writes
TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # radio notifies

class Worker:
    def __init__(self, directory, salt):
        self.directory, self.salt = directory, salt
        self.commands = queue.Queue(maxsize=64)
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.cancel = threading.Event()
        self.thread = threading.Thread(target=self._thread, daemon=True, name="MeshHalla-radio")
        self.thread.start()

    def command(self, name, *args):
        try:
            self.commands.put_nowait((name,args))
            if name == "disconnect": self.cancel.set()
            return True
        except queue.Full:
            self.emit("notice","Command queue busy. Nothing was submitted."); return False

    def emit(self, kind, value): self.events.put((kind,value))

    def close(self): self.stop.set(); self.cancel.set()

    def _thread(self):
        try: asyncio.run(self._run())
        except Exception as exc: self.emit("state",f"Worker stopped: {exc}")
        finally: self.emit("stopped",True)

    async def _run(self):
        self.core = self.client = self.fake = self.archive = None
        self.candidates = {}
        self.inbox = asyncio.Queue(maxsize=1024)
        self.link = ""
        self.generation = 0
        self.lost = self.overflow = False
        self.last_snapshot = None
        self.transport_status = "Disconnected"
        try:
            try: self.archive = Archive(self.directory)
            except Exception as exc: self.emit("notice",f"Chat archive unavailable: {exc}")
            self.emit("state",self.transport_status)
            last_publish = 0
            while not self.stop.is_set():
                try:
                    try: name,args = self.commands.get_nowait()
                    except queue.Empty: name,args = None,()
                    if name:
                        await self._command(name,args)
                    if self.core and not self.cancel.is_set():
                        if self.lost or self.overflow:
                            raise RuntimeError("BLE link lost" if self.lost else "Notification queue overflow")
                        # Bound work per iteration; no other thread touches Core.
                        for _ in range(128):
                            try: frame = self.inbox.get_nowait()
                            except asyncio.QueueEmpty: break
                            self.core.frame(frame)
                        self.core.tick()
                        for _ in range(16):
                            frame = self.core.poll()
                            if frame is None: break
                            if self.cancel.is_set() or self.stop.is_set(): break
                            if self.fake:
                                for response in self.fake.respond(frame):
                                    self.core.frame(response)
                            else:
                                if not self.client or not self.client.is_connected:
                                    raise RuntimeError("BLE disconnected before write")
                                # Await each write-with-response, never replay if uncertain.
                                await asyncio.wait_for(self.client.write_gatt_char(self.rx,frame,response=True),6)
                        if time.monotonic()-last_publish >= .20:
                            self._publish()
                            last_publish = time.monotonic()
                            if self.last_snapshot and self.last_snapshot.get("state") == 6:
                                raise RuntimeError("Protocol error or timeout. Reconnect explicitly.")
                            if self.last_snapshot and self.last_snapshot.get("state") == 5:
                                if not self.last_snapshot.get("radioConfig",{}).get("valid"):
                                    raise RuntimeError("Radio did not provide a valid identity")
                                if self.fake and not self.demo_packets_sent:
                                    for packet in self.fake.packets(): self.core.frame(packet)
                                    self.demo_packets_sent = True
                    await asyncio.sleep(.025)
                except Exception as exc:
                    await self._disconnect(f"Link stopped: {exc}")
        finally:
            await self._disconnect("Closed")
            if self.archive: self.archive.close()

    async def _command(self,name,args):
        if name == "scan":
            if self.core:
                self.emit("notice","Disconnect before scanning."); return
            await self._scan(); return
        if name == "connect":
            await self._disconnect("Switching connection")
            address,pair = args
            if address not in self.candidates:
                self.emit("state","Scan first and select a radio"); return
            await self._connect(address,pair); return
        if name == "demo":
            await self._disconnect("Starting simulation")
            self.fake = DemoRadio()
            self.demo_packets_sent = False
            self._start_core(self.fake.name)
            self.transport_status = "SIMULATION — no BLE / RF"
            self.emit("state",self.transport_status); return
        if name == "disconnect":
            self.cancel.clear()
            await self._disconnect("Disconnected"); return
        if self.cancel.is_set() or self.stop.is_set():
            if name == "send": self.emit("send_result",(False,args[-1],"Send canceled before submission."))
            return
        # Fence all actions against the specific link and verified identity
        # selected in the UI. A reconnect never replays a previous action.
        if not self.core or len(args)<1 or args[0] != self.link:
            self.emit("notice","Action ignored: no matching live radio session.")
            if name == "send":self.emit("send_result",(False,args[-1],"No matching live session."))
            return
        s = self.core.snapshot()
        if s.get("state") != 5 or not valid_key(s.get("selfKey")) or not s.get("radioConfig",{}).get("channelsReady"):
            self.emit("notice","Wait until the radio is verified and synchronized.")
            if name == "send":self.emit("send_result",(False,args[-1],"Radio not ready."))
            return
        if name == "dm":
            key = args[1]
            if self.core.open_dm(key):
                self._publish()
                self.emit("opened","d:"+key[:12])
            else: self.emit("notice","Cannot open direct chat: no unique chat contact.")
        elif name == "send":
            _, conv, identity, text = args
            if any(m.get("status")==1 for c in s.get("conversations",[]) for m in c.get("messages",[])):
                self.emit("send_result",(False,text,"Another message is still queued.")); return
            ok = self.core.send(conv,identity,text)
            self._publish()
            self.emit("send_result",(ok,text,"Queued — radio response pending" if ok else "Not queued; check conversation and byte limit."))
        elif name == "advert":
            ok = self.core.advert(args[1])
            self.emit("notice","Advert queued; watch Status for result." if ok else "Advert not queued.")
            self._publish()
        elif name == "read":
            self.core.mark_read(args[1]); self._publish()

    async def _interruptible(self, operation, timeout):
        task = asyncio.ensure_future(operation)
        deadline = time.monotonic()+timeout
        try:
            while not task.done():
                if self.cancel.is_set() or self.stop.is_set():
                    raise RuntimeError("Operation canceled")
                if time.monotonic() >= deadline:
                    raise RuntimeError("Bluetooth operation timed out")
                await asyncio.wait((task,),timeout=.1)
            return task.result()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)

    def _start_core(self, name):
        self.link = uuid.uuid4().hex
        self.last_snapshot = None
        self.core = Core(self.salt)
        self.core.connect(name)
        self._publish()

    async def _scan(self):
        try:
            from bleak import BleakScanner
        except ImportError as exc:
            raise RuntimeError("BLE library unavailable. Run setup-windows.bat, then start-windows.bat.") from exc
        self.emit("state","Scanning for Nordic UART / MeshCore radios…")
        found = await self._interruptible(BleakScanner.discover(timeout=8,return_adv=True),12)
        self.candidates = {}
        rows = []
        for addr,(dev,adv) in found.items():
            label = adv.local_name or dev.name or "Unnamed"
            service = NUS in [u.lower() for u in (adv.service_uuids or [])]
            # Custom radio names may not start with MeshCore. Other advertised
            # devices are visible but must pass explicit NUS service validation.
            if service or "mesh" in label.lower() or label != "Unnamed":
                self.candidates[addr] = dev
                rows.append({"address":addr,"name":label,"rssi":adv.rssi,"nus":service})
        rows.sort(key=lambda r:(not r["nus"],-r["rssi"]))
        self.emit("candidates",rows)
        self.emit("state",f"Scan complete — {len(rows)} candidates; select your radio")

    async def _connect(self,address,pair):
        try:
            from bleak import BleakClient
        except ImportError as exc:
            raise RuntimeError("BLE library unavailable. Run setup-windows.bat, then start-windows.bat.") from exc
        dev = self.candidates[address]
        self.generation += 1
        attempt = self.generation
        self.inbox = asyncio.Queue(maxsize=1024)
        self.lost = self.overflow = False
        loop = asyncio.get_running_loop()
        def disconnected(_client):
            def receive_loss():
                if self.generation == attempt: self.lost = True
            try: loop.call_soon_threadsafe(receive_loss)
            except RuntimeError: pass
        def notify(_characteristic,data):
            raw = bytes(data)
            def receive():
                if self.generation != attempt: return
                try: self.inbox.put_nowait(raw)
                except asyncio.QueueFull: self.overflow = True
            try: loop.call_soon_threadsafe(receive)
            except RuntimeError: pass
        self.emit("state",f"Connecting to {dev.name or address}…")
        self.client = BleakClient(dev,disconnect_callback=disconnected,pair=pair,timeout=90,
                                  winrt={"use_cached_services":False})
        await self._interruptible(self.client.connect(),95)
        service = self.client.services.get_service(NUS)
        if service is None: raise RuntimeError("Nordic UART service not present")
        self.rx = service.get_characteristic(RX)
        tx = service.get_characteristic(TX)
        if self.rx is None or tx is None or "write" not in self.rx.properties or "notify" not in tx.properties:
            raise RuntimeError("Expected NUS write-with-response and notify characteristics")
        await self._interruptible(self.client.start_notify(tx,notify),15)
        self.transport_status = "BLE subscribed"
        self._start_core(dev.name or address)
        self.emit("state",self.transport_status)

    def _publish(self, disconnected=False):
        if not self.core: return
        s = self.core.snapshot()
        s["link"] = self.link
        s["demo"] = self.fake is not None
        s["transport"] = self.transport_status
        if disconnected:
            s["state"] = 0; s["stateName"] = "Disconnected"; s["status"] = self.transport_status
        if self.archive:
            try:
                self.archive.attach(s,self.link)
            except Exception as exc:
                self.emit("notice",f"Archive paused: {exc}")
                self.archive.close(); self.archive = None
        if s != self.last_snapshot:
            self.last_snapshot = s
            self.emit("snapshot",s)

    async def _disconnect(self, reason):
        self.generation += 1
        self.transport_status = reason
        if self.core:
            try:
                self.core.disconnect()
                self._publish(disconnected=True)
            except Exception as exc: self.emit("notice",f"Final snapshot unavailable: {exc}")
            self.core.close(); self.core = None
        self.link = ""
        self.fake = None
        if self.client:
            client,self.client = self.client,None
            try: await asyncio.wait_for(client.disconnect(),10)
            except Exception as exc: self.emit("notice",f"BLE cleanup: {exc}")
        self.lost = self.overflow = False
        self.emit("state",reason)
