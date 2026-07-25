import os
import re
import tempfile
import glob
from flask import Flask, request, Response, jsonify
import yt_dlp

app = Flask(__name__)

# Set this in Render's environment variables (Settings -> Environment).
# Apps Script must send the same value in the X-Bridge-Secret header.
BRIDGE_SECRET = os.environ.get("BRIDGE_SECRET", "")

# Keep this conservative: Apps Script's UrlFetchApp hard-caps a single
# response at 50MB, so we refuse to hand back anything larger than that.
MAX_BYTES = 45 * 1024 * 1024  # 45MB safety margin under the 50MB GAS limit

YOUTUBE_URL_RE = re.compile(
    r"^(https?://)?(www\.)?(youtube\.com|youtu\.be|m\.youtube\.com)/"
)


def is_youtube_url(url: str) -> bool:
    return bool(YOUTUBE_URL_RE.match(url.strip()))


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/fetch", methods=["POST"])
def fetch_video():
    if BRIDGE_SECRET:
        if request.headers.get("X-Bridge-Secret") != BRIDGE_SECRET:
            return jsonify({"error": "unauthorized"}), 401

    data = request.get_json(force=True, silent=True) or {}
    url = (data.get("url") or "").strip()
    quality = data.get("quality", "480")

    if not url or not is_youtube_url(url):
        return jsonify({"error": "URL bukan link YouTube yang valid"}), 400

    format_map = {
        "1080": "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[height<=1080]",
        "720": "bestvideo[ext=mp4][height<=720]+bestaudio[ext=m4a]/best[height<=720]",
        "480": "bestvideo[ext=mp4][height<=480]+bestaudio[ext=m4a]/best[height<=480]",
        "360": "bestvideo[ext=mp4][height<=360]+bestaudio[ext=m4a]/best[height<=360]",
    }
    fmt = format_map.get(quality, format_map["480"])

    with tempfile.TemporaryDirectory() as tmpdir:
        outtmpl = os.path.join(tmpdir, "%(id)s.%(ext)s")
        ydl_opts = {
            "format": fmt,
            "outtmpl": outtmpl,
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "max_filesize": MAX_BYTES,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                title = info.get("title", "video")
        except Exception as e:
            return jsonify({"error": f"gagal download: {str(e)[:200]}"}), 502

        files = glob.glob(os.path.join(tmpdir, "*"))
        if not files:
            return jsonify({"error": "file tidak dihasilkan (mungkin melebihi batas ukuran)"}), 502

        filepath = files[0]
        size = os.path.getsize(filepath)
        if size > MAX_BYTES:
            return jsonify({"error": f"file terlalu besar ({size // 1024 // 1024}MB), coba kualitas lebih rendah"}), 413

        with open(filepath, "rb") as f:
            video_bytes = f.read()

        safe_title = re.sub(r'[\\/*?:"<>|]', "", title)[:80]
        headers = {
            "Content-Disposition": f'attachment; filename="{safe_title}.mp4"',
            "X-Video-Title": safe_title,
        }
        return Response(video_bytes, mimetype="video/mp4", headers=headers)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
