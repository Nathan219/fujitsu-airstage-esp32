# Fujitsu AirStage ESP32 controller

Local ESPHome / Home Assistant control, plus native Matter on the same firmware, for Fujitsu **AIRSTAGE** heat pumps such as the **ASUH09KPAS**.
It plugs into the indoor unit's **Wi-Fi adapter port**: the 4-pin USB-A-shaped socket meant for Fujitsu's UTY-TFSXH4 dongle.
It needs no cloud and no Fujitsu dongle.

```
 Wi-Fi port pin1 +12V ──► PTC + TVS + diode ──► R-78E 12→5 V ──► XIAO ESP32-C6 ──Wi-Fi──► Home Assistant (ESPHome API)
                                                                                  └──────► Apple / Google / SmartThings / HA (Matter)
            pin2/pin3 data (5 V, 9600 8N1 inverted) ◄──► BSS138 level shifters ◄──► GPIO17/GPIO19
```

| Folder | What |
|---|---|
| `hardware/` | atopile PCB project. `ato build` → `layouts/default/default.kicad_pcb` + BOM |
| `firmware/` | ESPHome config using `martinhladil/esphome_fujitsu_ac`, plus `components/matter_climate` (native Matter) |
| `sim/run_sims.py` | SPICE checks of the level shifters and 12 V input, using KiCad's bundled ngspice (`python3 sim/run_sims.py`; plots in `sim/out/`) |
| `docs/breadboard.md` | Easiest test build: off-the-shelf modules on a breadboard, USB-A extension cable to the unit |
| `docs/protoboard.md` | Port pinout, perfboard build, wiring list, bring-up steps |
| `docs/matter.md` | Matter: pairing, what maps to what, test-certificate caveats per ecosystem |
| `tools/` | Generates the atopile parts from KiCad's own libraries |
| `archive/three-wire-bus/` | First design, for units with the Red/White/Black 3-wire remote bus |

## Compatibility

ASUH09KPAS (and ASUH07/12/18KPAS) are listed as **tested** on the Benas09/FujitsuAC compatibility list, which covers the same protocol.
**The port is not USB.** Check its voltages with a meter first (`docs/protoboard.md`).

## Firmware

```bash
cd firmware && cp secrets.yaml.example secrets.yaml   # fill it in
esphome run fujitsu-airstage.yaml                     # USB-C first time (unplugged from the unit!), OTA after
```

The firmware runs ESPHome and Matter side by side on one Wi-Fi connection. Matter comes from the local `matter_climate` component, which builds Espressif's `esp_matter` SDK into ESPHome and exposes the heat pump as a Matter thermostat with fan control. The first build downloads that SDK and takes several minutes. To pair, use the code from the **Matter Pairing Code** sensor or the log; details are in [docs/matter.md](docs/matter.md). Delete the `matter_climate:` block for plain ESPHome.

Verified: `esphome config` and `esphome compile` both succeed for the XIAO ESP32-C6 (ESPHome 2026.11.1, esp_matter 1.6.1). The app uses 1.61 MB of the 1.79 MB OTA slot, so OTA updates still fit.
Not yet tested on a real unit or a real Matter controller, and the `fujitsu_ac` component's author has only tested it on a classic ESP32.

## PCB (atopile → KiCad): v0.4 dongle

The board is a dongle that slides into the official UTY-TFSXH4's slot and plugs onto the unit's USB-A-style plug, the same way the official one does.

