# Remote Polytoken sessions

`ptr` runs the local Polytoken TUI against a remote daemon through Rex. `ptr new`
starts a daemon, and `ptr continue` selects a remote session. Pass `-S` before
the subcommand to select a Rex server, or set `POLYTOKEN_REMOTE_SERVER`. Routes
in `$XDG_CONFIG_HOME/polytoken-remote/config.toml` can select a server and
project directory from the current local directory.

The remote host also needs SSH access, Python 3, rsync, Rex, and Polytoken. SSH
must work noninteractively for background sync. Configure hosts in the same TOML
file to include them in the hourly Home Manager job:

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
`ptr` with Python and rsync and schedules configured hosts hourly via launchd
on macOS or a systemd user timer on Linux. On macOS the scheduled job uses the
system SSH client, including its Keychain support.

Archives live under `$XDG_DATA_HOME/polytoken/remote-sessions-v1/<host>/<session-id>`
(defaulting to `$HOME/.local/share`). Plain hostnames keep their existing
archive names, while endpoints with usernames or ports get distinct names.
Existing complex `ssh://` archive names are reused, or you can set `id` to
reuse an existing archive name when upgrading. If both old and new names exist,
sync stops rather than choosing between them. Each archive name is bound to one
server and SSH source, so changing an SSH destination or data directory
requires a new `id`. Existing archives without a recorded source bind to the
source used by their first pull after upgrading. The archive and its private
staging files can contain sensitive conversation data.

An attachment starts a nonblocking host pull, repeats it every five minutes,
and starts another pull when it ends. The hourly job runs independently. Use
`ptr -S example sync` to wait for a pull, or `ptr -S example sync abcdef-name`
to pull one session. `ptr -S example sync-status` shows the last success and
latest error separately for full and single-session pulls. Failed transfers leave
the archive intact. Remote deletions do not delete archived sessions. Files whose
names contain `credential` and symbolic links are not copied. A longer local
JSONL transcript is retained. Divergent transcripts are retained and reported
as a sync error instead of being overwritten.

Automatic pulls use size and modification time to skip unchanged files, with a
full checksum and content comparison at least once a day when pulls succeed.
A same-size rewrite with an unchanged timestamp may therefore go unnoticed
until the next full check. Manual `sync` always performs a full check. Concurrent
automatic requests share one active pull and at most one waiting pull per host.

`ptr -S example forget abcdef-name` deletes the local archive and staging copy
and records a tombstone so later pulls do not restore it. `ptr -S example prune
--older-than 180d --dry-run` lists old sessions. Omit `--dry-run` to forget
them. Prune uses `last_activity_at`, falling back to `created_at`, and skips
sessions without a valid timezone-aware timestamp. It also skips sessions when
a pull cannot establish that the timestamp covers the retained transcript,
including after an interrupted update. A later pull can clear this protection
when it finds newer activity and a matching transcript. Neither command deletes
anything on the remote host. Tombstones are stored under
`$XDG_DATA_HOME/polytoken/remote-sync-v1/<host>/tombstones`. Removing one
manually allows a future sync to import that remote session again. Sync status,
staging data, and source bindings are stored alongside the tombstones. Remote
daemon credentials stay under `$HOME/.local/share/polytoken/remote-creds`. Rex
helper output is temporarily stored under `$HOME/.local/state/polytoken-remote/tmp`.
