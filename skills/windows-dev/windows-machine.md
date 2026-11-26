# Working on the linked Windows computer

The human links their Windows computer to T3 Code on the Linux machine. An
agent on Linux can then hand work to an agent on the Windows computer. That
agent runs on Windows, in the human's account, in its own checkout.

Linking is a beta feature of T3 Code. Its documentation is
`docs/user/remote-access.md` in the T3 Code repository at
github.com/pingdotgg/t3code. Check it when something here no longer
matches.

## Which server to link

T3 Code on Windows can run its server in Windows, in WSL, or both. Each
server is its own environment, with its own projects. Native Windows work
needs the Windows one. Before handing work over, call `t3_environment_read`
with the server's `environmentId`. The Windows server reports `os` as
`windows`, and a WSL server reports `linux`. A WSL agent can start Windows
programs through `powershell.exe` or `cmd.exe /c`, but it tends to fall back
to Linux tools. One example is a Linux `uv` that builds a Linux `.venv`
inside the Windows checkout. Reading `/mnt/c` from WSL is also slow. If only
a WSL server is linked, ask the human to also run the Windows server and
link it.

Each server has its own settings, even in one desktop app. Both
Labs → Linked environments and Sharing & access → T3 Connect must be on for
the Windows server itself. Turning them on for the WSL server does not
count. A link card that says the computer has no reachable address means
T3 Connect is off for that server. One that says linked environments is off
means the Labs switch is off for that server.

## How the link works

- The link goes one way, from the Linux machine to the Windows computer.
  Linux agents can start work there. Windows agents cannot start work here
  unless the human also linked back.
- The human picks the access level when linking: `read-only`,
  `approval-required`, `auto-accept-edits`, `auto` or `full-access`. Below
  `full-access`, Linux agents can manage only the threads they started, and
  project setup scripts are skipped. Ask for `auto`. It lets the Windows
  agent run commands without asking each time, and it is enough for this
  skill. It cannot clone or register projects there, so the human does
  that.
- The Windows computer must be on, awake and signed in. A locked screen
  keeps the link working, but not the desktop. While it is locked,
  screenshots come back black and simulated keys go nowhere. Signing out
  stops T3 Code.
- Files, screenshots and HTML renders made there stay on the Windows
  computer. Neither you nor the human sees them here unless the human
  connects to that computer directly in T3 Code.
- A link expires after 30 days without use.

## Before you start

1. List the linked computers with `t3_environment_links`. If the tool is
   missing, ask the human to switch on Settings → Labs → Linked environments
   on both computers. If no Windows computer is listed, ask them to link it,
   for example with `t3_environment_link`, which shows them a card. Never
   ask for a pairing code in chat.
2. Ask the human whether you may use the computer now, and whether they are
   at it. If they are working on it, keep to command-line checks and leave
   the desktop alone. Desktop checks need the screen unlocked.
3. Find the project's checkout there with `t3_project_list` and that
   computer's `environmentId`. Work cannot start without one, because
   `delegate_task` needs its `projectId`. If there is none, ask the human
   where it should go. Then ask them to clone it with Windows git, not WSL
   git, and add it as a project in that server's T3 Code. With `auto`
   access you cannot do it yourself.

## Getting code there

- Code moves through git. Push a branch from Linux, and have the Windows
  agent fetch and check it out. Fixes made on Windows are committed to the
  same branch and pushed back. Never copy files by hand, because then nobody
  knows which version was tested.
- Ask the human before the first push from a project, and record their
  answer as an office memory, so the next agent does not ask again.

## Giving the Windows agent its work

First call `orchestrator_capabilities` with that `environmentId`, to see
which agents and models run there. Then hand the work over with
`delegate_task`, with `target.environmentId` and `target.projectId` set to
the Windows computer's environment and project. The result comes back to
your thread when the agent finishes. Brief it as you would any colleague,
because it knows only what you write:

- the branch to check out, and the exact commands to set up and to test;
- the list of checks to do, each with what counts as a pass;
- the rules below, word for word;
- what to report: the result of each check, any error output in full, and
  what it left on the computer.

Collect checks and send them together. Each visit uses the human's computer.

## Rules for the Windows agent

Put these in every brief.

- This is the human's personal computer. Install nothing system-wide and
  change no settings without asking. Project dependencies go in the
  project's own environment, for example with `uv sync`. Anything that
  changes the computer outside the project follows the clean-install skill.
- Take screenshots of the app's window, not of the whole screen. Never
  commit a screenshot, and never save one outside the scratch folder.
- Close everything you started: the app, its child processes, and any test
  helpers. Report anything you could not close.
- Agents on Windows do not use Agent Office, either directly or through
  WSL. Skip the check-in, even where the project's AGENTS.md asks for one,
  and write no memories or work notes. Put everything in your final report.
  The agent on Linux that handed over the work records the results in its
  own project's office.

## Driving the desktop

With T3 Code's desktop app running on Windows, the agents it starts run in
the human's desktop session, and their windows appear on screen. This was
seen on 2026-11-26. T3 Code can also run as a background task with no
window, and that case has not been checked. Check once per computer before
any GUI test, in two steps. The agent on Linux records the answer as an
office memory.

1. Compare the agent's session with the desktop's:
   `[Diagnostics.Process]::GetCurrentProcess().SessionId` against
   `(Get-Process explorer).SessionId`. They must match, and must not be 0.
   `qwinsta` does not exist on Windows Home, so do not rely on it.
2. Have the agent show a small window of its own with a unique title that
   closes itself after 15 seconds, and ask the human whether they saw it. A
   PowerShell WinForms form works. Do not use Notepad, because on Windows 11
   a new Notepad may open as a tab in the human's own Notepad window.
   `Write-Output` inside a WinForms event handler never reaches stdout, so
   have the script write what it saw to a temporary file instead.

Do not run GUI tests over SSH. Windows runs SSH sessions apart from the
desktop, and their windows never appear.

- **Find and use controls** with Windows UI Automation, for example
  `pywinauto` with `backend="uia"`. In the app, give every control a stable
  accessible name with Qt's `setAccessibleName`, so tests find it by name
  and not by position.
- **Screenshots of one window**: `window.capture_as_image()` in pywinauto,
  which needs Pillow. Make the test process DPI-aware first with
  `ctypes.windll.shcore.SetProcessDpiAwareness(2)`, or the coordinates and
  sizes are off on a scaled display.
- **Keys**: `pywinauto.keyboard.send_keys("^%r")` sends Ctrl+Alt+R through
  `SendInput`, which reaches hotkeys registered with `RegisterHotKey`. A
  low-level keyboard hook sees such keys marked as injected, so do not
  filter injected keys in the app.
- **Microphone**: test the path from an audio file first, through the app's
  import or a fake device. A virtual audio cable can play a file into the
  "microphone", but installing one needs administrator rights, so ask.
- **Logs**: read the app's log from its data folder, such as
  `%LOCALAPPDATA%\<App>`, and include the relevant lines in the report.

## Getting results back

The Windows agent's final message is the report, so ask for everything you
need in it. Screenshots stay on the Windows computer. Ask the agent to
describe what each one shows, with the file path, so the human can open it
there. Then record what was checked, on which commit, in the project's
office work log on Linux.
