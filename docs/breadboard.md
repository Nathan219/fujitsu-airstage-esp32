# Breadboard test build

This is the PCB circuit (`hardware/main.ato`) built from off-the-shelf modules on a solderless breadboard. You don't need to cut a cable or solder SMD parts: the only soldering is the header pins that come with the modules.
Use it to prove the firmware and the link to the unit before you order the PCB.

```
 heat pump's male                USB-A extension cable                USB-A female
 Wi-Fi plug  ◄── female end ═══════════════════════════ male end ──►  breakout on
 (in the cradle)                  (1–2 m, 4-wire)                     the breadboard
```

The extension cable's female end slides onto the unit's plug, like the official dongle. Its male end goes into a USB-A **female breakout board** on the breadboard. The breakout labels its pins VBUS, D−, D+ and GND, so you don't have to work out wire colours.

**It is not USB.** The cable carries 12 V and serial data. Label it, and never plug that male end into a computer or charger. Read the port section of [protoboard.md](protoboard.md) and check the voltages with a meter before you connect anything.

## Shopping list

The links are DigiKey searches. Adafruit, SparkFun, Pololu and Amazon sell the same modules. All parts are through-hole or modules with 0.1" pins.

| Ref | Qty | Part | Example | Why |
|---|---|---|---|---|
| — | 1 | Solderless breadboard, 830 points, plus jumper wires | any | |
| — | 1 | **USB-A male-to-female extension cable**, 1–2 m | any **data** cable | Must have all 4 wires. Charge-only cables leave out D− and D+ |
| J1 | 1 | **USB-A female breakout board**, 4 pins at 0.1" | [SparkFun BOB-12700](https://www.digikey.com/en/products/result?keywords=BOB-12700) | Where the cable plugs in |
| U1 | 1 | **Seeed XIAO ESP32-C6** with its pin headers soldered on | [XIAO ESP32C6](https://www.digikey.com/en/products/result?keywords=XIAO+ESP32C6) | Same MCU as the PCB |
| PS1 | 1 | **5 V step-down module**, fixed output, ≥ 18 V input | [Pololu D24V5F5](https://www.digikey.com/en/products/result?keywords=D24V5F5) | Stands in for the AP63205. Fixed 5 V, so there's no trim pot to set wrong |
| LS | 1 | **BSS138 4-channel level shifter module** | [Adafruit 757](https://www.digikey.com/en/products/result?keywords=adafruit+757) or SparkFun BOB-12009 | Same as the PCB's Q/R pairs. 10 k pull-ups are already on the module |
| F1 | 1 | 500 mA resettable PTC fuse, radial | [RXEF050](https://www.digikey.com/en/products/result?keywords=RXEF050) | Protects the unit's 12 V supply |
| D1, D2 | 2 | 1N5819 Schottky diode | [1N5819](https://www.digikey.com/en/products/result?keywords=1N5819) | D1: reverse polarity. D2: blocks USB-C back-feed |
| C1 | 1 | 10 µF 25 V or higher electrolytic | any | 12 V bulk |
| R1 | 1 | 1 kΩ resistor | any | LED |
| LED1 | 1 | 3 mm or 5 mm LED | any | Status |
| — | 1 | **For bench testing:** 12 V DC adapter plus a DC barrel-jack breadboard adapter, or a bench supply | any | Lets you test it before it goes near the heat pump |

Expect about $35–45 for everything, or less if you already have a breadboard and diodes. The TVS diode from the PCB is left out: it's a surge part, and this rig is for supervised testing.

If you'd rather cut the cable than buy the breakout, see the J1 note in [protoboard.md](protoboard.md) for wire colours. Check them with a meter.

## Wiring

Wire everything on one line together. The breadboard's power rails are a good home for **12V** (top rail) and **GND** (both rails, joined at one end).

| Net | Connects |
|---|---|
| V12_IN | J1 **VBUS** — F1 leg 1 |
| V12_F | F1 leg 2 — D1 anode |
| V12 (top + rail) | D1 cathode (band) — PS1 **VIN** — C1 + (long leg) |
| GND (− rails) | J1 **GND** — PS1 **GND** — C1 − — LS **GND** (both sides, if it has two) — XIAO **GND** — LED1 cathode (short leg) |
| V5 | PS1 **VOUT** — D2 anode — LS **HV** |
| V5_XIAO | D2 cathode (band) — XIAO **5V** |
| V3V3 | XIAO **3V3** — LS **LV** |
| AC_TX (unit → ESP) | J1 **D−** — LS **HV1** |
| ESP_RX | LS **LV1** — XIAO **D7** (GPIO17) |
| AC_RX (ESP → unit) | J1 **D+** — LS **HV2** |
| ESP_TX | LS **LV2** — XIAO **D8** (GPIO19) |
| LED | XIAO **D10** (GPIO18) — R1 — LED1 anode (long leg) |

The pins are the same as the PCB's, so `firmware/fujitsu-airstage.yaml` works unchanged. The Pololu module's **EN** pin can stay unconnected: it has a pull-up and is on by default. Label names on the modules vary a little (VBUS may say VCC or 5V, HV1 may say B1, LV1 may say A1).

XIAO pins, viewed from the top with USB-C facing up: the left column runs D0…D6 from top to bottom; the right column runs 5V, GND, 3V3, D10, D9, D8, D7.

## Option: SN74AHCT125N instead of the level shifter module

A 74AHCT125 runs on 5 V and accepts 3.3 V as a valid high input, so it's ideal for the **ESP → unit** direction. It can't do **unit → ESP**: its output would put 5 V on the XIAO's GPIO, and the ESP32-C6 isn't 5 V tolerant. Use a resistor divider for that direction.

| Net | Connects |
|---|---|
| V5 | PS1 **VOUT** — D2 anode — '125 **pin 14** (VCC) |
| GND | '125 **pin 7** — pins **1** (1OE) — **9, 12** (unused 3A, 4A) — **5** (unused 2A) |
| (unused gates off) | '125 pins **4, 10, 13** (2OE, 3OE, 4OE) — V5 |
| ESP_TX | XIAO **D8** (GPIO19) — '125 **pin 2** (1A) — 10 kΩ to GND |
| AC_RX (ESP → unit) | '125 **pin 3** (1Y) — J1 **D+** |
| AC_TX (unit → ESP) | J1 **D−** — 10 kΩ — **ESP_RX** |
| ESP_RX | XIAO **D7** (GPIO17) — 20 kΩ to GND (or two 10 kΩ in series) |

- **Bypass capacitor:** put 100 nF across pins 14 and 7, right at the chip.
- **The 10 kΩ pull-down on pin 2:** holds the line at its idle level (low, because the link is inverted) while the XIAO boots, so the unit doesn't see junk.
- **The divider:** turns the unit's 5 V into about 3.3 V at GPIO17. At 9600 baud the 10k/20k values are fast enough, and they only load the unit's output by about 0.2 mA.
- **Rest of the wiring:** leave out the LS, HV and LV lines and wire everything else as in the table above. The buffer doesn't invert, so the YAML stays as it is.

## Suggested layout

```
        a b c d e   f g h i j
  +12V ─────────────────────────────────────  (top rail: V12 after D1)
  GND  ─────────────────────────────────────
   1   [J1 breakout]                   cable plugs in here, off the board edge
   5    F1 ──── D1 ──► +12V rail
   8   [PS1 5 V module]  VIN GND VOUT
  12    C1 across +12V / GND, close to PS1
  15   [LS level shifter]  HV side left, LV side right
  22    D2 ──► XIAO 5V
  24   [ XIAO straddling the centre gap, USB-C toward row 24 ]
  32    R1 ── LED1
  GND  ─────────────────────────────────────  (bottom rail, joined to top GND)
```

Keep the XIAO's antenna end (away from USB-C) clear of wires, and keep the 12 V wiring on one end of the board, away from the XIAO's 3V3 pins.

## Bring-up

1. **Flash the XIAO on its own**, not in the breadboard: `esphome run firmware/fujitsu-airstage.yaml` over USB-C. Do OTA updates after that.
2. **Power check with no XIAO or level shifter fitted:** feed 12 V from the adapter or bench supply into J1's header pins: + to VBUS, − to GND. You should read about 12 V after D1, **5.0 V** at PS1 VOUT and about 4.7 V after D2. Briefly swap the polarity: you should read 0 V, and nothing should get warm.
3. **Fit the level shifter and XIAO, still on the bench supply.** The LED should come on, the board should join Wi-Fi and appear in Home Assistant. The logs will show `fujitsu_ac` waiting for the unit, which is expected. Current at 12 V should average about 30–80 mA.
4. **Connect to the heat pump:** breaker **off**. Plug the extension cable's female end onto the unit's Wi-Fi plug and its male end into J1. Remove the bench supply. Breaker on.
   The logs should show the handshake (Init1, Init2), then register updates, and the climate entity becomes live.
5. **If the handshake never completes:** swap the D− and D+ jumpers at J1 (some breakouts label them the other way round), re-check the voltages from the port section in [protoboard.md](protoboard.md), and make sure `inverted: true` is set on both UART pins in the YAML.

**Never plug the XIAO's USB-C into a computer while the rig is connected to the heat pump.** The unit's ground isn't earth-referenced. Use OTA and the Home Assistant logs instead. Don't leave the breadboard running unattended inside the unit's cover: it's a test rig, not an install.

## What it does and doesn't test

| Tested | Not tested |
|---|---|
| The serial link: level shifting, inversion, pinout, firmware, Home Assistant and Matter | The AP63205 buck and its layout (the Pololu module stands in) |
| The 12 V input, PTC fuse and reverse-polarity diode | The TVS diode |
| The 5 V back-feed diode on the XIAO's 5V pin | Whether the PCB fits the slot |
