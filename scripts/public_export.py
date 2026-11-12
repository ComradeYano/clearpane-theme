"""The theme's public repository (design/proposals/PublicRelease.md, section 5): exports it and pushes it.

The export is a separate folder (default: clearpane-theme next to this project) with its own git history, never this
working tree. It holds exactly what public/allowlist.txt allows, copied byte for byte: the documents in public/ land at
its root, everything else keeps its path. Nothing is rewritten on the way; private details are fixed at the source.

Before anything is committed it checks the copy: no file outside the allowlist, no file over 5 MB, and no private
word from tools/prepush_words.txt or tools/public_words.txt (the second list is for this repository only: names that
are fine in the app's history but not here). After committing (with the GitHub noreply identity the app's repository
uses) it runs scripts/prepush_check.py on the whole history, with the allowlist and both word lists.

Usage:
  python -I scripts/public_export.py export [--out DIR] [-m MESSAGE] [--dry-run]
  python -I scripts/public_export.py push [--out DIR] [-m MESSAGE]   export, then push main to tools/github.json's
                                                                      "theme_repo" (owner/name) with its token
"""
import base64
import fnmatch
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prepush_check import MAX_SIZE, allowed, load_allowlist, private_words  # noqa: E402

ALLOWLIST = ROOT / "public" / "allowlist.txt"
DOCS = ROOT / "public"  # its files land at the export's root (except the allowlist, which keeps its path)
DEFAULT_OUT = ROOT.parent / "clearpane-theme"
PUBLIC_WORDS = ROOT / "tools" / "public_words.txt"
TEXT = {".py", ".ps1", ".md", ".json", ".html", ".txt", ".patch", ".cs", ".mk", ""}
FORK = ROOT / "installer"


def git(repo: Path, *args: str, env: dict | None = None) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:2])}: {r.stderr.strip()}")
    return r.stdout.strip()


# top-level folders never walked: private, generated, or another repository; and folders skipped at any depth
SKIP_TOP = {".git", "build", "tools", "installer", "systemData", "public", "notes"}
SKIP = {".git", "__pycache__"}


def sources(patterns: list[str]) -> dict[str, Path]:
    """export path -> file in this project"""
    out: dict[str, Path] = {}
    for p in sorted(DOCS.iterdir()):
        if p.is_file():
            out["public/allowlist.txt" if p.name == "allowlist.txt" else p.name] = p
    found = []
    for top in sorted(ROOT.iterdir()):
        if top.name in SKIP_TOP or top.name in SKIP:
            continue
        if top.is_file():
            found.append(top)
            continue
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
            found += [Path(dirpath) / f for f in sorted(filenames)]
    for p in found:
        rel = p.relative_to(ROOT).as_posix()
        if p.is_file() and rel not in out and allowed(rel, patterns):
            out[rel] = p
    return out


def lint(files: dict[str, Path], patterns: list[str]) -> list[str]:
    lists = [w for w in (private_words(), private_words(PUBLIC_WORDS)) if w]
    bad = []
    for rel, src in files.items():
        if not allowed(rel, patterns):
            bad.append(f"not on the allowlist: {rel}")
        size = src.stat().st_size
        if size > MAX_SIZE:
            bad.append(f"over 5 MB ({size:,} bytes): {rel}")
        if any(w.search(rel) for w in lists):
            bad.append(f"private word in the path: {rel}")
        if Path(rel).suffix.lower() in TEXT:
            text = src.read_bytes().decode("utf-8", "replace")
            for n, line in enumerate(text.splitlines(), 1):
                if any(w.search(line) for w in lists):
                    bad.append(f"private word: {rel}:{n}")
    return bad


def export(out: Path, message: str, dry_run: bool) -> bool:
    patterns = load_allowlist(ALLOWLIST)
    files = sources(patterns)
    bad = lint(files, patterns)
    unused = [p for p in patterns if not p.startswith("!") and not any(fnmatch.fnmatchcase(r, p) for r in files)]
    print(f"{len(files)} files on the allowlist ({sum(f.stat().st_size for f in files.values()):,} bytes)")
    if unused:
        print(f"allowlist patterns that match nothing: {unused}")
    if bad:
        print(f"FAIL: {len(bad)} problem(s), nothing exported:")
        for b in bad:
            print("  " + b)
        return False
    if dry_run:
        for rel in sorted(files):
            print(f"  {rel}")
        print("dry run: nothing copied")
        return True

    out.mkdir(parents=True, exist_ok=True)
    if not (out / ".git").exists():
        git(out, "init", "-q", "-b", "main")
    # the same GitHub noreply identity as the app's repository (set there by github_ci.py setup)
    git(out, "config", "user.name", git(FORK, "config", "user.name"))
    git(out, "config", "user.email", git(FORK, "config", "user.email"))
    git(out, "config", "core.autocrlf", "false")
    for p in sorted(out.rglob("*"), reverse=True):  # files that are no longer exported
        rel = p.relative_to(out).as_posix()
        if rel.startswith(".git/") or rel == ".git":
            continue
        if p.is_file() and rel not in files:
            p.unlink()
        elif p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    for rel, src in files.items():
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            shutil.copyfile(src, dst)
    git(out, "add", "-A")
    if git(out, "status", "--porcelain"):
        msg = out / ".git" / "EXPORT_MSG"
        msg.write_bytes((message.strip() + "\n").encode("utf-8"))
        git(out, "commit", "-q", "-F", str(msg))
        print(f"committed {git(out, 'rev-parse', '--short', 'HEAD')} in {out}")
    else:
        print(f"no changes since {git(out, 'rev-parse', '--short', 'HEAD')}")
    check = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "prepush_check.py"), str(out), "--ref", "main",
                            "--allowlist", str(ALLOWLIST), "--words", str(PUBLIC_WORDS)])
    return check.returncode == 0


def push(out: Path) -> bool:
    import json
    cfg = json.loads((ROOT / "tools" / "github.json").read_text(encoding="utf-8-sig"))
    repo = cfg.get("theme_repo")
    if not repo:
        raise SystemExit('tools/github.json has no "theme_repo": create the repository (private first), give the '
                         'token access to it, and add "theme_repo": "<owner>/<name>"')
    url = f"https://github.com/{repo}.git"
    if "origin" in git(out, "remote").split():
        git(out, "remote", "set-url", "origin", url)
    else:
        git(out, "remote", "add", "origin", url)
    env = os.environ.copy()
    basic = base64.b64encode(f"x-access-token:{cfg['token']}".encode()).decode()
    env.update({"GIT_CONFIG_COUNT": "2",
                "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}",
                "GIT_CONFIG_KEY_1": "credential.helper", "GIT_CONFIG_VALUE_1": "",
                "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"})
    r = subprocess.run(["git", "-C", str(out), "push", "origin", "main"], capture_output=True, text=True, env=env)
    print((r.stdout + r.stderr).replace(cfg["token"], "***").strip())
    return r.returncode == 0


def main() -> None:
    args = sys.argv[1:]
    out = Path(args[args.index("--out") + 1]).resolve() if "--out" in args else DEFAULT_OUT
    message = args[args.index("-m") + 1] if "-m" in args else "Update from the theme project"
    if args[:1] == ["export"]:
        ok = export(out, message, "--dry-run" in args)
    elif args[:1] == ["push"]:
        ok = export(out, message, False) and push(out)
    else:
        raise SystemExit(__doc__)
    print("OK" if ok else "FAILED (see above)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
