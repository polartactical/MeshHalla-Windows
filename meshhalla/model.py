"""UI-neutral validation, contact merging, mapping and safe export."""
import math
from datetime import datetime
from collections import Counter
from . import __version__

ROLES = {1: "Node", 2: "Repeater", 3: "Room server", 4: "Sensor"}
COLORS = {1: "#53d6bd", 2: "#f2b963", 3: "#ad9cf4", 4: "#78a7f9"}
STATUS = {0: "Received", 1: "Queued", 2: "Radio accepted", 3: "Delivered",
          4: "Failed / uncertain", 5: "Unconfirmed"}
ADVERT = {0: "No request", 1: "Pending", 2: "Radio accepted", 3: "Rejected",
          4: "Timed out", 5: "Disconnected", 6: "Unexpected reply"}
PACKET_TYPES = {0:"Request",1:"Response",2:"Direct text",3:"Acknowledgment",
                4:"Advert",5:"Channel text",6:"Group data",9:"Trace"}
MAX_LAT = 85.05112878


def valid_key(key):
    return isinstance(key, str) and len(key) == 64 and all(c in "0123456789abcdefABCDEF" for c in key)


def located(row):
    a, b = row.get("lat"), row.get("lon")
    return bool(row.get("hasLocation") and isinstance(a, (int, float)) and
                isinstance(b, (int, float)) and math.isfinite(a) and math.isfinite(b)
                and -90 <= a <= 90 and -180 <= b <= 180 and (a != 0 or b != 0))


def nodes(snapshot):
    rows = {}
    for c in snapshot.get("contacts", []):
        if valid_key(c.get("key")):
            rows[c["key"].lower()] = dict(c, source="Contact")
    # Native feed is chronological. Most recent full-key advert takes priority
    # for valid GPS, but a no-GPS advert must not erase an earlier known point.
    for p in snapshot.get("heardPackets", []):
        if p.get("type") != 4 or not valid_key(p.get("key")):
            continue
        key = p["key"].lower()
        old = rows.get(key, {})
        n = dict(old, key=key, name=p.get("name") or old.get("name") or key[:12],
                 type=p.get("role") or old.get("type", 0), source="Contact + advert" if old.get("source","").startswith("Contact") else "Advert",
                 favorite=old.get("favorite", False), heard=p.get("receivedAt", 0),
                 rssi=p.get("rssi"), snr=p.get("snr"))
        if located(p):
            n.update(hasLocation=True, lat=p["lat"], lon=p["lon"])
        rows[key] = n
    self_key = snapshot.get("selfKey", "")
    if valid_key(self_key):
        rows[self_key.lower()] = {"key":self_key.lower(), "name":snapshot.get("selfName") or "Connected radio",
             "type":1, "source":"Own radio", "hasLocation":snapshot.get("hasSelfLocation"),
             "lat":snapshot.get("selfLatitude"),"lon":snapshot.get("selfLongitude"),"favorite":False}
    return sorted(rows.values(), key=lambda n: (n.get("name","").casefold(), n["key"]))


def conversation_identity(snapshot, conv):
    if conv.get("channel"):
        try:
            index = int(conv["id"].split(":")[1])
        except (KeyError, ValueError, IndexError):
            return None
        channel = next((x for x in snapshot.get("channels",[]) if x["index"] == index), None)
        token = channel.get("historyToken") if channel else None
        return token if valid_key(token) else None
    key = conv.get("peerKey", "")
    matches = [c for c in snapshot.get("contacts",[]) if c.get("key","")[:12] == key[:12]]
    return key if valid_key(key) and len(matches) == 1 and matches[0]["key"] == key else None


def world(lat, lon):
    lat = max(-MAX_LAT, min(MAX_LAT, lat))
    return (lon + 180) / 360, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2


def geographic(x, y):
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * max(0,min(1,y)))))), x * 360 - 180


def distance(a, b):
    if not located(a) or not located(b):
        return None
    phi, psi = map(math.radians, (a["lat"], b["lat"]))
    dl = math.radians(b["lon"] - a["lon"])
    h = math.sin((psi-phi)/2)**2 + math.cos(phi)*math.cos(psi)*math.sin(dl/2)**2
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1,max(0,h))))


def clock(ms):
    try:
        return datetime.fromtimestamp(ms / 1000).strftime("%H:%M:%S")
    except (ValueError, OSError, OverflowError, TypeError):
        return "—"


def safe_diagnostics(s):
    # No names, coordinates, raw frames, contacts, message text, channel or
    # identity keys. Copy only fields with intentionally simple numeric types.
    radio = s.get("radioConfig", {})
    packets = []
    for p in s.get("heardPackets", []):
        packets.append({k:p.get(k) for k in ("receivedAt","receptionSequence","type","flood","rssi","snr")})
    return {"format":"MeshHalla-Windows-diagnostics", "version":__version__,
            "protocolState": s.get("state"), "firmwareCode":radio.get("firmwareCode"),
            "batteryMv":s.get("batteryMv"), "contactCount":len(s.get("contacts",[])),
            "channelCount":len(s.get("channels",[])), "packetCount":len(packets),
            "packets":packets, "demo":bool(s.get("demo"))}


def summary(packets):
    if not packets:
        return "No receptions yet"
    rssi = [p["rssi"] for p in packets if isinstance(p.get("rssi"),(float,int))]
    snr = [p["snr"] for p in packets if isinstance(p.get("snr"),(float,int))]
    counts = Counter(p.get("type") for p in packets)
    parts = [f"{len(packets)} retained receptions"]
    if rssi: parts.append(f"Mean RSSI {sum(rssi)/len(rssi):.0f} dBm")
    if snr: parts.append(f"Mean SNR {sum(snr)/len(snr):.1f} dB")
    parts.append(f"{counts[4]} adverts")
    return "  ·  ".join(parts)


def observed_advert_segments(snapshot, visible):
    """Only adjacent, uniquely resolved hops from the latest observed flooded advert."""
    packets=[p for p in snapshot.get("heardPackets",[]) if p.get("type")==4
             and p.get("flood") and valid_key(p.get("key"))]
    if not packets:return []
    packet=packets[-1]
    all_rows=nodes(snapshot)
    vis={n["key"].lower() for n in visible if located(n)}
    bykey={n["key"].lower():n for n in all_rows if located(n)}
    origin=packet["key"].lower()
    self_key=snapshot.get("selfKey","").lower()
    keys=[origin]
    for hop in packet.get("hops",[]):
        matches=[n["key"].lower() for n in all_rows if n.get("type")==2 and
                 n["key"].lower().startswith(hop.lower())] if isinstance(hop,str) and len(hop) in (2,4,6) and all(c in "0123456789abcdefABCDEF" for c in hop) else []
        keys.append(matches[0] if len(matches)==1 else None)
    keys.append(self_key if valid_key(self_key) else None)
    return [(bykey[a],bykey[b]) for a,b in zip(keys,keys[1:])
            if a!=b and a in vis and b in vis and a in bykey and b in bykey]
