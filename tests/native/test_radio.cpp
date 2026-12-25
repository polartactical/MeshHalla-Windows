// Radio-side tests: the companion protocol code (core/companion.cpp) against a pretend MeshCore radio.
// Covers the duplicate-channel causes found in 3.1.16: names that differ only in capitals, a lost "OK"
// from the radio, a slot that reads back empty, and repeats heard for a channel held twice.
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>
#include <vector>

#include "core/companion.h"
#include "core/sha256.h"

using namespace st;
static int fails = 0;
static void check(bool ok, const char *what) {
  printf("%s %s\n", ok ? "PASS" : "FAIL", what);
  fails += !ok;
}

struct FakeRadio {
  static const int SLOTS = 8;
  std::string name[SLOTS];
  uint8_t key[SLOTS][16] = {};
  bool oldFirmware = false;  // before 1.14: no path hash mode
  uint8_t hashMode = 0;
  bool repeatReported = true;
  uint8_t repeatMode = 0;
  uint8_t extraAck = 0;
  uint32_t frequencyKHz = 869618, bandwidthHz = 62500;
  uint8_t spreading = 8, coding = 8;
  int8_t power = 10;
  bool rejectNextRf = false;
  std::vector<uint8_t> lastRf, lastPower, lastOther;
  bool dropNextOk = false;  // the radio saves the channel but its "OK" never arrives
  bool rejectNextAdvert = false;
  bool dropNextAdvertReply = false;
  uint32_t clockSeconds = 1794800000U;
  int clockReads = 0, clockWrites = 0;
  bool advanceBeforeClockSet = false;
  bool dropNextClockRead = false;
  std::vector<std::vector<uint8_t>> adverts;
  std::deque<std::vector<uint8_t>> toRadio;
  Companion *c = nullptr;

  void reply(std::vector<uint8_t> f) { c->frame(f.data(), f.size()); }
  void handle(const std::vector<uint8_t> &f) {
    switch (f[0]) {
      case 22: {  // device query
        std::vector<uint8_t> r(oldFirmware || !repeatReported ? 80 : 82, 0);
        r[0] = 13, r[1] = oldFirmware ? 8 : 10, r[3] = SLOTS;
        if (!oldFirmware && repeatReported) { r[80] = repeatMode; r[81] = hashMode; }
        reply(r);
        break;
      }
      case 1: {  // app start -> self info
        std::vector<uint8_t> r(58, 0);
        r[0] = 5; r[2] = (uint8_t)power; r[3] = 22;
        r[44] = extraAck; r[45] = 1; r[46] = 5; r[47] = 1;
        for (int i = 0; i < 4; ++i) {
          r[48 + i] = (uint8_t)(frequencyKHz >> (8 * i));
          r[52 + i] = (uint8_t)(bandwidthHz >> (8 * i));
        }
        r[56] = spreading; r[57] = coding;
        const char *me = "DUDE-OTM";
        r.insert(r.end(), me, me + strlen(me));
        reply(r);
        break;
      }
      case 4:
        reply({2});
        reply({4, 0, 0, 0, 0});
        break;
      case 5: {  // read RTC
        ++clockReads;
        if (dropNextClockRead) { dropNextClockRead = false; break; }
        std::vector<uint8_t> response = {9};
        for (int i = 0; i < 4; ++i) response.push_back((uint8_t)(clockSeconds >> (8 * i)));
        reply(response);
        break;
      }
      case 6: {  // firmware forbids a backward RTC update
        ++clockWrites;
        if (f.size() != 5) { reply({1, 6}); break; }
        uint32_t requested = 0;
        for (int i = 0; i < 4; ++i) requested |= (uint32_t)f[i + 1] << (8 * i);
        if (advanceBeforeClockSet) {
          clockSeconds = requested + 5;
          advanceBeforeClockSet = false;
        }
        if (requested < clockSeconds) reply({1, 6});
        else { clockSeconds = requested; reply({0}); }
        break;
      }
      case 10:
        reply({10});
        break;
      case 7:  // send self advert: byte 1 = direct (0) / flood (1)
        adverts.push_back(f);
        if (dropNextAdvertReply) dropNextAdvertReply = false;
        else if (rejectNextAdvert) { rejectNextAdvert = false; reply({1, 6}); }
        else if (f.size() == 2 && f[1] <= 1) reply({0});
        else reply({1, 2});
        break;
      case 20:
        reply({12, 0x10, 0x0F, 0, 0, 0, 0, 0, 0, 0, 0});
        break;
      case 31: {  // get channel
        int i = f[1];
        std::vector<uint8_t> r = {18, (uint8_t)i};
        std::string n = i < SLOTS ? name[i] : "";
        for (int k = 0; k < 32; k++) r.push_back(k < (int)n.size() ? n[k] : 0);
        for (int k = 0; k < 16; k++) r.push_back(i < SLOTS ? key[i][k] : 0);
        reply(r);
        break;
      }
      case 11: {  // RF parameters; v9+ preserves explicit repeat mode
        lastRf = f;
        if (rejectNextRf || f.size() != (oldFirmware ? 11U : 12U)) {
          rejectNextRf = false;
          reply({1, 6});
          break;
        }
        frequencyKHz = bandwidthHz = 0;
        for (int i = 0; i < 4; ++i) {
          frequencyKHz |= (uint32_t)f[1+i] << (8*i);
          bandwidthHz |= (uint32_t)f[5+i] << (8*i);
        }
        spreading = f[9]; coding = f[10];
        if (!oldFirmware) repeatMode = f[11];
        reply({0});
        break;
      }
      case 12:
        lastPower = f;
        if (f.size() != 2) reply({1, 6});
        else { power = (int8_t)f[1]; reply({0}); }
        break;
      case 38:
        lastOther = f;
        if (f.size() != 5) reply({1, 6});
        else { extraAck = f[4]; reply({0}); }
        break;
      case 61:  // set path hash mode
        if (oldFirmware || f.size() < 3 || f[1] != 0 || f[2] >= 3) reply({1, 6});
        else hashMode = f[2], reply({0});
        break;
      case 32: {  // set channel
        int i = f[1];
        name[i] = std::string((const char *)&f[2], strnlen((const char *)&f[2], 32));
        memcpy(key[i], &f[34], 16);
        if (dropNextOk) dropNextOk = false;
        else reply({0});
        break;
      }
      default:
        reply({0});
    }
  }
  void run() {
    for (int guard = 0; !toRadio.empty() && guard < 2000; guard++) {
      auto f = toRadio.front();
      toRadio.pop_front();
      handle(f);
    }
  }
  int copiesOf(const uint8_t k[16]) {
    int n = 0;
    for (int i = 0; i < SLOTS; i++) n += !name[i].empty() && !memcmp(key[i], k, 16);
    return n;
  }
};

