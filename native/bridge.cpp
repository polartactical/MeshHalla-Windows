#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstdint>
#include <deque>
#include <iomanip>
#include <memory>
#include <locale>
#include <cmath>
#include <mutex>
#include <random>
#include <sstream>
#include <string>
#include <vector>
#include <utility>

#include "upstream/core/companion.h"
#include "upstream/core/sha256.h"

// The upstream PStr allocator uses PSRAM on the embedded panel and malloc in its simulator.
// Android uses the normal native heap.
namespace st {
void *extMalloc(size_t n) { return std::malloc(n); }
void extFree(void *p) { std::free(p); }
}

namespace {
struct NativeSession {
    st::Companion companion;
    std::string result, snapshot;
    std::mutex queueMutex;
    std::deque<std::vector<uint8_t>> outgoing;
    std::mutex stateMutex;
    bool changed = true;
    std::mutex eventMutex;
    std::deque<std::string> events;
    uint64_t radioSession = 0;
    uint64_t nextMessageAttempt = 0;
    std::string historySalt;
    uint64_t receptionSequence = 0; // per link; distinct from the payload-derived packet ID
    struct HeardPacketRecord { st::HeardPkt packet; int64_t receivedAt = 0; uint64_t radioSession = 0; uint64_t receptionSequence = 0; };
    std::mutex heardMutex;
    std::deque<HeardPacketRecord> heardPackets;
    std::deque<std::pair<std::string, int64_t>> contactRemovals;

    void recordEvent(const std::string &message) {
        std::lock_guard<std::mutex> lock(eventMutex);
        events.push_back(message);
        while (events.size() > 120) events.pop_front();
    }

    explicit NativeSession(std::string salt) : historySalt(std::move(salt)) {
        companion.nowMs = [] {
            return (int64_t)std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::system_clock::now().time_since_epoch()).count();
        };
        // Do not implicitly set the radio clock on connect in the desktop preview.
        companion.clockValid = [] { return false; };
        companion.randomBytes = [](uint8_t *out, size_t count) {
            std::random_device rd;
            for (size_t i = 0; i < count; ++i) out[i] = static_cast<uint8_t>(rd());
        };
        companion.write = [this](const std::vector<uint8_t> &frame) {
            std::lock_guard<std::mutex> lock(queueMutex);
            outgoing.push_back(frame);
        };
        companion.onChange = [this] {
            std::lock_guard<std::mutex> lock(stateMutex);
            changed = true;
        };
        companion.log = [this](const std::string &line) {
            recordEvent(line);
        };
        companion.onResult = [this](bool ok, const std::string &message) {
            result = (ok ? "OK: " : "Radio: ") + message;
            std::lock_guard<std::mutex> lock(stateMutex);
            changed = true;
        };
        companion.onMessage = [this](const st::Conv &, const st::RMsg &) {
            std::lock_guard<std::mutex> lock(stateMutex);
            changed = true;
        };
        companion.onContactRemoved = [this](const std::string &key) {
            if (key.empty()) return;
            std::lock_guard<std::mutex> lock(heardMutex);
            const auto at = companion.nowMs();
            contactRemovals.emplace_back(key, at);
            while (contactRemovals.size() > 80) contactRemovals.pop_front();
        };
        companion.onHeard = [this](const st::HeardPkt &packet) {
            std::lock_guard<std::mutex> lock(heardMutex);
            const auto receivedAt = std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::system_clock::now().time_since_epoch()).count();
            st::HeardPkt safePacket = packet;
            safePacket.text.clear();
            heardPackets.push_back({std::move(safePacket), receivedAt, radioSession, ++receptionSequence});
            while (heardPackets.size() > 80) heardPackets.pop_front();
        };
    }
};



