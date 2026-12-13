# Scans all Mach-O files in wheels (dir arg) and prints the max minimum macOS per wheel (mirrors build_macos.sh check)
import struct
import sys
import zipfile
from pathlib import Path

def ver(v):
    return (v >> 16, (v >> 8) & 0xFF)

def thin_minos(b, off=0):
    magic = struct.unpack_from("<I", b, off)[0]
    if magic not in (0xFEEDFACF, 0xFEEDFACE):
        return None, None
    cputype, _, _, ncmds, _, _ = struct.unpack_from("<iiIIII", b, off + 4)
    p = off + (32 if magic == 0xFEEDFACF else 28)
    res = None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", b, p)
        if cmd == 0x32:  # LC_BUILD_VERSION
            plat, minos = struct.unpack_from("<II", b, p + 8)
            res = ver(minos)
        elif cmd == 0x24:  # LC_VERSION_MIN_MACOSX
            res = ver(struct.unpack_from("<I", b, p + 8)[0])
        p += size
    return cputype, res

def minos(b):
    if len(b) < 8:
        return []
    m = struct.unpack_from(">I", b, 0)[0]
    if m in (0xCAFEBABE,):
        n = struct.unpack_from(">I", b, 4)[0]
        out = []
        for i in range(n):
            cpu, _, off, _, _ = struct.unpack_from(">iiIII", b, 8 + 20 * i)
            out.append(thin_minos(b, off))
        return out
    r = thin_minos(b)
    return [r] if r[0] is not None else []

CPU = {0x01000007: "x86_64", 0x0100000C: "arm64", 7: "i386"}
target = tuple(int(x) for x in sys.argv[2].split(".")) if len(sys.argv) > 2 else (10, 15)
bad = 0
for whl in sorted(Path(sys.argv[1]).glob("*.whl")):
    worst, archs, n = (0, 0), set(), 0
    with zipfile.ZipFile(whl) as z:
        for name in z.namelist():
            data = z.read(name)
            for cpu, mo in minos(data):
                n += 1
                archs.add(CPU.get(cpu, hex(cpu)))
                if mo and mo > worst:
                    worst = mo
    if n:
        flag = "  <-- ABOVE TARGET" if worst > target else ""
        bad += bool(flag)
        print(f"{whl.name}: {n} Mach-O slices, archs={sorted(archs)}, max minos={worst[0]}.{worst[1]}{flag}")
print("BAD" if bad else "OK", "target", target)
