"""Turn an animation spec (src/themes/<part>/anims.json) into a layout "Anims" list.

Edits the stock .bflan keyframes in a copy of the stock .szs, then runs `NxThemeTool diff`
on stock vs edited, so the AnimJson is serialised by the tool's own code (the same format
the console installer parses). Output: {"Anims": [...]} in <out.json>.

Each spec track {"anim", "pane", "tag", "target", "value"} has every key set to `value`
with slope 0, i.e. the track is frozen at that value. Add "kind": "mat" for a material track
(FLMC etc.); "pane" then names the material. "value" may also be a list with one value per key
(frames unchanged, slopes 0): a colour track that should keep its steps in a new colour.

"Retarget" entries {"anim", "rename": {"old": "new"}, "group": "G_Name"} edit an animation in
place: pane entries are renamed (the track then drives another pane), and the animation's single
pat1 group is replaced (the menu binds an animation to the panes of its group, so a renamed track
needs its new pane in that group; add the group with "AddGroups" in layout.json).

Usage: python -I scripts/anim_patch.py <stock.szs> <anims.json> <out.json>
"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bflan_dump import yaz0  # noqa: E402
from build_theme import nx  # noqa: E402


def sarc_ranges(d: bytes) -> dict[str, tuple[int, int]]:
    """name -> (start, end) absolute offsets of each file inside the SARC."""
    start = struct.unpack_from("<I", d, 0x0C)[0]
    count = struct.unpack_from("<H", d, 0x14 + 6)[0]
    nodes = 0x14 + 0x0C
    names = nodes + count * 0x10 + 8
    out = {}
    for i in range(count):
        _, attr, a, b = struct.unpack_from("<IIII", d, nodes + i * 0x10)
        off = names + (attr & 0xFFFF) * 4
        out[d[off:d.index(b"\0", off)].decode()] = (start + a, start + b)
    return out


KINDS = {"pane": 0, "mat": 1}  # pai1 entry kinds: pane tracks, material tracks (FLMC, FLTS, ...)


def freeze(d: bytearray, base: int, pane: str, tag: str, target: int, value: float | list, kind: int = 0) -> int:
    """Set every key of the matching hermite track in the bflan at d[base:]; returns keys changed.
    `pane` is the pane name, or the material name for kind 1 (material) entries. `value`: one value for
    every key, or a list with one value per key."""
    assert d[base:base + 4] == b"FLAN"
    pos = base + struct.unpack_from("<H", d, base + 6)[0]
    changed = 0
    for _ in range(struct.unpack_from("<H", d, base + 0x10)[0]):
        magic, size = bytes(d[pos:pos + 4]), struct.unpack_from("<I", d, pos + 4)[0]
        if magic == b"pai1":
            nent, ent_off = struct.unpack_from("<HI", d, pos + 0x0E)
            for e in range(nent):
                eo = pos + struct.unpack_from("<I", d, pos + ent_off + e * 4)[0]
                name = bytes(d[eo:eo + 28]).split(b"\0")[0].decode()
                ntags, ekind = d[eo + 28], d[eo + 29]
                if name != pane or ekind != kind:
                    continue
                for t in range(ntags):
                    to = eo + struct.unpack_from("<I", d, eo + 32 + t * 4)[0]
                    if bytes(d[to:to + 4]).decode() != tag:
                        continue
                    for k in range(d[to + 4]):
                        ko = to + struct.unpack_from("<I", d, to + 8 + k * 4)[0]
                        if d[ko + 1] != target:
                            continue
                        if d[ko + 2] != 2:
                            raise SystemExit(f"{pane} {tag} [{target}]: curve {d[ko + 2]}, expected hermite")
                        nkeys = struct.unpack_from("<H", d, ko + 4)[0]
                        koff = struct.unpack_from("<I", d, ko + 8)[0]
                        if isinstance(value, list) and len(value) != nkeys:
                            raise SystemExit(f"{pane} {tag} [{target}]: {nkeys} keys, {len(value)} values given")
                        for j in range(nkeys):
                            # hermite key: frame, value, slope
                            v = value[j] if isinstance(value, list) else value
                            struct.pack_into("<ff", d, ko + koff + j * 12 + 4, v, 0.0)
                            changed += 1
        pos += size
    return changed


def retarget(d: bytearray, base: int, rename: dict[str, str], group: str | None) -> list[str]:
    """Rename pane entries and/or replace the single pat1 group of the bflan at d[base:], in place.
    Returns a description of each change."""
    assert d[base:base + 4] == b"FLAN"
    pos = base + struct.unpack_from("<H", d, base + 6)[0]
    done = []
    for _ in range(struct.unpack_from("<H", d, base + 0x10)[0]):
        magic, size = bytes(d[pos:pos + 4]), struct.unpack_from("<I", d, pos + 4)[0]
        if magic == b"pat1" and group:
            gnum, goff = struct.unpack_from("<H", d, pos + 0x0A)[0], struct.unpack_from("<I", d, pos + 0x10)[0]
            if gnum != 1:
                raise SystemExit(f"pat1 has {gnum} groups; only single-group animations can be retargeted")
            raw = group.encode()
            if len(raw) >= 0x24:
                raise SystemExit(f"group name {group} too long")
            old = bytes(d[pos + goff:pos + goff + 0x24]).split(b"\0")[0].decode()
            d[pos + goff:pos + goff + 0x24] = raw.ljust(0x24, b"\0")
            done.append(f"group {old} -> {group}")
        if magic == b"pai1" and rename:
            nent, ent_off = struct.unpack_from("<HI", d, pos + 0x0E)
            for e in range(nent):
                eo = pos + struct.unpack_from("<I", d, pos + ent_off + e * 4)[0]
                name = bytes(d[eo:eo + 28]).split(b"\0")[0].decode()
                if d[eo + 29] == 0 and name in rename:
                    new = rename[name].encode()
                    if len(new) >= 28:
                        raise SystemExit(f"pane name {rename[name]} too long")
                    d[eo:eo + 28] = new.ljust(28, b"\0")
                    done.append(f"{name} -> {rename[name]}")
        pos += size
    return done


def yaz0_store(d: bytes) -> bytes:
    """Valid Yaz0 with no back-references (every byte a literal)."""
    out = bytearray(b"Yaz0" + struct.pack(">III", len(d), 0, 0))
    for i in range(0, len(d), 8):
        out.append(0xFF)
        out += d[i:i + 8]
    return bytes(out)


def main(stock: Path, spec_path: Path, out: Path) -> None:
    import style  # scripts/ is on sys.path (above)
    full = style.load(spec_path)  # roles resolved for STYLE (scripts/style.py)
    spec, moves = full.get("Tracks", []), full.get("Retarget", [])
    d = bytearray(yaz0(stock.read_bytes()))
    ranges = sarc_ranges(d)
    applied = []
    for t in spec:
        if t["anim"] not in ranges:
            if t.get("optional"):  # a spec shared by archives that don't all have this animation
                print(f"    {t['anim']}: not in {stock.name}, skipped (optional)")
                continue
            raise SystemExit(f"{t['anim']} not in {stock.name}")
        applied.append(t["anim"])
        value = [float(v) for v in t["value"]] if isinstance(t["value"], list) else float(t["value"])
        n = freeze(d, ranges[t["anim"]][0], t["pane"], t["tag"], t["target"], value, KINDS[t.get("kind", "pane")])
        if n == 0:
            raise SystemExit(f"{t['anim']}: no {t['pane']} {t['tag']} [{t['target']}] track")
        print(f"    {t['anim']}: {t['pane']} {t['tag']} [{t['target']}] {n} keys -> {t['value']}")
    for m in moves:
        if m["anim"] not in ranges:
            raise SystemExit(f"{m['anim']} not in {stock.name}")
        rename, group = m.get("rename", {}), m.get("group")
        done = retarget(d, ranges[m["anim"]][0], rename, group)
        if len(done) != len(rename) + (1 if group else 0):
            raise SystemExit(f"{m['anim']}: retarget incomplete, did {done}")
        print(f"    {m['anim']}: {', '.join(done)}")
        applied.append(m["anim"])

    work = out.parent
    work.mkdir(parents=True, exist_ok=True)
    edited = work / f"{out.stem}.edited.szs"
    edited.write_bytes(yaz0_store(bytes(d)))
    diff = work / f"{out.stem}.diff.json"
    nx("diff", str(stock), str(edited), str(diff))
    res = json.loads(diff.read_text(encoding="utf-8-sig"))
    if res.get("Files"):
        raise SystemExit(f"diff changed layouts too: {[f['FileName'] for f in res['Files']]}")
    got = sorted(a["FileName"] for a in res.get("Anims") or [])
    want = sorted(set(applied))
    if got != want:
        raise SystemExit(f"diff anims {got} != spec {want}")
    out.write_text(json.dumps({"Anims": res.get("Anims") or []}, indent=1), encoding="utf-8")
    print(f"    {len(got)} anim patches -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