static int64_t T = 1794800000000LL;

static void clockRegression() {
  int64_t phoneNow = T;
  Companion c;
  FakeRadio r;
  r.c = &c;
  c.nowMs = [&] { return phoneNow; };
  c.clockValid = [] { return true; };
  c.write = [&](const std::vector<uint8_t> &f) { r.toRadio.push_back(f); };
  const uint32_t phoneSeconds = (uint32_t)(phoneNow / 1000);
  r.clockSeconds = phoneSeconds - 60;
  c.connected();
  r.run();
  check(c.state == R_READY && r.clockReads == 2 && r.clockWrites == 1 &&
        r.clockSeconds == phoneSeconds && c.clockSampleValid, "startup reads before forward-only sync, then reads back");

  int writes = r.clockWrites;
  r.clockSeconds = phoneSeconds + 30;
  check(c.configure(4, "", 0, 0), "queue manual clock check");
  r.run();
  check(c.configState == CONFIG_CLOCK_AHEAD && r.clockWrites == writes &&
        c.clockRadioSeconds - c.clockPhoneSeconds == 30 && c.configAvailable(), "ahead clock left unchanged");

  r.clockSeconds = phoneSeconds - 1;
  check(c.configure(4, "", 0, 0), "queue near-equal clock check");
  r.run();
  check(c.configState == CONFIG_CLOCK_CURRENT && r.clockWrites == writes, "within two seconds, no write");

  r.clockSeconds = phoneSeconds - 35;
  check(c.configure(4, "", 0, 0), "queue behind clock sync");
  r.run();
  ++writes;
  check(c.configState == CONFIG_VERIFIED && r.clockWrites == writes &&
        c.clockRadioSeconds == phoneSeconds, "behind clock advanced and read back");

  r.clockSeconds = phoneSeconds - 35;
  r.advanceBeforeClockSet = true;
  check(c.configure(4, "", 0, 0), "queue clock sync with simulated RTC advance");
  r.run();
  ++writes;
  check(c.configState == CONFIG_CLOCK_AHEAD && c.configErrorCode == 6 &&
        r.clockWrites == writes && r.clockSeconds == phoneSeconds + 5 &&
        c.configAvailable(), "error 6 triggers one read-back, not a retry");

  // Startup must also skip writing into a radio whose clock is already ahead.
  c.disconnected();
  c.connected();
  r.run();
  check(c.state == R_READY && r.clockWrites == writes &&
        c.clockRadioSeconds - c.clockPhoneSeconds == 5, "reconnect does not set clock backwards");

  r.dropNextClockRead = true;
  check(c.configure(4, "", 0, 0), "queue clock check with missing response");
  r.run();
  phoneNow += 9000;
  c.tick();
  check(c.configState == CONFIG_TIMEOUT && c.configLocked && r.clockWrites == writes &&
        !c.configure(4, "", 0, 0), "clock read timeout is uncertain, requires reconnect and sends no write");
}

