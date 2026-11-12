"""Pre-push check for a git repository about to be pushed to GitHub (the installer fork now, the theme's public
repository later). Exits 1 if anything that must never leave this PC is in what would be pushed, history included.

Everything reachable from the ref being pushed (upstream history included):
  - Nintendo file formats, by content (Yaz0, SARC, FLYT, FLAN, FLIM, BNTX, FRES, NSO0, PFS0, MsgStdBn, MsgPrjBn, the
    installer's BFTTF header) and by extension (.szs .sarc .bflyt .bflan .bflim .bntx .bfres .msbt .msbp .nca .nsp
    .xci .nso .bfttf .bfsar), except blobs in ALLOW (with the reason they're not Nintendo's).
Only what we add (objects and commits not reachable from --base, i.e. not upstream's):
  - any file over 5 MB (upstream's history has its own build outputs: a linker map, compiled libraries);
  - forbidden paths: systemData/, build/, tools/, design/panes/, design/proposals/, design/reference/, notes/,
    CLAUDE.md, PLAN.md, PROGRESS.md, prod.keys / title.keys, deploy.json, github.json;
  - forbidden text on added lines (per commit, so something added then removed is still found) and in commit
    messages: private IPv4 addresses, Windows / macOS user folders, email addresses other than GitHub's and
    Anthropic's noreply ones, console key names (header_key, key_area_key, titlekek, master_key, ...), and
    32+ hex digits after "=" (key-file lines);
  - commit author / committer emails that aren't GitHub noreply addresses;
  - (stage 5) private words from tools/prepush_words.txt (git-ignored, one word or phrase per line, # comments): whole
    words, any case, in added lines, commit messages and paths;
  - (stage 5) image metadata: text, time and EXIF chunks in PNG files, EXIF / XMP (APP1) segments in JPEG files.
With --allowlist <file> (the theme repository, built by scripts/public_export.py): every path in the whole history must
match one of its glob patterns, and no archive (.nxtheme .zip .7z .rar .tar .gz) may be anywhere in it. --words <file>:
a second private word list, for that repository only.
Nothing it finds is printed beyond the file, line number and the kind of finding (no values).

Usage: python -I scripts/prepush_check.py <repo> [--ref main] [--base <upstream commit>] [--allowlist <file>]
       [--words <file>]
"""
import fnmatch
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORDS_FILE = ROOT / "tools" / "prepush_words.txt"
ARCHIVE_EXT = {".nxtheme", ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".xz", ".bz2"}
MAX_SIZE = 5 * 1024 * 1024
NINTENDO_EXT = {".szs", ".sarc", ".bflyt", ".bflan", ".bflim", ".bntx", ".bfres", ".msbt", ".msbp", ".nca", ".nsp",
                ".xci", ".nso", ".bfttf", ".bfsar", ".bcsar", ".zs"}
MAGIC = {b"Yaz0": "Yaz0", b"SARC": "SARC", b"FLYT": "layout (FLYT)", b"FLAN": "animation (FLAN)",
         b"BNTX": "texture archive (BNTX)", b"FRES": "model (FRES)", b"NSO0": "program (NSO)", b"PFS0": "PFS0",
         b"MsgStdBn": "message (MSBT)", b"MsgPrjBn": "message project (MSBP)",
         bytes.fromhex("36f81a1e"): "system font (BFTTF)"}
# blobs in upstream history that look like a Nintendo format but aren't Nintendo's (checked by hand)
ALLOW = {
    "08b6a7f449c7fb66814bf0fec6d5fe1657cae7d1": "exelix's synthetic 468-byte test layout (layout 'test', one pane)",
    "0b025bee17095abc427a8b6520cf008f05faf20f": "NXThemes Installer's own program (homebrew NSO; its strings name it), "
                                                "committed and removed by exelix on 2018-12-14",
}
FORBIDDEN_TOP = ("systemdata/", "build/", "tools/", "design/panes/", "design/proposals/", "design/reference/",
                 "notes/")
FORBIDDEN_NAMES = {"claude.md", "plan.md", "progress.md", "prod.keys", "title.keys", "dev.keys", "deploy.json",
                   "github.json"}
