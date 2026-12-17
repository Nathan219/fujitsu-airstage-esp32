# Protoboard build

The same circuit as the PCB (`hardware/main.ato`), using through-hole parts and modules you can solder on perfboard.
Build this first. Order the PCB once the prototype is talking to the unit.

## The port you're plugging into

AIRSTAGE H wall units like the **ASUH09KPAS** have a 4-pin **USB-A-shaped Wi-Fi adapter port**. It's where Fujitsu's UTY-TFSXH4 dongle goes.
On the ASUH09KPAS it's a **male USB-A plug** held in a white dongle cradle behind the right-hand front cover, above the wiring terminals. Fujitsu's UTY-TFSXH4 dongle (female USB-A on its end) slides onto it. That slot is only 46 × 34 × 8.7 mm, so a protoboard build won't fit inside it: plug it in with a short USB-A extension cable and tuck it beside the cradle, or build the v0.3 PCB, which does fit. **Leave the 1/2/3 terminal block below it alone**: that's the indoor-outdoor link, at mains voltage.

**It is not USB.** Never plug it into a computer, phone charger or anything USB.

| USB-A pin | Signal | Measured (community, ASUHxxKPAS) |
|---|---|---|
| 1 (VBUS position) | +12 V supply | ~13.5 V |
| 2 (D−) | data, unit → ESP | idles ~0 V |
| 3 (D+) | data, ESP → unit | idles ~5 V |
| 4 (GND) | ground, **not earth-referenced** | — |

Link settings: 9600 baud, 8N1, both lines inverted (handled in firmware), 5 V logic.

The pinout comes from the Benas09/FujitsuAC and esphome_fujitsu_ac projects and from one user's meter readings.
**Check it with a multimeter on your own unit before you connect anything** (power on, probes on the plug's contacts):
pins 1 to 4 should read about 13.5 V, pins 3 to 4 about 5 V, and pins 2 to 4 about 0 V.

## Parts

| Ref | Part | Notes |
|---|---|---|
| U1 | **Seeed XIAO ESP32-C6** + 2× 1×7 female headers | XIAO ESP32-C3 also fits (change pins in the YAML) |
| J1 | **USB-A female receptacle**: through-hole, or the socket end of a cut USB-A extension cable | Mates with the unit's male plug, like the official dongle does. With a cut cable: red = 12 V, white = pin 2, green = pin 3, black = GND. **Check the colours with a meter**; cheap cables vary |
| PS1 | **RECOM R-78E5.0-0.5** | 12 V → 5 V switching regulator in a 3-pin SIP. A CN3903 or MP1584 buck module set to **5.0 V** also works. Don't exceed 5 V: that rail also drives the unit's data lines |
| LS | **BSS138 4-channel level shifter module** (Pololu 2595, SparkFun BOB-12009, or a generic "I2C level converter") | Uses 2 of the 4 channels. HV = 5 V, LV = 3V3. These modules already include the 10 k pull-ups |
| D1 | 1N5819 | Reverse-polarity protection on +12 V |
| D2 | 1N5819 | 5 V → XIAO, blocks USB back-feed |
| D3 | P6KE18A (optional, recommended) | TVS diode across +12 V. Band (cathode) goes to the rail |
| F1 | 500 mA resettable PTC fuse (e.g. RXEF050) | Protects the unit's 12 V supply |
| C1, C2 | 10 µF 25 V | +12 V bulk, 5 V output |
| C3 | 100 nF ceramic | +12 V, next to the regulator |
| R1 | 1 kΩ | LED resistor |
| LED1 | 3 mm green LED | Status |
| J3 (optional) | 1×4 header + 2× 4.7 kΩ pull-ups | I2C room sensor: 3V3, GND, SDA, SCL |

The refs here are for the protoboard. The PCB's auto-assigned designators differ.

## Wiring by net

Wire every pin listed on a line to the others on that line.

```
V12_IN : J1 pin 1 (red, +12 V) — F1 in
V12_F  : F1 out — D1 anode — D3 cathode (band)
V12    : D1 cathode — PS1 pin 1 (IN) — C1+ — C3
GND    : J1 pin 4 (black) — D3 anode — PS1 pin 2 — C1− — C2− — C3 — LS GND (both sides)
         — XIAO GND — LED1 cathode
V5     : PS1 pin 3 (OUT) — C2+ — D2 anode — LS HV
V5_XIAO: D2 cathode — XIAO 5V
V3V3   : XIAO 3V3 — LS LV
AC_TX  : J1 pin 2 (white, unit → ESP) — LS HV1
ESP_RX : LS LV1 — XIAO D7 (GPIO17)
AC_RX  : J1 pin 3 (green, ESP → unit) — LS HV2
ESP_TX : LS LV2 — XIAO D8 (GPIO19)
LED    : XIAO D10 — R1 — LED1 anode
```

XIAO pins, viewed from the top with USB-C facing up: the left column runs D0…D6 from top to bottom.
The right column runs 5V, GND, 3V3, D10, D9, D8, D7 from top to bottom.

## Suggested layout (about 40 × 60 mm perfboard)

```
 ┌───────────────────────────────────┐
 │ [J1 USB-A] F1 D1 D3   PS1 C2 D2   │   ← 12 V side along one edge
 │            C1 C3                  │
 │   [ LS level-shifter module ]     │
 │   ┌──────── XIAO ────────┐  R1 LED│
 │   │ (USB-C to the edge)  │        │
 │   └──────────────────────┘        │
 └───────────────────────────────────┘
```

Keep the antenna end of the XIAO (the end away from USB-C) clear of copper and wires.

## Bring-up, in this order

1. **Flash first, unplugged from the heat pump:** connect the XIAO by itself over USB-C and run `esphome run firmware/fujitsu-airstage.yaml`.
   Do OTA updates after that. **Never have USB-C connected to a computer while the board is plugged into the unit**: the unit's ground isn't earth-referenced.
2. **Bench power test, no XIAO:** feed 12 V from a bench supply or 12 V adapter into J1 pin 1 (+) and pin 4 (−).
   Check for about 5.0 V at PS1's output and about 4.7 V at XIAO 5V. Reverse the polarity briefly: you should read 0 V and nothing should get warm.
3. **Add the XIAO, still on the bench:** it should join Wi-Fi and show up in Home Assistant.
   Current at 12 V should average about 30–80 mA. The fujitsu_ac logs will show it waiting for the unit. That's expected.
4. **Install:** breaker **off**, then plug J1 onto the unit's Wi-Fi adapter plug. Breaker on.
   The logs should show the handshake (Init1, Init2), then register updates. The climate entity becomes live.
5. **If the handshake never completes:** check the meter readings from the port section again, check that pins 2 and 3 aren't swapped, and confirm `inverted: true` is set on both UART pins.
