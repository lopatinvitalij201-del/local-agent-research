"""Publish completed stages, including immutable snapshots of raw experiment data."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
OWNER = "lopatinvitalij201-del"
REPO = OWNER + "/local-agent-research"
URL = "https://github.com/" + REPO + ".git"
ARCHIVE = Path("research_archive")
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
SECRET = re.compile(rb"gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[\w]{30,}|sk-[\w-]{30,}|hf_[a-zA-Z0-9]{30,}|AKIA[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:authorization:\s*bearer\s+\S{16,}|(?:api_key|password|access_token)\s*[=:]\s*['\"][^'\"]{12,}['\"])")

def git(*args, data=None):
    return subprocess.check_output(["git", *args], input=data, env=ENV)

def check_private():
    if git("remote", "get-url", "--push", "--all", "origin").decode().splitlines() != [URL]:
        raise RuntimeError("Unexpected destination")
    query = f"protocol=https\nhost=github.com\nusername={OWNER}\n\n".encode()
    fields = dict(line.split("=", 1) for line in git("credential", "fill", data=query).decode().splitlines() if "=" in line)
    req = urllib.request.Request("https://api.github.com/repos/" + REPO,
                                 headers={"Authorization": "Bearer " + fields["password"]})
    with urllib.request.urlopen(req, timeout=25) as response:
        meta = json.load(response)
    if (meta["id"], meta["full_name"], meta["visibility"]) != (1518552577, REPO, "private"):
        raise RuntimeError("Private repository identity check failed")

def scan(name, data):
    if SECRET.search(data):
        raise RuntimeError("Inspect possible credential in " + name)

def history():
    objects = git("rev-list", "--objects", "HEAD").splitlines()
    out = git("cat-file", "--batch-check=%(objecttype) %(objectsize)", data=b"".join(x.split()[0]+b"\n" for x in objects))
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for line, info in zip(objects, out.splitlines(), strict=True):
            if info.split()[0] not in (b"blob", b"commit"):
                continue
            sha, _, name = line.partition(b" ")
            if re.search(rb"(^|/)(\.env[^/]*|id_rsa|id_ed25519)$|\.(pem|pfx|key|gguf|safetensors)$", name, re.I):
                raise RuntimeError("Unexpected file " + repr(name))
            proc.stdin.write(sha + b"\n")
            proc.stdin.flush()
            size = int(proc.stdout.readline().split()[2])
            body = proc.stdout.read(size)
            if proc.stdout.read(1) != b"\n" or len(body) != size:
                raise RuntimeError("Incomplete Git object")
            scan(str(name or sha), body)
        proc.stdin.close()

def snapshot():
    manifest = ARCHIVE / "index.json"
    old = json.loads(manifest.read_text("utf8")) if manifest.exists() else {}
    current = {}
    changes = []
    for path in sorted(Path("08_results").rglob("*")):
        if not path.is_file() or path.name == ".gitkeep":
            continue
        key = path.as_posix()
        if path.resolve() != ROOT / path or path.suffix.lower() not in {".json", ".jsonl", ".log", ".sqlite"}:
            raise RuntimeError("Review new result type or link " + key)
        body = path.read_bytes()
        scan(key, body)
        digest = hashlib.sha256(body).hexdigest()
        if old.get(key, {}).get("sha256") == digest:
            current[key] = old[key]
        else:
            changes.append((key, digest))
    if not changes:
        return []
    ARCHIVE.mkdir(exist_ok=True)
    archive = ARCHIVE / (git("rev-parse", "--short=12", "HEAD").decode().strip() + ".zip")
    tmp = archive.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for key, digest in changes:
            body = Path(key).read_bytes()
            if hashlib.sha256(body).hexdigest() != digest:
                raise RuntimeError("Result changed while archiving " + key)
            z.writestr(key, body)
            current[key] = {"sha256": digest, "archive": archive.name}
    if tmp.stat().st_size > 95 * 1024**2:
        raise RuntimeError("Split large archive before publishing")
    with zipfile.ZipFile(tmp) as z:
        for key, digest in changes:
            if hashlib.sha256(z.read(key)).hexdigest() != digest:
                raise RuntimeError("Archive verification failed")
    tmp.replace(archive)
    manifest.write_text(json.dumps({**old, **current}, ensure_ascii=False, sort_keys=True, indent=1)+"\n", "utf8")
    print("Verified raw files:", len(changes), "ZIP bytes:", archive.stat().st_size)
    return [str(archive), str(manifest)]

def publish():
    if git("branch", "--show-current").strip() != b"main":
        raise RuntimeError("Expected main")
    check_private()
    history()
    snapshot()
    index = ARCHIVE / "index.json"
    files = {str(index)}
    for row in json.loads(index.read_text("utf8")).values():
        if not re.fullmatch(r"[0-9a-f]{12,40}\.zip", row["archive"]):
            raise RuntimeError("Invalid archive name")
        files.add(str(ARCHIVE / row["archive"]))
    git("add", "--", *sorted(files))
    if git("diff", "--cached", "--name-only", "--", str(ARCHIVE)).strip():
        ENV["STAGE_SYNC_ACTIVE"] = "1"
        git("commit", "--only", "-m", "Archive verified experiment outputs for " +
            git("rev-parse", "--short", "HEAD").decode().strip(), "--", *sorted(files))
    check_private()
    head = git("rev-parse", "HEAD").strip()
    git("push", "origin", head.decode()+":refs/heads/main")
    if git("ls-remote", "origin", "refs/heads/main").split()[0] != head:
        raise RuntimeError("Remote verification failed")
    print("Verified private GitHub main", head.decode())

if __name__ == "__main__":
    if os.environ.get("STAGE_SYNC_ACTIVE") == "1":
        sys.exit(0)
    if "--hook" in sys.argv:
        if git("branch", "--show-current").strip() != b"main":
            sys.exit(0)
        paths = git("diff-tree", "--root", "--no-commit-id", "--name-only",
                    "--diff-filter=AM", "-r", "HEAD").splitlines()
        if not (any(re.fullmatch(rb"07_experiments/stage[\w.-]+\.md", p) for p in paths)
                or b"Stage-Complete:" in git("log", "-1", "--format=%B")):
            sys.exit(0)
    pending = Path(git("rev-parse", "--git-path", "stage-sync.pending").decode().strip())
    pending.write_bytes(git("rev-parse", "HEAD"))
    try:
        publish()
    except Exception:
        print("Sync incomplete. Retry with .venv/Scripts/python tools/stage_sync.py", file=sys.stderr)
        raise
    pending.unlink(missing_ok=True)