const char *responseName(uint8_t code) {
    switch (code) {
        case 0: return "RESP_OK"; case 1: return "RESP_ERR";
        case 2: return "RESP_CONTACTS_START"; case 3: return "RESP_CONTACT";
        case 4: return "RESP_END_OF_CONTACTS"; case 5: return "RESP_SELF_INFO";
        case 6: return "RESP_SENT"; case 7: return "RESP_CONTACT_MSG_RECV";
        case 8: return "RESP_CHANNEL_MSG_RECV"; case 9: return "RESP_CURR_TIME";
        case 10: return "RESP_NO_MORE_MESSAGES"; case 12: return "RESP_BATT_AND_STORAGE";
        case 13: return "RESP_DEVICE_INFO"; case 16: return "RESP_CONTACT_MSG_RECV_V3";
        case 17: return "RESP_CHANNEL_MSG_RECV_V3"; case 18: return "RESP_CHANNEL_INFO";
        case 24: return "RESP_STATS"; case 0x80: return "PUSH_ADVERT";
        case 0x81: return "PUSH_PATH_UPDATED"; case 0x82: return "PUSH_SEND_CONFIRMED";
        case 0x83: return "PUSH_MSG_WAITING"; case 0x88: return "PUSH_LOG_RX_DATA";
        case 0x89: return "PUSH_TRACE_DATA"; case 0x8A: return "PUSH_NEW_ADVERT";
        default: return "UNKNOWN";
    }
}

std::string jsonQuote(const std::string &s) {
    std::ostringstream out;
    out << '"';
    auto emitUnicode = [&out](uint16_t value) {
        static const char *hex = "0123456789abcdef";
        out << "\\u" << hex[(value >> 12) & 0x0F] << hex[(value >> 8) & 0x0F]
            << hex[(value >> 4) & 0x0F] << hex[value & 0x0F];
    };
    for (size_t i = 0; i < s.size();) {
        const uint8_t b0 = static_cast<uint8_t>(s[i]);
        uint32_t cp = 0xFFFD;
        size_t count = 1;
        if (b0 < 0x80) cp = b0;
        else if ((b0 & 0xE0) == 0xC0 && i + 1 < s.size()) {
            const uint8_t b1 = static_cast<uint8_t>(s[i + 1]);
            if ((b1 & 0xC0) == 0x80) { cp = ((b0 & 0x1F) << 6) | (b1 & 0x3F); count = 2; }
        } else if ((b0 & 0xF0) == 0xE0 && i + 2 < s.size()) {
            const uint8_t b1 = static_cast<uint8_t>(s[i + 1]), b2 = static_cast<uint8_t>(s[i + 2]);
            if ((b1 & 0xC0) == 0x80 && (b2 & 0xC0) == 0x80) {
                cp = ((b0 & 0x0F) << 12) | ((b1 & 0x3F) << 6) | (b2 & 0x3F); count = 3;
            }
        } else if ((b0 & 0xF8) == 0xF0 && i + 3 < s.size()) {
            const uint8_t b1 = static_cast<uint8_t>(s[i + 1]), b2 = static_cast<uint8_t>(s[i + 2]), b3 = static_cast<uint8_t>(s[i + 3]);
            if ((b1 & 0xC0) == 0x80 && (b2 & 0xC0) == 0x80 && (b3 & 0xC0) == 0x80) {
                cp = ((b0 & 0x07) << 18) | ((b1 & 0x3F) << 12) | ((b2 & 0x3F) << 6) | (b3 & 0x3F); count = 4;
            }
        }
        i += count;
        if (cp == '"' || cp == '\\') out << '\\' << static_cast<char>(cp);
        else if (cp == '\b') out << "\\b";
        else if (cp == '\f') out << "\\f";
        else if (cp == '\n') out << "\\n";
        else if (cp == '\r') out << "\\r";
        else if (cp == '\t') out << "\\t";
        else if (cp < 0x20) emitUnicode(static_cast<uint16_t>(cp));
        else if (cp < 0x80) out << static_cast<char>(cp);
        else if (cp <= 0xFFFF) emitUnicode(static_cast<uint16_t>(cp));
        else if (cp <= 0x10FFFF) {
            cp -= 0x10000;
            emitUnicode(static_cast<uint16_t>(0xD800 + (cp >> 10)));
            emitUnicode(static_cast<uint16_t>(0xDC00 + (cp & 0x3FF)));
        } else emitUnicode(0xFFFD);
    }
    out << '"';
    return out.str();
}


} // namespace

#if defined(_WIN32)
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif

