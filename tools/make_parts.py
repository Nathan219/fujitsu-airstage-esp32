"""Generate atopile atomic parts (hardware/parts/*) from KiCad's stock libraries.

atopile 0.15's part server needs a sign-in, so every part here is built locally:
footprint + symbol come from the installed KiCad, the XIAO footprint/symbol are
written by hand below. Re-run after editing PARTS:

    python3 tools/make_parts.py

LCSC numbers marked "TBD-..." are not known/verified: fill them in before
ordering assembly from JLCPCB. Verify every LCSC number anyway.
"""
import pathlib, re, shutil, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import kicad_extract as kx

ROOT = pathlib.Path(__file__).resolve().parent.parent / "hardware" / "parts"
FP = pathlib.Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")

# name, prefix, mfr, mpn, lcsc, footprint (lib/fp or None=custom), symbol (lib, sym)
PARTS = [
    ("USB_A_Receptacle", "J", "Wurth Elektronik", "61400416021", "n/a",
     "custom:wurth61400416021", ("Connector", "USB_A")),
    ("BSS138_SOT23", "Q", "onsemi", "BSS138", "TBD-BSS138",
     "Package_TO_SOT_SMD/SOT-23", ("Transistor_FET", "BSS138")),
    ("AP63205WU", "U", "Diodes Inc", "AP63205WU-7", "TBD-AP63205WU-7",
     "Package_TO_SOT_SMD/TSOT-23-6", ("Regulator_Switching", "AP63205WU")),
    ("L_6u8_4018", "L", "Bourns", "SRN4018-6R8M", "TBD-SRN4018-6R8M",
     "Inductor_SMD/L_Bourns-SRN4018", ("Device", "L")),
    ("C_22u_25V_0805", "C", "Samsung", "CL21A226MAQNNNE", "C45783",
     "Capacitor_SMD/C_0805_2012Metric", ("Device", "C")),
    ("Header_1x02_2mm54", "J", "Generic", "PZ254V-11-02P", "TBD-PZ254V-11-02P",
     "Connector_PinHeader_2.54mm/PinHeader_1x02_P2.54mm_Vertical", ("Connector_Generic", "Conn_01x02")),
    ("Header_1x04_2mm54", "J", "Generic", "PZ254V-11-04P", "TBD-PZ254V-11-04P",
     "Connector_PinHeader_2.54mm/PinHeader_1x04_P2.54mm_Vertical", ("Connector_Generic", "Conn_01x04")),
    ("R_4k7_0603", "R", "UNI-ROYAL", "0603WAF4701T5E", "C23162",
     "Resistor_SMD/R_0603_1608Metric", ("Device", "R")),
    ("R_10k_0603", "R", "UNI-ROYAL", "0603WAF1002T5E", "C25804",
     "Resistor_SMD/R_0603_1608Metric", ("Device", "R")),
    ("R_1k_0603", "R", "UNI-ROYAL", "0603WAF1001T5E", "C21190",
     "Resistor_SMD/R_0603_1608Metric", ("Device", "R")),
    ("C_100n_50V_0603", "C", "Samsung", "CL10B104KB8NNNC", "C14663",
     "Capacitor_SMD/C_0603_1608Metric", ("Device", "C")),
    ("C_10u_25V_0805", "C", "Samsung", "CL21A106KAYNNNE", "C15850",
     "Capacitor_SMD/C_0805_2012Metric", ("Device", "C")),
    ("D_SS14_SMA", "D", "MDD", "SS14", "C2480",
     "Diode_SMD/D_SMA", ("Device", "D_Schottky")),
    ("D_TVS_SMAJ18A", "D", "Littelfuse", "SMAJ18A", "TBD-SMAJ18A",
     "Diode_SMD/D_SMA", ("Device", "D_TVS")),
    ("F_PTC_500mA_1206", "F", "Bourns", "MF-NSMF050/24X-2", "TBD-MF-NSMF050/24X-2",
     "Fuse/Fuse_1206_3216Metric", ("Device", "Polyfuse")),
    ("LED_Green_0603", "LED", "Everlight", "19-217/GHC-YR1S2/3T", "C72043",
     "LED_SMD/LED_0603_1608Metric", ("Device", "LED")),
    ("Seeed_XIAO", "U", "Seeed Studio", "XIAO ESP32C6 (soldered flat, castellated)", "TBD-XIAO-ESP32C6",
     None, None),
]

