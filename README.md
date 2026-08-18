# Radio Mosquito 🦟

The world's most annoying web radio. Every classic song pitched up +18 semitones through Rubber Band with mosquito EQ, so it buzzes like a zanzara at 3am.

**Live**: TBD (Render static)
**Domain (planned)**: radiomosquito.com

## Stack
- Vanilla HTML + CSS + JS (no framework, one page)
- Static site on Render
- Audio: server-side pre-rendered with `rubberband -p 18 --formant` + FFmpeg EQ
- Tracks: **public domain only** (Grieg, Wagner, Rossini, Strauss × 2, Joplin, Denza)

## Build a new track
```bash
rubberband -p 18 --formant --pitch-hq input.ogg tmp.wav
ffmpeg -y -i tmp.wav -af "highpass=f=700,equalizer=f=3500:width_type=q:width=2:g=6,equalizer=f=5500:width_type=q:width=3:g=4,alimiter=limit=0.95" -codec:a libmp3lame -q:a 5 public/tracks/name_mosquito.mp3
```
Then add an entry to `public/tracks.json`.

## Deploy
Push to GitHub → Render auto-deploys the `public/` folder.
