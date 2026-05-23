import argparse
import json
import re
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


DEFAULT_FFMPEG = Path(r"C:\Program Files\ShareX\ffmpeg.exe")
DEFAULT_REALESRGAN = Path(r".\tools\realesrgan-ncnn-vulkan\realesrgan-ncnn-vulkan.exe")
FORMATS = {"mp4", "mkv", "mov"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"}
FALLBACK_WIDTH = 1920
FALLBACK_HEIGHT = 1080

JOB_LOCK = threading.Lock()
JOB = {
    "running": False,
    "status": "Idle",
    "logs": [],
    "output": "",
    "error": "",
    "started_at": None,
    "finished_at": None,
    "progress_current": 0,
    "progress_total": 0,
    "progress_percent": 0,
    "eta_seconds": None,
    "video_current": 0,
    "video_total": 0,
}


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Anime Video Upscaler</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #121417;
      --panel: #1b1f25;
      --panel-2: #222832;
      --text: #eef2f6;
      --muted: #aeb7c2;
      --border: #343c48;
      --accent: #46b4a5;
      --accent-2: #f1c35b;
      --danger: #ff6b6b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Segoe UI, system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
      background: var(--bg);
      color: var(--text);
    }
    main {
      width: min(980px, calc(100vw - 32px));
      margin: 28px auto;
    }
    h1 {
      margin: 0 0 18px;
      font-size: 28px;
      font-weight: 650;
      letter-spacing: 0;
    }
    form, .status {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 18px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }
    .full { grid-column: 1 / -1; }
    label {
      display: block;
      margin-bottom: 7px;
      color: var(--muted);
      font-size: 13px;
    }
    input, select, button {
      height: 38px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--panel-2);
      color: var(--text);
      font: inherit;
    }
    input, select {
      width: 100%;
      padding: 0 10px;
    }
    .mode-row {
      display: flex;
      align-items: center;
      gap: 10px;
      min-height: 38px;
    }
    .mode-row input {
      width: 18px;
      height: 18px;
      accent-color: var(--accent);
    }
    .mode-row label {
      margin: 0;
      color: var(--text);
      font-size: 14px;
    }
    .hidden {
      display: none;
    }
    .path-row {
      display: grid;
      grid-template-columns: 1fr 112px;
      gap: 8px;
    }
    button {
      padding: 0 14px;
      cursor: pointer;
    }
    button.primary {
      margin-top: 16px;
      min-width: 150px;
      background: var(--accent);
      border-color: var(--accent);
      color: #071312;
      font-weight: 650;
    }
    button:disabled {
      opacity: .55;
      cursor: not-allowed;
    }
    .status {
      margin-top: 16px;
    }
    .status-line {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }
    .pill {
      display: inline-flex;
      align-items: center;
      min-height: 28px;
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--panel-2);
      color: var(--accent-2);
      font-size: 13px;
    }
    pre {
      margin: 0;
      height: 310px;
      overflow: auto;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
      background: #0b0d10;
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 12px;
      color: #d7dde5;
      font: 12px Consolas, "Cascadia Mono", monospace;
    }
    .error { color: var(--danger); }
    .progress-wrap {
      margin-top: 14px;
      border-top: 1px solid var(--border);
      padding-top: 14px;
    }
    .progress-meta {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 8px;
      color: var(--muted);
      font-size: 13px;
    }
    progress {
      width: 100%;
      height: 18px;
      accent-color: var(--accent);
    }
    .terminal {
      margin-top: 14px;
    }
    .terminal summary {
      cursor: pointer;
      color: var(--muted);
      user-select: none;
    }
    .terminal[open] summary {
      margin-bottom: 10px;
    }
    @media (max-width: 760px) {
      .grid { grid-template-columns: 1fr; }
      .path-row { grid-template-columns: 1fr; }
      main { width: min(100vw - 20px, 980px); }
    }
  </style>
