# Make a theme

A theme changes the look of all characters and studios. It is a folder of pictures with fixed names and sizes. There is nothing to configure and no code to write.

1. Make a folder with the theme's name in the board's `Themes` folder, for example
   `~/.local/share/night-shift/Themes/Anime` (on Windows, `.local\share\night-shift\Themes\Anime` in your user folder).
2. Drop the pictures in, with the names and sizes below.
3. Night Shift finds the folder by itself within two minutes and checks every file.
4. Ask Claude Code to **"change the Night Shift theme to Anime"**. The board's Theme page then shows its characters and studios.

You don't need all the pictures to start. Wherever one is missing, or fails the check, the default is shown.

## The pictures

PNG, JPG or WebP, up to 15 MB each. Capital letters in names don't matter.

**Characters.** Two pictures for each of the 30 people. Both are needed, so that the portrait always matches the person at the desk.

| Name | Size | What it shows |
|---|---|---|
| `maya-face` | 1024 x 1024 or 800 x 800 | Portrait, head and shoulders, facing the viewer |
| `maya-desk` | 1536 x 1536 or 768 x 768, **transparent background** | The same person on a chair, typing, seen from behind and the side |

The 30 names: Maya, Marcus, Iris, Kenji, Elena, Walter, Zoe, Mateo, Felix, Nora, Danny, Freya, Omar, Yuki, Theo, Lucia, Ravi, Ingrid, Miles, Amara, Hugo, Leila, Boris, Mei, Gunnar, Ruby, Tomas, Clara, Owen, Chloe.

**Studios.** One picture for each of the 8 rooms.

| Name | Size | What it shows |
|---|---|---|
| `studio1` to `studio8` | 2496 x 1632 or 3328 x 2176 | The whole room, without people or chairs. `studio2` is the basement: only the other chats sit there, never a project |
| `studio1-wall` to `studio8-wall` | 3072 x 612 | Optional: the room's window wall seen straight on, for the banner |

## Guides

The [`Guides`](https://github.com/gkuba/night-shift/tree/main/night-shift/Themes/Guides) folder has a picture for each studio and for the two character pictures. They show where the desks, screens, chairs and hands go. Draw or generate over them, and leave nothing of the guide visible.

| Person at the desk | Portrait | Studio |
|---|---|---|
| ![Guide for a person at the desk](https://raw.githubusercontent.com/gkuba/night-shift/main/night-shift/Themes/Guides/NAME-desk.png) | ![Guide for a portrait](https://raw.githubusercontent.com/gkuba/night-shift/main/night-shift/Themes/Guides/NAME-face.png) | ![Guide for a studio](https://raw.githubusercontent.com/gkuba/night-shift/main/night-shift/Themes/Guides/studio1.png) |

The board puts the screens, people and the things in front of them in the right place by itself, as long as the desks stand where the guide has them.

## Rules for good results

- **Each name stays the same person** in every theme: same apparent age, skin tone and build. Clothes, hair styling and props change. Walter is an older man with a silver beard, also as a wizard.
- **Everyone looks different.** No two share pants, shoes or a main color. Shrink all 30 to 60 pixels high: each should still be clearly someone else.
- **What the portrait shows is also there at the desk:** headwear, glasses, jewelry and clothes.
- **Both hands rest on the keyboard** in every posture.
- **Screens are painted dark and flat,** with nothing in front of them. The board draws the moving picture on them.
- **The two right-hand windows stay free** of furniture.
- **No writing or logos** in any picture.

### Theme sheet

```text
Theme name:
Style in one sentence:
Painting technique:            photo-like, cel shaded, oil ...
Light:                         where it comes from, time of day
What replaces the monitor:     flat, four corners: magic mirror, hologram ...
What replaces the keyboard:    both hands rest here: rune tablet, console ...
What replaces the chair:       same place and height
Never show:
```

### Character sheet

```text
Name:                          Zoe
Who:                           background, age, build     (same in every theme)
Face and hair:                 recognizable in every theme
Top and its color:
Bottoms and shoes:
Head, ears and neck:
Two personal details:          jewelry, scarf, tool, tattoo, bag ...
Posture:
```

### Studio sheet

```text
Studio:                        studio3
Two main colors:               different from the other studios
Furniture and props:
View and weather in the windows:
Light:
```

## The check

It runs by itself whenever something in a theme folder changes. The board lists files it can't use, for example `kenji-desk.png is 900 x 900, it must be 768 x 768 or 1536 x 1536`. To see what is ready, wrong or missing, ask Claude Code to **"check my Night Shift themes"**.

It looks at:

- the name, with a suggestion when it is almost right
- the real type of the picture, whatever its ending says
- exact size, file size, transparency, and whether the file is complete
- anything that doesn't belong in a theme

Themes can come from strangers, so only pictures and the two kinds of text file below are ever read. Scripts, web pages, SVG files, links and subfolders are ignored, and nothing in a theme is run.

## Optional extras

- `studio2-maya-desk`: Maya lit for studio 2. Without it, `maya-desk` is used in every room.
- `maya-face-small`, 144 x 144: a portrait drawn for small lists.
- `characters.json`: what the board's Theme page says about your characters. Every line is optional, up to 200 characters each. `color` marks the card.

  ```json
  {"walter": {"who": "Wizard, 60s", "style": "Old-school scholar", "color": "#f1f0fa", "look": "Silver beard, round glasses",
              "wears": "Grey robe, leather boots", "head": "Pointed hat", "details": "Brass pocket watch", "sits": "Leaning back"}}
  ```

- `studio3.json`: for a room whose desks stand elsewhere. Six desks, numbered as in the guide, in percent of the picture. `screen` has the corners of the glass from top left, clockwise. `at` moves the person and may be left out.

  ```json
  [{"screen": [[44.4, 26.9], [49.9, 31.3], [49.9, 35.9], [44.4, 31.7]], "at": [41.1, 50.0]}]
  ```

  With `at`, things that stand in front of a person need pictures of their own: `studio3-front-0` to `studio3-front-5`, 576 x 576, transparent.
