"""One source, two styles (design/proposals/LightStyle.md, section 3): the theme's patch files for a style.

The patch files (src/themes/**) name colours by role, and some entries belong to one style only:
- a string "@<name>" becomes the role's value for the style, from design/roles.json (a colour as layout-JSON
  AABBGGRR text, or a number);
- an object with "@style": "light" (or "dark") is kept only for that style, without the key: a list drops it, an
  object drops the key holding it, and a list left with nothing but the other style's items goes with its key
  (except a Files entry's Patches list, which NxThemeTool needs even empty).
The style is CLEARPANE_STYLE (the Makefile passes STYLE), dark by default. Every script that reads a file under
src/themes reads it with load(); scripts take role values with value().

Outputs: out() is build/ for dark (the paths 1.0.0 was built in, unchanged) and build/light/ for light. Inputs both
styles share (build/sysdata, the apps' originals in build/applets/<title>/, build/exefs) don't go through it. Scripts
whose outputs haven't moved yet call require_dark() (none now: build_applets.py builds only its LIGHT_TARGETS in light).

Usage:
  python -I scripts/style.py check [--backup DIR] [--expect FILE ...]
                                                   every patch file resolves, for dark, to exactly what it was before
                                                   roles (DIR: build/backup/pre-light-stage1-20261114/src/themes);
                                                   every role named exists and has a value of the same kind per style.
                                                   --expect (last): patch files (e.g. home/layout.json) where dark
                                                   changes on purpose; their differences are listed, and one that
                                                   doesn't differ fails
  python -I scripts/style.py show <file> [--style light]   the resolved JSON
  python -I scripts/style.py roles [--style light]         every role and its value
  python -I scripts/style.py table [--style light]         {role: value} as JSON (verify_common.ps1's Role)
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROLES = ROOT / "design" / "roles.json"
THEMES = ROOT / "src" / "themes"
BACKUP = ROOT / "build" / "backup" / "pre-light-stage1-20261114" / "src" / "themes"
STYLES = ("dark", "light")
REF = re.compile(r"^@([a-z0-9]+(?:-[a-z0-9]+)*)$")
_roles = None


def current() -> str:
    s = os.environ.get("CLEARPANE_STYLE") or "dark"
    if s not in STYLES:
        raise SystemExit(f"CLEARPANE_STYLE={s!r}: use dark or light")
    return s


def require_dark(script: str) -> None:
    """For scripts whose outputs don't go through out() yet: refuse rather than overwrite the dark build."""
    if current() != "dark":
        raise SystemExit(f"{script}: STYLE=light isn't wired up yet (LightStyle.md, section 5); it would overwrite "
                         f"the dark build's outputs")


def out(*parts: str, style: str | None = None) -> Path:
    """An output path for the style: build/<parts> for dark, build/light/<parts> for light."""
    base = ROOT / "build" if (style or current()) == "dark" else ROOT / "build" / "light"
    return base.joinpath(*parts)


def roles() -> dict:
    global _roles
    if _roles is None:
        _roles = json.loads(ROLES.read_text(encoding="utf-8"))["roles"]
    return _roles


def value(name: str, style: str | None = None):
    r = roles().get(name)
    if r is None:
        raise SystemExit(f"design/roles.json has no role {name!r}")
    return r[style or current()]


def _drop(v, style: str) -> bool:
    if not isinstance(v, dict) or "@style" not in v:
        return False
    if v["@style"] not in STYLES:
        raise SystemExit(f'"@style": {v["@style"]!r}: use dark or light')
    return v["@style"] != style


def resolve(node, style: str | None = None):
    style = style or current()
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "@style" or _drop(v, style):
                continue
            # a list that holds only the other style's items goes with its key (light stage 5: Keys.json's light-only
            # Materials), so the style without them resolves to the file as it was; a Files entry keeps its Patches
            if isinstance(v, list) and v and k != "Patches" and all(_drop(x, style) for x in v):
                continue
            out[k] = resolve(v, style)
        return out
    if isinstance(node, list):
        return [resolve(v, style) for v in node if not _drop(v, style)]
    if isinstance(node, str) and node.startswith("@"):
        m = REF.match(node)
        if not m:
            raise SystemExit(f"{node!r} isn't a role reference (@name, lower case and hyphens)")
        return value(m.group(1), style)
    return node


def load(path, style: str | None = None):
    """A patch file (JSON) resolved for the style."""
    return resolve(json.loads(Path(path).read_text(encoding="utf-8")), style)


def references(node, out=None) -> dict:
    """{role: count} of the role references in a raw (unresolved) patch file."""
    out = {} if out is None else out
    if isinstance(node, dict):
        for v in node.values():
            references(v, out)
    elif isinstance(node, list):
        for v in node:
            references(v, out)
    elif isinstance(node, str) and node.startswith("@"):
        m = REF.match(node)
        name = m.group(1) if m else node
        out[name] = out.get(name, 0) + 1
    return out


LABELS = ("FileName", "PaneName", "MaterialName", "PropName", "GroupName", "anim", "pane")


def _label(x):
    if isinstance(x, dict):
        for k in LABELS:
            if k in x:
                return str(x[k])
    return None


