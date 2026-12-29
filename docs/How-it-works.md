# How it works

Night Shift is a Claude Code plugin. Its hooks record what your chats and their subagents do, in `~/.local/share/night-shift` (`.local\share\night-shift` in your user folder on Windows). The board is one HTML page there that re-reads that data.

A small updater keeps the page live and saves what you choose on it. A new chat starts it if it isn't running. It listens on this computer only (127.0.0.1) and accepts nothing without a key that only your user can read.

## Cloud projects

Threads from Projects on claude.ai run no hooks, so they report through a repository of yours. Choose it under **Settings** on the board.

Make that repository private. Task titles, notes and pictures end up in it and in its history, so never put passwords, keys or personal details in a chat or status.

Threads report with one command, described in [STATUS.md](../night-shift/STATUS.md). The board puts it in your repository.

For this your computer needs access to the repository, and Git needs your name and email. The setup check in Settings tells you what is missing.

### Answering from the board

A chat or thread that ends on a question shows as waiting on you, with the question. So does a cloud report marked done whose note ends on one.

A waiting thread shows its question with buttons. To send a click straight to the thread, sign in once with `claude auth login`. Until then the answer is copied and the chat opens, so you can paste it. On Windows this needs Claude Code from its own installer. A chat on this computer works the second way when Remote Control is on for it. Without that, answer in the chat.

An answer from the board is fine for a review or a choice. Before a step that can't be undone, ask in the chat.

## Characters and studios

Click an agent, then the pencil beside its name, and pick another character. It changes everywhere, also on past tasks. The pencil beside a project's name does the same for its office, one of six. The Theme page lists them all.

## Character stats

Characters earn jobs, hours, finished posts, five skills and a level from their work, plus moods and badges. **Roster** in the sidebar ranks everyone. Stats stay when old tasks leave the board.

## Updates

An open board reloads itself after an update, and when no agent has reported for five minutes, once you have nothing open or half typed. It also checks as soon as you come back to it. Under **Settings**, **Refresh by itself** turns that off or sets how often it looks.

Some browsers open a new tab when a pinned page reloads itself (Vivaldi with **Restrict Pinned Tab to Current Site**). The board then stops after the first copy. Turn that setting off for the board's tab.

## Themes

A theme changes the portraits, banners and offices. See [Make a theme](Make-a-theme.md).

## Your own icon

Put a square picture named `icon.png` in the board's data folder.

## If something is off

- **The page doesn't update:** start a new chat, or ask Claude to open Night Shift.
- **Look for errors:** `watch.log` in the board's data folder.
- **You installed Night Shift by hand before:** installing the plugin takes over. It removes the old hooks from `~/.claude/settings.json` (a copy is kept beside it), moves the old skill folder into the data folder as `hand-install`, and keeps your board.

## Change the page

`night-shift/NightShift.html` is built from the files in `page/`. Edit those, then run `python3 page/build.py`.