TEXT_RULES = [
    ("private IPv4 address", re.compile(r"(?<![\d.])(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}"
                                       r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?![\d.])")),
    ("user folder path", re.compile(r"[A-Za-z]:[\\/]+Users[\\/]|/Users/[^/\s]+/|/home/[^/\s]+/", re.I)),
    ("console key name", re.compile(r"header_key|key_area_key|titlekek|title_kek|master_key|package2_key|"
                                    r"eticket_rsa|aes_kek_generation|bis_key", re.I)),
    # key material is 32 or 64 hex digits (or longer); exactly 40 is a SHA-1 (a git commit, a build ID), not a key
    ("hex key value", re.compile(r"=\s*(?![0-9A-Fa-f]{40}\b)[0-9A-Fa-f]{32,}\b")),
]
# this file spells out the patterns it looks for: the text rules above don't apply to its own lines (the email, word
# and every other check still do)
SELF = {"scripts/prepush_check.py"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
OK_EMAIL = re.compile(r"(?:\d+\+)?[A-Za-z0-9-]+@users\.noreply\.github\.com|noreply@github\.com|noreply@anthropic\.com",
                      re.I)


def git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    r = subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def objects(repo: Path, *revs: str) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for line in git(repo, "rev-list", "--objects", *revs).decode("utf-8", "replace").splitlines():
        sha, _, path = line.partition(" ")
        out.setdefault(sha, set())
        if path:
            out[sha].add(path)
    return out


def blob_info(repo: Path, shas: list[str]) -> dict[str, int]:
    """size of every blob among shas"""
    data = git(repo, "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
               data="\n".join(shas).encode() + b"\n")
    sizes = {}
    for line in data.decode().splitlines():
        sha, kind, size = line.split()
        if kind == "blob":
            sizes[sha] = int(size)
    return sizes


def blob_heads(repo: Path, shas: list[str]) -> dict[str, tuple[bytes, bytes]]:
    """(first 16 bytes, last 40 bytes) of each blob, streamed through one cat-file --batch"""
    p = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE)
    out = {}
    try:
        for sha in shas:
            p.stdin.write(sha.encode() + b"\n")
            p.stdin.flush()
            header = p.stdout.readline().split()
            size = int(header[2])
            body = p.stdout.read(size)
            p.stdout.read(1)  # trailing newline
            out[sha] = (body[:16], body[-40:])
    finally:
        p.stdin.close()
        p.wait()
    return out


def kind_of(head: bytes, tail: bytes) -> str | None:
    for magic, name in MAGIC.items():
        if head.startswith(magic):
            return name
    if b"FLIM" in tail:
        return "texture (FLIM)"
    return None


def private_words(path: Path = WORDS_FILE) -> re.Pattern | None:
    """A word list (tools/prepush_words.txt by default): whole words or phrases, any case; None if the file is missing
    or empty."""
    if not path.exists():
        return None
    words = [w.strip() for w in path.read_text(encoding="utf-8-sig").splitlines()
             if w.strip() and not w.strip().startswith("#")]
    if not words:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(w) for w in words) + r")(?![A-Za-z0-9])", re.I)


def blob(repo: Path, sha: str) -> bytes:
    return git(repo, "cat-file", "blob", sha)


