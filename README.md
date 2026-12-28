# Night Shift

A board for your Claude Code agents that reads like a team chat. You see who is working on what, how far they are and what they finished, with pictures. Each project has its own office, and each agent a name, a face and a desk.

It is a single page on your own computer. Nothing is uploaded unless you turn on full sync.

![The Night Shift overview: four project studios with their agents, and the questions waiting on you](docs/images/overview.webp)

## A look around

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/office.webp"><img src="docs/images/office.webp" alt="A project's office, with four agents at their desks and their progress"></a><br><b>Offices</b></td>
    <td width="50%" valign="top"><a href="docs/images/chat.webp"><img src="docs/images/chat.webp" alt="A project chat with a picture to review and buttons to answer"></a><br><b>Chat</b></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/agent-work.webp"><img src="docs/images/agent-work.webp" alt="An agent's panel with the task, the steps and the latest posts"></a><br><b>What an agent is doing</b></td>
    <td width="50%" valign="top"><a href="docs/images/agent-stats.webp"><img src="docs/images/agent-stats.webp" alt="An agent's panel with level, hours, skills and badges"></a><br><b>Character stats</b></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/roster.webp"><img src="docs/images/roster.webp" alt="The characters ranked by how much they have worked"></a><br><b>Roster</b></td>
    <td width="50%" valign="top"><a href="docs/images/settings.webp"><img src="docs/images/settings.webp" alt="The settings page with the setup check and switches"></a><br><b>Settings</b></td>
  </tr>
</table>

## Theme

Thirty characters and six studios come with it, and you can [make your own](https://github.com/gkuba/night-shift/wiki/Make-a-theme).

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/theme-characters.webp"><img src="docs/images/theme-characters.webp" alt="The theme page showing character portraits and their descriptions"></a><br><b>Characters</b></td>
    <td width="50%" valign="top"><a href="docs/images/theme-studios.webp"><img src="docs/images/theme-studios.webp" alt="The theme page showing the painted studios"></a><br><b>Studios</b></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/images/character-picker.webp"><img src="docs/images/character-picker.webp" alt="The window for choosing an agent's character, ranked by skill"></a><br><b>Choose a character</b></td>
    <td width="50%" valign="top"><a href="docs/images/studio-picker.webp"><img src="docs/images/studio-picker.webp" alt="The window for choosing a project's studio"></a><br><b>Choose a studio</b></td>
  </tr>
</table>

The pictures show invented projects.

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

The pages are on the [wiki](https://github.com/gkuba/night-shift/wiki). The same files are in the [docs](docs) folder.

- [How it works](https://github.com/gkuba/night-shift/wiki/How-it-works): cloud projects, characters, stats, icon and troubleshooting
- [Make a theme](https://github.com/gkuba/night-shift/wiki/Make-a-theme): your own portraits, banners and offices

## License

The code, page and art are under the [MIT License](LICENSE). The Inter and Inter Tight fonts in `page/fonts` are under the SIL Open Font License, which lies next to them.