// All calls are serialized on the Python transport event loop. A handle
// belongs to exactly one BLE link. No JNI or Android runtime dependency.
API NativeSession *mh_create(const char *salt) noexcept {
    try { return new NativeSession(salt ? salt : ""); } catch (...) { return nullptr; }
}
API void mh_destroy(NativeSession *s) noexcept { delete s; }
API int mh_connect(NativeSession *s, const char *name) noexcept {
    try {
        if (!s) return -1;
        s->radioSession = 1;
        s->companion.devName = name ? name : "MeshCore";
        s->companion.connected();
        return 1;
    } catch (...) { return -1; }
}
API int mh_disconnect(NativeSession *s) noexcept {
    try {
        if (!s) return -1;
        s->companion.disconnected();
        s->companion.setState(st::R_OFF, "Disconnected");
        s->outgoing.clear();
        return 1;
    } catch (...) { return -1; }
}
API int mh_frame(NativeSession *s, const uint8_t *frame, size_t size) noexcept {
    try {
        if (!s || !frame || size == 0 || size > 4096) return -1;
        s->recordEvent(std::string("RX ") + responseName(frame[0]) + " (" + std::to_string(size) + " B)");
        s->companion.frame(frame, size);
        return 1;
    } catch (...) { return -1; }
}
API int mh_tick(NativeSession *s) noexcept {
    try { if (!s) return -1; s->companion.tick(); return 1; } catch (...) { return -1; }
}
API int mh_poll(NativeSession *s, uint8_t *out, size_t capacity) noexcept {
    try {
        if (!s || !out) return -1;
        if (s->outgoing.empty()) return 0;
        auto &f = s->outgoing.front();
        if (f.size() > capacity) return -1;
        std::copy(f.begin(), f.end(), out);
        const int size = static_cast<int>(f.size());
        s->recordEvent("TX command=" + std::to_string(f[0]) + " (" + std::to_string(size) + " B)");
        s->outgoing.pop_front();
        return size;
    } catch (...) { return -1; }
}
static bool ready(NativeSession *s) {
    if (!s) return false;
    auto &c = s->companion;
    return c.state == st::R_READY && c.selfInfoValid && c.channelsReady() && !c.configLocked;
}
static bool uniquePrefix(const st::Companion &c, const std::string &key) {
    if (key.size() != 64) return false;
    int matches = 0;
    bool exact = false;
    for (auto &contact: c.contacts) {
        if (contact.key.str() == key) exact = true;
        if (contact.key.substr(0, 12) == key.substr(0, 12)) ++matches;
    }
    return exact && matches == 1;
}
API int mh_open_dm(NativeSession *s, const char *key) noexcept {
    try {
        if (!ready(s) || !key || !uniquePrefix(s->companion, key)) return 0;
        for (auto &contact: s->companion.contacts) {
            if (contact.key.str() == key && contact.type == st::CT_CHAT) {
                s->companion.openDm(contact); return 1;
            }
        }
        return 0;
    } catch (...) { return -1; }
}
API int mh_send(NativeSession *s, const char *id, const char *identity, const char *text) noexcept {
    try {
        if (!ready(s) || !id || !identity || !text) return 0;
        const std::string msg(text);
        if (msg.empty() || msg.size() > 150) return 0;
        auto *cv = s->companion.conv(id);
        if (!cv) return 0;
        if (cv->isChannel) {
            auto *ch = s->companion.channelByIdx(cv->chIdx);
            if (!ch) return 0;
            std::string input = s->historySalt;
            input.append(reinterpret_cast<const char *>(ch->secret), sizeof(ch->secret));
            uint8_t digest[32];
            st::sha256(reinterpret_cast<const uint8_t *>(input.data()), input.size(), digest);
            std::ostringstream token;
            token << std::hex << std::setfill('0');
            for (uint8_t byte : digest) token << std::setw(2) << static_cast<unsigned>(byte);
            if (token.str() != identity) return 0;
        } else {
            if (cv->key != identity || !uniquePrefix(s->companion, identity)) return 0;
        }
        return s->companion.sendText(id, msg) ? 1 : 0;
    } catch (...) { return -1; }
}
API int mh_advert(NativeSession *s, int flood) noexcept {
    try { return ready(s) && s->companion.sendAdvert(flood != 0) ? 1 : 0; } catch (...) { return -1; }
}
API int mh_mark_read(NativeSession *s, const char *id) noexcept {
    try { if (!s || !id) return -1; s->companion.markRead(id); return 1; } catch (...) { return -1; }
}
API const char *mh_snapshot(NativeSession *s) noexcept {
    try {
        if (!s) return nullptr;
    const auto &c = s->companion;
    std::ostringstream o;
    o.imbue(std::locale::classic());
    o << std::setprecision(12) << "{\"state\":" << static_cast<int>(c.state)
      << ",\"stateName\":" << jsonQuote(st::radioStateName(c.state))
      << ",\"status\":" << jsonQuote(c.status)
      << ",\"deviceName\":" << jsonQuote(c.devName)
      << ",\"selfName\":" << jsonQuote(c.selfName)
      << ",\"selfKey\":" << jsonQuote(c.selfInfoValid ? c.selfKey : std::string())
      << ",\"hasSelfLocation\":" << (c.selfInfoValid && c.hasSelfLoc ? "true" : "false")
      << ",\"selfLatitude\":" << (c.selfInfoValid && c.hasSelfLoc ? c.selfLat : 0.0)
      << ",\"selfLongitude\":" << (c.selfInfoValid && c.hasSelfLoc ? c.selfLon : 0.0)
      << ",\"radioSession\":" << s->radioSession
      << ",\"advertState\":" << static_cast<int>(c.advertState)
      << ",\"advertFlood\":" << (c.advertFlood ? "true" : "false")
      << ",\"advertErrorCode\":" << c.advertErrorCode
      << ",\"radioConfig\":{"
      << "\"valid\":" << (c.selfInfoValid ? "true" : "false")
      << ",\"available\":" << (c.configAvailable() ? "true" : "false")
      << ",\"locked\":" << (c.configLocked ? "true" : "false")
      << ",\"state\":" << static_cast<int>(c.configState)
      << ",\"operation\":" << c.configOperation
      << ",\"errorCode\":" << c.configErrorCode
      << ",\"clockSampleValid\":" << (c.clockSampleValid ? "true" : "false")
      << ",\"clockRadioSeconds\":" << c.clockRadioSeconds
      << ",\"clockPhoneSeconds\":" << c.clockPhoneSeconds
      << ",\"model\":" << jsonQuote(c.model)
      << ",\"firmwareCode\":" << c.fwCode
      << ",\"frequencyMHz\":" << c.freqMHz
      << ",\"bandwidthKHz\":" << c.bwKHz
      << ",\"spreadingFactor\":" << c.sf
      << ",\"codingRate\":" << c.cr
      << ",\"txPower\":" << c.txPower
      << ",\"maxTxPower\":" << c.maxTxPower
      << ",\"clientRepeatMode\":" << c.clientRepeatMode
      << ",\"multiAcks\":" << static_cast<int>(c.multiAcks)
      << ",\"locationPolicy\":" << static_cast<int>(c.locPolicy)
      << ",\"manualAdd\":" << static_cast<int>(c.manualAdd)
      << ",\"pathHashMode\":" << c.pathHashMode
      << ",\"maxChannels\":" << c.maxChannels
      << ",\"channelsReady\":" << (c.configChannelsReady() ? "true" : "false")
      << "}"
      << ",\"firmware\":" << jsonQuote(c.fwVersion)
      << ",\"batteryMv\":" << c.battMv << ",\"contacts\":[";
    for (size_t i = 0; i < c.contacts.size(); ++i) {
        const auto &v = c.contacts[i];
        if (i) o.put(',');
        o << "{\"key\":" << jsonQuote(v.key.str())
          << ",\"name\":" << jsonQuote(v.name.str())
          << ",\"type\":" << static_cast<int>(v.type)
          << ",\"favorite\":" << (v.fav() ? "true" : "false")
          << ",\"pathLen\":" << v.pathLen
          << ",\"lastAdvert\":" << v.lastAdvert
          << ",\"hasLocation\":" << (v.hasLoc ? "true" : "false")
          << ",\"lat\":" << v.lat << ",\"lon\":" << v.lon << '}';
    }
    o << "],\"channels\":[";
    for (size_t i = 0; i < c.channels.size(); ++i) {
        const auto &v = c.channels[i];
        if (i) o.put(',');
        // A locally salted, opaque channel configuration token. Never expose
        // the channel secret or the private app salt to Kotlin or diagnostics.
        std::string input = s->historySalt;
        input.append(reinterpret_cast<const char *>(v.secret), sizeof(v.secret));
        uint8_t digest[32];
        st::sha256(reinterpret_cast<const uint8_t *>(input.data()), input.size(), digest);
        std::ostringstream token;
        token << std::hex << std::setfill('0');
        for (uint8_t byte : digest) token << std::setw(2) << static_cast<unsigned>(byte);
        o << "{\"index\":" << v.idx << ",\"name\":" << jsonQuote(v.name)
          << ",\"kind\":" << static_cast<int>(v.kind)
          << ",\"historyToken\":" << jsonQuote(s->historySalt.empty() ? "" : token.str()) << '}';
    }
    o << "],\"conversations\":[";
    for (size_t i = 0; i < c.convs.size(); ++i) {
        const auto &v = c.convs[i];
        if (i) o.put(',');
        o << "{\"id\":" << jsonQuote(v.id) << ",\"title\":" << jsonQuote(v.title)
          << ",\"peerKey\":" << jsonQuote(v.key)
          << ",\"channel\":" << (v.isChannel ? "true" : "false") << ",\"unread\":" << v.unread
          << ",\"messageCount\":" << v.msgs.size() << ",\"messages\":[";
        for (size_t j = 0; j < v.msgs.size(); ++j) {
            const auto &m = v.msgs[j];
            if (j) o.put(',');
            o << "{\"who\":" << jsonQuote(m.who)
              << ",\"text\":" << jsonQuote(m.text)
              << ",\"timestamp\":" << m.ts
              << ",\"mine\":" << (m.mine ? "true" : "false")
              << ",\"status\":" << static_cast<int>(m.status)
              << ",\"hops\":" << m.hops
              << ",\"heardByCount\":" << m.heard.size()
              << ",\"attemptId\":" << m.clientAttemptId
              << ",\"attemptLink\":" << m.clientAttemptLink
              << ",\"sentTimestamp\":" << m.sentTs
              << ",\"nativeSequence\":" << m.clientMessageSequence
              << ",\"senderIdentity\":" << jsonQuote(m.clientSenderIdentity) << '}';
        }
        o << "]}";
    }
    o << "],\"heardPackets\":[";
    {
        std::lock_guard<std::mutex> lock(s->heardMutex);
        bool firstPacket = true;
        for (const auto &record : s->heardPackets) {
            const auto &packet = record.packet;
            if (!firstPacket) o.put(',');
            firstPacket = false;
            o << "{\"receivedAt\":" << record.receivedAt
              << ",\"radioSession\":" << record.radioSession
              << ",\"receptionSequence\":" << record.receptionSequence
              << ",\"type\":" << static_cast<unsigned>(packet.type)
              << ",\"flood\":" << (packet.flood ? "true" : "false")
              << ",\"hops\":[";
            for (size_t h = 0; h < packet.hops.size(); ++h) {
                if (h) o.put(',');
                o << jsonQuote(packet.hops[h]);
            }
            o << "],\"snr\":" << (std::isfinite(packet.snr) ? std::to_string(packet.snr) : "null")
              << ",\"rssi\":" << packet.rssi
              << ",\"id\":" << packet.id
              << ",\"key\":" << jsonQuote(packet.key)
              << ",\"name\":" << jsonQuote(packet.name)
              << ",\"role\":" << static_cast<unsigned>(packet.role)
              << ",\"hasLocation\":" << (packet.hasLoc ? "true" : "false")
              << ",\"lat\":" << packet.lat
              << ",\"lon\":" << packet.lon
              << ",\"channel\":" << jsonQuote(packet.channel)
              << ",\"sender\":" << jsonQuote(packet.sender)
              << ",\"srcHash\":" << packet.srcHash << '}';
        }
    }
    o << "],\"contactRemovals\":[";
    {
        std::lock_guard<std::mutex> lock(s->heardMutex);
        bool first = true;
        for (const auto &removal : s->contactRemovals) {
            if (!first) o.put(',');
            first = false;
            o << "{\"key\":" << jsonQuote(removal.first) << ",\"at\":" << removal.second << '}';
        }
    }
    o << "]}";

        o.seekp(-1, std::ios_base::end);
        o << ",\"result\":" << jsonQuote(s->result) << '}';
        s->snapshot = o.str();
        return s->snapshot.c_str();
    } catch (...) { return nullptr; }
}
