# Make a theme

A theme is a folder of pictures: **portraits**, **banners** and **offices**. Drop them in with the names and sizes below. There is no code to write.

1. Make a folder with the theme's name in the board's `Themes` folder, for example
   `~/.local/share/night-shift/Themes/Anime` (on Windows, `.local\share\night-shift\Themes\Anime` in your user folder).
2. Put the pictures in it.
3. Ask Claude Code to **"change the Night Shift theme to Anime"**.

You don't need them all. Wherever one is missing, or fails the check, the default is shown.

You can hand this page to your own Claude and ask it to make the theme.

## The pictures

PNG, JPG or WebP, up to 15 MB each. Capital letters in names don't matter.

| Name | Size | What it shows |
|---|---|---|
| `maya-face` | 1024 x 1024 or 800 x 800 | A portrait, head and shoulders, facing the viewer. It is shown as a circle, so keep the face in the middle |
| `studio1-wall` to `studio6-wall` | 3072 x 612 | An office's banner. Its bottom third fades out behind the page title |
| `studio1` to `studio6` | 1672 x 941 or 3344 x 1882 | The office, without people, screens off |
| `studio1-lit` to `studio6-lit` | same as its office | Optional: the same picture with the screens on. It shows where somebody sits |

The 30 portrait names: Maya, Marcus, Iris, Kenji, Elena, Walter, Zoe, Mateo, Felix, Nora, Danny, Freya, Omar, Yuki, Theo, Lucia, Ravi, Ingrid, Miles, Amara, Hugo, Leila, Boris, Mei, Gunnar, Ruby, Tomas, Clara, Owen, Chloe.

`studio2` is where the other chats sit. Projects share the other five.

## Where the desks are

An office seats five. Unless you say otherwise, the portraits go here, in percent of the picture (from the left, from the top):

| Desk | Portrait center | Width |
|---|---|---|
| 1, back left | 36.6, 39.2 | 3.4 |
| 2, back right | 58.7, 39.2 | 3.4 |
| 3, left | 26.6, 46.4 | 4.8 |
| 4, right | 73.2, 46.4 | 4.8 |
| 5, front | 51.6, 52.5 | 6 |

Draw your desks to match, and each portrait lands just in front of its screen.

For desks that stand elsewhere, or for lit screens, add `studio1.json` beside `studio1`, with five desks. `at` is the portrait's center, `size` its width (1 to 15), and `screens` lists each screen's corners (3 to 12 of them). All numbers but `size` run from 0 to 100.

```json
[{"at": [36.6, 39.2], "size": 3.4, "screens": [[[33.2, 37.0], [36.3, 37.0], [36.3, 42.3], [33.2, 42.3]]]},
 {"at": [58.7, 39.2]}, {"at": [26.6, 46.4]}, {"at": [73.2, 46.4]}, {"at": [51.6, 52.5]}]
```

Without screens there is nothing to light, so give them if you add a `-lit` picture. The files in the [default theme](https://github.com/gkuba/night-shift/tree/main/night-shift/Themes/Default) are complete examples.

## Good results

- **Each name stays the same person** in every theme: same apparent age, skin tone and build.
- **Everyone looks different**, also at 40 pixels wide.
- **No writing or logos** in any picture.

## The check

It runs by itself whenever something in a theme folder changes. To see what is ready, wrong or missing, ask Claude Code to **"check my Night Shift themes"**. It looks at the name, the real type of the picture, its size, and whether the file is complete.

Themes can come from strangers, so only pictures and the two kinds of text file on this page are ever read. Scripts, web pages, SVG files, links and subfolders are ignored, and nothing in a theme is run.

## Optional extras

- `maya-face-small`, 144 x 144: a portrait drawn for small sizes.
- `characters.json`: what the board's Theme page says about your characters. Every line is optional, up to 200 characters each. `color` marks the card.

  ```json
  {"walter": {"who": "Wizard, 60s", "style": "Old-school scholar", "color": "#f1f0fa", "look": "Silver beard, round glasses",
              "wears": "Grey robe", "head": "Pointed hat", "details": "Brass pocket watch", "sits": "Leaning back"}}
  ```

## Themes made before

An older theme keeps working. Its offices (2496 x 1632 or 3328 x 2176) and their `json` files are still read, and pictures the board no longer shows are left alone.
