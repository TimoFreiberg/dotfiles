# Remote Polytoken sessions

`ptr` runs the local Polytoken TUI against a remote daemon through Rex. `ptr new`
starts a daemon; `ptr continue` selects a remote session. Pass `-S` before the
subcommand to select a Rex server, or set `POLYTOKEN_REMOTE_SERVER`. Routes in
`$XDG_CONFIG_HOME/polytoken-remote/config.toml` can select a server and project
directory from the current local directory.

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

The SSH login's `XDG_DATA_HOME`, or `$HOME/.local/share` when unset, selects the
remote data directory for both the daemon and the archive. Set
`remote_data_home` if the SSH login and Rex need a different shared location.
The SSH destination can be a host, `user@host`, or an `ssh://` URL with a port.
Home Manager supplies Python, rsync, and SSH locally and schedules configured
hosts hourly via launchd on macOS or a systemd user timer on Linux.

Archives live under `$XDG_DATA_HOME/polytoken/remote-sessions-v1/<host>/<id>`
(defaulting to `$HOME/.local/share`). Plain hostnames keep their existing
archive names. Endpoints with usernames or ports get distinct names; set `id`
to reuse an existing archive name when upgrading. Each archive name is bound
to one server, so give different servers distinct IDs. The archive and its
private staging files can contain sensitive conversation data.

An attachment starts a nonblocking host pull, repeats it every five minutes,
and starts another pull when it ends. The hourly job runs independently. Use
`ptr -S example sync` to wait for a pull, or `ptr -S example sync abcdef-name`
to pull one session. `ptr -S example sync-status` shows the last success and
latest error. Failed transfers leave the archive intact. The staging mirror is
incremental, and remote deletions do not delete archived sessions. Files whose
names contain `credential` and symbolic links are not copied. A longer local
JSONL transcript is retained; divergent transcripts are retained and reported
as a sync error instead of being overwritten.

`ptr -S example forget abcdef-name` deletes the local archive and staging copy
and records a tombstone so later pulls do not restore it. `ptr -S example prune
--older-than 180d --dry-run` lists old sessions; omit `--dry-run` to forget them.
Prune uses `last_activity_at`, falling back to `created_at`, and skips sessions
without a valid timezone-aware timestamp. Neither command deletes anything on
the remote host. Tombstones are stored under
`$XDG_DATA_HOME/polytoken/remote-sync-v1/<host>/tombstones`; removing one
manually allows a future sync to import that remote session again.