- **Fit:** the slot measures 46 mm long to the bottom of the thumb arc, about 53 mm at its top, 34 mm wide and 8.7 mm deep.
- **Size:** 54.4 × 30 mm board, about 55 mm end to end with the USB-A socket's lip. The outer 5 mm is a bare pull strip that sits across the thumb arc as a grip.
- **XIAO orientation:** the XIAO sits sideways with its USB-C flush with the board's long edge. Installed, the slot wall covers the port, so nobody can plug a computer in while it's connected to the heat pump (the grounds aren't isolated). Pulled out, any USB-C cable fits for flashing and recovery. The built-in ceramic antenna ends up mid-board, so for the best Wi-Fi plug an external antenna into the XIAO's U.FL socket and run its lead out of the pull end; a fitted U.FL plug stays below the USB-C height, so it clears the slot. Switching to the external antenna is a firmware setting.
- **Bench power:** two bare pads marked "12V GND" in the corner by the fuse. Feed 12 V there for testing instead of through a cut USB cable; it goes through the fuse, TVS and reverse-polarity diode like the port does. Don't use them while the dongle is plugged into the unit.
- **Holes:** four M2 holes, 50.1 × 25.8 mm apart, for a two-part case. The two on the pull strip also take a string to pull the dongle straight out, with "GO VEGAN" between them on top. The bottom reads "Be kind to all kinds" and "unplug before USB-C" under the port.
- **Pull tab:** two Ø2.2 mm holes at the outer corners, marked "PULL". Tie a strap across them to pull the dongle straight out.
- **Board:** order it **0.8 mm thick**. All parts are on top. The bottom is flat except for the socket's four pins and two shell pegs, which you **trim** to 0.5 mm or less after assembly (see below).
- **USB-A socket:** **Würth 61400416021** (WR-COM USB 2.0 Type A, horizontal, through-hole). Its body stands 6.9 ± 0.2 mm above the board, and the flared lip at its mouth rises about 0.7 mm higher (scaled from the drawing; not dimensioned), so about 7.6 mm. Its four signal pins reach 2.84 ± 0.30 mm and its two soldered shell pegs 3.3 ± 0.25 mm below the seating plane, which carry the pull-out force. Untrimmed, the pegs stick out about 2.5 mm under the 0.8 mm board and the dongle is about **10.2 mm** thick, so it won't enter the 8.7 mm slot. With all four pins and both pegs trimmed to 0.5 mm or less below the board, it is about **8.2 mm** at the legs (6.9 + 0.8 + 0.5) and about **8.4 mm** at the lip (7.6 + 0.8), which leaves 0.3 mm at the entrance. Its opening sits roughly 4.8 mm above the board's bottom face (not dimensioned on the drawing), against about 4.35 mm for a plug centred in the slot. The socket opening's play absorbs most of that; see the measurement under "Before ordering".
- **XIAO ESP32-C6:** soldered flat by its castellated pads, with USB-C out of the far end. There's no copper under its antenna end and no vias under the module. A 22 µF capacitor sits right at its 5V pin.
- **5 V supply:** AP63205 buck (12 V → 5 V) with a 4 × 4 × 1.8 mm inductor.
- **v0.4 changes:** the input fuse is now the 24 V-rated MF-NSMF050/24X (the plain MF-NSMF050 is only rated 13.2 V, below the port's 13.5 V); transmit moved from D6/GPIO16 to D8/GPIO19, so the ESP32-C6's boot messages no longer go out to the heat pump; the buck's input capacitor sits directly across its VIN and GND pins; and a 5 V capacitor was added at the XIAO.
- **I²C sensor:** bare pads, no header.
- **Parts list:** see [hardware/BOM.md](hardware/BOM.md), with DigiKey links.

```bash
tools/layout_all.sh      # atopile netlist -> place -> route -> silkscreen -> KiCad DRC
tools/export_fab.sh      # Gerbers + drills (zip), positions.csv, bom.csv, renders -> hardware/fab/
```

- `tools/layout_place.py`: board outline, thickness and part positions (`PLACEMENT`).
- `tools/layout_route.py`: a small A* router, GND pours and stitching vias, the antenna keepout and the no-via area under the XIAO.
- `tools/layout_silk.py`: reference labels and board text.

KiCad 10 can open the project `hardware/layouts/default/default.kicad_pro` (board only; `main.ato` is the schematic source) for hand edits, but atopile 0.15 can't read the file back afterwards. If you change `main.ato`, re-run `tools/layout_all.sh` and carry any hand edits over into the scripts.

**Before ordering:**
1. For JLCPCB assembly only (PCBWay uses the manufacturer part numbers, so it doesn't need this): fill in the LCSC numbers marked `TBD-…` in `tools/make_parts.py` and re-run it. Hand-built boards just need [BOM.md](hardware/BOM.md).
2. **Plug position (measured on the ASUH09KPAS):** the slot is 8.7 mm at its entrance (a rib narrows it) and wider down at the plug. There, a 1.7 mm ruler fits in the gap on one side of the plug (gap A) and a 4 mm caliper beam fits on the other (gap B, the side the plug's contact block faces). The dongle goes in **with its board toward gap B and its parts facing gap A**. The design needs gap A ≥ about 1.1 mm for the socket body and about 1.8 mm at its lip (0.7 mm higher), and gap B ≥ about 2.9 mm (2.4 mm for the socket floor and board, plus up to 0.5 mm of trimmed pins, pegs and solder). Gap B has 1.1 mm of margin; **gap A at the lip has none (1.8 mm needed, 1.7 mm measured) if the lip sits beside the plug**, so check that before ordering. The thickest part (lip + 0.8 mm board, about 8.4 mm) passes the 8.7 mm entrance with 0.3 mm to spare; at the trimmed legs it's about 8.2 mm. **Untrimmed (about 10.2 mm) it does not fit.** Order the board 0.8 mm thick.
3. Print `hardware/fab/assembly-top.pdf` at 100 % and lay the socket on it to check the pin and peg holes.

**Ordering from PCBWay with the SMD parts fitted:** PCBWay places the 22 SMD parts and the Würth USB-A socket (one through-hole part; rated 30 V, so it's fine on the 13.5 V port). You hand-solder only the XIAO ESP32-C6; the I²C pads and the 12 V bench pads stay unfitted. `tools/export_fab.sh` writes everything into `hardware/fab/`:

| File | Upload as |
|---|---|
| `fujitsu-airstage-esp32-gerbers.zip` | Gerber files |
| `pcbway/pcbway-bom.csv` | BOM (14 lines, with manufacturer part numbers) |
| `pcbway/pcbway-centroid.csv` | Centroid / pick-and-place file (mm, from the board's lower-left corner, top side only; includes the socket) |

1. Go to PCBWay → **PCB Assembly** → **Quote & Order**. Choose **Turnkey** (PCBWay buys the parts), **single pieces**, **top side**, quantity **5**. Set "accept alternatives" to **Yes** for the passives if you want it cheaper.
2. Board options: 2 layers, **54.4 × 30 mm**, **0.8 mm** thick, any solder mask colour, HASL or ENIG.
3. When the boards arrive, **trim the socket's four pins and two shell pegs** with flush cutters (flat face against the board), leaving at most 0.5 mm below the board. Check the dongle measures about 8.2 mm or less across the legs and about 8.4 mm or less across the lip before trying the slot.
4. Upload the three files. PCBWay's engineers review the files and confirm part orientation and the parts price before you pay. Check that the diodes' bands match the silkscreen if they ask.
5. **Approximate cost for 5 boards** (PCBWay quick quote, December 2026): assembly $29 (the same price up to 20 boards), bare boards about $5–15, parts roughly $15–30 once their minimum quantities and spares are included, DHL shipping about $29 (offset by a discount at the time of quoting). Expect about **$60–100** in total; the exact figure comes after their review.

The earlier 62 × 30 mm v0.1 board (socketed XIAO, RECOM module) is in `archive/rev-a-62x30/` with its Gerbers. It works on a cable but doesn't fit the slot.

Any fab takes the Gerber zip (PCBWay, JLCPCB, …): 2 layers, 0.8 mm. The mid-mount GCT USB1015 version (notch in the board edge) is still in `tools/make_parts.py` (`usb1015_footprint`) and `layout_place.py` (`NOTCH`) if you ever want it; GCT is discontinuing that part.

## No-build alternatives

- Fujitsu's own **UTY-TFSXH4** dongle plus the local [ha_airstage](https://github.com/danielkaldheim/ha_airstage) integration.
- [Benas09/FujitsuAC](https://github.com/Benas09/FujitsuAC): the original Arduino/MQTT project for this port, with a compatibility list and its own DIY dongle.

## Credits

Protocol reverse-engineered by [Benas09/FujitsuAC](https://github.com/Benas09/FujitsuAC).
ESPHome port by [martinhladil/esphome_fujitsu_ac](https://github.com/martinhladil/esphome_fujitsu_ac).
Discussion: [FujitsuAC thread](https://community.home-assistant.io/t/fujitsuac-integration/914288).

## License

MIT — see [LICENSE](LICENSE).
