"""Private, additive archives of remote Polytoken sessions."""

import fcntl
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def state_root(data_home, host):
    return data_home / "polytoken" / "remote-sync-v1" / host


def archive_root(data_home, host):
    return data_home / "polytoken" / "remote-sessions-v1" / host


def ensure_real_directory(path):
    if path.is_symlink():
        raise ValueError(f"Refusing symlink directory: {path}")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.is_dir():
        raise ValueError(f"Not a directory: {path}")
    os.chmod(path, 0o700)


@contextmanager
def host_lock(data_home, host, server):
    state = state_root(data_home, host)
    ensure_real_directory(state)
    lock = state / "lock"
    if lock.is_symlink():
        raise ValueError(f"Refusing symlink lock: {lock}")
    with lock.open("a+") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        identity = state / "server"
        canonical = server.removeprefix("ssh://")
        if identity.is_symlink():
            raise ValueError(f"Refusing symlink identity: {identity}")
        if identity.exists() and identity.read_text() != canonical:
            raise ValueError(f"Archive host {host!r} already belongs to {identity.read_text()!r}")
        if not identity.exists():
            atomic_write(identity, canonical.encode())
        yield state


def is_credential(name):
    return "credential" in name.lower()


def same_contents(first, second):
    if first.stat().st_size != second.stat().st_size:
        return False
    with first.open("rb") as left, second.open("rb") as right:
        while True:
            chunk = left.read(1024 * 1024)
            if chunk != right.read(1024 * 1024):
                return False
            if not chunk:
                return True