# XIAO (ESP32-C6 / ESP32-C3 / ESP32-S3 share this footprint): 2x7, 2.54 mm,
# rows 15.24 mm apart. Pin numbers follow Seeed (counter-clockwise from D0).
XIAO_PINS = [
    ("1", "D0"), ("2", "D1"), ("3", "D2"), ("4", "D3"), ("5", "D4_SDA"), ("6", "D5_SCL"), ("7", "D6_TX"),
    ("8", "D7_RX"), ("9", "D8"), ("10", "D9"), ("11", "D10"), ("12", "3V3"), ("13", "GND"), ("14", "5V"),
]


def xiao_footprint() -> str:
    """Surface-mount footprint: the XIAO is soldered flat by its castellated edge pads
    (no sockets: the dongle slot is only 8.7 mm deep). Pad centres sit 0.6 mm outside the
    castellation line (x = +-7.62) so a solder fillet forms on the module edge."""
    pads = []
    for i in range(7):
        y = -7.62 + 2.54 * i
        pads.append((str(i + 1), -8.2, y))            # left column, top->bottom = 1..7
        pads.append((str(14 - i), 8.2, y))             # right column, top->bottom = 14..8
    pad_txt = "\n".join(
        f'  (pad "{n}" smd {"rect" if n == "1" else "roundrect"} (at {x:.2f} {y:.2f}) (size 2.4 1.5) '
        f'(layers "F.Cu" "F.Paste" "F.Mask"){"" if n == "1" else " (roundrect_rratio 0.25)"})'
        for n, x, y in sorted(pads, key=lambda p: int(p[0]))
    )
    return f"""(footprint "Seeed_XIAO_SMD"
  (version 20240108)
  (generator "make_parts")
  (layer "F.Cu")
  (descr "Seeed XIAO module soldered flat (castellated pads), 2x7 2.54mm, rows 15.24mm apart. USB-C points to -Y")
  (attr smd)
  (property "Reference" "U**" (at 0 -12.5 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "Seeed_XIAO" (at 0 12.5 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (fp_line (start -9.5 10.5) (end 9.5 10.5) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_rect (start -4.5 -11.5) (end 4.5 -8.5) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
  (fp_rect (start -8.9 -10.5) (end 8.9 10.5) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
  (fp_rect (start -9.65 -11.7) (end 9.65 10.75) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (fp_text user "antenna end" (at 0 8.5 0) (layer "F.Fab") (effects (font (size 0.7 0.7) (thickness 0.1))))
{pad_txt}
)
"""


