"""SPICE checks of the dongle's level shifters and 12 V input path.

Runs KiCad's bundled ngspice (libngspice) through ctypes, so nothing extra needs
installing. Writes SVG plots and a summary into sim/out/.

    python3 sim/run_sims.py

The circuits copy hardware/main.ato. The heat pump's side of the link is not
documented, so its driver strength, pull-up and cable capacitance are guesses
(listed in each netlist); the results show the margin, not the exact waveform.
Device models are generic approximations of the datasheet parameters, not the
vendors' own models.
"""
import ctypes, os, pathlib

LIB = "/Applications/KiCad/KiCad.app/Contents/PlugIns/sim/libngspice.0.dylib"
OUT = pathlib.Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)

MODELS = """
* BSS138 approximation: Vth ~1.3 V, Rds(on) ~2 ohm at Vgs 3.3 V, Ciss ~27 pF, body diode
.subckt BSS138 D G S
M1 D G S S NM L=1u W=1u
.model NM NMOS(LEVEL=1 VTO=1.3 KP=0.25 LAMBDA=0.01)
Cgs G S 20p
Cgd G D 6p
Cds D S 13p
Dbody S D DBODY
.model DBODY D(IS=1e-12 N=1.0 RS=0.5 BV=50)
.ends
* SS14 1 A / 40 V Schottky: Vf ~0.31 V at 0.1 A, ~0.5 V at 1 A
.model SS14 D(IS=2e-6 N=1.1 RS=0.12 BV=40 CJO=110p)
* SMAJ18A TVS, unidirectional: 18 V standoff, ~20 V breakdown
.model SMAJ18A D(IS=1e-12 N=1.0 RS=0.05 BV=20 IBV=1m CJO=1n)
"""


class VecInfo(ctypes.Structure):
    _fields_ = [("vname", ctypes.c_char_p), ("vtype", ctypes.c_int), ("vflags", ctypes.c_short),
                ("vrealdata", ctypes.POINTER(ctypes.c_double)), ("vcompdata", ctypes.c_void_p),
                ("vlength", ctypes.c_int)]


class Spice:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB)
        self.log = []
        P = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
        E = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
        self._p = P(lambda s, i, u: self.log.append(s.decode(errors="replace")) or 0)
        self._s = P(lambda s, i, u: 0)
        self._e = E(lambda *a: 0)
        self.lib.ngSpice_Init(self._p, self._s, self._e, None, None, None, None)
        self.lib.ngGet_Vec_Info.restype = ctypes.POINTER(VecInfo)

    def run(self, netlist):
        lines = [l for l in netlist.strip().splitlines()] + [".end"]
        arr = (ctypes.c_char_p * (len(lines) + 1))(*[l.encode() for l in lines], None)
        self.lib.ngSpice_Command(b"remcirc")
        self.lib.ngSpice_Circ(arr)
        self.lib.ngSpice_Command(b"run")

    def vec(self, name):
        p = self.lib.ngGet_Vec_Info(name.encode())
        if not p:
            raise KeyError(name + "\n" + "\n".join(self.log[-20:]))
        v = p.contents
        return [v.vrealdata[i] for i in range(v.vlength)]