def diff(a, b, path: str = "") -> list[str]:
    """Where two JSON values differ, as readable paths: list entries go by their FileName / PaneName / MaterialName /
    PropName (and their occurrence) when every entry has one, else by index."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in list(a) + [k for k in b if k not in a]:
            p = f"{path}.{k}"
            out += [f"{p}: removed"] if k not in b else [f"{p}: added {json.dumps(b[k])}"] if k not in a \
                else diff(a[k], b[k], p)
        return out
    if isinstance(a, list) and isinstance(b, list):
        la, lb = [_label(x) for x in a], [_label(x) for x in b]
        if not (all(la) and all(lb)):
            out = [f"{path}[{i}]: removed" for i in range(len(b), len(a))]
            out += [f"{path}[{i}]: added {json.dumps(b[i])}" for i in range(len(a), len(b))]
            for i in range(min(len(a), len(b))):
                out += diff(a[i], b[i], f"{path}[{i}]")
            return out

        def keyed(items, labels):
            seen, res = {}, {}
            for x, lab in zip(items, labels):
                res[(lab, seen.get(lab, 0))] = x
                seen[lab] = seen.get(lab, 0) + 1
            return res
        ka, kb = keyed(a, la), keyed(b, lb)
        out = []
        for k in list(ka) + [k for k in kb if k not in ka]:
            p = f"{path}[{k[0]}{f' #{k[1] + 1}' if k[1] else ''}]"
            out += [f"{p}: removed"] if k not in kb else [f"{p}: added"] if k not in ka else diff(ka[k], kb[k], p)
        return out
    return [] if a == b else [f"{path}: {json.dumps(a)} -> {json.dumps(b)}"]


def check(backup: Path, expect: frozenset = frozenset()) -> int:
    """expect: patch files (relative to src/themes) where dark deliberately differs from the pre-roles file: each
    difference is listed, and an expected file that doesn't differ fails."""
    fails = 0
    table = roles()
    for name, r in table.items():
        if set(r) - {"about"} != set(STYLES):
            print(f"FAIL  role {name}: needs exactly {STYLES} (+ about)")
            fails += 1
        elif type(r["dark"]) is not type(r["light"]):
            print(f"FAIL  role {name}: dark and light values of different kinds")
            fails += 1
        elif isinstance(r["dark"], str) and not all(re.fullmatch(r"[0-9A-F]{8}", r[s]) for s in STYLES):
            print(f"FAIL  role {name}: colours are 8 upper-case hex digits (AABBGGRR)")
            fails += 1
    used = {}
    files = sorted(THEMES.rglob("*.json"))
    for p in files:
        rel = p.relative_to(THEMES).as_posix()
        raw = json.loads(p.read_text(encoding="utf-8"))
        refs = references(raw)
        for k, n in refs.items():
            used[k] = used.get(k, 0) + n
        bad = sorted(k for k in refs if k not in table)
        if bad:
            print(f"FAIL  {rel}: unknown roles {bad}")
            fails += 1
            continue
        for style in STYLES:
            resolve(raw, style)  # every reference and style marker resolves
        old = backup / rel
        if not old.exists():
            print(f"new   {rel}: {sum(refs.values())} role references (no pre-roles copy to compare with)")
            continue
        dark, before = resolve(raw, "dark"), json.loads(old.read_text(encoding="utf-8"))
        same = dark == before
        if rel in expect:
            print(f"{'FAIL ' if same else 'ok   '} {rel}: dark {'= the pre-roles file, but a change was expected' if same else 'changed as expected:'}")
            for d in diff(before, dark):
                print(f"        {d}")
            fails += 1 if same else 0
            continue
        print(f"{'ok   ' if same else 'FAIL '} {rel}: dark {'=' if same else '!='} the pre-roles file"
              f"{f', {sum(refs.values())} role references' if refs else ''}")
        fails += 0 if same else 1
    unused = sorted(set(table) - set(used))
    print(f"{len(files)} patch files, {sum(used.values())} role references to {len(used)} roles; "
          f"roles not named by a patch file (generators may use them): {', '.join(unused) or 'none'}")
    print("all checks passed" if not fails else f"{fails} check(s) failed")
    return 1 if fails else 0


def main() -> None:
    args = sys.argv[1:]
    style = None
    if "--style" in args:
        k = args.index("--style")
        style = args[k + 1]
        del args[k:k + 2]
        if style not in STYLES:
            raise SystemExit(f"--style {style}: use dark or light")
    if args[:1] == ["check"]:
        expect = frozenset()
        if "--expect" in args:
            k = args.index("--expect")
            expect = frozenset(args[k + 1:])
            del args[k:]
        backup = Path(args[args.index("--backup") + 1]) if "--backup" in args else BACKUP
        unknown = sorted(e for e in expect if not (THEMES / e).is_file())
        if unknown:
            raise SystemExit(f"--expect: not patch files under src/themes: {unknown}")
        raise SystemExit(check(backup, expect))
    if args[:1] == ["show"] and len(args) == 2:
        print(json.dumps(load(args[1], style), indent=2))
    elif args[:1] == ["roles"]:
        s = style or current()
        for name, r in roles().items():
            print(f"{name:26s} {r[s]!s:10s} {r.get('about', '')}")
    elif args[:1] == ["table"]:
        s = style or current()
        print(json.dumps({name: r[s] for name, r in roles().items()}))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