def usb1015_footprint() -> str:
    """GCT USB1015 USB-A receptacle, top mid-mount (shell drops into a notch at the board edge).
    From GCT drawing USB1015 rev C1, 'Recommended PCB Layout' (component side).
    Origin = board edge at the receptacle's centre line; board is at -Y, mouth faces +Y.
    The board outline needs a 14.80 x 9.65 mm notch here (drawn by tools/layout_place.py).
    Shell stakes are made non-plated so no copper sits on the notch edge; the two SMT
    hold-downs carry the mechanical load. Check against a real part before ordering."""
    pins = [("1", -3.5), ("2", -1.0), ("3", 1.0), ("4", 3.5)]       # USB-A contact pitch 2.5/2.0/2.5
    pads = [f'  (pad "{n}" thru_hole {"rect" if n == "1" else "circle"} (at {x:.2f} -11.65) (size 1.4 1.4) '
            f'(drill 0.92) (layers "*.Cu" "*.Mask"))' for n, x in pins]
    for x in (-7.85, 7.85):                                          # shell stakes: 0.9 x 2.1 slots
        pads.append(f'  (pad "" np_thru_hole oval (at {x:.2f} -10.80) (size 0.9 2.1) (drill oval 0.9 2.1) '
                    f'(layers "*.Cu" "*.Mask"))')
    for n, x in (("SH", -8.35), ("", 8.35)):                         # SMT hold-downs beside the notch
        pads.append(f'  (pad "{n}" smd rect (at {x:.2f} -6.15) (size 1.3 2.5) (layers "F.Cu" "F.Paste" "F.Mask"))')
    pad_txt = "\n".join(pads)
    return f"""(footprint "GCT_USB1015_MidMount"
  (version 20240108)
  (generator "make_parts")
  (layer "F.Cu")
  (descr "GCT USB1015 USB-A receptacle, top mid-mount, THT. Needs a 14.80 x 9.65 mm board-edge notch. https://gct.co/files/drawings/usb1015.pdf")
  (attr through_hole)
  (property "Reference" "J**" (at 0 -14.0 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "USB1015" (at 0 2.0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (fp_rect (start -8.55 -12.15) (end 8.55 0.5) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
  (fp_line (start -7.4 0) (end -7.4 -9.65) (stroke (width 0.1) (type solid)) (layer "Dwgs.User"))
  (fp_line (start -7.4 -9.65) (end 7.4 -9.65) (stroke (width 0.1) (type solid)) (layer "Dwgs.User"))
  (fp_line (start 7.4 -9.65) (end 7.4 0) (stroke (width 0.1) (type solid)) (layer "Dwgs.User"))
  (fp_text user "notch 14.80 x 9.65" (at 0 -5 0) (layer "Dwgs.User") (effects (font (size 0.8 0.8) (thickness 0.1))))
  (fp_line (start -9.2 -12.6) (end 9.2 -12.6) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_rect (start -9.3 -12.7) (end 9.3 0.75) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
{pad_txt}
)
"""


def wurth_usb_a_footprint() -> str:
    """Wurth WR-COM 61400416021 USB-A receptacle, horizontal, top-mount, THT.
    From the Wurth datasheet (rev 002.000, 2022-09-22), 'Recommended Hole Pattern'.
    Origin = board edge at the receptacle's centre line; board at -Y, mouth faces +Y.
    Body stands 6.9 mm above the board; front face sits flush with the board edge."""
    pin_y = -12.99                 # 10.28 (peg -> front face) + 2.71 (pins -> pegs)
    peg_y = pin_y + 2.71
    pads = [f'  (pad "{n}" thru_hole {"rect" if n == "1" else "circle"} (at {x:.2f} {pin_y:.2f}) (size 1.5 1.5) '
            f'(drill 0.92) (layers "*.Cu" "*.Mask"))' for n, x in (("1", -3.5), ("2", -1.0), ("3", 1.0), ("4", 3.5))]
    for n, x in (("SH", -6.57), ("", 6.57)):          # shell pegs, plated, soldered for strength
        pads.append(f'  (pad "{n}" thru_hole circle (at {x:.2f} {peg_y:.2f}) (size 3.1 3.1) (drill 2.3) '
                    f'(layers "*.Cu" "*.Mask"))')
    pad_txt = "\n".join(pads)
    return f"""(footprint "Wurth_61400416021_USB_A_Horizontal"
  (version 20240108)
  (generator "make_parts")
  (layer "F.Cu")
  (descr "Wurth WR-COM 61400416021 USB 2.0 Type A receptacle, horizontal THT, 6.9 mm high. https://www.we-online.com/catalog/datasheet/61400416021.pdf")
  (attr through_hole)
  (property "Reference" "J**" (at 0 -15.5 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "61400416021" (at 0 1.5 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (fp_rect (start -7.25 -14.0) (end 7.25 0) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
  (fp_line (start -7.4 -14.15) (end 7.4 -14.15) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_line (start -7.4 -14.15) (end -7.4 -12.2) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_line (start 7.4 -14.15) (end 7.4 -12.2) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_rect (start -8.4 -14.4) (end 8.4 0.5) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (fp_text user "board edge" (at 0 -0.8 0) (layer "Dwgs.User") (effects (font (size 0.8 0.8) (thickness 0.1))))
{pad_txt}
)
"""


