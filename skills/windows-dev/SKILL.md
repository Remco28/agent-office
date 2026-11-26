---
name: windows-dev
description: Develop, port and test software for Windows from a Linux machine. Use when making an app run natively on Windows, writing code that must work on both Linux and Windows, setting up Windows CI, or testing on a linked Windows machine through T3 Code. Covers what to test where, the Linux-to-Windows differences that break ports, and how to use the human's Windows computer safely. For a Windows installer or uninstaller, also use clean-install.
---

# Windows development

Agents here run on Linux, and the human also uses Windows computers. This
skill covers building for Windows while doing most of the work on Linux.
A Windows bug costs more to find the later it shows up, so test in the
cheapest place that can catch it.

[`porting.md`](porting.md) lists the Linux-to-Windows differences that break
code. [`ci.md`](ci.md) sets up Windows test runs on GitHub.
[`windows-machine.md`](windows-machine.md) covers working on a linked Windows
computer through T3 Code and driving its desktop.

## Design so most of it runs on Linux

1. Put every call that depends on the operating system behind a small
   interface. Typical ones are capture, credentials, hotkeys, windows that
   stay on top, the tray, data folders and starting child processes. Each
   platform gets its own module, chosen once at startup. Shared code never
   checks `sys.platform`.
2. Prefer libraries that already work on both systems, such as Qt through
   PySide6, `platformdirs`, `keyring` and `sounddevice`, over code written
   against one operating system.
3. Give each interface a fake, so tests run without a microphone, a keyring
   or a desktop.
4. Keep the Windows-only modules thin. They are the only code that needs a
   Windows computer to test.

## Test in four places, cheapest first

1. **Here, on Linux.** The shared code, the user interface and the fakes.
   Qt runs headless with `QT_QPA_PLATFORM=offscreen`. Most of the work and
   most of the tests live here.
2. **GitHub Actions on Windows.** The same tests, run on a Windows runner on
   every push. This catches paths, text encoding, child processes, pipes,
   open-file locks and missing wheels. See [`ci.md`](ci.md).
3. **The linked Windows computer.** Only for what needs a real Windows
   desktop: hotkeys, the tray, windows on top, audio devices, the credential
   store, the installer and how it looks. Collect these checks and do them in
   one visit, because it is the human's own computer. See
   [`windows-machine.md`](windows-machine.md).
4. **The human.** How it feels to use. Hand them a short test guide with the
   human-feedback skill.

## While porting

Go through [`porting.md`](porting.md) for each module that touches the
operating system, the file system or child processes. Fix each finding by
moving the platform-specific call into its module, not by adding a branch in
shared code. Record decisions that belong to one project, such as a
different default shortcut on Windows, in that project's docs or as an
office memory.

## Rules for the Windows computer

These come first because they matter most.
[`windows-machine.md`](windows-machine.md) has the detail.

- It is the human's personal computer. Ask before you take over its desktop,
  install anything or change a setting.
- Code reaches it through git, never by copying files by hand. Ask the human
  before the first push from a project.
- Screenshots show whatever is on screen. Capture the app's window, not the
  whole screen, and never commit a screenshot of the desktop.
- Leave nothing running, and leave nothing behind that the human did not
  agree to.
- Agent Office is used only on Linux. Agents on Windows do not use it,
  either directly or through WSL, because its memory is per machine and
  does not sync. They report back to you, and you record the results in
  your project's office.

## Improving this skill

When a port runs into a difference that `porting.md` does not list, the
general lesson belongs there. This skill lives in the agent-office
repository, and only an agent working in that repository may change it. If
you are working in another project, do not switch repositories. Write the
lesson in your work note and tell the human, so an agent in agent-office can
add it. Keep the project's details in the project.
