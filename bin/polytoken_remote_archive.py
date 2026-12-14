"""Private, additive archives of remote Polytoken sessions."""

import fcntl
import json
import os
import shlex
import shutil
import stat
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


def managed_directory(data_home, path, create=False):
    """Check each component below the trusted data home before using it."""
    current = data_home
    for part in path.relative_to(data_home).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Refusing symlink directory: {current}")
        if create:
            ensure_real_directory(current)
        elif current.exists() and not current.is_dir():
            raise ValueError(f"Not a directory: {current}")


def read_host_state(data_home, host, server):
    state = state_root(data_home, host)
    managed_directory(data_home, state)
    identity = state / "server"
    if identity.is_symlink():
        raise ValueError(f"Refusing symlink identity: {identity}")
    if identity.exists() and identity.read_text() != server.removeprefix("ssh://"):
        raise ValueError(f"Archive host {host!r} already belongs to {identity.read_text()!r}")
    return state


@contextmanager
def host_lock(data_home, host, server, background=False):
    state = state_root(data_home, host)
    managed_directory(data_home, state, create=True)
    lock = state / "lock"
    pending = state / "pending-lock"
    for path in (lock, pending):
        if path.is_symlink():
            raise ValueError(f"Refusing symlink lock: {path}")
    with pending.open("a+") as queue, lock.open("a+") as stream:
        if background:
            try:
                fcntl.flock(queue, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield None
                return
        fcntl.flock(stream, fcntl.LOCK_EX)
        if background:
            fcntl.flock(queue, fcntl.LOCK_UN)
        identity = state / "server"
        canonical = server.removeprefix("ssh://")
        read_host_state(data_home, host, server)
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


def activity(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd) as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or path.is_symlink():
                return None
            data = json.load(stream)
        value = data.get("last_activity_at") or data.get("created_at")
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return timestamp if timestamp.tzinfo is not None else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def copy_archive(stage, archive, valid_session_id, tombstones, uncertain, observed, session_id=None, deep=True):
    ensure_real_directory(archive)
    ensure_real_directory(uncertain)
    ensure_real_directory(observed)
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
        had_history = any(destination.iterdir())
        marker = uncertain / session.name
        observation = observed / session.name
        if marker.is_symlink() or observation.is_symlink():
            raise ValueError(f"Refusing symlink sync state for: {session.name}")
        try:
            last_observed = datetime.fromisoformat(observation.read_text())
            if last_observed.tzinfo is None:
                last_observed = None
        except (OSError, ValueError):
            last_observed = None
        local_metadata = destination / "session.json"
        remote_metadata = session / "session.json"
        old_activity = None if local_metadata.is_symlink() else activity(local_metadata)
        new_activity = None if remote_metadata.is_symlink() else activity(remote_metadata)
        previous_marker = marker.exists()
        observed_now = datetime.now(timezone.utc)
        if previous_marker:
            try:
                marker_data = json.loads(marker.read_text())
                verify_needed = marker_data.get("verify_needed", True)
                baseline = marker_data["baseline"]
                since = datetime.fromisoformat(marker_data["since"])
                if since.tzinfo is None:
                    raise ValueError("Unzoned uncertainty timestamp")
                baseline = datetime.fromisoformat(baseline) if baseline is not None else None
                if baseline is not None and baseline.tzinfo is None:
                    raise ValueError("Unzoned baseline")
            except (OSError, ValueError, TypeError, KeyError):
                baseline = datetime.max.replace(tzinfo=timezone.utc)
                since = baseline
                verify_needed = True
        else:
            baseline = old_activity
            since = observed_now
            verify_needed = False

        def protect(needs_verification=False):
            nonlocal verify_needed
            if not marker.exists() or (needs_verification and not verify_needed):
                verify_needed = verify_needed or needs_verification
                atomic_write(marker, json.dumps({
                    "baseline": baseline.isoformat() if baseline else None,
                    "since": since.isoformat(),
                    "verify_needed": verify_needed,
                }).encode())

        transcript_mismatch = False

        uncertain_history = new_activity is None or (old_activity is not None and new_activity < old_activity)
        recent_activity = (old_activity is not None and new_activity is not None and
                           new_activity > old_activity and last_observed is not None and
                           new_activity >= last_observed)
        recovered = (not previous_marker or
                     (new_activity is not None and new_activity >= since and
                      (baseline is None or new_activity > baseline)))
        session_errors = len(errors)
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
                    protect(needs_verification=True)
                    transcript_mismatch = True
                    continue
                if target.exists():
                    if name == "session.json":
                        # Prune must not use activity older than the retained archive.
                        target_activity = old_activity if not relative.parts else activity(target)
                        source_activity = new_activity if not relative.parts else activity(source)
                        if source_activity is None or (target_activity is not None and source_activity < target_activity):
                            continue
                    source_stat, target_stat = source.stat(), target.stat()
                    if not deep and source_stat.st_size == target_stat.st_size and source_stat.st_mtime_ns == target_stat.st_mtime_ns:
                        continue
                # JSONL transcripts are append-only. Never replace a longer or divergent local copy.
                unverified_append = False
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
                        uncertain_history = True
                        transcript_mismatch = True
                        protect(needs_verification=True)
                        errors.append(f"Divergent transcript retained: {target}")
                        continue
                    if target.stat().st_size > source.stat().st_size:
                        uncertain_history = True
                        transcript_mismatch = True
                        protect(needs_verification=True)
                        continue
                    if target.stat().st_size == source.stat().st_size:
                        continue
                    unverified_append = not recent_activity or not recovered
                elif target.exists() and same_contents(source, target):
                    continue
                elif not target.exists() and name.endswith(".jsonl") and had_history:
                    unverified_append = not recent_activity or not recovered
                if unverified_append:
                    uncertain_history = True
                    # Persist the latest unverified history before replacing the transcript.
                    if previous_marker and observed_now > since:
                        since = observed_now
                        atomic_write(marker, json.dumps({
                            "baseline": baseline.isoformat() if baseline else None,
                            "since": since.isoformat(),
                            "verify_needed": verify_needed,
                        }).encode())
                protect()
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
        for root, dirs, files in os.walk(destination, followlinks=False):
            dirs[:] = [name for name in dirs if not (Path(root) / name).is_symlink()]
            for name in files:
                if name.endswith(".jsonl"):
                    incoming = session / (Path(root) / name).relative_to(destination)
                    if incoming.is_symlink() or not incoming.is_file():
                        uncertain_history = True
                        transcript_mismatch = True
                        protect(needs_verification=True)
        if uncertain_history or len(errors) != session_errors:
            protect()
        # Once equality has been checked, timestamp uncertainty alone need not
        # force checksums on every automatic pull.
        if deep and verify_needed and not transcript_mismatch and len(errors) == session_errors:
            verify_needed = False
            atomic_write(marker, json.dumps({
                "baseline": baseline.isoformat() if baseline else None,
                "since": since.isoformat(),
                "verify_needed": False,
            }).encode())
        # Record the observation before clearing the marker, so an interruption stays safe.
        atomic_write(observation, observed_now.isoformat().encode())
        # A prior interruption or uncertainty requires newer evidence before pruning.
        recovered = (not previous_marker or
                     (new_activity is not None and new_activity >= since and
                      (baseline is None or new_activity > baseline)))
        if (not previous_marker or deep) and not uncertain_history and len(errors) == session_errors and recovered:
            marker.unlink(missing_ok=True)
    return updated, errors


def remove_local_session(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def read_status(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def sync(data_home, host, server, remote, valid_session_id, session_id=None, background=False):
    with host_lock(data_home, host, server, background=background) as state:
        if state is None:
            return None
        status_path = state / ("single-status.json" if session_id else "status.json")
        if status_path.is_symlink():
            raise ValueError(f"Refusing symlink status: {status_path}")
        integrity_error = None
        try:
            stage = state / "stage"
            managed_directory(data_home, stage, create=True)
            tombstones = state / "tombstones"
            managed_directory(data_home, tombstones, create=True)
            forgotten = [entry.name for entry in tombstones.iterdir() if valid_session_id(entry.name)]
            saved = archive_root(data_home, host)
            managed_directory(data_home, saved)
            old_status = read_status(status_path)
            last_deep = old_status.get("last_deep")
            try:
                deep_due = datetime.now(timezone.utc) - datetime.fromisoformat(last_deep) >= timedelta(days=1)
            except (TypeError, ValueError):
                deep_due = True
            uncertain = state / "uncertain"
            observed = state / "observed"
            managed_directory(data_home, uncertain, create=True)
            managed_directory(data_home, observed, create=True)
            needs_verification = {
                entry.name for entry in uncertain.iterdir()
                if valid_session_id(entry.name) and (not session_id or entry.name == session_id)
                and (entry.is_symlink() or not entry.is_file() or read_status(entry).get("verify_needed", True))
            }
            deep = (not background or deep_due or bool(old_status.get("last_error")) or
                    any((stage / sid).is_dir() for sid in needs_verification))
            for sid in forgotten:
                remove_local_session(stage / sid)
                remove_local_session(saved / sid)
                remove_local_session(uncertain / sid)
                remove_local_session(observed / sid)
            if session_id and session_id in forgotten:
                raise RuntimeError(f"Session {session_id} was forgotten locally")
            target, ssh_options, remote_path = remote()
            source_identity = json.dumps([target, ssh_options, remote_path], separators=(",", ":"))
            source_file = state / "source"
            if source_file.is_symlink():
                raise ValueError(f"Refusing symlink source identity: {source_file}")
            if source_file.exists() and source_file.read_text() != source_identity:
                raise ValueError(f"Archive host {host!r} is bound to a different SSH source")
            if not source_file.exists():
                atomic_write(source_file, source_identity.encode())
            # rsync --delete applies only to the staging mirror, never the archive.
            source = remote_path.rstrip("/")
            user, separator, hostname = target.rpartition("@")
            if not separator:
                hostname = target
            rsync_target = f"[{hostname}]" if ":" in hostname else hostname
            if separator:
                rsync_target = f"{user}@{rsync_target}"
            command = [
                "rsync", "-rtc" if deep else "-rt", "--delete", "--no-links",
                "--exclude=*[Cc][Rr][Ee][Dd][Ee][Nn][Tt][Ii][Aa][Ll]*", "-e",
                " ".join(shlex.quote(arg) for arg in [
                    "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", *ssh_options]),
                f"{rsync_target}:{shlex.quote(source + '/')}", str(stage) + "/",
            ]
            with tempfile.NamedTemporaryFile(mode="w", dir=state) as excludes:
                if session_id:
                    # Select from the root rather than following a session directory symlink.
                    command[3:3] = [f"--include=/{session_id}/", "--exclude=/*"]
                else:
                    excludes.writelines(f"/{sid}/\n" for sid in forgotten)
                    excludes.flush()
                    command[3:3] = [f"--exclude-from={excludes.name}"]
                # New GNU rsync escapes arguments itself, while old rsync and openrsync do not.
                # Request the traditional protocol so the quoted remote path works with both.
                env = {**os.environ, "RSYNC_OLD_ARGS": "1"}
                result = subprocess.run(command, capture_output=True, text=True, timeout=300, env=env)
                if not result.returncode and not deep and any((stage / sid).is_dir() for sid in needs_verification):
                    # A previously missing session reappeared, so verify its remote
                    # contents before comparing staging with the archive.
                    command[1] = "-rtc"
                    result = subprocess.run(command, capture_output=True, text=True, timeout=300, env=env)
                    deep = True
            if result.returncode:
                raise RuntimeError(f"rsync failed ({result.returncode}): {result.stderr.strip()}")
            if session_id and not (stage / session_id).is_dir():
                raise RuntimeError(f"Remote session {session_id} not found")
            managed_directory(data_home, saved, create=True)
            updated, errors = copy_archive(stage, saved, valid_session_id, tombstones, uncertain, observed, session_id, deep)
            if errors:
                integrity_error = "; ".join(errors)
                raise RuntimeError(integrity_error)
            now = datetime.now(timezone.utc).isoformat()
            status = {"last_success": now, "last_error": None, "last_deep": now if deep else last_deep}
            if session_id:
                status["session_id"] = session_id
            atomic_write(status_path, json.dumps(status).encode())
            return updated
        except Exception as exc:
            try:
                old = read_status(status_path)
                if session_id and old.get("session_id") != session_id:
                    old = {}
                previous_error = old.get("integrity_error")
                if not previous_error and str(old.get("last_error", "")).startswith(
                        ("Divergent transcript retained:", "Refusing unsafe archive path:")):
                    previous_error = old["last_error"]
                current_integrity_error = integrity_error
                if previous_error and integrity_error:
                    prior_errors = previous_error.split("; ")
                    integrity_error = "; ".join(dict.fromkeys(prior_errors + integrity_error.split("; ")))
                else:
                    integrity_error = previous_error or integrity_error
                message = str(exc)
                if current_integrity_error and message == current_integrity_error:
                    message = integrity_error
                elif integrity_error and integrity_error != message:
                    message = f"{message}; Previous archive error: {integrity_error}"
                failed_status = {"last_success": old.get("last_success"), "last_deep": old.get("last_deep"),
                                 "last_error": message, "last_attempt": datetime.now(timezone.utc).isoformat()}
                if integrity_error:
                    failed_status["integrity_error"] = integrity_error
                if session_id:
                    failed_status["session_id"] = session_id
                atomic_write(status_path, json.dumps(failed_status).encode())
            except (OSError, ValueError):
                pass
            raise


def forget_locked(data_home, host, state, session_id):
    roots = (archive_root(data_home, host), state / "stage", state / "uncertain", state / "observed")
    for root in roots:
        managed_directory(data_home, root)
    tombstones = state / "tombstones"
    managed_directory(data_home, tombstones, create=True)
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
        uncertain = state / "uncertain"
        managed_directory(data_home, archive)
        managed_directory(data_home, uncertain)
        if not archive.exists():
            return result
        for session in sorted(archive.iterdir()):
            if session.is_symlink() or not session.is_dir() or not valid_session_id(session.name):
                continue
            marker = uncertain / session.name
            if marker.is_symlink() or marker.exists():
                continue
            timestamp = activity(session / "session.json")
            if timestamp is None:
                continue
            if timestamp < cutoff:
                result.append(session.name)
                if not dry_run:
                    forget_locked(data_home, host, state, session.name)
    return result
