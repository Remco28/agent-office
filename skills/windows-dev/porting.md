# Linux-to-Windows differences

Check each module that touches the operating system against this list. The
examples are Python, but most of the points hold in any language.

## Child processes and signals

- `Popen.send_signal(signal.SIGINT)` raises `ValueError` on Windows. Windows
  only has `CTRL_C_EVENT`, `CTRL_BREAK_EVENT` and `terminate()`, and
  `SIGTERM` maps to `terminate()`. The console events need a shared
  console, so a GUI app often cannot send them at all. Stop a child through
  its own protocol, such as a "stop" line on stdin, or do the work
  in-process. Never rely on a signal to make a child finish a file.
- `start_new_session` and `process_group` are POSIX-only and do nothing on
  Windows. Use `creationflags=subprocess.CREATE_NEW_PROCESS_GROUP` if you
  need a group.
- A GUI app started with `pythonw.exe` opens a console window for every
  console child it starts. Pass `creationflags=subprocess.CREATE_NO_WINDOW`.
- Exit statuses differ. A killed process never has a negative status, and
  `terminate()` gives status 1. Code that reads a negative status as "killed
  by a signal" never sees one on Windows.
- Commands need their `.exe`, `.cmd` or `.bat`. `subprocess` finds `.exe`
  files on `PATH` but not `.cmd` files unless you name the extension. Prefer
  `sys.executable` for starting Python.

## Pipes

- `os.fpathconf` and `PC_PIPE_BUF` do not exist. Atomic pipe writes are not
  guaranteed.
- `os.set_blocking` works on pipes only from Python 3.12, and a non-blocking
  write behaves differently than on Linux. If the GUI must never block on a
  child, write from a separate thread with a queue.
- `select()` works only on sockets, not pipes. Read pipes from a thread.

## Files and folders

- An open file cannot be deleted or replaced. `os.remove`, `os.replace` and
  `shutil.rmtree` fail with `PermissionError` while any process has it open,
  and that includes antivirus. Close files before you delete them, and retry
  a delete briefly in cleanup code.
- `tempfile.NamedTemporaryFile` cannot be opened a second time by name while
  it is open. Use `delete_on_close=False`, which needs Python 3.12, or a
  temporary folder.
- The file system ignores case, so `Readme.md` and `README.md` are one file.
- Names cannot contain `< > : " / \ | ? *`, cannot end in a dot or a space,
  and cannot be `CON`, `PRN`, `AUX`, `NUL`, `COM1` to `COM9` or `LPT1` to
  `LPT9`, with any extension. Clean up any file name built from user text.
- Paths longer than 260 characters fail unless long paths are switched on.
  Keep data folders shallow.
- `os.O_NOFOLLOW` does not exist. `os.fchmod` exists only from Python 3.13,
  and on Windows it can only set the read-only flag. Modes such as `0o600`
  mean nothing. The user's profile folders are already private through
  their access lists, so keep private data there.
- Symlinks need administrator rights or Developer Mode. Do not depend on
  them.

## Where things go

- Use `platformdirs` instead of XDG variables or `~/.local`. On Windows,
  `%LOCALAPPDATA%\<App>` holds data and logs, and `%APPDATA%\<App>` holds
  settings that should follow the user to other computers.
- `platformdirs` needs two arguments to give those folders. Without
  `appauthor=False` it puts the app name in twice, as
  `%LOCALAPPDATA%\<App>\<App>`. Settings land under `%LOCALAPPDATA%` unless
  you pass `roaming=True`.
- A virtual environment keeps Python in `.venv\Scripts\python.exe`, not
  `.venv/bin/python`. Prefer `sys.executable` when the code runs in the same
  environment.
- Never write next to the program under `C:\Program Files`. Normal users
  cannot.

## Text

- Before Python 3.15, `open()` without `encoding` uses the Windows code page,
  usually cp1252, not UTF-8. Pass `encoding="utf-8"` everywhere, or set
  `PYTHONUTF8=1` for the process and its children.
- Console output may not be UTF-8. Never use the console as a protocol
  channel without setting the encoding on both ends.
- Git for Windows sets `core.autocrlf=true` system-wide by default, so a
  checkout on Windows has CRLF line endings. That breaks shell scripts and
  byte-exact tests. Do not change the human's git config. Add a
  `.gitattributes` to the repository instead, for example:

  ```
  * text=auto eol=lf
  *.cmd text eol=crlf
  *.bat text eol=crlf
  ```

  `cmd.exe` misreads some batch files with LF endings, which is why `.cmd`
  and `.bat` keep CRLF. Push the file before the human clones on Windows.
  A checkout made earlier keeps its CRLF files until it is renormalized. On
  a clean working tree, run `git rm -r --cached -q .` and then
  `git reset --hard`. Ask first if the tree has changes.

## Scripts and starting the app

- `.sh` scripts do not run. Use Python entry points, `uv run`, or `.cmd`
  files. Windows blocks `.ps1` scripts by default, so run one with
  `powershell -ExecutionPolicy Bypass -File <script>`. That flag applies to
  the one process and changes no setting.
- `/usr/bin/python3` does not exist, and `python3` is often the Microsoft
  Store stub, which opens the Store or prints a message instead of running
  Python. Use `sys.executable`, `uv run` or the `py` launcher. Do not split
  the app between system Python and a virtual environment on Windows. One
  environment can hold everything.

## Desktop integration

- **Global hotkeys.** Use `RegisterHotKey`. It fails if another app holds
  the combination, so report that to the user. Windows reserves most
  Win+letter combinations, including Win+R. Make the shortcut configurable.
  A shortcut made of modifiers alone, such as Win+Shift, needs a low-level
  keyboard hook instead.
- **A window on top that never takes focus.** Windows allows this. In Qt use
  `WindowStaysOnTopHint`, `FramelessWindowHint`, `Tool` and
  `WindowDoesNotAcceptFocus`, and show it with `WA_ShowWithoutActivating`.
- **Tray.** `QSystemTrayIcon` works, but Windows 11 puts new icons in the
  hidden overflow area until the user drags them out. Say so in the docs.
- **Clipboard.** Any app can set it, even without focus.
- **Notifications.** Proper toasts need an AppUserModelID and a Start menu
  shortcut that carries it. `QSystemTrayIcon.showMessage` works without one.
- **Elevated windows.** A normal app cannot send keys or paste into a window
  that runs as administrator, and a low-level keyboard hook does not see
  keys typed there. Test with an administrator terminal in front, and make
  sure the app tells the user what happened.

## Secrets

- Use `keyring`, which stores secrets in Windows Credential Manager. A
  secret can hold up to 2560 bytes. `keyring` stores text as UTF-16, so that
  is about 1280 characters. It is enough for API keys, but some long tokens
  do not fit, so test with the longest real value.

## Audio

- Capture in-process with `sounddevice` instead of a command-line recorder.
  Its PortAudio uses the MME host API on Windows by default and can use
  WASAPI. `query_devices()` lists the devices and their host APIs.
- Desktop apps can only use the microphone when *Settings → Privacy &
  security → Microphone → Let desktop apps access your microphone* is on.
  When it is off, capture fails or records silence. Check for silence and
  tell the user where the setting is.

## Security prompts

- SmartScreen warns about an unsigned program downloaded from the internet.
  Defender scans every new file, which makes installing many small files,
  such as a virtual environment, slow the first time.
- Anything that needs administrator rights shows a UAC prompt. Install per
  user, under the user's profile, so it never needs one.