def wurth_629_footprint() -> str:
    """Wurth WR-COM 629104151021 USB-A receptacle, horizontal SMT with through-hole shell stakes.
    From the Wurth datasheet (rev 002.003, 2025-09-18), 'Recommended Land Pattern' and side view.
    Origin = board edge at the receptacle's centre line; board at -Y, mouth faces +Y.
    Body stands 7.1 mm above the board; the front lip sits flush with the board edge.
    Below the board: shell stakes 2.1 mm, plastic pegs 0.8 +-0.2 mm (both from the seating plane)."""
    stake_y = -10.3                # stake centre -> front lip
    pin_y = stake_y - 3.7          # signal pad centres, 3.7 behind the stake/peg line
    pads = [f'  (pad "{n}" smd rect (at {x:.2f} {pin_y:.2f}) (size 1.1 3.8) '
            f'(layers "F.Cu" "F.Paste" "F.Mask"))' for n, x in (("1", -3.5), ("2", -1.0), ("3", 1.0), ("4", 3.5))]
    for n, x in (("SH", -6.4), ("", 6.4)):            # shell stakes: plated slots, carry the pull-out force
        pads.append(f'  (pad "{n}" thru_hole oval (at {x:.2f} {stake_y:.2f}) (size 1.6 3.2) (drill oval 0.7 2.3) '
                    f'(layers "*.Cu" "*.Mask"))')
    for x in (-2.5, 2.5):                              # plastic locating pegs
        pads.append(f'  (pad "" np_thru_hole circle (at {x:.2f} {stake_y:.2f}) (size 1.2 1.2) (drill 1.2) '
                    f'(layers "*.Cu" "*.Mask"))')
    pad_txt = "\n".join(pads)
    return f"""(footprint "Wurth_629104151021_USB_A_Horizontal_SMT"
  (version 20240108)
  (generator "make_parts")
  (layer "F.Cu")
  (descr "Wurth WR-COM 629104151021 USB 2.0 Type A receptacle, horizontal SMT, through-hole shell stakes, 7.1 mm high. https://www.we-online.com/components/products/datasheet/629104151021.pdf")
  (attr through_hole)
  (property "Reference" "J**" (at 0 -17.0 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "629104151021" (at 0 1.5 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (fp_rect (start -7.25 -13.8) (end 7.25 0) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
  (fp_line (start -7.4 -12.3) (end -7.4 -12.0) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_line (start 7.4 -12.3) (end 7.4 -12.0) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_poly (pts (xy -7.75 0.5) (xy 7.75 0.5) (xy 7.75 -14.0) (xy 4.4 -14.0) (xy 4.4 -16.2) (xy -4.4 -16.2) (xy -4.4 -14.0) (xy -7.75 -14.0)) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (fp_text user "board edge" (at 0 -0.8 0) (layer "Dwgs.User") (effects (font (size 0.8 0.8) (thickness 0.1))))
{pad_txt}
)
"""


def xiao_symbol() -> str:
    lines = []
    for i, (num, name) in enumerate(XIAO_PINS):
        if i < 7:
            x, y, rot = -12.7, 7.62 - 2.54 * i, 0
        else:
            x, y, rot = 12.7, -7.62 + 2.54 * (i - 7), 180
        etype = "power_in" if name in ("3V3", "GND", "5V") else "bidirectional"
        lines.append(
            f'\t\t\t(pin {etype} line (at {x} {y} {rot}) (length 2.54) '
            f'(name "{name}" (effects (font (size 1.27 1.27)))) (number "{num}" (effects (font (size 1.27 1.27)))))'
        )
    pins = "\n".join(lines)
    return f"""(kicad_symbol_lib
\t(version 20241209)
\t(generator "make_parts")
\t(symbol "Seeed_XIAO"
\t\t(in_bom yes) (on_board yes)
\t\t(property "Reference" "U" (at 0 11.43 0) (effects (font (size 1.27 1.27))))
\t\t(property "Value" "Seeed_XIAO" (at 0 -11.43 0) (effects (font (size 1.27 1.27))))
\t\t(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
\t\t(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
\t\t(symbol "Seeed_XIAO_0_1"
\t\t\t(rectangle (start -10.16 10.16) (end 10.16 -10.16) (stroke (width 0.254) (type default)) (fill (type background)))
\t\t)
\t\t(symbol "Seeed_XIAO_1_1"
{pins}
\t\t)
\t)
)
"""


