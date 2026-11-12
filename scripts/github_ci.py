"""GitHub side of the installer fork (installer/, its own git repository): identity, push, CI build, download.

Reads tools/github.json, which you write yourself (tools/ never goes in git; this script never prints the token):
    {"repo": "<owner>/<name>", "token": "<fine-grained personal access token>"}
The token needs, for that one repository: Contents read and write (pushes and draft releases), Workflows read and
write (to push the build workflow), Actions read (build status and downloads); Metadata read comes with it.

Usage: python -I scripts/github_ci.py <command>
  whoami      the token's account, the repository, and the noreply identity commits will use
  setup       installer/: remote "upstream" = exelix's repository, "origin" = yours (no token in the URL), commit
              identity = your GitHub noreply address, branch main
  push        scripts/prepush_check.py on main and the patch set's audit (patchset.py verify), then push main (the
              token travels in an environment-only header)
  wait [SHA]  wait for the Clearpane workflow run of SHA (default: main's head) and print its result; on a failure,
              the failing step's log tail
  fetch [SHA] download that run's artifact to build/installer/<sha12>/, copy Clearpane.nro to build/installer/, and
              the boot guard on its own (ThemeSysmodule.nsp, toolbox.json) and its test app (ClearpaneGuardTest.nro)
              when the build has them (stage 4 on)
  release TAG [--dry-run]
              stage 5: a DRAFT release TAG (v1.0.0) on main's head, never published (you publish it on GitHub).
              Checks first: main is pushed, build/installer/Clearpane.nro is main's checked build (`fetch`,
              nro_check.py), TAG is the fork's APP_VERSION, and the notes (design/release/TAG.md) pass the push
              check's text rules and both private-word lists. Writes build/release/TAG/ (Clearpane.nro,
              SHA256SUMS.txt, notes.md) and uploads the two files; run again to replace a draft's text and files.
              --dry-run: every check, the folder, and what it would do, with nothing sent to GitHub but reads.
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepush_check  # noqa: E402  (the push check's text rules, for the release notes)

ROOT = Path(__file__).resolve().parent.parent
FORK = ROOT / "installer"
CONFIG = ROOT / "tools" / "github.json"
OUT = ROOT / "build" / "installer"
NOTES = ROOT / "design" / "release"  # release notes, one Markdown file per tag (they become the release's text)
RELEASES = ROOT / "build" / "release"
PUBLIC_WORDS = ROOT / "tools" / "public_words.txt"
UPSTREAM_URL = "https://github.com/exelix11/SwitchThemeInjector.git"
UPSTREAM_BASE = "66ccc56c6370908cbc1b09059122004cbb6ee605"
WORKFLOW = ".github/workflows/clearpane.yml"
API = "https://api.github.com"
EXTRAS = ("ThemeSysmodule.nsp", "toolbox.json", "ClearpaneGuardTest.nro")  # stage 4: the boot guard and its test app


def config() -> dict:
    if not CONFIG.exists():
        raise SystemExit(f"{CONFIG.relative_to(ROOT)} missing: create it with your repository and token "
                         '({"repo": "<owner>/<name>", "token": "..."})')
    raw = CONFIG.read_bytes()
    # Notepad may add a byte-order mark, or save as UTF-16 ("Unicode")
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    try:
        cfg = json.loads(text)
    except json.JSONDecodeError as e:
        raise SystemExit(f"{CONFIG.relative_to(ROOT)} isn't valid JSON (line {e.lineno}, column {e.colno}); "
                         'expected {"repo": "<owner>/<name>", "token": "..."}') from None
    repo = str(cfg.get("repo", "")).strip()
    for prefix in ("https://github.com/", "http://github.com/", "github.com/"):
        if repo.lower().startswith(prefix):
            repo = repo[len(prefix):]
    repo = repo.removesuffix(".git").strip("/")
    cfg["repo"], cfg["token"] = repo, str(cfg.get("token", "")).strip()
    if repo.count("/") != 1 or not cfg["token"]:
        raise SystemExit(f"{CONFIG.relative_to(ROOT)} needs \"repo\" (<owner>/<name>) and \"token\"")
    return cfg


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(cfg: dict, path: str, raw: bool = False):
    """GET an API path; raw=True returns bytes, following a redirect without the token (downloads, logs)."""
    req = urllib.request.Request(path if path.startswith("http") else API + path, headers={
        "Authorization": f"Bearer {cfg['token']}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "clearpane-build"})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=60) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and raw:
            with urllib.request.urlopen(urllib.request.Request(e.headers["Location"], headers={
                    "User-Agent": "clearpane-build"}), timeout=300) as r:
                return r.read()
        detail = e.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"GitHub API {path}: HTTP {e.code} {detail}") from None
    return body if raw else json.loads(body or b"null")


def git(*args: str, env: dict | None = None, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(FORK), *args], capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def identity(cfg: dict) -> tuple[str, str]:
    me = api(cfg, "/user")
    return me["login"], f"{me['id']}+{me['login']}@users.noreply.github.com"


def whoami(cfg: dict) -> None:
    login, email = identity(cfg)
    repo = api(cfg, f"/repos/{cfg['repo']}")
    print(f"account {login}; commits will use {login} <{email}>")
    print(f"repository {repo['full_name']}: {'private' if repo['private'] else 'PUBLIC'}, "
          f"default branch {repo.get('default_branch') or '(empty repository)'}")


def setup(cfg: dict) -> None:
    login, email = identity(cfg)
    remotes = git("remote").split()
    if "upstream" not in remotes:
        if "origin" in remotes and git("remote", "get-url", "origin") == UPSTREAM_URL:
            git("remote", "rename", "origin", "upstream")
        else:
            git("remote", "add", "upstream", UPSTREAM_URL)
    url = f"https://github.com/{cfg['repo']}.git"
    if "origin" in git("remote").split():
        git("remote", "set-url", "origin", url)
    else:
        git("remote", "add", "origin", url)
    git("config", "user.name", login)
    git("config", "user.email", email)
    if not git("branch", "--list", "main"):
        git("checkout", "-b", "main")
    print(f"installer/: origin {url}, upstream {UPSTREAM_URL}, identity {login} <{email}>, "
          f"branch {git('branch', '--show-current')}")


def push(cfg: dict) -> None:
    check = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "prepush_check.py"), str(FORK),
                            "--ref", "main", "--base", UPSTREAM_BASE])
    if check.returncode != 0:
        raise SystemExit("pre-push check failed: nothing pushed")
    # Stage 5: the deltas and parts are compressed, so the push check can't see inside them; the patch set's audit
    # (every delta rebuilds the bundle and carries no stretch of an original; the parts carry no animation data) can.
    # It needs the private bundle, so pushes happen from this PC.
    audit = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "patchset.py"), "verify"])
    if audit.returncode != 0:
        raise SystemExit("patch set audit failed: nothing pushed")
    env = os.environ.copy()
    basic = base64.b64encode(f"x-access-token:{cfg['token']}".encode()).decode()
    env.update({"GIT_CONFIG_COUNT": "2",
                "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}",
                "GIT_CONFIG_KEY_1": "credential.helper", "GIT_CONFIG_VALUE_1": "",
                "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"})
    r = subprocess.run(["git", "-C", str(FORK), "push", "origin", "main"], capture_output=True, text=True, env=env)
    out = (r.stdout + r.stderr).replace(cfg["token"], "***")
    print(out.strip())
    if r.returncode != 0:
        raise SystemExit("push failed")
    print(f"pushed main at {git('rev-parse', 'main')[:12]}")


def find_run(cfg: dict, sha: str) -> dict | None:
    runs = api(cfg, f"/repos/{cfg['repo']}/actions/runs?head_sha={sha}&per_page=20").get("workflow_runs", [])
    runs = [r for r in runs if (r.get("path") or "").split("@")[0] == WORKFLOW or r.get("name") == "Clearpane"]
    return max(runs, key=lambda r: r["run_number"]) if runs else None


def wait(cfg: dict, sha: str, limit: float = 1800) -> dict:
    deadline, last = time.monotonic() + limit, None
    while True:
        run = find_run(cfg, sha)
        state = (run["status"], run.get("conclusion")) if run else ("not started", None)
        if state != last:
            print(f"  {time.strftime('%H:%M:%S')} build {sha[:12]}: {state[0]}"
                  + (f" ({state[1]})" if state[1] else ""), flush=True)
            last = state
        if run and run["status"] == "completed":
            break
        if time.monotonic() > deadline:
            raise SystemExit(f"no finished build after {int(limit)} s")
        time.sleep(20)
    if run["conclusion"] != "success":
        for job in api(cfg, f"/repos/{cfg['repo']}/actions/runs/{run['id']}/jobs").get("jobs", []):
            bad = [s["name"] for s in job.get("steps", []) if s.get("conclusion") == "failure"]
            if job.get("conclusion") == "failure":
                print(f"failed job {job['name']}, step(s): {', '.join(bad) or '?'}")
                log = api(cfg, f"/repos/{cfg['repo']}/actions/jobs/{job['id']}/logs", raw=True)
                tail = log.decode("utf-8", "replace").splitlines()[-80:]
                print("\n".join(tail))
        raise SystemExit(f"build {run['conclusion']}: {run['html_url']}")
    print(f"build succeeded: {run['html_url']}")
    return run


def fetch(cfg: dict, sha: str) -> None:
    run = find_run(cfg, sha)
    if not run or run.get("conclusion") != "success":
        raise SystemExit(f"no successful build for {sha[:12]} (run `wait` first)")
    arts = api(cfg, f"/repos/{cfg['repo']}/actions/runs/{run['id']}/artifacts").get("artifacts", [])
    art = next((a for a in arts if a["name"] == "Clearpane" and not a.get("expired")), None)
    if not art:
        raise SystemExit("the build has no Clearpane artifact")
    data = api(cfg, art["archive_download_url"], raw=True)
    dest = OUT / sha[:12]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            if "/" in n or "\\" in n or n.startswith("."):
                raise SystemExit(f"unexpected file in the artifact: {n}")
            (dest / n).write_bytes(z.read(n))
    nro = dest / "Clearpane.nro"
    if not nro.exists() or nro.read_bytes()[0x10:0x14] != b"NRO0":
        raise SystemExit("the artifact has no valid Clearpane.nro")
    shutil.copyfile(nro, OUT / "Clearpane.nro")
    info = {"sha": sha, "run": run["html_url"], "size": nro.stat().st_size,
            "sha256": hashlib.sha256(nro.read_bytes()).hexdigest(), "fetched": time.strftime("%Y-%m-%d %H:%M:%S"),
            "extras": {}}
    for name in EXTRAS:
        src = dest / name
        if src.exists():
            shutil.copyfile(src, OUT / name)
            data = src.read_bytes()
            info["extras"][name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        elif (OUT / name).exists():
            (OUT / name).unlink()  # never leave an older build's copy next to this one
    (OUT / "latest.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(f"build/installer/Clearpane.nro  {info['size']:,} bytes  sha256 {info['sha256'][:16]}  (commit {sha[:12]})")
    for name, e in info["extras"].items():
        print(f"build/installer/{name}  {e['size']:,} bytes  sha256 {e['sha256'][:16]}")


def send(cfg: dict, method: str, url: str, body=None, content_type: str = "application/json",
         missing_ok: bool = False):
    """An API call with a method or body (or a GET that may find nothing: missing_ok returns None on 404). JSON in and
    out; bytes go out as they are (release files). Redirects aren't followed, so the token never leaves GitHub's API."""
    data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
    headers = {"Authorization": f"Bearer {cfg['token']}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "clearpane-build"}
    if data is not None:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url if url.startswith("http") else API + url, data=data, method=method,
                                 headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=600) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        if missing_ok and e.code == 404:
            return None
        detail = e.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"GitHub API {method} {url.split('?')[0]}: HTTP {e.code} {detail}") from None
    return json.loads(raw) if raw else None


def text_findings(text: str) -> list[str]:
    """The push check's rules for added text, on text that will be public (release notes): kinds only, no values."""
    found = [name for name, rule in prepush_check.TEXT_RULES if rule.search(text)]
    if any(not prepush_check.OK_EMAIL.fullmatch(m.group(0)) for m in prepush_check.EMAIL.finditer(text)):
        found.append("email address")
    for path in (prepush_check.WORDS_FILE, PUBLIC_WORDS):
        words = prepush_check.private_words(path)
        if words is not None and words.search(text):
            found.append(f"a word from tools/{path.name}")
    return found


