# Setting up Trinity

These scripts install Trinity on the office Mac Studios, keep it up to date, and back up its database.
Run them from the Trinity folder (a git clone of `github.com/itsamoghgr/trinity`), as the user who stays
logged in on that Mac. Not with `sudo`: each script asks for your password itself, once, when it needs
admin rights.

| Script | Where | What it does |
| --- | --- | --- |
| `setup-mac-server.sh` | every Mac, first | Turns the Mac into an always-on server: name, no sleep, start after a power failure, automatic login, Remote Login, no automatic macOS updates. Ends with what IT needs to know. |
| `setup-mac.sh core` | Mac #1 | Creates the `trinity-core` VM with the portal, backend and database, then makes Mac #1 a node too. Ends with the portal address, the first-admin link and the join code. |
| `setup-mac.sh node` | every other Mac | Joins Trinity with the join code and installs the node-agent, which creates the instances, and exo, which runs language models once they are switched on for the Mac in the portal. Also sets up people's own accounts on the Mac (ssh to macOS). |
| `update.sh` | every Mac, Mac #1 first | Updates to a newer version (or back to an older one). On Mac #1 it backs up the database first. |
| `database-backup.sh` | Mac #1 | `backup`, `list`, `restore FILE`, `schedule` (nightly at 03:00; `core` sets this up). Every backup is also copied to the other Macs. |
| `release.sh` | the developer's computer | Makes a new version from `main` and puts it on GitHub, for `update.sh`. |

`setup-core-services.sh` runs inside `trinity-core`; `setup-mac.sh core` starts it, so it is never run by hand.

## Installing, in order

1. On every Mac: `setup/setup-mac-server.sh`. Give IT the summary at the end (Ethernet hardware
   address, the ports, and a reserved address for `trinity-core` on Mac #1).
2. On Mac #1: `setup/setup-mac.sh core`. The first time takes 20 minutes or more (it downloads Ubuntu and
   builds the portal). Open the first-admin link it prints and create your account.
3. On each other Mac: `setup/setup-mac.sh node`. It asks for the portal address and the join code, both
   shown at the end of step 2 and in the portal under **Admin › Macs › Add Mac**.

Every script is safe to run again: what is already done is checked and skipped, and a Mac that already
joined keeps its place.

## Updating

On the developer's computer: `setup/release.sh` (asks patch, minor or major). Then on Mac #1 first, the
other Macs after:

```
setup/update.sh              # the newest version
setup/update.sh --list       # the versions there are, and the one installed here
setup/update.sh v0.1.0       # that version; also the way back
setup/update.sh --dry-run    # what it would do, changing nothing
```

The portal is down for a few minutes during an update on Mac #1. Running instances keep running.

## Language models (exo)