static void rfRegression() {
  Companion c;
  FakeRadio r;
  r.c = &c;
  r.repeatMode = 1;
  c.nowMs = [] { return T; };
  c.write = [&](const std::vector<uint8_t> &f) { r.toRadio.push_back(f); };
  c.connected();
  r.run();
  check(c.configAvailable() && c.clientRepeatMode == 1 && c.txPower == 10, "RF capability and current power read");
  // Synthetic wire fixture, no actual RF transmission.
  check(c.configure(11, "", 869525, 250000, 10, 5) && c.configState == CONFIG_PENDING,
        "RF settings use the tracked command queue");
  check(!c.configure(12, "", 8, 0), "no power write while RF parameters pending");
  r.run();
  check(r.lastRf.size() == 12 && r.frequencyKHz == 869525 && r.bandwidthHz == 250000 &&
        r.spreading == 10 && r.coding == 5 && r.repeatMode == 1 && r.power == 10 &&
        c.configState == CONFIG_ACCEPTED && c.sf == 10 && c.cr == 5, "RF acceptance preserves repeat and TX power");
  r.rejectNextRf = true;
  check(c.configure(11, "", 869618, 62500, 8, 8), "manual RF change queued");
  r.run();
  check(c.configState == CONFIG_REJECTED && r.frequencyKHz == 869525 && c.sf == 10,
        "RF rejection does not change last reported settings");
  check(!c.configure(11, "", 1, 62500, 8, 8) && !c.configure(11, "", 869618, 1, 8, 8) &&
        !c.configure(11, "", 869618, 62500, 13, 8) && !c.configure(12, "", 23, 0),
        "invalid numeric bounds never send");
  check(c.configure(12, "", -3, 0), "signed TX power queued");
  r.run();
  check(r.lastPower == std::vector<uint8_t>({12, (uint8_t)(int8_t)-3}) &&
        c.txPower == -3 && c.configState == CONFIG_ACCEPTED, "TX power uses signed wire byte");
  check(c.configure(13, "", 1, 0), "extra acknowledgment queued");
  r.run();
  check(r.lastOther == std::vector<uint8_t>({38, 1, 5, 1, 1}) && c.multiAcks == 1,
        "extra ACK preserves manual add, telemetry and location bytes");
  c.disconnected();
  r.repeatReported = false;
  c.connected();
  r.run();
  check(c.clientRepeatMode == -1 && !c.configure(11, "", 869618, 62500, 8, 8),
        "newer firmware without reported repeat bit cannot change RF parameters");
  c.disconnected();
  r.oldFirmware = true;
  c.connected();
  r.run();
  check(c.configure(11, "", 869618, 62500, 8, 8), "legacy firmware can change RF with no repeat byte");
  r.run();
  check(r.lastRf.size() == 11 && c.configState == CONFIG_ACCEPTED, "legacy RF frame remains compatible");
}

