# Nice to have

Ideas for later. Nothing here is being built yet.

- **Theme selection.** Pick a theme and the characters and studios change to its style, for example Anime, Cyberpunk or D&D. A theme is a folder of pictures, described in [Themes/README.md](night-shift/Themes/README.md). Still to do here: a theme picker on the board itself.
- **Linux and Windows for the public version.** New code is written for both. What is Linux only today:
  - Locking the data file uses `fcntl`, so the program doesn't start on Windows.
  - Opening the board uses `xdg-open`. Python's `webbrowser` works on both.
  - The live-update service is a systemd service. Windows needs a scheduled task that starts at login. It finds Claude Code as `claude`, and Windows may only have `claude.cmd`.
  - Board data lives in `~/.local/share/night-shift`. On Windows it belongs in `%LOCALAPPDATA%`.
  - The hook runs `python3` through `$HOME`. Windows often has only `python` or `py`, and hooks run in Git Bash or, without it, in PowerShell.
  - Some files are read in the system's own encoding. Windows needs UTF-8 stated, or accents break.
  - Replacing the data file can fail for a moment on Windows while the browser reads it, so it needs a retry.
  - Git calls from a hook could flash a console window, and the status cache holds read-only files that Windows won't delete.
  - The install steps in the README are shell commands. A small installer for both would replace them.
  - Projects are expected in `~/Projects`. That should be a setting.

  Testing: the automatic checks can run on GitHub's Windows machines, which are free for public repositories. Hooks, the scheduled task and the board in a browser get a check on a real Windows computer.
