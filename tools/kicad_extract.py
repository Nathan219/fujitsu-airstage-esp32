"""Extract one symbol from a KiCad .kicad_sym library into its own file
(resolving 'extends'), and print its pins. Used to build atopile atomic parts
from KiCad's stock libraries without the atopile part server.

usage: python3 kicad_extract.py <Lib> <Symbol> [out.kicad_sym]
"""
import re, sys, pathlib

KS = pathlib.Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols")

def find_block(text, start):
    depth = 0; i = start; instr = False
    while i < len(text):
        c = text[i]
        if instr:
            if c == "\\": i += 1
            elif c == '"': instr = False
        elif c == '"': instr = True
        elif c == "(": depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0: return text[start:i+1]
        i += 1
    raise ValueError("unbalanced")

def get_symbol(text, name):
    m = re.search(r'\n\t\(symbol "%s"' % re.escape(name), text)
    if not m: raise KeyError(name)
    return find_block(text, m.start() + 2)

def resolve(text, name):
    blk = get_symbol(text, name)
    ext = re.search(r'\(extends "([^"]+)"\)', blk)
    if not ext: return blk
    parent = resolve(text, ext.group(1))
    # use parent's graphics/pins, child's name
    body = parent.replace('(symbol "%s"' % ext.group(1), '(symbol "%s"' % name, 1)
    body = re.sub(r'\(symbol "%s_' % re.escape(ext.group(1)), '(symbol "%s_' % name, body)
    return body

def pins(blk):
    out = []
    for m in re.finditer(r'\(pin (\w+) \w+.*?\(name "([^"]*)".*?\(number "([^"]*)"', blk, re.S):
        out.append((m.group(3), m.group(2), m.group(1)))
    return out

if __name__ == "__main__":
    lib, name = sys.argv[1], sys.argv[2]
    text = (KS / f"{lib}.kicad_sym").read_text()
    blk = resolve(text, name)
    for p in sorted(pins(blk), key=lambda p: (len(p[0]), p[0])):
        print(*p)
    if len(sys.argv) > 3:
        pathlib.Path(sys.argv[3]).write_text(
            '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "kicad_extract")\n\t(generator_version "9.0")\n\t'
            + blk + "\n)\n")
