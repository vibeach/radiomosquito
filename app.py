"""Radio Mosquito — Flask web service.
Serves the static radio page + admin upload/URL-import endpoint.
Uploaded songs are pitch-shifted server-side and committed back to git so they
persist across Render redeploys.
"""
import base64
import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import requests
from flask import Flask, jsonify, render_template_string, request, send_from_directory, abort

APP_DIR = Path(__file__).resolve().parent
PUBLIC = APP_DIR / "public"
TRACKS_DIR = PUBLIC / "tracks"
TRACKS_JSON = PUBLIC / "tracks.json"

ADMIN_KEY = os.environ.get("RM_ADMIN_KEY", "RM-CHANGEME")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITHUB_REPO = os.environ.get("GITHUB_REPO", "vibeach/radiomosquito")
DEFAULT_SEMITONES = int(os.environ.get("RM_DEFAULT_SEMITONES", "18"))

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024  # 60 MB


# ---------- Static site ----------

@app.route("/")
def index():
    return send_from_directory(PUBLIC, "index.html")


@app.route("/<path:path>")
def static_file(path):
    if path == "admin":
        return admin_page()
    fp = PUBLIC / path
    if fp.is_file():
        return send_from_directory(PUBLIC, path)
    abort(404)


# ---------- Admin page ----------

ADMIN_HTML = """<!DOCTYPE html>
<html lang="it"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Radio Mosquito — admin</title>
<link rel="stylesheet" href="/style.css">
<style>
  body { overflow: auto !important; }
  .admin-wrap { max-width: 560px; margin: 40px auto; padding: 24px; position: relative; z-index: 6;
    background: #0d0d1a; border: 3px solid #F4E04D; border-radius: 12px; color: #F7E3AF; }
  .admin-wrap h1 { font-family: 'Lilita One',cursive; color: #F4E04D; font-size: 32px; margin-bottom: 8px; }
  .admin-wrap h2 { font-size: 16px; margin-top: 20px; color: #F4E04D; }
  .admin-wrap p, .admin-wrap li { font-size: 13px; line-height: 1.5; opacity: 0.85; }
  .admin-wrap form { display: flex; flex-direction: column; gap: 10px; margin: 12px 0; padding: 14px;
    background: #ffffff08; border-radius: 8px; }
  .admin-wrap input, .admin-wrap button, .admin-wrap select {
    padding: 10px; border-radius: 6px; border: 1px solid #F7E3AF40; background: #0d0d1a; color: #F7E3AF; font-family: inherit; font-size: 13px; }
  .admin-wrap button { background: #F4E04D; color: #0d0d1a; font-weight: bold; cursor: pointer; border: none; }
  .admin-wrap button:hover { background: #FFB84D; }
  .admin-wrap button:disabled { opacity: 0.4; cursor: wait; }
  .admin-wrap .row { display: flex; gap: 8px; }
  .admin-wrap .row > * { flex: 1; }
  .admin-wrap .status { padding: 10px; border-radius: 6px; margin-top: 8px; font-family: monospace; font-size: 12px; white-space: pre-wrap; word-break: break-word; }
  .admin-wrap .ok { background: #4ECDC420; border: 1px solid #4ECDC4; color: #4ECDC4; }
  .admin-wrap .err { background: #C73E1D20; border: 1px solid #C73E1D; color: #C73E1D; }
  .admin-wrap ul.tracks { list-style: none; padding: 0; }
  .admin-wrap ul.tracks li { padding: 6px 0; border-bottom: 1px solid #F7E3AF20; font-size: 12px; display: flex; justify-content: space-between; }
  .admin-wrap a { color: #F4E04D; }
</style>
</head><body>
<div class="night"><div class="stars"></div></div>
<div class="window"><div class="pane pane-tl"></div><div class="pane pane-tr"></div><div class="pane pane-bl"></div><div class="pane pane-br"></div><div class="frame-h"></div><div class="frame-v"></div><div class="mesh"></div>
<div class="admin-wrap">
  <h1>🦟 Admin</h1>
  <p>Aggiungi tracce a Radio Mosquito. Ogni caricamento viene pitch-shiftato server-side e committato su GitHub — Render riparte in ~2 min e la traccia va live.</p>

  <h2>1. Carica file audio</h2>
  <form id="fileForm">
    <input type="text" id="f_title" placeholder="Titolo (es. Bohemian Rhapsody)" required>
    <input type="text" id="f_artist" placeholder="Artista (es. Queen)" required>
    <div class="row">
      <input type="number" id="f_year" placeholder="Anno" value="2026" min="1500" max="2050">
      <select id="f_semi"><option value="12">+12 semitoni (lieve)</option><option value="18" selected>+18 semitoni (standard)</option><option value="24">+24 semitoni (aggressivo)</option></select>
    </div>
    <input type="file" id="f_file" accept="audio/*" required>
    <button type="submit">🦟 Zanzarifica &amp; pubblica</button>
    <div id="fileStatus" class="status" style="display:none"></div>
  </form>

  <h2>2. Carica da URL (YouTube, SoundCloud, MP3 diretto)</h2>
  <form id="urlForm">
    <input type="text" id="u_title" placeholder="Titolo" required>
    <input type="text" id="u_artist" placeholder="Artista" required>
    <div class="row">
      <input type="number" id="u_year" placeholder="Anno" value="2026" min="1500" max="2050">
      <select id="u_semi"><option value="12">+12</option><option value="18" selected>+18</option><option value="24">+24</option></select>
    </div>
    <input type="text" id="u_url" placeholder="https://youtube.com/watch?v=..." required>
    <button type="submit">📥 Scarica &amp; zanzarifica</button>
    <div id="urlStatus" class="status" style="display:none"></div>
  </form>

  <h2>Tracce attuali ({{ n_tracks }})</h2>
  <ul class="tracks">
  {% for t in tracks %}
    <li><span>{{ t.title }} — {{ t.artist }}</span><span style="opacity:0.5">{{ t.year }}</span></li>
  {% endfor %}
  </ul>
  <p style="margin-top:20px"><a href="/">← torna alla radio</a></p>
</div>
</div>

<script>
const KEY = new URLSearchParams(location.search).get('key');

async function submitFile(e) {
  e.preventDefault();
  const btn = e.target.querySelector('button');
  const st = document.getElementById('fileStatus');
  st.style.display = 'block'; st.className = 'status'; st.textContent = 'Uploading + processing... (30-90s)';
  btn.disabled = true;
  const fd = new FormData();
  fd.append('title', document.getElementById('f_title').value);
  fd.append('artist', document.getElementById('f_artist').value);
  fd.append('year', document.getElementById('f_year').value);
  fd.append('semitones', document.getElementById('f_semi').value);
  fd.append('file', document.getElementById('f_file').files[0]);
  try {
    const r = await fetch('/admin/upload?key=' + encodeURIComponent(KEY), {method:'POST', body: fd});
    const j = await r.json();
    st.className = 'status ' + (r.ok ? 'ok' : 'err');
    st.textContent = JSON.stringify(j, null, 2);
    if (r.ok) e.target.reset();
  } catch (err) { st.className = 'status err'; st.textContent = err.message; }
  btn.disabled = false;
}

async function submitUrl(e) {
  e.preventDefault();
  const btn = e.target.querySelector('button');
  const st = document.getElementById('urlStatus');
  st.style.display = 'block'; st.className = 'status'; st.textContent = 'Downloading + processing... (60-180s)';
  btn.disabled = true;
  const body = {
    title: document.getElementById('u_title').value,
    artist: document.getElementById('u_artist').value,
    year: parseInt(document.getElementById('u_year').value),
    semitones: parseInt(document.getElementById('u_semi').value),
    url: document.getElementById('u_url').value,
  };
  try {
    const r = await fetch('/admin/from-url?key=' + encodeURIComponent(KEY), {
      method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)
    });
    const j = await r.json();
    st.className = 'status ' + (r.ok ? 'ok' : 'err');
    st.textContent = JSON.stringify(j, null, 2);
    if (r.ok) e.target.reset();
  } catch (err) { st.className = 'status err'; st.textContent = err.message; }
  btn.disabled = false;
}

document.getElementById('fileForm').addEventListener('submit', submitFile);
document.getElementById('urlForm').addEventListener('submit', submitUrl);
</script>
</body></html>"""


