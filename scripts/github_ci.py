"""GitHub side of the installer fork (installer/, its own git repository): identity, push, CI build, download.

Reads tools/github.json, which you write yourself (tools/ never goes in git; this script never prints the token):
    {"repo": "<owner>/<name>", "token": "<fine-grained personal access token>"}
The token needs, for that one repository: Contents read and write, Workflows read and write (to push the build
workflow), Actions read (build status and downloads); Metadata read comes with it.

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
"""
import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORK = ROOT / "installer"
CONFIG = ROOT / "tools" / "github.json"
OUT = ROOT / "build" / "installer"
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


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] not in ("whoami", "setup", "push", "wait", "fetch"):
        raise SystemExit(__doc__)
    cfg = config()
    sha = args[1] if len(args) > 1 else None
    if args[0] in ("wait", "fetch") and not sha:
        sha = git("rev-parse", "main")
    {"whoami": lambda: whoami(cfg), "setup": lambda: setup(cfg), "push": lambda: push(cfg),
     "wait": lambda: wait(cfg, sha), "fetch": lambda: fetch(cfg, sha)}[args[0]]()


if __name__ == "__main__":
    main()
