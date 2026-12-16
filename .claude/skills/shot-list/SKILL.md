---
name: shot-list
description: Add, update or remove a documentation screenshot ("Shot") in doc/screenshots.toml, the qtscreenshotter Shot List, from a plain-language request. Use whenever the user wants a new screenshot for the docs, wants to change what, where or how big an existing one is, rename or retire one, set a scene, project or locator for a shot, or asks what shots exist, even if they never say "shot list" or "toml". Also use after UI changes when a doc page needs a new image.
---

# Shot List maintenance

`doc/screenshots.toml` is the single record of every documentation image: its
size, theme, project, scene and locator. `qtscreenshotter` (ADR 0036) reads it
to retake images. This skill turns a request such as "add a shot of the Go
menu" into a correct edit of that file and its companions.

## Run the tool

Use the repo venv and run from the repo root:

```
.venv/bin/python -m qtscreenshotter.cli check     # validate, no capture
.venv/bin/python -m qtscreenshotter.cli status    # which images are stale or missing
```

`status` marks each shot `manual`, `needs-scene` (no scene yet, so the tool
cannot retake it) or a staleness state. Use it to answer "what is left to
automate". `check` exits 1 on any finding, including old warnings, so read the findings
and compare with what you changed. Do not run `bootstrap` to make an edit: it
rebuilds entries from the app's help topics and knows nothing about the request.

## Entry fields

One `[[shot]]` table per image. Keys the loader accepts, and nothing else:

| Key | Meaning |
| --- | --- |
| `id` | Unique. The filename minus `screenshot-` and `.png`. |
| `file` | `screenshot-<id>.png`, served from `doc/source/_static/`. |
| `kind` | `window` (default, captured by a scene), `composite` (built from other Shots, needs `inputs`, no `scene`) or `manual` (hand-made, never retaken). |
| `width`, `height` | Size in points. Required for `window` and `composite`. The image is exactly 2x. |
| `window_size` | `[w, h]` main window size, only when the shot needs a non-default window. |
| `theme` | `light` (default) or `dark`. |
| `scene` | A registered scene name. See below. |
| `project`, `locator` | Project and content location: `{ chapter = 1, section = 1, sentence = 2, expect = "text in that sentence" }`. `expect` makes the run fail loudly if the content moved. |
| `text` | Typed-in text a scene uses. |
| `inputs`, `split` | Composite only. `split` needs exactly two inputs. |
| `needs_review` | `true` when the size is a guess, so a human confirms it. |

Scenes are Python functions in `qtscreenshotter/scenes/`. List the registered
ones before writing `scene = "..."`: a name that is not registered fails
`check`. If no scene fits, leave `scene` off and say a scene still has to be
written; do not invent a name.

## Add

If the shot the user describes already has an entry, do not add a second one
and do not edit the existing one. Say which entry covers it, what state it is
in (`status`) and what is missing, such as a scene. Edit it only when the user
asked for a change. An unrequested comment is still a change to a file people
read line by line.

1. Pick the id and file. Check neither exists (`grep '^id = ' doc/screenshots.toml`).
2. Append the `[[shot]]` entry in the file's style, with a short comment above
   it saying what it shows and why its size or project was chosen.
3. Create a gray 2x placeholder PNG at `doc/source/_static/<file>` so the docs
   build before the real image exists. Never overwrite an existing PNG.
4. If a page should show it, add `.. thumbnail:: /_static/<file>` with an
   `:alt:` and a `.. TODO: screenshot <id>, see doc/screenshot_shotlist.md`
   line above it. A thumbnail with no entry fails `check`.
5. Add a row for it in `doc/screenshot_shotlist.md`.

Placeholder one-liner (size from the entry, 144 dpi like the real images):

```
.venv/bin/python -c "from PIL import Image; Image.new('RGB',(W*2,H*2),(200,200,200)).save('doc/source/_static/FILE', dpi=(144,144))"
```

## Update

Edit only the lines that change, with the Edit tool. Never load the file with
`tomllib` and dump it back: that deletes every comment, and the comments carry
the reasons for sizes and project choices. If the size changes, set
`needs_review = true` until someone has seen a capture. A changed size, theme or
description also changes that shot's row in `doc/screenshot_shotlist.md`, so
edit that row in the same step. Leave the other rows alone. Keep `id` and `file`
stable, since pages reference the filename. A rename means changing the id,
the file, the PNG name and every page reference together.

## Remove

Find every reference first: `grep -rn 'screenshot-<id>' doc README.md`. Remove
the page directives, then the entry and its row in `doc/screenshot_shotlist.md`.
Deleting the PNG is a separate step; ask before doing it, because for a shot
nobody has retaken yet the old image is the only copy of that UI.

## Finish

Run `check`, then `sphinx-build -q -b html doc/source <scratch dir>` and confirm
no warnings. Report what changed in the file, which findings are yours and
which were there before, and whether a scene is still missing. Capture itself
(`capture`, `promote`) needs a visible desktop and Screen Recording permission,
so only run it when the user asks.
