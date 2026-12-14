# Remote Polytoken sessions

`ptr` (the shell abbreviation for `polytoken-remote`) runs the local Polytoken
TUI against a remote daemon through Rex. `ptr new` starts a daemon, and
`ptr continue` selects a remote session. Pass `-S` before the subcommand to
select a Rex server, or set `POLYTOKEN_REMOTE_SERVER`. Routes in
`$XDG_CONFIG_HOME/polytoken-remote/config.toml` can select a server and project
directory from the current local directory.

Session operations (`new`, `continue`, `list`) use Rex, while archive syncing
separately runs noninteractive SSH (`BatchMode=yes`) and remote `rsync`. The
remote host needs Rex, Polytoken, Python 3, SSH access, and `rsync`, and SSH
must work without interactive prompts for all syncs. Configure hosts in the same
TOML file to include them in the hourly Home Manager job:

```toml
[[hosts]]
server = "ssh://example"

[[hosts]]
server = "rex-name"
ssh = "user@example:2222" # SSH destination when it differs from the Rex server
id = "example-work"       # optional local archive directory name
# remote_data_home = "/absolute/path/to/data" # optional remote XDG_DATA_HOME

[[routes]]
local = "~/src/project"
server = "ssh://example"
remote = "~/src/project"
```

The daemon and archive use `XDG_DATA_HOME`, or `$HOME/.local/share` when unset.
Rex and the SSH login must see the same value. Set `remote_data_home` to an
absolute path if their environments differ. The SSH destination can be a host,
`user@host` (with an optional `:port`), or an `ssh://` URL. Home Manager wraps
`polytoken-remote` with Python and `rsync` and schedules configured hosts hourly
via launchd on macOS or a systemd user timer on Linux. On macOS, the scheduled
launchd job uses the system SSH client (including its Keychain support).
Interactive runs use your shell `PATH`, and the Linux timer uses Nix OpenSSH.

Archives live under `$XDG_DATA_HOME/polytoken/remote-sessions-v1/<host>/<session-id>`
(defaulting to `$HOME/.local/share`). The default `<host>` directory name comes
from `server`, not `ssh`. Plain hostnames (with `ssh://` stripped) use the
hostname itself, while endpoints with usernames or ports get a `<hostname>-<hash>`
name. Earlier versions stored endpoints like `ssh://user@host:2222` under the
plain hostname. To keep that archive after upgrading, verify it belongs to the
same remote source and set `id` explicitly. Separately, archives created under
the older hashed `ssh://` name are reused automatically, and if both the old
and new hashed names exist for a server, archive operations stop rather than
choosing between them. Listing and attaching to remote sessions still work, but
background archive pulls fail until the ambiguity is resolved.

Each `<host>` directory is bound to one `server` and SSH source (destination
and remote data directory), so changing the SSH destination or `remote_data_home`
requires a new `id`. An existing archive with no recorded source binds on its
first sync attempt, before `rsync` finishes, so a failed first attempt can still
record that binding. The archive and its private staging files can contain
sensitive conversation data.

An attachment starts a nonblocking host pull, repeats it every five minutes,
and starts another pull when it ends. The hourly job runs independently. Use
`ptr -S example sync` to wait for a pull, or `ptr -S example sync abcdef-name`
to pull one session. `ptr -S example sync-status` shows the last success and
latest error separately for full and single-session pulls. If `rsync` fails,
nothing is imported from staging and the archive stays intact. Remote deletions
do not delete archived sessions. Files whose names contain `credential` and
symbolic links are not copied. A longer local JSONL transcript is retained. A
divergent transcript keeps only the local copy of that transcript and reports a
sync error, while other files and sessions can still update.

Automatic pulls use size and modification time to skip unchanged files, with a
full checksum and content comparison at least once a day when pulls succeed.
A same-size rewrite with an unchanged timestamp may therefore go unnoticed
until the next full check. Manual `sync` always performs a full check. A known
transcript mismatch also forces a full check when that session is present on an
automatic retry, until the retained transcript matches. A missing session stays
protected; if it reappears, it is checked before import. Concurrent automatic
requests share one active pull and at most one waiting pull per host.

`ptr -S example forget abcdef-name` deletes the local archive and staging copy
and records a tombstone so later pulls do not restore it. `ptr -S example prune
--older-than 180d --dry-run` lists old local archives, and omitting `--dry-run`
forgets them. Because `prune` inspects only local archives, a session whose
local copy is behind can look stale and be pruned even while the remote session
is still active. Run a successful full `sync` and review `--dry-run` before
pruning. Prune uses `last_activity_at`, falling back to `created_at`, and skips
sessions without a regular metadata file and a valid timezone-aware timestamp.
It also skips sessions when a pull cannot establish that the timestamp covers the
retained transcript, including after an interrupted update. A later full check
can clear this protection when it finds newer activity and a matching transcript;
a fast pull alone cannot clear it. Neither command deletes anything on the remote
host.

Tombstones live locally under `$XDG_DATA_HOME/polytoken/remote-sync-v1/<host>/tombstones`.
Removing one manually lets a future sync import whatever still exists on the
remote host, but it cannot restore local-only history that was already deleted.
Sync status, staging data, and source bindings are stored alongside the
tombstones. On the remote host, daemon credentials stay under
`$HOME/.local/share/polytoken/remote-creds`, and Rex helper output is
temporarily stored under `$HOME/.local/state/polytoken-remote/tmp`.
