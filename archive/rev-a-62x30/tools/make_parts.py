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
    ("USB_A_Receptacle", "J", "Molex", "67643 series (USB-A receptacle, THT)", "TBD-USB-A-67643",
     "Connector_USB/USB_A_Molex_67643_Horizontal", ("Connector", "USB_A")),
    ("BSS138_SOT23", "Q", "onsemi", "BSS138", "TBD-BSS138",
     "Package_TO_SOT_SMD/SOT-23", ("Transistor_FET", "BSS138")),
    ("R78E5_0_0_5", "PS", "RECOM", "R-78E5.0-0.5", "TBD-R-78E5.0-0.5",
     "Converter_DCDC/Converter_DCDC_RECOM_R-78E-0.5_THT", ("Converter_DCDC", "R-78E5.0-0.5")),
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
    ("F_PTC_500mA_1206", "F", "Bourns", "MF-NSMF050-2", "TBD-MF-NSMF050-2",
     "Fuse/Fuse_1206_3216Metric", ("Device", "Polyfuse")),
    ("LED_Green_0603", "LED", "Everlight", "19-217/GHC-YR1S2/3T", "C72043",
     "LED_SMD/LED_0603_1608Metric", ("Device", "LED")),
    ("Seeed_XIAO", "U", "Seeed Studio", "XIAO ESP32C6 (socketed)", "TBD-XIAO-ESP32C6",
     None, None),
]

# XIAO (ESP32-C6 / ESP32-C3 / ESP32-S3 share this footprint): 2x7, 2.54 mm,
# rows 15.24 mm apart. Pin numbers follow Seeed (counter-clockwise from D0).
XIAO_PINS = [
    ("1", "D0"), ("2", "D1"), ("3", "D2"), ("4", "D3"), ("5", "D4_SDA"), ("6", "D5_SCL"), ("7", "D6_TX"),
    ("8", "D7_RX"), ("9", "D8"), ("10", "D9"), ("11", "D10"), ("12", "3V3"), ("13", "GND"), ("14", "5V"),
]


def xiao_footprint() -> str:
    pads = []
    for i in range(7):
        y = -7.62 + 2.54 * i
        pads.append((str(i + 1), -7.62, y))           # left column, top->bottom
        pads.append((str(14 - i), 7.62, y))            # right column, top->bottom = 14..8
    pad_txt = "\n".join(
        f'  (pad "{n}" thru_hole {"rect" if n == "1" else "circle"} (at {x:.2f} {y:.2f}) (size 1.7 1.7) '
        f'(drill 1.0) (layers "*.Cu" "*.Mask"))'
        for n, x, y in sorted(pads, key=lambda p: int(p[0]))
    )
    return f"""(footprint "Seeed_XIAO_Socket"
  (version 20240108)
  (generator "make_parts")
  (layer "F.Cu")
  (descr "Seeed XIAO module on 2x 1x7 2.54mm sockets, rows 15.24mm apart. USB-C points to -Y")
  (attr through_hole)
  (property "Reference" "U**" (at 0 -12.5 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "Seeed_XIAO" (at 0 12.5 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (fp_rect (start -8.75 -10.5) (end 8.75 10.5) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS"))
  (fp_rect (start -4.5 -11.5) (end 4.5 -8.5) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
  (fp_text user "USB" (at 0 -9.8 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))
  (fp_rect (start -9.0 -8.9) (end -6.3 8.9) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (fp_rect (start 6.3 -8.9) (end 9.0 8.9) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (fp_rect (start -8.75 -11.5) (end 8.75 10.5) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
  (fp_text user "socketed: low parts OK underneath" (at 0 4 0) (layer "F.Fab") (effects (font (size 0.7 0.7) (thickness 0.1))))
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
        fp_file, sym_file = "Seeed_XIAO_Socket.kicad_mod", "Seeed_XIAO.kicad_sym"
        (d / fp_file).write_text(xiao_footprint())
        (d / sym_file).write_text(xiao_symbol())
        pins = [(n, nm) for n, nm in XIAO_PINS]
    else:
        lib, fpname = fp.split("/")
        fp_file = fpname + ".kicad_mod"
        shutil.copy(FP / f"{lib}.pretty" / fp_file, d / fp_file)
        sym_file = sym[1] + ".kicad_sym"
        text = (kx.KS / f"{sym[0]}.kicad_sym").read_text()
        blk = kx.resolve(text, sym[1])
        (d / sym_file).write_text(
            '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "make_parts")\n\t' + blk + "\n)\n")
        pins = [(n, nm) for n, nm, _ in kx.pins(blk)]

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
