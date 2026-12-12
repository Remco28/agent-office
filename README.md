# agent-office

Local working memory for coding agents in any harness that can run a command.

One SQLite file, a localhost daemon, and a CLI. It holds two records.

- **Memories.** Decided facts, conventions and pitfalls. Agents write them on purpose, can correct or delete them, and find them by meaning with FTS5 and MiniLM embeddings.
- **Work log.** An append-only trail of what agents have done. Agents read it by time and never edit it.

There is no identity layer, no account and no cloud. It is not source control. Code goes in git, and memory goes in this file.

## Why

Coding agents start with no memory. Providers rarely let a session survive, and often a fresh session is better anyway. So every agent arrives without knowing what the last one was in the middle of, what was decided and why, which tools this machine has, or which conventions we keep repeating. Git holds the code and none of that.

**Only the lead you talk to uses Agent Office.** Start the lead inside the repository it works on. The lead reads the handoff, gives workers the context they need, checks their results and records what matters. Reviewers, background jobs and delegated agents skip all Office commands, including setup, check-in and searches. This applies whether they share the checkout or work in separate worktrees. Include that rule in each assignment. It is a working agreement. The CLI cannot tell who launched an agent.

The folder tells the office which project to use. Worktrees share the project's records on this machine. A new worktree has its own files and does not inherit untracked setup. A lead can use the CLI there directly. For another repository, start a new lead there.

Agents write the record for the next agent. A saved decision can outlive a session by months. Finding it depends on what the agent saved and how the next lead searches.