def svg_plot(path, title, t, series, tunit=1e-6, tlabel="µs", ylabel="V", ymin=None, ymax=None):
    W, H, L, R, T, B = 760, 300, 60, 20, 40, 45
    xs = [x / tunit for x in t]
    allv = [y for _, ys, _ in series for y in ys]
    y0 = min(allv) if ymin is None else ymin
    y1 = max(allv) if ymax is None else ymax
    y1 = y1 + 0.05 * (y1 - y0 or 1)
    X = lambda x: L + (x - xs[0]) / (xs[-1] - xs[0]) * (W - L - R)
    Y = lambda y: T + (y1 - y) / (y1 - y0) * (H - T - B)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif" font-size="12">',
         f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<text x="{L}" y="22" font-size="14">{title}</text>']
    for k in range(6):
        yv = y0 + k * (y1 - y0) / 5
        o.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(yv):.1f}" y2="{Y(yv):.1f}" stroke="#ddd"/>'
                 f'<text x="{L-6}" y="{Y(yv)+4:.1f}" text-anchor="end">{yv:.1f}</text>')
    for k in range(6):
        xv = xs[0] + k * (xs[-1] - xs[0]) / 5
        o.append(f'<text x="{X(xv):.1f}" y="{H-B+16}" text-anchor="middle">{xv:.0f}</text>')
    o.append(f'<text x="{(L+W-R)/2}" y="{H-8}" text-anchor="middle">time ({tlabel})</text>'
             f'<text x="14" y="{T-10}">{ylabel}</text>')
    lx = L + 10
    for name, ys, col in series:
        step = max(1, len(xs) // 1500)
        pts = " ".join(f"{X(xs[i]):.1f},{Y(ys[i]):.1f}" for i in range(0, len(xs), step))
        o.append(f'<polyline fill="none" stroke="{col}" stroke-width="1.6" points="{pts}"/>')
        o.append(f'<rect x="{lx}" y="{T+4}" width="12" height="3" fill="{col}"/><text x="{lx+16}" y="{T+9}">{name}</text>')
        lx += 16 + 7 * len(name) + 20
    o.append("</svg>")
    path.write_text("\n".join(o))


def edges(t, v, lo, hi):
    """10-90 % rise and fall times of the first full pulse, in µs."""
    a, b = lo + 0.1 * (hi - lo), lo + 0.9 * (hi - lo)
    def cross(level, start, rising):
        for i in range(start, len(v) - 1):
            if (v[i] < level <= v[i + 1]) if rising else (v[i] > level >= v[i + 1]):
                return i, t[i] + (level - v[i]) / (v[i + 1] - v[i]) * (t[i + 1] - t[i])
        return None, None
    i1, tf_a = cross(b, 0, False); _, tf_b = cross(a, i1 or 0, False)
    i2, tr_a = cross(a, i1 or 0, True); _, tr_b = cross(b, i2 or 0, True)
    f = (tf_b - tf_a) * 1e6 if tf_a and tf_b else None
    r = (tr_b - tr_a) * 1e6 if tr_a and tr_b else None
    return r, f


def window(t, v, t0, t1):
    s = [x for x, tt in zip(v, t) if t0 <= tt <= t1]
    return min(s), max(s)


sp = Spice()
summary = []

# --------------------------------------------------------------------------
# 1. ESP -> unit (q_tx). The ESP pin drives the 3.3 V side; the unit reads the 5 V side.
#    Guess for the unit's input: its own 10k pull-up to 5 V (the line idles ~5 V)
#    plus 150 pF of cable and input capacitance.
for baud in (9600, 115200):
    bit = 1 / baud
    sp.run(f"""
tx {baud}
{MODELS}
V5 v5 0 5
V33 v33 0 3.3
* ESP GPIO: push-pull 3.3 V, ~30 ohm output, sends 0-1-0-1 at {baud} baud
Vg gpio 0 PULSE(3.3 0 {bit} 5n 5n {bit} {2*bit})
Rgpio gpio esp_tx 30
Rlv esp_tx v33 10k
Rhv ac_rx v5 10k
XQ ac_rx v33 esp_tx BSS138
* heat pump input (guess): own pull-up + cable/input capacitance
Runit ac_rx v5 10k
Cunit ac_rx 0 150p
.tran {bit/400} {4*bit}
""")
    t, vin, vout = sp.vec("time"), sp.vec("esp_tx"), sp.vec("ac_rx")
    lo, hi = window(t, vout, 1.6 * bit, 1.9 * bit)[0], window(t, vout, 2.6 * bit, 2.9 * bit)[1]
    r, f = edges(t, vout, lo, hi)
    summary.append(f"ESP -> unit @ {baud} baud: low {lo:.2f} V, high {hi:.2f} V, rise {r:.2f} µs, fall {f:.3f} µs "
                   f"(bit = {bit*1e6:.1f} µs, rise is {100*r*1e-6/bit:.1f}% of a bit)")
    svg_plot(OUT / f"tx_esp_to_unit_{baud}.svg", f"ESP -> heat pump at {baud} baud (q_tx)",
             t, [("ESP pin (3.3 V side)", vin, "#378ADD"), ("to heat pump (5 V side)", vout, "#D85A30")],
             tunit=1e-6, ymin=-0.2, ymax=5.2)

# --------------------------------------------------------------------------
# 2. Unit -> ESP (q_rx). The unit drives the 5 V side; the ESP reads the 3.3 V side.
#    Guess for the unit's output: push-pull 0/5 V through 220 ohm, 150 pF cable.
for baud in (9600, 115200):
    bit = 1 / baud
    sp.run(f"""
rx {baud}
{MODELS}
V5 v5 0 5
V33 v33 0 3.3
Vu unit 0 PULSE(5 0 {bit} 5n 5n {bit} {2*bit})
Ru unit ac_tx 220
Ccab ac_tx 0 150p
Rhv ac_tx v5 10k
Rlv esp_rx v33 10k
XQ ac_tx v33 esp_rx BSS138
* ESP input pin
Cin esp_rx 0 10p
.tran {bit/400} {4*bit}
""")
    t, vin, vout = sp.vec("time"), sp.vec("ac_tx"), sp.vec("esp_rx")
    lo, hi = window(t, vout, 1.6 * bit, 1.9 * bit)[0], window(t, vout, 2.6 * bit, 2.9 * bit)[1]
    peak = max(vout)
    r, f = edges(t, vout, lo, hi)
    summary.append(f"unit -> ESP @ {baud} baud: low {lo:.2f} V, high {hi:.2f} V, peak {peak:.2f} V "
                   f"(ESP32-C6 max 3.6 V), rise {r:.2f} µs, fall {f:.3f} µs")
    svg_plot(OUT / f"rx_unit_to_esp_{baud}.svg", f"Heat pump -> ESP at {baud} baud (q_rx)",
             t, [("from heat pump (5 V side)", vin, "#D85A30"), ("ESP pin (3.3 V side)", vout, "#378ADD")],
             tunit=1e-6, ymin=-0.2, ymax=5.2)

# --------------------------------------------------------------------------
# 3. 12 V input: PTC -> TVS -> reverse diode -> bulk caps -> buck (as a load).
#    The buck is modelled as the current it draws: XIAO at ~350 mA Wi-Fi peaks
#    -> ~1.9 W at 88 % efficiency -> ~150 mA from 12.9 V. Then the 5 V OR diode.
for label, vport in (("normal", 13.5), ("reversed", -13.5)):
    sp.run(f"""
pwr {label}
{MODELS}
Vport v12_in 0 {vport}
Rptc v12_in v12_f 1.0
Dtvs 0 v12_f SMAJ18A
Drev v12_f v12 SS14
C1 v12 0 10u
C2 v12 0 100n
* buck input as a 150 mA load (only when forward-biased)
Rbuck v12 0 86
* buck output 5.0 V, then d_5v to the XIAO's 5V pin at 350 mA peak
V5 v5 0 5.0
D5 v5 v5_xiao SS14
Rxiao v5_xiao 0 13
.op
""")
    v12, vf = sp.vec("v12")[0], sp.vec("v12_f")[0]
    i_port = -sp.vec("vport#branch")[0]
    if label == "normal":
        v5x = sp.vec("v5_xiao")[0]
        summary.append(f"12 V input, normal (13.5 V): buck sees {v12:.2f} V; port current {i_port*1e3:.0f} mA "
                       f"(PTC holds 500 mA); XIAO 5V pin {v5x:.2f} V at {v5x/13*1e3:.0f} mA "
                       f"(SS14 drop {5-v5x:.2f} V)")
    else:
        summary.append(f"12 V input, reversed (-13.5 V): buck sees {v12:.3f} V; port current "
                       f"{abs(i_port)*1e3:.1f} mA (TVS conducts forward: PTC would trip if it lasted)")

# reverse current through the reverse diode alone (TVS removed) to show the diode blocks
sp.run(f"""
rev-diode only
{MODELS}
Vport v12_f 0 -13.5
Drev v12_f v12 SS14
Rbuck v12 0 86
.op
""")
summary.append(f"reverse diode alone at -13.5 V: buck sees {sp.vec('v12')[0]*1e3:.2f} mV (blocked)")

# USB-C back-feed: USB 5 V on the XIAO's 5V pin, buck off (0 V)
sp.run(f"""
backfeed
{MODELS}
Vusb v5_xiao 0 5.0
D5 v5 v5_xiao SS14
Rbuckout v5 0 1k
C5 v5 0 44u
.op
""")
summary.append(f"USB-C plugged in, board unpowered: buck output pulled to {sp.vec('v5')[0]*1e3:.1f} mV "
               f"through d_5v (blocked: SS14 leakage only)")

(OUT / "summary.txt").write_text("\n".join(summary) + "\n")
print("\n".join(summary))
print("plots in", OUT)
