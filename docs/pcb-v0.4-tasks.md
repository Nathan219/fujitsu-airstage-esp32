# PCB v0.4 task list

From a read-only design review of the v0.3 dongle on 2026-12-16.

**Status (2026-12-17): A to F are done in v0.4.** Rule check: 0 errors, 0 unconnected; no vias in or touching
pads; no vias inside `XIAO_BODY`; no track in the antenna area; nothing on B.Cu under U2; `esphome config` passes.
Fuse is MF-NSMF050/24X-2 (checked against the Bourns datasheet); socket dimensions checked against the Würth drawing.
On the XIAO ESP32-C3, D8 is GPIO8, a strapping pin; the 10k pull-up on ESP_TX holds it high at boot, which is its
normal state, so the C3 option stays. Still open: the items under "For the owner", and a person checking the copper.
After the review the owner tried the Würth 629104151021 (SMT pins, shell stakes), then switched back to the
61400416021. Its flared lip rises about 0.7 mm above the 6.9 mm body (scaled from the drawing), so the dongle
is about 8.4 mm at the lip (0.3 mm spare at the 8.7 mm entrance), about 8.2 mm at the legs with the four pins
and two shell pegs trimmed to 0.5 mm or less, and about 10.2 mm untrimmed. The owner trims; there's no PCBWay
trim note. The lip also adds 0.7 mm in gap A: about 1.8 mm needed against 1.7 mm measured, if it sits beside
the plug. Check that on the unit.

## Rules for whoever does this

- Do A and B first, then C to F one at a time.
- `hardware/main.ato` and the scripts in `tools/` are the source. Don't hand-edit `default.kicad_pcb`:
  `tools/layout_all.sh` deletes and rebuilds `hardware/layouts/` and `hardware/build/`.
- After each of B to F, run `tools/layout_all.sh`. Expect 0 errors and 0 unconnected. v0.3 gives 25
  `lib_footprint_issues` warnings, which are harmless.
- Run `tools/export_fab.sh` once at the end. It deletes and rebuilds `hardware/fab/`.
- Don't guess part numbers or datasheet values. If you can't verify one, stop and say so.
- Coordinates are mm from the board's top-left corner, as in `PLACEMENT` in `tools/layout_place.py`.
- Don't order anything.

## Must fix before ordering

### A. Socket legs make the dongle too thick
The Würth 61400416021 drawing gives 6.9 ± 0.2 mm above the board, signal pins 2.84 ± 0.30 mm below the
seating plane and shell pegs 3.3 ± 0.25 mm below it. Through a 0.8 mm board the pegs stick out about 2.5 mm,
so the untrimmed dongle is about 10.2 mm thick. The slot entrance is 8.7 mm. Trimmed flush with about 0.5 mm
of solder it is about 8.2 mm.

The owner measured gap B (board side of the plug) on the real unit: a 4 mm caliper beam fits, but barely, so
treat 4.0 mm as the whole gap. The README puts the plug-to-board-bottom distance at about 2.4 mm:

| Legs below the board | Needed in gap B (have 4.0) | Total thickness (entrance 8.7) |
|---|---|---|
| Untrimmed, about 2.5 mm | about 4.9 mm: doesn't fit | about 10.2 mm: doesn't fit |
| Trimmed, 0.5 mm max | about 2.9 mm: fits, 1.1 mm spare | about 8.2 mm at the legs; about 8.4 mm at the lip: fits, 0.3 mm spare |

The entrance is the tighter limit.

- README: correct the 7.7 mm and 7.9 mm thickness figures, "the bottom is flat", and the gap B requirement
  (2.4 mm counts only the board).
- README, PCBWay section: add the assembly note "Trim USB-A socket pins and pegs flush after soldering,
  max 0.5 mm below the board."

**Done when:** every stated thickness includes the legs and solder, and the trim note is in the ordering steps.

