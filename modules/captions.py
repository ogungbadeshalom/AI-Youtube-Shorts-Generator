"""
Subtitles for AutoShorts AI.
Generates word-by-word karaoke-style ASS captions (via faster-whisper) and
burns them into the final video with ffmpeg's libass filter.

Self-contained — ported from the youtube-shorts-pipeline caption logic so this
repo doesn't depend on the other project.
"""

import os
import subprocess
from pathlib import Path


def _whisper_word_timestamps(audio_path: str, lang: str = "en") -> list[dict]:
    """Get word-level timestamps from faster-whisper.

    Returns list of {"word": str, "start": float, "end": float}.
    """
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("⚠️  faster-whisper not installed — skipping subtitles. `pip install faster-whisper`")
        return []

    print("🎙️  Running faster-whisper for word timestamps (CPU)...")
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(audio_path, language=lang[:2], word_timestamps=True)

    words = []
    for segment in segments:
        for w in segment.words or []:
            words.append({
                "word": (w.word or "").strip(),
                "start": float(w.start),
                "end": float(w.end),
            })

    print(f"   Got {len(words)} word timestamps.")
    return words


def _group_words(words: list[dict], group_size: int = 4) -> list[list[dict]]:
    return [words[i:i + group_size] for i in range(0, len(words), group_size)]


def _format_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int((seconds % 1) * 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_ass(
    words: list[dict],
    output_path: str,
    video_width: int = 1080,
    video_height: int = 1920,
    highlight_color: str = "#00FF88",
    group_size: int = 4,
    font_family: str = "Arial",
    font_size: int = 80,
) -> str:
    """Generate an ASS caption file with word-by-word highlight (karaoke style)."""
    margin_v = int(video_height * 0.25)
    header = f"""[Script Info]
Title: AutoShorts Captions
ScriptType: v4.00+
PlayResX: {video_width}
PlayResY: {video_height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_family},{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,3,0,2,40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text

"""

    hc = highlight_color.lstrip("#")
    if len(hc) == 6:
        ass_highlight = f"&H{hc[4:6]}{hc[2:4]}{hc[0:2]}&"
    else:
        ass_highlight = "&H00FFFF&"

    groups = _group_words(words, group_size=group_size)
    events = []

    for group in groups:
        if not group:
            continue
        for active_idx, active_word in enumerate(group):
            start = active_word["start"]
            end = active_word["end"]
            parts = []
            for j, w in enumerate(group):
                if j == active_idx:
                    parts.append(f"{{\\c{ass_highlight}\\b1}}{w['word']}{{\\r}}")
                else:
                    parts.append(w["word"])
            text = " ".join(parts)
            events.append(f"Dialogue: 0,{_format_ass_time(start)},{_format_ass_time(end)},Default,,0,0,0,,{text}")

    Path(output_path).write_text(header + "\n".join(events), encoding="utf-8")
    print(f"   ASS captions saved: {output_path}")
    return output_path


def _has_ass_filter() -> bool:
    try:
        r = subprocess.run(["ffmpeg", "-filters"], capture_output=True, text=True, timeout=5)
        return " ass " in r.stdout or "\n ass" in r.stdout or "ass " in r.stdout
    except Exception:
        return False


def burn_subtitles(video_path: str, lang: str = "en",
                   out_suffix: str = "_captioned",
                   highlight_color: str = "#00FF88",
                   keep_original: bool = True) -> str:
    """Extract audio from the final video, transcribe it, and burn word captions.

    Produces {stem}{out_suffix}.mp4 next to the original.
    Returns the new captioned video path, or the original if subtitles failed.
    """
    vp = Path(video_path)
    if not vp.exists():
        print(f"❌ Cannot caption: {video_path} not found")
        return video_path

    if not _has_ass_filter():
        print("⚠️  ffmpeg has no libass 'ass' filter — skipping subtitles.")
        return video_path

    work_dir = vp.parent
    audio_path = os.path.join(work_dir, "_subs_audio.wav")
    ass_path = os.path.join(work_dir, "_subs.ass")
    out_path = os.path.join(work_dir, f"{vp.stem}{out_suffix}.mp4")

    # 1. Extract audio
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", str(vp), "-vn", "-ac", "1", "-ar", "16000", str(audio_path)],
        capture_output=True, text=True,
    )
    if r.returncode != 0 or not os.path.exists(audio_path):
        print("⚠️  Audio extraction failed — skipping subtitles.")
        return video_path

    # 2. Transcribe
    words = _whisper_word_timestamps(audio_path, lang)
    if not words:
        print("⚠️  No word timestamps — skipping subtitles.")
        return video_path

    # 3. Generate ASS
    generate_ass(words, ass_path, highlight_color=highlight_color)

    # 4. Burn captions in (re-encode)
    print("🎞️  Burning captions into final video...")
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", str(vp), "-vf", f"ass={ass_path}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-c:a", "copy", "-movflags", "+faststart", str(out_path)],
        capture_output=True, text=True,
    )
    if r.returncode != 0 or not os.path.exists(out_path):
        print(f"⚠️  Caption burn-in failed:\n{r.stderr[-300:]}")
        return video_path

    print(f"✅ CAPTIONED VIDEO SAVED: {out_path}")
    if not keep_original:
        try:
            os.remove(str(vp))
        except Exception:
            pass
    return out_path