</head>
<body>
  <main>
    <h1>Anime Video Upscaler</h1>
    <form id="upscaleForm">
      <div class="grid">
        <div>
          <label for="sourceMode">Input source</label>
          <select id="sourceMode" name="source_mode">
            <option value="local">Local video</option>
            <option value="youtube">YouTube link</option>
          </select>
        </div>
        <div class="mode-row" id="batchRow">
          <input id="batchMode" name="batch_mode" type="checkbox">
          <label for="batchMode">Process a group of videos</label>
        </div>
        <div class="full" id="localInputRow">
          <label for="inputPath" id="inputLabel">Input video path</label>
          <div class="path-row">
            <input id="inputPath" name="input_path" autocomplete="off" required>
            <button type="button" id="browseInput">Browse</button>
          </div>
        </div>
        <div class="full hidden" id="youtubeInputRow">
          <label for="youtubeUrl">YouTube URL</label>
          <div class="path-row">
            <input id="youtubeUrl" name="youtube_url" autocomplete="off">
            <button type="button" id="checkYoutube">Check</button>
          </div>
        </div>
        <div class="hidden" id="youtubeQualityRow">
          <label for="youtubeQuality">YouTube download quality</label>
          <select id="youtubeQuality" name="youtube_quality">
            <option value="best">Best available</option>
            <option value="1080">Best up to 1080p</option>
            <option value="720">Best up to 720p</option>
            <option value="480">Best up to 480p</option>
          </select>
        </div>
        <div class="full">
          <label for="outputDir">Output save location</label>
          <div class="path-row">
            <input id="outputDir" name="output_dir" autocomplete="off" required>
            <button type="button" id="browseOutput">Browse</button>
          </div>
        </div>
        <div>
          <label for="outputName">Output name</label>
          <input id="outputName" name="output_name" value="output_1440x1080" required>
        </div>
        <div>
          <label for="outputFormat">Output format</label>
          <select id="outputFormat" name="output_format">
            <option value="mp4">mp4</option>
            <option value="mkv">mkv</option>
            <option value="mov">mov</option>
          </select>
        </div>
        <div>
          <label for="resolution">Output resolution</label>
          <select id="resolution" name="resolution" required>
            <option value="">Select an input video first</option>
          </select>
        </div>
        <div>
          <label for="scale">Real-ESRGAN scale</label>
          <select id="scale" name="scale">
            <option value="3">3x</option>
            <option value="2">2x</option>
            <option value="4">4x</option>
          </select>
        </div>
        <div>
          <label for="crf">Quality CRF</label>
          <input id="crf" name="crf" type="number" min="0" max="35" value="16" required>
        </div>
      </div>
      <button class="primary" id="startButton" type="submit">Start Upscaling</button>
    </form>

    <section class="status">
      <div class="status-line">
        <strong>Status</strong>
        <span class="pill" id="status">Idle</span>
      </div>
      <div class="progress-wrap" id="progressWrap">
        <div class="progress-meta">
          <span id="progressText">0 / 0 frames</span>
          <span id="videoText">Video 0 / 0</span>
          <span id="etaText">ETA: calculating</span>
        </div>
        <progress id="progressBar" value="0" max="100"></progress>
      </div>
      <details class="terminal" id="terminal">
        <summary>Status terminal</summary>
        <pre id="logs"></pre>
      </details>
    </section>
  </main>

  <script>
    const form = document.querySelector("#upscaleForm");
    const startButton = document.querySelector("#startButton");
    const statusEl = document.querySelector("#status");
    const logsEl = document.querySelector("#logs");
    const sourceModeEl = document.querySelector("#sourceMode");
    const inputPathEl = document.querySelector("#inputPath");
    const inputLabelEl = document.querySelector("#inputLabel");
    const batchModeEl = document.querySelector("#batchMode");
    const batchRow = document.querySelector("#batchRow");
    const localInputRow = document.querySelector("#localInputRow");
    const youtubeInputRow = document.querySelector("#youtubeInputRow");
    const youtubeQualityRow = document.querySelector("#youtubeQualityRow");
    const youtubeUrlEl = document.querySelector("#youtubeUrl");
    const resolutionEl = document.querySelector("#resolution");
    const progressWrap = document.querySelector("#progressWrap");
    const progressText = document.querySelector("#progressText");
    const videoText = document.querySelector("#videoText");
    const etaText = document.querySelector("#etaText");
    const progressBar = document.querySelector("#progressBar");

    function formatEta(seconds) {
      if (seconds === null || seconds === undefined) return "ETA: calculating";
      if (seconds <= 0) return "ETA: almost done";
      const rounded = Math.round(seconds);
      const hours = Math.floor(rounded / 3600);
      const minutes = Math.floor((rounded % 3600) / 60);
      const secs = rounded % 60;
      if (hours) return `ETA: ${hours}h ${minutes}m`;
      if (minutes) return `ETA: ${minutes}m ${secs}s`;
      return `ETA: ${secs}s`;
    }

    async function fillResolutions(url) {
      const response = await fetch(url);
      const data = await response.json();
      if (!response.ok) {
        const message = data.error || "Could not read video info";
        resolutionEl.innerHTML = `<option value="">${message}</option>`;
        logsEl.textContent += `\n${message}`;
        if (data.resolutions) {
          data.resolutions.forEach((item) => {
            const option = document.createElement("option");
            option.value = `${item.width}x${item.height}`;
            option.textContent = item.label || `${item.width} x ${item.height}`;
            if (item.recommended) option.selected = true;
            resolutionEl.appendChild(option);
          });
        }
        return;
      }
      resolutionEl.innerHTML = "";
      data.resolutions.forEach((item) => {
        const option = document.createElement("option");
        option.value = `${item.width}x${item.height}`;
        option.textContent = item.label || `${item.width} x ${item.height}`;
        if (item.recommended) option.selected = true;
        resolutionEl.appendChild(option);
      });
    }

    async function loadVideoInfo() {
      const path = inputPathEl.value.trim();
      resolutionEl.innerHTML = `<option value="">Loading video info...</option>`;
      if (!path) return;
      const firstPath = path.split("|")[0].trim();
      await fillResolutions(`/video-info?path=${encodeURIComponent(firstPath)}`);
    }

    async function loadYoutubeInfo() {
      const url = youtubeUrlEl.value.trim();
      resolutionEl.innerHTML = `<option value="">Loading YouTube info...</option>`;
      if (!url) return;
      await fillResolutions(`/youtube-info?url=${encodeURIComponent(url)}`);
    }

    function updateSourceMode() {
      const youtube = sourceModeEl.value === "youtube";
      localInputRow.classList.toggle("hidden", youtube);
      batchRow.classList.toggle("hidden", youtube);
      youtubeInputRow.classList.toggle("hidden", !youtube);
      youtubeQualityRow.classList.toggle("hidden", !youtube);
      inputPathEl.required = !youtube;
      youtubeUrlEl.required = youtube;
      resolutionEl.innerHTML = `<option value="">${youtube ? "Enter a YouTube URL first" : "Select an input video first"}</option>`;
    }

    async function browse(kind) {
      const response = await fetch(`/browse?kind=${kind}&batch=${batchModeEl.checked ? "1" : "0"}`);
      const data = await response.json();
      if (!data.path && !data.paths) return;
      if (kind === "file") {
        inputPathEl.value = data.paths ? data.paths.join("|") : data.path;
        loadVideoInfo();
      }
      if (kind === "dir") document.querySelector("#outputDir").value = data.path;
    }

    document.querySelector("#browseInput").addEventListener("click", () => browse("file"));
    document.querySelector("#browseOutput").addEventListener("click", () => browse("dir"));
    document.querySelector("#checkYoutube").addEventListener("click", loadYoutubeInfo);
    sourceModeEl.addEventListener("change", updateSourceMode);
    youtubeUrlEl.addEventListener("change", loadYoutubeInfo);
    youtubeUrlEl.addEventListener("blur", loadYoutubeInfo);
    batchModeEl.addEventListener("change", () => {
      inputPathEl.value = "";
      resolutionEl.innerHTML = `<option value="">Select an input video first</option>`;
      inputLabelEl.textContent = batchModeEl.checked ? "Input video paths" : "Input video path";
    });
    inputPathEl.addEventListener("change", loadVideoInfo);
    inputPathEl.addEventListener("blur", loadVideoInfo);
    updateSourceMode();

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      startButton.disabled = true;
      progressWrap.style.display = "block";
      progressBar.value = 0;
      progressText.textContent = "0 / 0 frames";
      videoText.textContent = "Video 0 / 0";
      etaText.textContent = "ETA: calculating";
      const body = Object.fromEntries(new FormData(form).entries());
      const response = await fetch("/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      const data = await response.json();
      if (!response.ok) {
        startButton.disabled = false;
        logsEl.textContent += `\n${data.error || "Unable to start job"}`;
      }
    });

    async function poll() {
      const response = await fetch("/status");
      const data = await response.json();
      statusEl.textContent = data.status;
      logsEl.textContent = data.logs.join("\n");
      logsEl.scrollTop = logsEl.scrollHeight;
      startButton.disabled = data.running;
      if (data.running || data.progress_total) {
        progressWrap.style.display = "block";
      }
      const total = data.progress_total || 0;
      const current = data.progress_current || 0;
      const percent = data.progress_percent || 0;
      const videoCurrent = data.video_current || 0;
      const videoTotal = data.video_total || 0;
      progressBar.value = percent;
      progressText.textContent = `${current} / ${total} frames (${percent.toFixed(1)}%)`;
      videoText.textContent = `Video ${videoCurrent} / ${videoTotal}`;
      etaText.textContent = formatEta(data.eta_seconds);
      setTimeout(poll, 1500);
    }
    poll();
  </script>