def sanitize(name: str) -> str | None:
    if re.fullmatch(r"[0-9]+", name):
        return None
    if name.upper() in ("NC", "~"):
        return None
    name = name.replace("~{", "n").replace("}", "")
    name = name.lstrip("~")
    if name.endswith("+"):
        name = name[:-1] + "_pos"
    elif name.endswith("-"):
        name = name[:-1] + "_neg"
    name = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not name:
        return None
    if name[0].isdigit():
        name = "V" + name if name.startswith("3V3") or name.startswith("5V") else "P" + name
    return name


def write_part(name, prefix, mfr, mpn, lcsc, fp, sym):
    d = ROOT / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    if fp is None:
        fp_file, sym_file = "Seeed_XIAO_SMD.kicad_mod", "Seeed_XIAO.kicad_sym"
        (d / fp_file).write_text(xiao_footprint())
        (d / sym_file).write_text(xiao_symbol())
        pins = [(n, nm) for n, nm in XIAO_PINS]
    else:
        if fp in ("custom:usb1015", "custom:wurth61400416021", "custom:wurth629104151021"):
            if fp == "custom:usb1015":
                fp_file, text = "GCT_USB1015_MidMount.kicad_mod", usb1015_footprint()
            elif fp == "custom:wurth629104151021":
                fp_file, text = "Wurth_629104151021_USB_A_Horizontal_SMT.kicad_mod", wurth_629_footprint()
            else:
                fp_file, text = "Wurth_61400416021_USB_A_Horizontal.kicad_mod", wurth_usb_a_footprint()
            (d / fp_file).write_text(text)
            sym_file = sym[1] + ".kicad_sym"
            blk = kx.resolve((kx.KS / f"{sym[0]}.kicad_sym").read_text(), sym[1])
            (d / sym_file).write_text(
                '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "make_parts")\n\t' + blk + "\n)\n")
            pins = [(n, nm) for n, nm, _ in kx.pins(blk)]
            return _write_ato(d, name, prefix, mfr, mpn, lcsc, fp_file, sym_file, pins)
        lib, fpname = fp.split("/")
        fp_file = fpname + ".kicad_mod"
        fp_text = (FP / f"{lib}.pretty" / fp_file).read_text()
        (d / fp_file).write_text(fp_text)
        sym_file = sym[1] + ".kicad_sym"
        text = (kx.KS / f"{sym[0]}.kicad_sym").read_text()
        blk = kx.resolve(text, sym[1])
        (d / sym_file).write_text(
            '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "make_parts")\n\t' + blk + "\n)\n")
        pins = [(n, nm) for n, nm, _ in kx.pins(blk)]

    return _write_ato(d, name, prefix, mfr, mpn, lcsc, fp_file, sym_file, pins)


def _write_ato(d, name, prefix, mfr, mpn, lcsc, fp_file, sym_file, pins):
    out = [
        f'"""{mfr} {mpn} -- generated by tools/make_parts.py from KiCad libraries"""',
        '#pragma experiment("TRAITS")',
        "import is_atomic_part",
        "import has_designator_prefix",
        "import has_part_picked",
        "",
        f"component {name}:",
        f'    trait is_atomic_part<manufacturer="{mfr}", partnumber="{mpn}", footprint="{fp_file}", symbol="{sym_file}">',
        f'    trait has_part_picked::by_supplier<supplier_id="lcsc", supplier_partno="{lcsc}", manufacturer="{mfr}", partno="{mpn}">',
        f'    trait has_designator_prefix<prefix="{prefix}">',
        "",
    ]
    nums = {n for n, _ in pins}
    seen = set()
    for num, pname in sorted(pins, key=lambda p: int(p[0]) if p[0].isdigit() else 999):
        s = sanitize(pname)
        if s is None or s in nums:
            out.append(f"    pin {num}")
            continue
        out.append(f"    {'signal ' if s not in seen else ''}{s} ~ pin {num}")
        seen.add(s)
    (d / f"{name}.ato").write_text("\n".join(out) + "\n")
    print(f"{name:26s} pins: " + ", ".join(f"{n}={nm}" for n, nm in pins))


if __name__ == "__main__":
    for p in PARTS:
        write_part(*p)