`setup-mac.sh node` (and `core`, for Mac #1) installs exo on every Mac, but leaves it off. Whether a Mac
runs language models is switched in the portal: **Admin › Macs**, open the Mac, **Switch on**. Its
node-agent starts exo within 30 seconds, and stops it again when it is switched off. The Mac's page also
shows how exo is doing and has **Restart exo**. Setup does only what needs admin rights, once:

- downloads exo 1.0.71 from GitHub, checks the file's SHA-256 against the one in the script and Apple's
  signature, and copies out only the command-line program (`~/.trinity/exo/1.0.71`): no app, no menu-bar
  icon, no automatic updates. A new exo version comes with a Trinity release, never by itself.
- adds a firewall rule (pf, anchor `com.apple/trinity-exo`, loaded at every start by the LaunchDaemon
  `com.trinity.exo-firewall`): exo's API, port 52415, has no login, so it is open only on the Mac itself
  and on Thunderbolt, where the other Macs check it. The portal never talks to exo directly; it goes
  through the node-agent, with the agent token.
- lets models use all but 8 GB of memory (`iogpu.wired_limit_mb`, set at every start by the
  LaunchDaemon `com.trinity.gpu-memory`; macOS's own limit is about three quarters).
- writes exo's start script and launchd file (`com.trinity.exo`) into `~/.trinity/exo`, not into
  `~/Library/LaunchAgents`: macOS never starts exo by itself, only the node-agent does.

When exo is switched on, the node-agent fetches the cluster key and the Hugging Face token from the
backend with its agent token and keeps them in `~/.trinity/exo`, readable only by this user. Only exo
with the same cluster key joins Trinity's cluster, and the key also encrypts the traffic between the
Macs.

exo never downloads anything itself (`EXO_OFFLINE=true`): the node-agent does, exactly the revision the
library checked. Every Mac with language models switched on gets a copy of every model in the library,
because exo runs a model only from files on the Mac itself. The first Mac downloads it from Hugging Face;
the others then copy it from that Mac over the Thunderbolt cables, which is much faster and uses the office
internet once. A Mac without Thunderbolt, or whose copy failed, downloads from Hugging Face. Every file is
checked against Hugging Face's checksums, and 20 GB of disk is always left free. Models are kept in
`~/.trinity/models` (unfinished ones in `.unfinished`, resumed after a restart), stay there when the Mac is
switched off, and are deleted when they leave the library. The Models page shows how each copy is going.

The Hugging Face token, needed only for gated models such as Llama, is set in the portal under
**Settings › System**. It is never shown again, and the Macs pick up a new one within 5 minutes.

Big models can run across Macs connected with Thunderbolt 5 cables: one cable between every pair of
Macs, and not in the Thunderbolt port next to Ethernet. For the fastest way (RDMA), turn RDMA on once
on each Mac, by hand: shut it down, hold the power button for 10 seconds, choose Options, open
Utilities › Terminal, run `rdma_ctl enable`, and restart. Every Mac must run exactly the same macOS version.

### Using the models from other programs

Trinity answers like OpenAI's API at `http://<Trinity's address>/v1` (`/v1/chat/completions` and
`/v1/models`), so OpenAI's SDKs and most AI tools work with it: set the base URL to that address, the API
key to a Trinity API key, and the model to its name in the library, for example
`mlx-community/Qwen3-4B-4bit`. Anyone with `language_models.use` makes their own keys (up to 10, shown once,
expiring after 30, 90 or 365 days, or never). A model that is not loaded loads on the first request, which
waits for it (up to 10 minutes); when no Mac has the memory free, the answer is 503 "busy" with
`Retry-After`. Every request is recorded with its tokens, for the usage pages.

```
curl http://<Trinity's address>/v1/chat/completions -H "Authorization: Bearer trinity_…" \
  -H "Content-Type: application/json" \
  -d '{"model": "mlx-community/Qwen3-4B-4bit", "messages": [{"role": "user", "content": "Hello"}]}'
```

## People's own accounts on the Macs (ssh to macOS)

Everyone with the permission `mac_accounts.use` gets their own macOS account on every Mac, with the same
username (from their email: `amogh.ramagiri@kyndryl.com` becomes `amogh.ramagiri`), for work that needs
macOS itself: the GPU, Metal, MLX. Admins have it; others ask on the portal's **Mac access** page, and
someone with `mac_accounts.manage` approves under **Admin › Mac accounts** (or gives the permission to a
role, or to one person under **Users**). The node-agent creates the accounts within a minute, as the portal
says; `setup-mac.sh node` does only what needs admin rights, once:

- makes `$HOME` and `~/.trinity` of the Mac's own user readable by that user only (the agent token is there).
- creates the group `trinity-mac-users` and lets it use Remote Login.
- installs the helper `/usr/local/libexec/trinity-mac-accounts` (root's), and a sudo rule
  (`/etc/sudoers.d/trinity-mac-accounts`) that lets the node-agent run that one program, nothing else. The
  helper only touches accounts in the group with user ids 2000-2999, so the Mac's own users are out of its
  reach. Accounts are standard users (no admin rights, no sudo), hidden from the login window, with home
  folders only they can open.
- adds an sshd rule (`/etc/ssh/sshd_config.d/110-trinity-mac-accounts.conf`): these accounts log in only
  with the SSH keys the person added in the portal, which sshd asks the backend for at each login
  (`/usr/local/libexec/trinity-mac-account-keys`). No passwords, and no keys of their own in `~/.ssh`.
- adds a line to exo's firewall rule: programs of these accounts never reach exo's ports, here or on the
  other Macs (exo has no login, so they would get round the portal's API keys and records).

When someone loses the permission (or is disabled), their next login is refused at once, and within a
minute their account is locked on every Mac and everything it runs is stopped. Its files stay 30 days,
then the account is deleted with its home folder; **Admin › Mac accounts** can delete it sooner. Getting
access again brings the same username back. Nothing reserves memory for these accounts: what they run
shares each Mac's memory with instances and models, and the admin page shows what each one takes.

## Database backups

Mac #1 backs up the database every night at 03:00, before every update, before a restore, and before
`setup-mac.sh core` changes an existing `trinity-core`. Each backup is a `.dump` file and a `.env` file
with `trinity-core`'s passwords and keys; a restore needs both.

- On Mac #1 they are kept in `~/.trinity/backups` (the newest 30).
- Every other Mac keeps a copy of each backup in `~/.trinity/backups-from-<name of Mac #1>` (also the
  newest 30), so a dead disk on Mac #1 loses nothing. Mac #1 sends them over ssh with a key of its own,
  which the other Macs let in for one thing only: dropping backup files into that folder. With only one
  Mac, backups stay on it; a Mac that joins later gets copies by itself.
- A Mac that is offline at backup time misses that copy (a warning, not an error); the next one is
  copied again. Copies need Remote Login on the receiving Macs, which `setup-mac-server.sh` turns on.
- Macs set up before backup copies existed take part once `setup-mac.sh node` (or `core` on Mac #1)
  runs on them again, for example with the next `update.sh`.

```
setup/database-backup.sh backup before-something   # one now (copied to the other Macs too)
setup/database-backup.sh list
setup/database-backup.sh restore FILE              # asks first; FILE may be a copy from another Mac
```

## Options every script knows

| Option | Meaning |
| --- | --- |
| `-h`, `--help` | What the script does, its commands and options. |
| `-y`, `--yes` | Answer every question with its default, or with the environment variable named in `--help`. A question without a default then stops the script with what to set. |
| `--dry-run` | Say what would happen and change nothing. In `setup-mac-server.sh`, `update.sh`, `database-backup.sh` and `release.sh`; not in `setup-mac.sh`, whose steps depend on each other. |

Answers can be given ahead, for example on a Mac without anyone typing:

```
TRINITY_PORTAL_ADDRESS=http://192.168.1.50 TRINITY_JOIN_CODE=… TRINITY_INSTANCE_NETWORK=en0 \
    setup/setup-mac.sh node --yes
```

Passwords are never taken this way: automatic login is skipped with `--yes`, and a database restore
needs `TRINITY_CONFIRM_RESTORE=restore` on top of `--yes`.

## When something goes wrong

The script stops at the step that failed, shows the failing command's last lines and says what to try.
Every run also writes a full log, which the first lines of the script's output point to:

```
~/.trinity/logs/setup/<script>-<date>-<time>.log
```

It holds each command, its whole output and every answer given (never a password, join code or token).
The newest 20 logs of each script are kept. Send the log along when asking for help.

Other logs on the Macs:

| Log | What |
| --- | --- |
| `~/.trinity/logs/node-agent.log` | the node-agent on this Mac |
| `~/.trinity/logs/exo.log` | exo, the language model engine, on this Mac |
| `~/.trinity/logs/core-vm.log` | the `trinity-core` VM on Mac #1 |
| `~/.trinity/logs/database-backup.log` | the nightly backups on Mac #1 |
| `/root/.trinity/logs/setup/` inside `trinity-core` | `setup-core-services.sh` (`tart exec trinity-core sudo ls /root/.trinity/logs/setup/`) |

## Writing or changing a script

All scripts load `lib/common.sh` and call `start_script` before printing anything. They must run with the
bash 3.2 that comes with macOS (`release.sh` checks that every script at least parses with it). The rules
that matter most, each learned from a bug:

- **Never call `run` or `try` as a condition** (`run … || …`, `if run …`). Bash then ignores failures
  inside the command, so a function that fails halfway reports success. Give a message or a clean-up as
  a one-off prefix instead, and read `try_succeeded` after a `try`:

  ```
  failure_message="What to do now" run "Doing X" some_command
  on_failure=put_things_back run "Doing X" some_function
  failure_message="Do it by hand: …" try "Doing X" some_command
  ```

  `run` stops with a script error if it is called as a condition.
- **Never pipe into `grep -q`.** With `pipefail`, the command before it can die of SIGPIPE after the
  match and fail the test. Use `grep … >/dev/null`.
- A function whose output is captured (`answer="$(ask_portal_address)"`) prints everything meant for the
  screen to stderr; only the answer goes to stdout.
- Never pass a password, join code or token as an argument to `run`: the command line goes to the log.
- Changes go through `run` (or `try`), so `--dry-run` skips them. Checks that only read may run directly.