def tag_commit(cfg: dict, tag: str) -> str | None:
    """The commit an existing tag points to, or None if there's no such tag."""
    ref = send(cfg, "GET", f"/repos/{cfg['repo']}/git/ref/tags/{urllib.parse.quote(tag)}", missing_ok=True)
    if not ref:
        return None
    obj = ref["object"]
    while obj["type"] == "tag":  # an annotated tag: follow it to its commit
        obj = send(cfg, "GET", f"/repos/{cfg['repo']}/git/tags/{obj['sha']}")["object"]
    return obj["sha"]


def release(cfg: dict, tag: str, dry_run: bool) -> None:
    m = re.fullmatch(r"v(\d+\.\d+\.\d+)", tag)
    if not m:
        raise SystemExit(f"{tag}: a release tag looks like v1.0.0")
    version = m.group(1)
    makefile = (FORK / "SwitchThemesNX" / "Makefile").read_text(encoding="utf-8")
    want = re.search(r"^APP_VERSION\s*:=\s*(\S+)", makefile, re.M)
    if not want or want.group(1) != version:
        raise SystemExit(f"{tag} isn't the fork's APP_VERSION ({want.group(1) if want else 'none'})")

    # the build: main's head, pushed, fetched and checked
    head = git("rev-parse", "main")
    pushed = api(cfg, f"/repos/{cfg['repo']}/branches/main")["commit"]["sha"]
    if pushed != head:
        raise SystemExit(f"main ({head[:12]}) isn't what GitHub has ({pushed[:12]}): `make installer-push` first")
    latest = json.loads((OUT / "latest.json").read_text(encoding="utf-8")) if (OUT / "latest.json").exists() else {}
    if latest.get("sha") != head:
        raise SystemExit(f"build/installer/Clearpane.nro isn't main's build ({head[:12]}): `make installer-build`")
    nro = (OUT / "Clearpane.nro").read_bytes()
    digest = hashlib.sha256(nro).hexdigest()
    if digest != latest.get("sha256"):
        raise SystemExit("build/installer/Clearpane.nro changed since it was fetched: `make installer-build` again")
    check = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "nro_check.py"), str(OUT / "Clearpane.nro")],
                           capture_output=True, text=True)
    if check.returncode != 0:
        print(check.stdout.strip())
        raise SystemExit("nro_check.py found a mismatch: nothing released")

    # the notes: they become public, so the push check's text rules and both word lists apply
    notes_file = NOTES / f"{tag}.md"
    if not notes_file.exists():
        raise SystemExit(f"no release notes: write {notes_file.relative_to(ROOT).as_posix()} first")
    notes = notes_file.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip() + "\n"
    found = text_findings(notes)
    if found:
        raise SystemExit(f"{notes_file.relative_to(ROOT).as_posix()}: {', '.join(found)} (values not shown); "
                         "nothing released")

    folder = RELEASES / tag
    folder.mkdir(parents=True, exist_ok=True)
    sums = f"{digest}  Clearpane.nro\n".encode()
    files = {"Clearpane.nro": nro, "SHA256SUMS.txt": sums}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    (folder / "notes.md").write_bytes(notes.encode())
    print(f"{tag}: commit {head[:12]}, Clearpane.nro {len(nro):,} bytes sha256 {digest}")
    print(f"files in build/release/{tag}/: Clearpane.nro, SHA256SUMS.txt, notes.md ({len(notes):,} characters)")

    # GitHub: the tag must be free or on this commit, and a release for it must still be a draft
    on = tag_commit(cfg, tag)
    if on and on != head:
        raise SystemExit(f"tag {tag} already exists on {on[:12]}, not {head[:12]}: nothing released")
    existing = next((r for r in api(cfg, f"/repos/{cfg['repo']}/releases?per_page=100") if r["tag_name"] == tag), None)
    if existing and not existing["draft"]:
        raise SystemExit(f"{tag} is already published ({existing['html_url']}): nothing changed")
    fields = {"tag_name": tag, "target_commitish": head, "name": f"Clearpane {version}", "body": notes,
              "draft": True, "prerelease": False}
    if dry_run:
        print(f"dry run: would {'update the draft' if existing else 'create a draft'} {fields['name']!r} for {tag} "
              f"on {head[:12]} and upload {', '.join(files)}; nothing sent")
        return
    if existing:
        rel = send(cfg, "PATCH", f"/repos/{cfg['repo']}/releases/{existing['id']}", fields)
    else:
        rel = send(cfg, "POST", f"/repos/{cfg['repo']}/releases", fields)
    if not rel.get("draft"):
        raise SystemExit(f"GitHub didn't keep {tag} a draft: {rel.get('html_url')}")
    upload = rel["upload_url"].split("{")[0]
    for name, data in files.items():
        for a in rel.get("assets", []):
            if a["name"] == name:
                send(cfg, "DELETE", f"/repos/{cfg['repo']}/releases/assets/{a['id']}")
        asset = send(cfg, "POST", f"{upload}?name={urllib.parse.quote(name)}", data,
                     content_type="application/octet-stream")
        if asset.get("size") != len(data):
            raise SystemExit(f"{name}: GitHub has {asset.get('size')} bytes, not {len(data)}")
        if asset.get("digest") and asset["digest"] != "sha256:" + hashlib.sha256(data).hexdigest():
            raise SystemExit(f"{name}: GitHub's SHA-256 differs from the file's")
        print(f"  uploaded {name} ({len(data):,} bytes)")
    print(f"draft release {tag} ({'updated' if existing else 'new'}): {rel['html_url']}")
    print("Not published: open it on GitHub, read it, and press Publish release yourself.")


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] not in ("whoami", "setup", "push", "wait", "fetch", "release"):
        raise SystemExit(__doc__)
    cfg = config()
    if args[0] == "release":
        tags = [a for a in args[1:] if not a.startswith("--")]
        if len(tags) != 1:
            raise SystemExit("usage: github_ci.py release TAG [--dry-run]")
        release(cfg, tags[0], "--dry-run" in args)
        return
    sha = args[1] if len(args) > 1 else None
    if args[0] in ("wait", "fetch") and not sha:
        sha = git("rev-parse", "main")
    {"whoami": lambda: whoami(cfg), "setup": lambda: setup(cfg), "push": lambda: push(cfg),
     "wait": lambda: wait(cfg, sha), "fetch": lambda: fetch(cfg, sha)}[args[0]]()


if __name__ == "__main__":
    main()