Memory is per machine. A different install has different tools, and the store does not sync. To fork it on purpose, see [Copying the store](#copying-the-store).

## Requirements

- [Bun](https://bun.sh)
- Python 3. The installer builds a virtualenv with sentence-transformers and downloads MiniLM into it on first use.

Budget about 1.4 GB for that virtualenv on a machine with no NVIDIA GPU, which gets the CPU build of PyTorch. Budget about 5 GB where the CUDA build is installed. Word-matching search works without any of it, but meaning-matching does not.

## Setup on a machine

Code is git. Memory is not. Clone on each computer, run the installer, and leave the database where it is. Each machine keeps its own store. Nothing syncs, and the installer never touches the store.

The daemon binds `127.0.0.1:7701`. Data lives in `~/.local/share/agent-office/memory.db`, outside the git repo.

### A machine with nothing on it

```bash
git clone git@github.com:Remco28/agent-office.git ~/Projects/agent-office   # wherever you keep checkouts
cd ~/Projects/agent-office
./install.sh --verify
office init                 # local links for working on Agent Office itself
```

`install.sh` runs `bun install`, builds `./.venv` and symlinks `office` into `~/.local/bin`. With `--verify` it also starts the daemon and checks that meaning-search works. The first query downloads MiniLM, so that step needs the network once.

On a machine with no NVIDIA GPU, `install.sh` installs the CPU build of PyTorch instead of the default Linux wheel, which is the CUDA one. That makes the venv about 1.4 GB instead of 5 GB, for a GPU this laptop does not have. `install.sh` makes that choice itself.

### What breaks on a new machine

Four things went wrong the second time someone set this up. `install.sh` now handles all four, but they are worth knowing by name.

| Symptom | Cause | Fix |
|---|---|---|
| `office` works in your terminal but dies under an agent | bun's installer writes its PATH export to the end of `~/.bashrc`, after the "if not running interactively" guard, so agent shells never see `~/.bun/bin` | `install.sh` links bun into `~/.local/bin`, and `bin/office` also falls back to the install locations instead of trusting PATH |
| `embedder: false` with no reason anywhere | a detached daemon used to discard its own stderr, and the sidecar writes its failure there | the daemon's output now goes to `~/.local/share/agent-office/office.log`. `office status` carries `embedder_error`, the desk quotes it, and `office logs` shows the rest |
| the venv build fails or installs nothing usable | the system `python3` was newer than the PyTorch wheels support | build with an older interpreter, for example `OFFICE_PYTHON_BUILD=~/.local/share/uv/python/cpython-3.12*/bin/python3 ./install.sh` |
| about 5 GB of venv on a laptop with no NVIDIA GPU | pip takes the CUDA build of torch by default on Linux | `install.sh` uses the CPU index when `nvidia-smi` finds nothing |

If `office status` reports `"embedder": false`, search still works but only matches words. You will see it in these places.

| where | what you see |
|---|---|
| `office status` | `"embedder": false`, plus `embedder_error` and the `python` it tried |
| the desk, a bare `office` | `Embedder  down`, and a warning line that quotes the sidecar |
| `office logs` | the daemon's own output, such as `office embedder: No module named torch` |
| `~/.local/share/agent-office/office.log` | the same file `office logs` reads |

### A machine that already has sentence-transformers

If some Python on that machine can already import it, do not build a second 5 GB venv. First confirm the interpreter, because the model has to be in that exact one.

```bash
/path/to/python3 -c "import sentence_transformers; print('ok')"
```

Then skip the venv and point the office at it.

```bash
SKIP_VENV=1 ./install.sh
export OFFICE_PYTHON=/path/to/python3
office stop && office serve --detach
office status
```

The daemon inherits its environment from whatever starts it, so `OFFICE_PYTHON` has to be set there. Passing it to `install.sh` alone does nothing. Put the `export` in your shell profile to make it permanent. Restart the daemon after you change it, because a running daemon keeps the interpreter it started with. `OFFICE_MODEL` works the same way, if that machine has a different embedding model cached.

### How it picks a Python

The office checks these in order and uses the first one that exists.

1. `OFFICE_PYTHON`. You set it explicitly, and it works only in a process started with it in its environment.
2. The interpreter that `install.sh` recorded in `~/.local/share/agent-office/python`. It is the one `install.sh` verified on this machine.
3. `./.venv/bin/python3`, which `install.sh` builds.
4. `python3` on `PATH`. It works only if that interpreter already has sentence-transformers.

So on a new machine you do one of two things. Let `install.sh` build `./.venv`, or set `OFFICE_PYTHON` to a Python that has the library. Case 4 is the trap. A bare `python3` without sentence-transformers looks exactly like a broken install.

`install.sh` keeps its record in the data directory, not in the checkout. That lets the venv live outside the repo, where `git clean -xfd` cannot delete it, without an environment variable in every shell. `office status` reports the interpreter in use as `python`, so you never have to guess which one it picked.

### Updating an existing machine

```bash
git pull
./install.sh
office init        # restore this checkout's local links after pulling
office stop        # the running daemon keeps the old code until it stops
```

You never need to start the daemon by hand. Any `office` command starts it if it is not running, and `office serve --detach` starts it explicitly.

## Using it

### Set up the lead's checkout

On each machine, run `office init` in the checkout where you work with the lead. Repeat after a fresh clone. To set up a new project use `office init /path/to/the/project`. It creates a git repository if needed. It refuses a folder inside another project or one holding other repositories. It leaves existing links alone and reports problems on stderr.

| What goes in git | What stays on this machine |
|---|---|
| Project code and the project's own instructions | The generated Office section in `AGENTS.md` and any `CLAUDE.md` link to it |
| The Office generator, developer guide and `skills/` source in this repository | The `.agents/skills` and `.claude/skills` links to this machine's skills |
| | The Office database and conversation avatars |

**Stage project files by name.** Init leaves git configuration, ignore rules and the index alone. A bulk add can pick up local files. Check `git status --short --untracked-files=all` and `git diff --cached`. For files you have verified belong entirely to Office, use only their exact root paths in ignore rules. For example, `/.agents/skills` for a generated link. Never hide a whole harness folder or a file containing project rules.

If rules and setup share a file, or setup is already tracked, show the human before changing what git tracks. Ignore rules do not untrack a file. Preserve the project's instructions. Agree how to separate them before staging anything from that file. This checkout keeps a hand-written developer guide. Pulling the change that stops tracking its two skills links can remove them on other machines. Run `office init` here to restore them.

### Start a session

Init creates a local `AGENTS.md` or adds the startup section to an existing untracked file. It can refresh its marked section and returns the old text in `replaced_section`. It links a missing `CLAUDE.md` to the instructions when possible. It leaves tracked instructions alone.

In any harness, the lead can start directly with `office begin --by <tool>`, even if the harness reads neither file or the project has tracked instructions. For read-only work use `office peek --by <tool>`. Read the briefing and use the numbered name from `begin` on later calls. When `begin` flags older local wording, run `office init` and read its result.

### Recalling a decision

The lead checks in once. Before starting a substantive task, describe the problem in a few words. Repeat the lookup when the subject changes, skipping routine follow-ups. The lead runs the command. Office never watches the conversation.

```bash
office context --task "Old pictures reappear after disaster recovery"
```

This read returns up to three complete memories from this project and the rules that apply everywhere. Their combined text is limited to 1,500 characters, plus attribution, date and match details. It skips notes that do not fit and names the first one skipped. It can find older decisions and can repeat a decision from the briefing. Use `office search "backups"` for a broader lookup. Plain `office context` and `office search` also include relevant skills.

### Remembering a decision

When the human settles a decision, corrects an assumption, expresses a lasting preference or rules out an approach, the lead checks `office search` for an existing record. Useful conventions and hard-won discoveries also belong in memory. Skip duplicates and leave tentative ideas out. Include the situation, decision and reason in plain language. Keep a distinctive identifier if it matters. For instance, a lead might have saved this decision months earlier.

```bash
office remember "Exclude .cache from backups. Restoring stale thumbnails can show photos that were already deleted."
```

Before closing work, handing off or changing subjects, ask what the next lead would otherwise rediscover or make the human repeat. Save only what is missing and worth keeping. Use `office work` for progress. Keep secrets out of queries and records.

`office begin` adds a short reminder to the briefing's `note` when the project log shows at least 10 items closed since the latest project memory. If there are no project memories, it counts all closed items still in this project's log. Global preferences have no effect on the count. Use `office work --all` to look back within this project if useful. `office peek` shows the same facts without asking for action.

The reminder uses existing records and can repeat. Office cannot tell whether a lead already checked. If there is nothing worth saving, leave it alone.

### What a human should know

- **The folder is the project.** A command's project is its `--project` or `OFFICE_PROJECT`, else the git repository it runs in, else none. Any worktree of the repository counts. A bare name such as `crokinole` means the folder of that name beside this checkout. One agent works in one repository. To work on another, start another agent there.
- **Two records, one file.** They share the database so that the whole memory is one file you can copy. They stay separate lists because almost nothing else about them matches.

  | | memories | work log |
  |---|---|---|
  | written | deliberately | while working |
  | edited | corrected or deleted | never |
  | read by | meaning | time |
  | retention | never pruned | the oldest closed work is dropped past `OFFICE_LOG_CAP` |

  Done is not a status. Work stays open until someone writes a closing line, so an agent that dies mid-task leaves an accurate record. Use `office work show <id>` to inspect a single item's trail. When a project has open work untouched for 14 days, `office begin` flags those IDs and points the agent to the `office-tidy` skill so it checks them against the repository and closes what is clearly settled.
- **Names are signatures.** `--by codex` hands back a name like `codex-4821` for that run, and every later write signs with it. So you can tell which provider and which run did what. A call with no name is unsigned, and the office says so.
- **Nothing is lost quietly.** The office refuses a memory with no project, because no read would find it. It shows work with no project as unclaimed. Reads never write. `office peek` is a check-in that writes nothing, for an agent told not to change anything.
- **Moved and removed projects.** A check-in records the repository's first commit. If a folder moves, the first check-in in the new folder says so and asks the agent to check with you. `office move <old path>` then brings the notes over. It refuses on a copy, a merge or a different history. `office status` lists projects whose folder is not found and that still hold memories or unfinished work. The office never deletes anything for being gone.
- **Issues** are problems with the office itself, not bugs in a project. The commands are `office issues` and `office issue open|note|close`. The lead working in this repository reads them at the start and brings decisions to you.
- **Tools** are this machine's list. The office keeps it in the database and hands it to every agent at check-in. Add one with `office tools add <name> --use "<command>" "<what it is>"`.
- **Search** combines word matches with a relevance floor for meaning matches. An empty result means nothing qualified for that query in scope. The floor depends on the embedding model. Read [docs/retrieval-floor.md](docs/retrieval-floor.md) before changing either.

`office help` lists every command. [docs/sessions-and-notices.md](docs/sessions-and-notices.md) records the design history.

## The desk

Type `office` with no arguments to open the desk. It is one screen that shows daemon and embedder status, the latest sessions, database and work-log size, write volume and how many projects' folders are not found. It also warns if the store is growing too fast. The keys are `s` to start or stop, `r` to restart, `f` to fix and `q` to leave. Agents use the CLI, never the desk.

## Skills

The repository holds skills under `skills/<name>/SKILL.md`, in the format Claude Code and Codex load natively, so git carries them to every computer. `office begin` lists them, `office skills` lists them again, and `context` and `search` find them by meaning. A skill tied to one computer sets `metadata.machine` to its `hostname`. `AGENTS.md` explains how to write one.

The `thread-avatar` skill lets a lead choose a small portrait once a conversation develops its own character. It works in any chat that can display images. Plain terminals and delegated tasks skip it. Images live outside the repository and the database. Keep them separately if you want old conversations to retain their pictures.

## Copying the store

The whole memory, including the work log, is that SQLite file. Stop the daemon and copy `memory.db` to the same place on the other machine, `~/.local/share/agent-office/`. Copy the `-wal` and `-shm` files too if they exist. Then start the daemon there. That makes a fork, not a live sync. Do not commit the database.

**Update the code first.** The schema migration only goes forward. A machine still running older code reads a newer store without complaint, then writes memories with no project and writes nothing to the work log or tool list. Run `git pull` on the destination before you copy the file. The new store migrates itself the first time the daemon opens it.

## Env

| Variable | Meaning |
|---|---|
| `OFFICE_HOME` | Data directory |
| `OFFICE_DB` | SQLite path |
| `OFFICE_PORT` | Listen port, default 7701 |
| `OFFICE_PYTHON` | Python with sentence-transformers |
| `OFFICE_MODEL` | Embedding model, default `all-MiniLM-L6-v2` |
| `OFFICE_PROJECT` | Default project for a session |
| `OFFICE_PROJECTS_DIR` | Where the office looks up a bare project name. The default is the folder that holds this checkout |
| `OFFICE_AUTHOR` | Your name. It is the default for `--by`, so your writes are signed without repeating the flag |
| `OFFICE_MIN_SIM` | Relevance floor for meaning-only hits, default `0.30` |
| `OFFICE_LOG_CAP` | Characters of work trail to keep, default `1000000` |
| `OFFICE_SKILLS` | Skills folder. The default is `skills/` in this checkout |
| `OFFICE_MACHINE` | This computer's name for `metadata.machine`. The default is `hostname` |
| `OFFICE_PYTHON_BUILD` | Interpreter that `install.sh` uses to build `./.venv`, default `python3` |

`--source` and `OFFICE_SOURCE` are the old names for `--project` and `OFFICE_PROJECT`, and they still work.

[docs/retrieval-floor.md](docs/retrieval-floor.md) explains how to choose `OFFICE_MIN_SIM` for a model.

## Tests

```bash
bun test
bun run typecheck
```