int main() {
  clockRegression();
  rfRegression();
  Companion c;
  FakeRadio r;
  r.c = &c;
  std::vector<std::string> toasts;
  c.nowMs = [] { return T; };
  c.clockValid = [] { return true; };
  c.write = [&](const std::vector<uint8_t> &f) { r.toRadio.push_back(f); };
  c.onResult = [&](bool, const std::string &t) { toasts.push_back(t); };
  // the radio already has Public and "#NWBurbs" (saved by the phone app with capitals)
  r.name[0] = "Public";
  const uint8_t pub[16] = {0x8b, 0x33, 0x87, 0xe9, 0xc5, 0xcd, 0xea, 0x6a, 0xc9, 0xe5, 0xed, 0xba, 0xa1, 0x15, 0xcd, 0x72};
  memcpy(r.key[0], pub, 16);
  uint8_t nw[16];
  hashtagKey("#nwburbs", nw);
  r.name[1] = "#NWBurbs";
  memcpy(r.key[1], nw, 16);

  check(!c.sendAdvert(false) && r.toRadio.empty(), "no self advert while offline");
  c.connected();
  check(!c.sendAdvert(true), "no self advert while syncing");
  r.run();
  check(c.channelsReady() && c.channels.size() == 2, "the channel list is read from the radio");

  toasts.clear();
  check(!c.addHashtagChannel("#nwburbs") && r.copiesOf(nw) == 1, "joining #nwburbs when the radio has #NWBurbs adds no second copy");
  check(!toasts.empty() && toasts.back().find("already") != std::string::npos, "...and says it's already there");

  // a lost OK: the radio saves #test, the panel never hears back
  uint8_t tk[16];
  hashtagKey("#test", tk);
  r.dropNextOk = true;
  check(c.addHashtagChannel("#test"), "joining #test is sent");
  r.run();
  check(c.channelBusy(), "while the reply is outstanding the change counts as pending");
  check(!c.addHashtagChannel("#test") && r.copiesOf(tk) == 1, "a second tap while it's pending adds nothing");
  T += 9000;
  c.tick();  // the radio didn't answer: time out
  r.run();
  check(c.channelByKey(tk) != nullptr, "after a lost OK the read-back shows #test is on the radio");
  check(!c.addHashtagChannel("#test") && r.copiesOf(tk) == 1, "so trying again doesn't make a second #test");

  // a slot that empties behind the panel's back (the phone app removed it): no chat left over
  check(c.conv("c:1") != nullptr, "(the #NWBurbs chat exists before)");
  r.name[1] = "";
  memset(r.key[1], 0, 16);
  c.connected();
  r.run();
  check(c.conv("c:1") == nullptr, "a slot that reads back empty leaves no chat behind");

  // a duplicate made elsewhere (two slots, one key): marked, pointed out once, repeats counted in either chat
  r.name[1] = "#nwburbs";
  memcpy(r.key[1], nw, 16);
  r.name[5] = "#nwburbs";
  memcpy(r.key[5], nw, 16);
  toasts.clear();
  c.connected();
  r.run();
  RChannel *d5 = c.channelByIdx(5);
  check(d5 && d5->dupOf == 1, "a channel in two slots is marked as a duplicate");
  int said = 0;
  for (auto &t : toasts) said += t.find("twice") != std::string::npos;
  check(said == 1, "...and pointed out once");

  // path hash size
  r.hashMode = 1;
  c.connected();
  r.run();
  check(c.pathHashMode == 1, "the radio's path hash size is read (2 bytes)");
  c.setPathHashSize(3);
  r.run();
  check(r.hashMode == 2 && c.pathHashMode == 2, "setting 3 bytes reaches the radio");
  c.setPathHashSize(4);
  r.run();
  check(r.hashMode == 2, "a size the radio doesn't have is not sent");
  r.oldFirmware = true;
  c.connected();
  r.run();
  check(c.pathHashMode == -1, "older radio firmware: the setting is hidden");
  c.setPathHashSize(2);
  r.run();
  check(r.hashMode == 2, "...and nothing is sent to it");

  // Self advert mode and outcome: verify the exact command frame and that
  // only a requested advert is sent, never a retry or duplicate on reconnect.
  check(c.sendAdvert(false) && c.advertState == ADVERT_PENDING && !c.advertFlood,
        "manual direct advert queues");
  check(!c.sendAdvert(true), "second advert blocked while pending");
  r.run();
  check(r.adverts.size() == 1 && r.adverts.back() == std::vector<uint8_t>({7, 0}),
        "direct advert command has mode 0");
  check(c.advertState == ADVERT_ACCEPTED, "radio OK accepts direct advert (not a delivery receipt)");

  check(c.sendAdvert(true) && c.advertState == ADVERT_PENDING && c.advertFlood,
        "manual flood advert queues");
  r.run();
  check(r.adverts.size() == 2 && r.adverts.back() == std::vector<uint8_t>({7, 1}),
        "flood advert command has mode 1");
  check(c.advertState == ADVERT_ACCEPTED, "radio OK accepts flood advert");

  r.rejectNextAdvert = true;
  check(c.sendAdvert(false), "advert may be retried manually after completion");
  r.run();
  check(c.advertState == ADVERT_REJECTED && c.advertErrorCode == 6, "radio error reported");

  r.dropNextAdvertReply = true;
  check(c.sendAdvert(true), "advert waits for radio response");
  r.run();
  r.reply({0x80});  // unsolicited advert push must not complete the in-flight command
  check(c.advertState == ADVERT_PENDING, "unsolicited push cannot accept an advert");
  T += 9000;
  c.tick();
  r.run();
  check(c.advertState == ADVERT_TIMEOUT && r.adverts.size() == 4,
        "timeout shown and no auto-retry");

  r.dropNextAdvertReply = true;
  check(c.sendAdvert(false), "new manual advert after timeout");
  r.run();
  c.disconnected();
  check(c.advertState == ADVERT_DISCONNECTED && !c.sendAdvert(true), "pending advert interrupted by disconnect");
  c.connected();
  r.run();
  check(c.advertState == ADVERT_IDLE && r.adverts.size() == 5, "reconnect does not retry advert");

  printf(fails ? "RADIO TESTS FAILED (%d)\n" : "RADIO TESTS OK\n", fails);
  return fails ? 1 : 0;
}