def _load_tracks():
    if TRACKS_JSON.exists():
        return json.loads(TRACKS_JSON.read_text())
    return []


def admin_page():
    key = request.args.get("key", "")
    if key != ADMIN_KEY:
        return "forbidden", 403
    tracks = _load_tracks()
    return render_template_string(ADMIN_HTML, tracks=tracks, n_tracks=len(tracks))


# ---------- Audio processing ----------

def _slug(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s.lower()).strip("_")
    return s[:40] or "track"


def process_audio(input_path: Path, semitones: int) -> Path:
    """Rubberband + FFmpeg mosquito recipe. Returns path to output mp3."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_wav = Path(tmp.name)
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        out_mp3 = Path(tmp.name)
    subprocess.run(
        ["rubberband", "-p", str(semitones), "--formant", "--pitch-hq",
         str(input_path), str(tmp_wav)],
        check=True, capture_output=True, timeout=180,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(tmp_wav),
         "-af", "highpass=f=700,equalizer=f=3500:width_type=q:width=2:g=6,"
                "equalizer=f=5500:width_type=q:width=3:g=4,alimiter=limit=0.95",
         "-codec:a", "libmp3lame", "-q:a", "5", str(out_mp3)],
        check=True, capture_output=True, timeout=180,
    )
    tmp_wav.unlink(missing_ok=True)
    return out_mp3


def download_url(url: str) -> Path:
    """Download audio from URL (YouTube, SoundCloud, direct file) via yt-dlp."""
    out_template = tempfile.mktemp(suffix=".%(ext)s")
    r = subprocess.run(
        ["yt-dlp", "-x", "--audio-format", "mp3", "--audio-quality", "0",
         "-o", out_template, "--no-playlist", "--max-filesize", "40m", url],
        capture_output=True, text=True, timeout=300,
    )
    if r.returncode != 0:
        raise RuntimeError(f"yt-dlp failed: {r.stderr[-500:]}")
    # yt-dlp replaces %(ext)s with actual extension
    parent = Path(out_template).parent
    stem = Path(out_template).name.replace(".%(ext)s", "")
    for f in parent.iterdir():
        if f.name.startswith(stem):
            return f
    raise RuntimeError("yt-dlp: output file not found")


# ---------- GitHub commit ----------

def gh_headers():
    return {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def gh_get_sha(path: str) -> str | None:
    r = requests.get(f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}",
                     headers=gh_headers(), timeout=15)
    if r.status_code == 200:
        return r.json().get("sha")
    return None


def gh_put_file(path: str, content_bytes: bytes, message: str) -> dict:
    sha = gh_get_sha(path)
    body = {
        "message": message,
        "content": base64.b64encode(content_bytes).decode(),
        "branch": "main",
    }
    if sha:
        body["sha"] = sha
    r = requests.put(f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}",
                     headers=gh_headers(), json=body, timeout=30)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"GitHub commit failed {r.status_code}: {r.text[:500]}")
    return r.json()


def persist_track(mp3_path: Path, title: str, artist: str, year: int, semitones: int) -> dict:
    slug = f"{_slug(artist)}_{_slug(title)}"
    filename = f"{slug}_mosquito.mp3"
    audio_bytes = mp3_path.read_bytes()

    # Commit audio file to GitHub
    gh_put_file(f"public/tracks/{filename}", audio_bytes,
                f"add track: {artist} — {title} (+{semitones} semi)")

    # Update tracks.json: prepend new entry
    tracks = _load_tracks()
    new_entry = {"title": title, "artist": artist, "year": year,
                 "src": f"tracks/{filename}"}
    # Remove any existing entry with same src (idempotent)
    tracks = [t for t in tracks if t.get("src") != new_entry["src"]]
    tracks.insert(0, new_entry)
    gh_put_file("public/tracks.json",
                (json.dumps(tracks, indent=2, ensure_ascii=False) + "\n").encode(),
                f"tracks.json: add {artist} — {title}")

    # Also update local file so admin page reflects immediately (until next deploy)
    TRACKS_DIR.mkdir(parents=True, exist_ok=True)
    (TRACKS_DIR / filename).write_bytes(audio_bytes)
    TRACKS_JSON.write_text(json.dumps(tracks, indent=2, ensure_ascii=False) + "\n")

    return {"ok": True, "filename": filename, "count": len(tracks),
            "note": "Live via git commit. Render redeploys in ~2 min."}


# ---------- Admin endpoints ----------

def _check_key():
    if request.args.get("key") != ADMIN_KEY:
        abort(403, description="bad key")


@app.route("/admin/upload", methods=["POST"])
def upload():
    _check_key()
    f = request.files.get("file")
    title = (request.form.get("title") or "").strip()
    artist = (request.form.get("artist") or "").strip()
    year = int(request.form.get("year") or 2026)
    semi = int(request.form.get("semitones") or DEFAULT_SEMITONES)
    if not (f and title and artist):
        return jsonify({"error": "missing file/title/artist"}), 400
    if not GITHUB_TOKEN:
        return jsonify({"error": "no GITHUB_TOKEN configured"}), 500

    ext = Path(f.filename).suffix.lower() or ".mp3"
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        f.save(tmp.name)
        in_path = Path(tmp.name)

    try:
        out = process_audio(in_path, semi)
        result = persist_track(out, title, artist, year, semi)
        return jsonify(result)
    except subprocess.CalledProcessError as e:
        return jsonify({"error": "audio processing failed",
                        "stderr": e.stderr.decode()[-500:] if e.stderr else ""}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        in_path.unlink(missing_ok=True)
        try: out.unlink(missing_ok=True)
        except Exception: pass


@app.route("/admin/from-url", methods=["POST"])
def from_url():
    _check_key()
    body = request.get_json(silent=True) or {}
    url = (body.get("url") or "").strip()
    title = (body.get("title") or "").strip()
    artist = (body.get("artist") or "").strip()
    year = int(body.get("year") or 2026)
    semi = int(body.get("semitones") or DEFAULT_SEMITONES)
    if not (url and title and artist):
        return jsonify({"error": "missing url/title/artist"}), 400
    if not GITHUB_TOKEN:
        return jsonify({"error": "no GITHUB_TOKEN configured"}), 500

    try:
        dl = download_url(url)
        out = process_audio(dl, semi)
        result = persist_track(out, title, artist, year, semi)
        dl.unlink(missing_ok=True)
        out.unlink(missing_ok=True)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/health")
def health():
    return jsonify({"ok": True, "tracks": len(_load_tracks())})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), debug=False)
