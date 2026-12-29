# Code Toon Video Maker

Render chibi cartoon story videos — school gym set, expressive characters,
camera zooms, flying props, captions and generated background music —
**entirely with code**. No AI video generation, no GPU, and no weekly
generation limit: if you can describe the story in a small JSON file,
this tool renders the MP4 on an ordinary computer.

![Style](https://img.shields.io/badge/render-code--only-blue)
![Python](https://img.shields.io/badge/python-3.9%2B-green)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

## Why

AI video tools ration generations (weekly limits, credits, queues).
For a repeatable cartoon format — same characters, same set, new story
every episode — code rendering is unlimited, free, and perfectly
consistent: the hero's jacket, hair and face never drift between scenes.

## Quick start

Requirements: Python 3.9+, [Pillow](https://python-pillow.org/), and
[ffmpeg](https://ffmpeg.org/) on your PATH.

```bash
pip install -r requirements.txt

# Render the included 30-second example story (1280x720, 30fps)
python toon_video_maker.py examples/basketball_timer.json -o basketball-timer.mp4

# Vertical reel / Shorts format
python toon_video_maker.py examples/basketball_timer.json -o reel.mp4 --width 720 --height 1280

# Mix in your own narration (music is ducked automatically)
python toon_video_maker.py my_story.json -o out.mp4 --audio narration.mp3

# Preview a single frame before a full render
python toon_video_maker.py my_story.json --preview-frame 12 --preview-out frame.png
```

A 30-second 720p video renders in about a minute on a modest CPU.

## Writing your own story

Stories are JSON. The stage is 1280×720; characters stand with their
feet at `[x, y]` coordinates on that stage.

```json
{
  "title": "My Episode",
  "school": "MAPLEWOOD HIGH",
  "duration": 12,
  "characters": {
    "hero":  {"outfit": "hero",  "hair": "curly_brown"},
    "girl":  {"outfit": "girl",  "hair": "buns"},
    "rival": {"outfit": "rival", "hair": "curly_black"},
    "coach": {"outfit": "coach", "hair": "cap"}
  },
  "scenes": [
    {
      "start": 0, "end": 4,
      "caption": "Match se pehle kuch ajeeb hua...",
      "camera": {"zoom_from": 1.0, "zoom_to": 1.25, "x": 640, "y": 390},
      "actors": {
        "hero": {"from": [300, 630], "to": [640, 640],
                 "pose": "run", "expression": "determined", "scale": 1.38}
      },
      "props": [
        {"type": "ball", "from": [700, 420], "to": [640, 262],
         "arc": 170, "start": 2.5, "end": 3.6}
      ]
    }
  ]
}
```

### Poses

`idle`, `hip`, `wave`, `celebrate`, `think`, `point`, `crossed`,
`clap`, `whisper`, `surprised`, `shrug`, `shoot`, `hold`, `salute`,
`run`, `cover_mouth`, `kneel`

### Expressions

`cool`, `happy`, `surprised`, `sad`, `determined`

### Actor options

| Option | Meaning |
|---|---|
| `from` / `to` | Feet position at scene start/end (smoothly interpolated) |
| `pose`, `expression` | From the lists above |
| `scale` | Character size (1.38 fills a 720p frame nicely) |
| `flip` | Face left instead of right |
| `jump` | Jump height in pixels across the scene |
| `speed_lines` | Anime-style speed lines behind the character |
| `sparkles` | Star sparkles around the character |

### Props

| Type | Options |
|---|---|
| `ball`, `paper` | `from`, `to`, `arc` (height), `start`, `end`, `bounce` |
| `ball_at` | Static ball at `at` |
| `bin` | Dustbin at `at` |
| `timer` | Glowing hologram orb + label; `anchor` to a character's hand, `text` for the label |

Set `"crowd": true` on a scene for a cheering crowd row, and
`"caption": "..."` for a subtitle pill (Hindi, English, Hinglish —
any text works).

## Honest limitations

This is a 2.5D cartoon renderer, not an AI video model. Characters are
drawn shapes with posed arms and expressions, so motion is snappy and
readable rather than fluid 3D animation. In exchange you get unlimited
renders, zero cost, exact character consistency, and full control of
every scene. New sets and outfits are just new drawing functions —
pull requests welcome.

## License

MIT — use it for your channel, your classroom, or your own tool.