def copy_archive(stage, archive, valid_session_id, tombstones, session_id=None):
    ensure_real_directory(archive)
    updated = 0
    errors = []
    for session in sorted(stage.iterdir()):
        if session_id and session.name != session_id:
            continue
        if session.is_symlink() or not session.is_dir() or not valid_session_id(session.name):
            continue
        if (tombstones / session.name).exists():
            continue
        destination = archive / session.name
        ensure_real_directory(destination)
        for root, dirs, files in os.walk(session, followlinks=False):
            relative = Path(root).relative_to(session)
            dirs[:] = [name for name in dirs if not is_credential(name) and not (Path(root) / name).is_symlink()]
            target_dir = destination
            for part in relative.parts:
                target_dir = target_dir / part
                ensure_real_directory(target_dir)
            for name in files:
                source = Path(root) / name
                target = target_dir / name
                if is_credential(name) or source.is_symlink() or not source.is_file():
                    continue
                if target.is_symlink() or (target.exists() and not target.is_file()):
                    errors.append(f"Refusing unsafe archive path: {target}")
                    continue
                # JSONL transcripts are append-only. Never replace a longer or divergent local copy.
                if target.exists() and name.endswith(".jsonl"):
                    with source.open("rb") as incoming, target.open("rb") as existing:
                        matches = True
                        while True:
                            a, b = incoming.read(1024 * 1024), existing.read(1024 * 1024)
                            if a[:min(len(a), len(b))] != b[:min(len(a), len(b))]:
                                matches = False
                                break
                            if len(a) < 1024 * 1024 or len(b) < 1024 * 1024:
                                break
                    if not matches:
                        errors.append(f"Divergent transcript retained: {target}")
                        continue
                    if target.stat().st_size >= source.stat().st_size:
                        continue
                elif target.exists() and same_contents(source, target):
                    continue
                with tempfile.NamedTemporaryFile(dir=target_dir, delete=False) as stream:
                    temporary = Path(stream.name)
                    try:
                        with source.open("rb") as incoming:
                            shutil.copyfileobj(incoming, stream)
                        stream.flush()
                        os.fsync(stream.fileno())
                        source_stat = source.stat()
                        os.utime(temporary, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
                        os.replace(temporary, target)
                    finally:
                        temporary.unlink(missing_ok=True)
                updated += 1
    return updated, errors


def remove_local_session(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def sync(data_home, host, server, remote, valid_session_id, session_id=None):
    with host_lock(data_home, host, server) as state:
        status_path = state / "status.json"
        try:
            stage = state / "stage"
            ensure_real_directory(stage)
            tombstones = state / "tombstones"
            ensure_real_directory(tombstones)
            forgotten = [entry.name for entry in tombstones.iterdir() if valid_session_id(entry.name)]
            saved = archive_root(data_home, host)
            if saved.is_symlink():
                raise ValueError(f"Refusing symlink directory: {saved}")
            for sid in forgotten:
                remove_local_session(stage / sid)
                remove_local_session(saved / sid)
            if session_id and session_id in forgotten:
                raise RuntimeError(f"Session {session_id} was forgotten locally")
            target, ssh_options, remote_path = remote()
            # The staging mirror can be deleted/rebuilt; the archive itself is never a delete target.
            source = remote_path.rstrip("/")
            user, separator, hostname = target.rpartition("@")
            if not separator:
                hostname = target
            rsync_target = f"[{hostname}]" if ":" in hostname else hostname
            if separator:
                rsync_target = f"{user}@{rsync_target}"
            command = [
                "rsync", "-rtc", "--delete", "--no-links",
                "--exclude=*[Cc][Rr][Ee][Dd][Ee][Nn][Tt][Ii][Aa][Ll]*", "-e",
                " ".join(shlex.quote(arg) for arg in [
                    "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", *ssh_options]),
                f"{rsync_target}:{shlex.quote(source + '/')}", str(stage) + "/",
            ]
            if session_id:
                # Select from the root rather than following a session directory symlink.
                command[3:3] = [f"--include=/{session_id}/", "--exclude=/*"]
            else:
                command[3:3] = [f"--exclude=/{sid}/" for sid in forgotten]
            result = subprocess.run(command, capture_output=True, text=True, timeout=300)
            if result.returncode:
                raise RuntimeError(f"rsync failed ({result.returncode}): {result.stderr.strip()}")
            if session_id and not (stage / session_id).is_dir():
                raise RuntimeError(f"Remote session {session_id} not found")
            updated, errors = copy_archive(stage, archive_root(data_home, host), valid_session_id, tombstones, session_id)
            if errors:
                raise RuntimeError("; ".join(errors))
            status = {"last_success": datetime.now(timezone.utc).isoformat(), "last_error": None}
            atomic_write(status_path, json.dumps(status).encode())
            return updated
        except Exception as exc:
            try:
                old = json.loads(status_path.read_text()) if status_path.exists() else {}
                atomic_write(status_path, json.dumps({"last_success": old.get("last_success"), "last_error": str(exc),
                                                      "last_attempt": datetime.now(timezone.utc).isoformat()}).encode())
            except (OSError, ValueError):
                pass
            raise


def forget_locked(data_home, host, state, session_id):
    roots = (archive_root(data_home, host), state / "stage")
    for root in roots:
        if root.is_symlink():
            raise ValueError(f"Refusing symlink directory: {root}")
    tombstones = state / "tombstones"
    ensure_real_directory(tombstones)
    atomic_write(tombstones / session_id, datetime.now(timezone.utc).isoformat().encode())
    for root in roots:
        remove_local_session(root / session_id)


def forget(data_home, host, server, session_id):
    with host_lock(data_home, host, server) as state:
        forget_locked(data_home, host, state, session_id)


def prune(data_home, host, server, days, dry_run, valid_session_id):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = []
    with host_lock(data_home, host, server) as state:
        archive = archive_root(data_home, host)
        if not archive.exists():
            return result
        if archive.is_symlink():
            raise ValueError(f"Refusing symlink archive: {archive}")
        for session in sorted(archive.iterdir()):
            if session.is_symlink() or not session.is_dir() or not valid_session_id(session.name):
                continue
            metadata = session / "session.json"
            if metadata.is_symlink():
                continue
            try:
                data = json.loads(metadata.read_text())
                timestamp = data.get("last_activity_at") or data.get("created_at")
                activity = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                if activity.tzinfo is None:
                    continue
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            if activity < cutoff:
                result.append(session.name)
                if not dry_run:
                    forget_locked(data_home, host, state, session.name)
    return result