def image_metadata(data: bytes) -> str | None:
    """The kind of metadata an image carries (names, folders, places, times), or None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        pos = 8
        while pos + 8 <= len(data):
            n, kind = struct.unpack(">I4s", data[pos:pos + 8])
            if kind in (b"tEXt", b"iTXt", b"zTXt", b"tIME", b"eXIf"):
                return f"PNG {kind.decode()} chunk"
            pos += 12 + n
        return None
    if data[:2] == b"\xff\xd8":
        pos = 2
        while pos + 4 <= len(data) and data[pos] == 0xFF:
            marker = data[pos + 1]
            if marker in (0xD9, 0xDA):  # end of image / start of scan: no more metadata segments
                break
            length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
            if marker == 0xE1:
                return "JPEG EXIF / XMP segment"
            pos += 2 + length
    return None


def load_allowlist(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")]


def allowed(path: str, patterns: list[str]) -> bool:
    """On the allowlist: a pattern matches and no "!" pattern takes it out again."""
    if any(p.startswith("!") and fnmatch.fnmatchcase(path, p[1:]) for p in patterns):
        return False
    return any(not p.startswith("!") and fnmatch.fnmatchcase(path, p) for p in patterns)


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    repo = Path(args[0]).resolve()
    ref = args[args.index("--ref") + 1] if "--ref" in args else "HEAD"
    base = args[args.index("--base") + 1] if "--base" in args else None
    allow_list = load_allowlist(Path(args[args.index("--allowlist") + 1])) if "--allowlist" in args else None
    lists = [private_words()] + ([private_words(Path(args[args.index("--words") + 1]))] if "--words" in args else [])
    if lists[0] is None:
        print(f"note: no private words to look for ({WORDS_FILE.relative_to(ROOT)} missing or empty)")
    lists = [w for w in lists if w]

    class Words:  # every word list at once
        @staticmethod
        def search(text: str) -> bool:
            return any(w.search(text) for w in lists)
    words = Words() if lists else None
    problems: list[str] = []

    # 1. whole history: Nintendo formats and big files
    allobj = objects(repo, ref)
    sizes = blob_info(repo, list(allobj))
    heads = blob_heads(repo, sorted(sizes))
    for sha, size in sorted(sizes.items()):
        paths = sorted(allobj.get(sha, ())) or ["?"]
        where = ", ".join(paths[:3]) + (" ..." if len(paths) > 3 else "")
        if sha in ALLOW:
            continue
        kind = kind_of(*heads[sha])
        ext = {Path(p).suffix.lower() for p in paths} & NINTENDO_EXT
        if kind or ext:
            problems.append(f"Nintendo format ({kind or ', '.join(sorted(ext))}): {where}  [{sha[:12]}]")
        if allow_list is not None:
            for p in paths:
                if not allowed(p, allow_list):
                    problems.append(f"not on the allowlist: {p}")
                if Path(p).suffix.lower() in ARCHIVE_EXT:
                    problems.append(f"an archive: {p}")
    print(f"history: {len(sizes)} files checked for Nintendo formats"
          + (f" and against the allowlist ({len(allow_list)} patterns)" if allow_list is not None else ""))

    # 2. what we add on top of the base
    revs = [ref] + ([f"^{base}"] if base else [])
    ours = objects(repo, *revs)
    for sha, paths in sorted(ours.items()):
        if sizes.get(sha, 0) > MAX_SIZE:
            problems.append(f"file over 5 MB ({sizes[sha]:,} bytes): {', '.join(sorted(paths))}  [{sha[:12]}]")
        for p in paths:
            low = p.lower()
            if low.startswith(FORBIDDEN_TOP) or Path(low).name in FORBIDDEN_NAMES:
                problems.append(f"forbidden path: {p}")
            if words and words.search(p):
                problems.append(f"private word in a path: {p}")
        if sha in sizes and {Path(p).suffix.lower() for p in paths} & {".png", ".jpg", ".jpeg"}:
            meta = image_metadata(blob(repo, sha))
            if meta:
                problems.append(f"image metadata ({meta}): {', '.join(sorted(paths))}  [{sha[:12]}]")
    commits = git(repo, "rev-list", *revs).decode().split()
    for c in commits:
        meta = git(repo, "show", "-s", "--format=%ae%x00%ce%x00%B", c).decode("utf-8", "replace")
        ae, ce, msg = meta.split("\x00", 2)
        for who, mail in (("author", ae), ("committer", ce)):
            if not OK_EMAIL.fullmatch(mail.strip()):
                problems.append(f"commit {c[:12]}: {who} email isn't a GitHub noreply address")
        diff = git(repo, "show", "--format=", "-U0", "--no-color", "--no-ext-diff", c).decode("utf-8", "replace")
        current, lineno = "?", 0
        for line in diff.splitlines():
            if line.startswith("+++ "):
                current = line[6:] if line.startswith("+++ b/") else line[4:]
                continue
            if line.startswith("@@"):
                m = re.search(r"\+(\d+)", line)
                lineno = int(m.group(1)) if m else 0
                continue
            if line.startswith("+"):
                for name, rx in TEXT_RULES:
                    if current not in SELF and rx.search(line):
                        problems.append(f"commit {c[:12]} {current}:{lineno}: {name}")
                for m in EMAIL.finditer(line):
                    if not OK_EMAIL.fullmatch(m.group(0)):
                        problems.append(f"commit {c[:12]} {current}:{lineno}: email address")
                if words and words.search(line):
                    problems.append(f"commit {c[:12]} {current}:{lineno}: private word")
                lineno += 1
        for text in msg.splitlines():
            for name, rx in TEXT_RULES:
                if rx.search(text):
                    problems.append(f"commit {c[:12]} message: {name}")
            for m in EMAIL.finditer(text):
                if not OK_EMAIL.fullmatch(m.group(0)):
                    problems.append(f"commit {c[:12]} message: email address")
            if words and words.search(text):
                problems.append(f"commit {c[:12]} message: private word")
    print(f"ours: {len(commits)} commits, {len(ours)} new objects checked"
          + ("" if base else " (no --base: every commit counts as ours)"))

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        for p in problems:
            print("  " + p)
        sys.exit(1)
    print("OK: nothing private or Nintendo's in what would be pushed")


if __name__ == "__main__":
    main()