</body>
</html>
"""


def log(message):
    with JOB_LOCK:
        JOB["logs"].append(message)
        JOB["logs"] = JOB["logs"][-600:]


def set_job(**updates):
    with JOB_LOCK:
        JOB.update(updates)


def update_progress(current, total, eta_seconds=None):
    percent = 0
    if total:
        percent = min(100, (current / total) * 100)
    set_job(
        progress_current=current,
        progress_total=total,
        progress_percent=round(percent, 1),
        eta_seconds=eta_seconds,
    )


def run(command):
    log("Running: " + " ".join(f'"{part}"' if " " in str(part) else str(part) for part in command))
    process = subprocess.Popen(
        [str(part) for part in command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert process.stdout is not None
    for line in process.stdout:
        line = line.strip()
        if line:
            log(line)
    if process.wait() != 0:
        raise subprocess.CalledProcessError(process.returncode, [str(part) for part in command])


def run_with_frame_progress(command, output_dir, total_frames):
    log("Running: " + " ".join(f'"{part}"' if " " in str(part) else str(part) for part in command))
    process = subprocess.Popen(
        [str(part) for part in command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    def read_output():
        assert process.stdout is not None
        for line in process.stdout:
            line = line.strip()
            if line:
                log(line)

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    started_at = time.time()
    last_count = 0
    while process.poll() is None:
        current = len(list(output_dir.glob("*.png")))
        if current != last_count:
            elapsed = max(1, time.time() - started_at)
            eta = None
            if current:
                eta = max(0, (elapsed / current) * max(0, total_frames - current))
            update_progress(current, total_frames, eta)
            last_count = current
        time.sleep(2)
    reader.join(timeout=2)
    current = len(list(output_dir.glob("*.png")))
    update_progress(current, total_frames, 0 if current >= total_frames else None)
    if process.returncode != 0:
        raise subprocess.CalledProcessError(process.returncode, [str(part) for part in command])


def require_file(path, label):
    if not path.is_file():
        raise FileNotFoundError(f"{label} not found: {path}")


def yt_dlp_command():
    return ["python", "-m", "yt_dlp"]


def require_ytdlp():
    result = subprocess.run(
        yt_dlp_command() + ["--version"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError("yt-dlp is not installed. Run: python -m pip install yt-dlp")


def youtube_format_selector(quality):
    if quality == "best":
        return "bv*+ba/b"
    if quality in {"480", "720", "1080"}:
        return f"bv*[height<={quality}]+ba/b[height<={quality}]"
    return "bv*+ba/b"


def youtube_info(url):
    require_ytdlp()
    result = subprocess.run(
        yt_dlp_command() + ["--dump-single-json", "--no-playlist", "--no-warnings", url],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Could not read YouTube video info")
    json_start = result.stdout.find("{")
    if json_start < 0:
        raise RuntimeError("yt-dlp did not return video metadata")
    data = json.loads(result.stdout[json_start:])
    width = data.get("width")
    height = data.get("height")
    thumbnails = data.get("thumbnails") or []
    if (not width or not height) and thumbnails:
        thumb = max(
            (item for item in thumbnails if item.get("width") and item.get("height")),
            key=lambda item: item.get("width", 0) * item.get("height", 0),
            default=None,
        )
        if thumb:
            width = thumb.get("width")
            height = thumb.get("height")
    if not width or not height:
        formats = [
            item for item in data.get("formats", [])
            if item.get("width")
            and item.get("height")
            and item.get("vcodec") != "none"
            and item.get("height") < 5000
        ]
        if formats:
            best = max(formats, key=lambda item: item.get("height") or 0)
            width = best.get("width")
            height = best.get("height")
    if not width or not height:
        raise ValueError("Could not detect YouTube video resolution")
    return {
        "title": data.get("title", ""),
        "width": int(width),
        "height": int(height),
        "duration": data.get("duration"),
    }


def video_files_in(folder):
    return {
        path.resolve()
        for path in Path(folder).rglob("*")
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
    }


def download_youtube_video(url, quality, download_dir):
    require_ytdlp()
    before = video_files_in(download_dir)
    output_template = str(Path(download_dir) / "%(title).120B_%(id)s.%(ext)s")
    set_job(status="Downloading YouTube video")
    run(
        yt_dlp_command() + [
            "--no-playlist",
            "-f", youtube_format_selector(quality),
            "--merge-output-format", "mp4",
            "-o", output_template,
            url,
        ]
    )
    after = video_files_in(download_dir)
    new_files = sorted(after - before, key=lambda path: path.stat().st_mtime, reverse=True)
    if not new_files:
        raise RuntimeError("YouTube download completed, but no video file was found")
    return new_files[0]


def download_youtube_to_output(url, quality, output_video):
    require_ytdlp()
    output_video.parent.mkdir(parents=True, exist_ok=True)
    set_job(status="Downloading YouTube video")
    log("Selected 1x source resolution. Downloading directly to output without upscaling.")
    run(
        yt_dlp_command() + [
            "--no-playlist",
            "--force-overwrites",
            "-f", youtube_format_selector(quality),
            "--merge-output-format", output_video.suffix.lstrip("."),
            "-o", str(output_video),
            url,
        ]
    )


def parse_duration_seconds(text):
    match = re.search(r"Duration:\s+(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def parse_fps(value):
    if "/" in value:
        numerator, denominator = value.split("/", 1)
        return float(numerator) / float(denominator)
    return float(value)


def probe_video(ffmpeg, input_video):
    result = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(input_video)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 1 and "Video:" not in result.stderr:
        raise RuntimeError(result.stderr.strip() or "FFmpeg could not read the video")
    info = {
        "fps": "24000/1001",
        "fps_float": 24000 / 1001,
        "width": None,
        "height": None,
        "duration_seconds": parse_duration_seconds(result.stderr),
        "total_frames": 0,
    }
    for line in result.stderr.splitlines():
        if "Video:" not in line:
            continue
        match = re.search(r"(\d+(?:\.\d+)?)\s+fps", line)
        if match:
            info["fps"] = match.group(1)
            info["fps_float"] = parse_fps(match.group(1))
        size_match = re.search(r"(?<![\w-])(\d{2,5})x(\d{2,5})(?![\w-])", line)
        if size_match:
            info["width"] = int(size_match.group(1))
            info["height"] = int(size_match.group(2))
    if info["duration_seconds"]:
        info["total_frames"] = int(round(info["duration_seconds"] * info["fps_float"]))
    return info


def resolution_options(width, height):
    if not width or not height:
        return []
    ratio = width / height
    heights = [height, 720, 1080, 1440, 2160]
    options = []
    seen = set()
    for option_height in heights:
        option_width = int(round((option_height * ratio) / 2) * 2)
        if option_width < 16 or option_height < 16:
            continue
        key = (option_width, option_height)
        if key in seen:
            continue
        seen.add(key)
        multiplier = option_height / height
        options.append({
            "width": option_width,
            "height": option_height,
            "label": f"{multiplier:g}x - {option_width} x {option_height}",
            "copy_only": option_width == width and option_height == height,
            "recommended": option_width == width and option_height == height,
        })
    if not any(item["recommended"] for item in options):
        options[-1]["recommended"] = True
    return sorted(options, key=lambda item: (not item["copy_only"], item["height"]))


def parse_resolution(value):
    match = re.fullmatch(r"\s*(\d{2,5})x(\d{2,5})\s*", value.lower())
    if not match:
        raise ValueError("Invalid resolution")
    return int(match.group(1)), int(match.group(2))


def validate_same_ratio(input_width, input_height, output_width, output_height):
    if not input_width or not input_height:
        raise ValueError("Could not detect input video ratio")
    source_ratio = input_width / input_height
    output_ratio = output_width / output_height
    if abs(source_ratio - output_ratio) > 0.01:
        raise ValueError("Output resolution must use the same aspect ratio as the input video")


def safe_output_path(output_dir, output_name, output_format):
    if output_format not in FORMATS:
        raise ValueError("Unsupported output format")
    clean_name = Path(output_name).stem.strip()
    if not clean_name:
        raise ValueError("Output name is required")
    return Path(output_dir).expanduser().resolve() / f"{clean_name}.{output_format}"


def input_paths_from_options(options):
    raw = options["input_path"]
    if str(options.get("batch_mode", "")).lower() in {"on", "true", "1"}:
        return [Path(item).expanduser().resolve() for item in raw.split("|") if item.strip()]
    return [Path(raw).expanduser().resolve()]


def numbered_output_path(output_dir, output_name, output_format, index, total):
    clean_name = Path(output_name).stem.strip()
    if total > 1:
        clean_name = f"{clean_name}_{index}"
    return safe_output_path(output_dir, clean_name, output_format)


def process_one_video(ffmpeg, realesrgan, input_video, output_video, width, height, scale, crf):
    require_file(input_video, "Input video")
    output_video.parent.mkdir(parents=True, exist_ok=True)

    log(f"Input: {input_video}")
    log(f"Output: {output_video}")
    log("Temporary frame folders will be deleted when this video finishes.")

    video_info = probe_video(ffmpeg, input_video)
    validate_same_ratio(video_info["width"], video_info["height"], width, height)
    fps = video_info["fps"]
    total_frames = video_info["total_frames"]
    log(f"Detected FPS: {fps}")
    log(f"Detected input resolution: {video_info['width']}x{video_info['height']}")
    if total_frames:
        log(f"Calculated total frames: {total_frames}")
        update_progress(0, total_frames, None)

    if video_info["width"] == width and video_info["height"] == height:
        set_job(status="Saving without upscaling")
        log("Selected 1x source resolution. Skipping frame extraction and Real-ESRGAN.")
        run([
            ffmpeg,
            "-y",
            "-i", input_video,
            "-map", "0",
            "-c", "copy",
            output_video,
        ])
        update_progress(total_frames, total_frames, 0)
        log(f"Done: {output_video}")
        return

    with tempfile.TemporaryDirectory(prefix="anime_upscale_") as temp_dir:
        temp_path = Path(temp_dir)
        frames_dir = temp_path / "frames"
        upscaled_dir = temp_path / "upscaled"
        frames_dir.mkdir()
        upscaled_dir.mkdir()

        set_job(status="Extracting frames")
        run([
            ffmpeg,
            "-i", input_video,
            "-vsync", "0",
            frames_dir / "frame_%08d.png",
        ])
        extracted_frames = len(list(frames_dir.glob("*.png")))
        if extracted_frames:
            total_frames = extracted_frames
            log(f"Extracted frames: {total_frames}")
            update_progress(0, total_frames, None)

        set_job(status="Upscaling frames")
        run_with_frame_progress([
            realesrgan,
            "-i", frames_dir,
            "-o", upscaled_dir,
            "-n", "realesr-animevideov3",
            "-m", realesrgan.parent / "models",
            "-s", scale,
            "-f", "png",
        ], upscaled_dir, total_frames)

        set_job(status="Encoding video")
        update_progress(total_frames, total_frames, None)
        run([
            ffmpeg,
            "-y",
            "-framerate", fps,
            "-i", upscaled_dir / "frame_%08d.png",
            "-i", input_video,
            "-map", "0:v",
            "-map", "1:a?",
            "-vf", f"scale={width}:{height}:flags=lanczos",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-crf", crf,
            "-preset", "slow",
            "-c:a", "copy",
            "-shortest",
            output_video,
        ])

    log("Temporary frames deleted.")
    log(f"Done: {output_video}")


def upscale_video(options):
    ffmpeg = DEFAULT_FFMPEG.resolve()
    realesrgan = DEFAULT_REALESRGAN.resolve()
    source_mode = options.get("source_mode", "local")
    input_videos = [] if source_mode == "youtube" else input_paths_from_options(options)
    width, height = parse_resolution(options["resolution"])
    scale = int(options["scale"])
    crf = int(options["crf"])

    require_file(ffmpeg, "FFmpeg")
    require_file(realesrgan, "Real-ESRGAN")
    if source_mode != "youtube" and not input_videos:
        raise ValueError("No input videos selected")
    for input_video in input_videos:
        require_file(input_video, "Input video")
    video_total = 1 if source_mode == "youtube" else len(input_videos)

    set_job(
        running=True,
        status="Preparing",
        output="",
        error="",
        started_at=time.time(),
        finished_at=None,
        progress_current=0,
        progress_total=0,
        progress_percent=0,
        eta_seconds=None,
        video_current=0,
        video_total=video_total,
        logs=[],
    )

    try:
        if source_mode == "youtube":
            youtube_url = options["youtube_url"].strip()
            set_job(video_current=1, status="Checking YouTube video")
            log(f"YouTube URL: {youtube_url}")
            info = youtube_info(youtube_url)
            output_video = numbered_output_path(
                options["output_dir"],
                options["output_name"],
                options["output_format"],
                1,
                1,
            )
            set_job(output=str(output_video))
            if info["width"] == width and info["height"] == height:
                update_progress(0, 0, None)
                download_youtube_to_output(
                    youtube_url,
                    options.get("youtube_quality", "best"),
                    output_video,
                )
                log(f"Done: {output_video}")
            else:
                with tempfile.TemporaryDirectory(prefix="youtube_source_") as download_dir:
                    set_job(status="Downloading YouTube video")
                    input_video = download_youtube_video(
                        youtube_url,
                        options.get("youtube_quality", "best"),
                        download_dir,
                    )
                    set_job(output=str(output_video), status="Preparing downloaded video")
                    process_one_video(ffmpeg, realesrgan, input_video, output_video, width, height, scale, crf)
                    log("Downloaded YouTube source deleted.")
        else:
            for index, input_video in enumerate(input_videos, start=1):
                output_video = numbered_output_path(
                    options["output_dir"],
                    options["output_name"],
                    options["output_format"],
                    index,
                    len(input_videos),
                )
                set_job(video_current=index, output=str(output_video), status=f"Preparing video {index}/{len(input_videos)}")
                log(f"Video {index}/{len(input_videos)}")
                process_one_video(ffmpeg, realesrgan, input_video, output_video, width, height, scale, crf)
        set_job(running=False, status="Complete", finished_at=time.time(), eta_seconds=0)
    except Exception as exc:
        log(f"ERROR: {exc}")
        set_job(running=False, status="Failed", error=str(exc), finished_at=time.time())


def open_file_dialog(multiple=False):
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    picker = filedialog.askopenfilenames if multiple else filedialog.askopenfilename
    path = picker(
        title="Select input video",
        filetypes=[
            ("Video files", "*.mp4 *.mkv *.mov *.avi *.webm"),
            ("All files", "*.*"),
        ],
    )
    root.destroy()
    return path


def open_dir_dialog():
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askdirectory(title="Select output folder")
    root.destroy()
    return path


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type="application/json"):
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
        else:
            data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.respond(200, INDEX_HTML, "text/html; charset=utf-8")
            return
        if parsed.path == "/status":
            with JOB_LOCK:
                self.respond(200, dict(JOB))
            return
        if parsed.path == "/browse":
            query = parse_qs(parsed.query)
            kind = query.get("kind", [""])[0]
            batch = query.get("batch", ["0"])[0] == "1"
            if kind == "file":
                path = open_file_dialog(multiple=batch)
                if batch:
                    self.respond(200, {"paths": list(path)})
                else:
                    self.respond(200, {"path": path})
            else:
                self.respond(200, {"path": open_dir_dialog()})
            return
        if parsed.path == "/video-info":
            path = parse_qs(parsed.query).get("path", [""])[0]
            try:
                input_video = Path(path).expanduser().resolve()
                require_file(DEFAULT_FFMPEG.resolve(), "FFmpeg")
                require_file(input_video, "Input video")
                info = probe_video(DEFAULT_FFMPEG.resolve(), input_video)
                if not info["width"] or not info["height"]:
                    raise ValueError("Could not detect video resolution")
                self.respond(200, {
                    "width": info["width"],
                    "height": info["height"],
                    "fps": info["fps"],
                    "total_frames": info["total_frames"],
                    "resolutions": resolution_options(info["width"], info["height"]),
                })
            except Exception as exc:
                self.respond(400, {
                    "error": str(exc),
                    "resolutions": resolution_options(FALLBACK_WIDTH, FALLBACK_HEIGHT),
                })
            return
        if parsed.path == "/youtube-info":
            url = parse_qs(parsed.query).get("url", [""])[0]
            try:
                info = youtube_info(url)
                self.respond(200, {
                    "width": info["width"],
                    "height": info["height"],
                    "title": info["title"],
                    "resolutions": resolution_options(info["width"], info["height"]),
                })
            except Exception as exc:
                self.respond(400, {
                    "error": str(exc),
                    "resolutions": resolution_options(FALLBACK_WIDTH, FALLBACK_HEIGHT),
                })
            return
        self.respond(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/start":
            self.respond(404, {"error": "Not found"})
            return
        with JOB_LOCK:
            if JOB["running"]:
                self.respond(409, {"error": "A job is already running"})
                return
        length = int(self.headers.get("Content-Length", "0"))
        options = json.loads(self.rfile.read(length) or b"{}")
        required = ["source_mode", "output_dir", "output_name", "output_format", "resolution", "scale", "crf"]
        if options.get("source_mode") == "youtube":
            required.append("youtube_url")
        else:
            required.append("input_path")
        missing = [name for name in required if not str(options.get(name, "")).strip()]
        if missing:
            self.respond(400, {"error": "Missing fields: " + ", ".join(missing)})
            return
        thread = threading.Thread(target=upscale_video, args=(options,), daemon=True)
        thread.start()
        self.respond(202, {"started": True})

    def log_message(self, format, *args):
        return


def start_web_ui(host, port):
    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}"
    print(f"Web UI running at {url}")
    webbrowser.open(url)
    server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description="Local web UI for anime video upscaling.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7860)
    args = parser.parse_args()
    start_web_ui(args.host, args.port)


if __name__ == "__main__":
    main()
