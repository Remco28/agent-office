# Windows tests on GitHub Actions

GitHub's hosted Windows runners are free for public repositories. For a
private repository, every Windows minute counts as two against the plan's
minutes. Adding a workflow and pushing it is the human's call, so ask first.

## A starting workflow

Save it as `.github/workflows/test.yml`. It assumes a uv project with a
committed `uv.lock`, because `--frozen` fails without one. Change the setup
and test commands to the project's own.

```yaml
name: test
on: [push, pull_request]
jobs:
  test:
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, windows-latest]
    runs-on: ${{ matrix.os }}
    defaults:
      run:
        shell: bash          # Git Bash on Windows, so one script serves both
    env:
      PYTHONUTF8: "1"
      QT_QPA_PLATFORM: offscreen
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv sync --frozen
      - run: uv run python -m unittest discover -s tests
```

## Notes

- Test both systems in one matrix, so a change that fixes Windows and
  breaks Linux shows up at once.
- `PYTHONUTF8: "1"` hides encoding bugs that users will still hit, because
  their computers do not set it. Either the app sets it for itself and its
  children, or at least one test runs without it.
- Mark a test that needs Linux, such as one that uses PipeWire, GNOME or
  D-Bus, with a skip on Windows that says why. For example,
  `@unittest.skipUnless(sys.platform == "linux", "needs PipeWire")`.
  Do the reverse for Windows-only modules. Each skip needs its reason.
- Large downloads such as model files belong in an `actions/cache` step
  keyed by their checksums, or the tests use a small fixture in their place.
- A runner has no microphone, no tray you can see and no logged-in user.
  Tests there use the fakes. Real devices are for the Windows computer.
- If the CI run fails only on Windows, read the log with the CI tools, which
  are `ci_logs` in T3 Code. Reproduce the case in a Linux test if you can,
  and fix it there.
