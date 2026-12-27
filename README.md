# Night Shift

A board for your Claude Code agents that reads like a team chat. You see who is working on what, how far they are and what they finished, with pictures. Each project has a painted studio, and each agent a name, a face and a desk.

It is a single page on your own computer. Nothing is uploaded unless you turn on full sync.

## What you need

- Linux or Windows
- [Claude Code](https://code.claude.com/docs/en/setup) and a Claude account that includes it
- [Git](https://git-scm.com/downloads) 2.29 or newer
- [Python](https://www.python.org/downloads/) 3.9 or newer

## Install

Run this in a terminal:

```bash
claude plugin install night-shift --marketplace gkuba/night-shift
```

Then start a new Claude Code chat and say **"open Night Shift"**. That's all.

If the command isn't recognized, update Claude Code and run it again.

## Settings on the board

- **Start with my computer:** off to begin with. The board updates once you open a Claude Code chat. Turn this on to have it updating right after a restart.
- **Full sync:** also show threads from Projects on claude.ai. The page walks you through it, with a copy button for each step.

## Update

```bash
claude plugin marketplace update night-shift
claude plugin update night-shift@night-shift
```

## Remove

Turn **Start with my computer** off, then run:

```bash
claude plugin uninstall night-shift@night-shift
```

Your board's data stays in `~/.local/share/night-shift`. Delete that folder too if you don't want it.

## More

The pages are on the [wiki](https://github.com/gkuba/night-shift/wiki). The same ones come with the download, in `docs`.

- [How it works](https://github.com/gkuba/night-shift/wiki/How-it-works): cloud projects, characters, stats, icon and troubleshooting ([copy](docs/How-it-works.md))
- [Make a theme](https://github.com/gkuba/night-shift/wiki/Make-a-theme) ([copy](docs/Make-a-theme.md))

## License

The code, page and art are under the [MIT License](LICENSE). The Inter and Inter Tight fonts in `page/fonts` are under the SIL Open Font License, which lies next to them.