### B. Input fuse is rated below the supply voltage
Bourns MF-NSMF050 is rated 13.2 V max; the port is noted as about 13.5 V. MF-NSMF050/24X is rated 24 V, with the
same 0.5 A hold, 1.0 A trip and 1206 size.

- Look up the full order code, including any packaging suffix.
- Change it in `tools/make_parts.py` and re-run that script, then update `hardware/BOM.md`. Check
  `tools/export_pcbway.py` for a hard-coded part number or description.

**Done when:** `hardware/fab/pcbway/pcbway-bom.csv` lists the 24 V part after the final export.

## Improvements

### C. Buck regulator input capacitor
The AP63205 datasheet (Figure 25) puts the input capacitor directly across VIN (pin 3) and GND (pin 4).
On v0.3, `c_12v_hf` (C2) is off to one side, and there is no ground via near pin 4 or C1's ground pad.

- In `tools/layout_place.py`, move `c_12v_hf` to about `(28.0, 6.4, 0, "F")`: pad 1 (V12) left under pin 3,
  pad 2 (GND) right under pin 4.
- In `tools/layout_route.py`, add ground vias by U2 pin 4 and by C1's ground pad (about 24.2, 1.45).
- If it's easy, stop the V5 track on B.Cu (y = 3.0, x = 25.8 to 33.8) cutting the ground under the chip.

**Done when:** there are no errors and C2 sits directly across pins 3 and 4. A clean rule check doesn't prove the
layout is good, so have a person or a stronger model look at the copper.

### D. Move the transmit pin off GPIO16
GPIO16 is UART0 TX, so the ESP32-C6 prints boot messages to the heat pump at each reset (probably harmless).
Its track also loops around the antenna end.

- `main.ato`: connect `ESP_TX` to `mcu.D8` instead of `mcu.D6_TX`, and fix the header comment.
- `firmware/fujitsu-airstage.yaml`: `tx_pin: GPIO19`, and fix the comment.
- Update the pin references in `README.md`, `docs/protoboard.md` and `docs/breadboard.md`.
- **Owner to decide:** on a XIAO ESP32-C3, D8 is GPIO8, a boot-configuration pin. Recheck or drop the C3 option
  in the YAML and docs.

**Done when:** no track passes the antenna end, `esphome config` passes, and no old pin references remain.

### E. Capacitor at the XIAO's 5 V pin
The regulator's output capacitors are about 50 mm of track from the XIAO.

- Add a 10-22 uF, 25 V 0805 capacitor from `V5_XIAO` to GND, reusing a part already in the BOM.
- Place it beside the XIAO's 5 V pad (about 31.8, 25.9).

**Done when:** it is placed, routed, and in `hardware/BOM.md` and the PCBWay BOM.

### F. Ground vias under the XIAO
The README says there are no vias under the module, but v0.3 has 18 ground vias there. The stitching code in
`tools/layout_route.py` keeps clear of `ANTENNA` but not `XIAO_BODY`.

- Keep stitching vias out of `XIAO_BODY` as well.

**Done when:** there are no vias inside `XIAO_BODY` (31.1, 7.8 to 48.9, 30.0).

## For the owner

- **Test on the real heat pump first**, using the breadboard build. The firmware hasn't been tested on a real unit.
- **Wi-Fi:** the antenna sits mid-board, surrounded by ground copper. Plan on an external antenna, which needs
  GPIO14 high. The YAML currently sets it low.

## Sources

- Socket: https://www.we-online.com/components/products/datasheet/61400416021.pdf
- Fuse: https://www.bourns.com/docs/product-datasheets/mfnsmf.pdf
- Regulator: https://www.diodes.com/assets/Datasheets/AP63200-AP63201-AP63203-AP63205.pdf
- XIAO pins and antenna switch: https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/
- ESP32-C6 boot messages: https://docs.espressif.com/projects/esptool/en/latest/esp32c6/advanced-topics/boot-mode-selection.html
