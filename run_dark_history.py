"""Run AutoShorts AI with a specific dark-history topic (bypass auto topic-pick).
Optionally auto-uploads the finished video to YouTube via uploader/upload.py."""
import asyncio, os, sys, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modules.brain import ContentBrain
from modules.asset_manager import AssetManager
from modules.audio import AudioEngine
from modules.composer import Composer
from modules.captions import burn_subtitles

TOPIC = os.environ.get("DARK_TOPIC", "The Tunguska Event: the 1908 explosion that flattened 800 square miles with no crater")

# Auto-upload settings (set UPLOAD=1 to enable after auth is set up)
AUTO_UPLOAD = os.environ.get("AUTO_UPLOAD", "0") == "1"
UPLOAD_PRIVACY = os.environ.get("UPLOAD_PRIVACY", "private")
UPLOAD_SCRIPT = "/root/shalom-dark-history/uploader/upload.py"

def do_upload(video_path, srt_path=None):
    if not os.path.exists(video_path):
        print("⚠️  upload: video not found, skipping")
        return
    cmd = ["python3", UPLOAD_SCRIPT, "--file", video_path, "--privacy", UPLOAD_PRIVACY]
    if srt_path and os.path.exists(srt_path):
        cmd += ["--srt", srt_path]
    if TOPIC:
        cmd += ["--title", TOPIC[:95]]
    print("📤 Auto-uploading to YouTube...")
    r = subprocess.run(cmd)
    if r.returncode == 0:
        print("✅ Uploaded (or queued for auth).")
    else:
        print("⚠️  Upload failed. Check 'client_secrets.json' and 'request.token' in uploader/.")

async def main():
    print("🚀 DARK HISTORY VIDEO -", TOPIC)
    brain = ContentBrain()
    script = brain.generate_script(TOPIC)
    if not script:
        print("❌ script failed")
        return
    print("SCRIPT OK")

    audio_engine = AudioEngine()
    script = await audio_engine.process_script(script)
    print("AUDIO OK")

    asset_manager = AssetManager()
    assets_map = asset_manager.get_videos(script)
    print("ASSETS OK")

    composer = Composer()
    final_scene_paths = composer.render_all_scenes(script, assets_map)
    if final_scene_paths:
        composer.concatenate_with_transitions(final_scene_paths)
        final_path = os.path.join(os.getcwd(), "assets", "final", "final_short.mp4")
        if os.path.exists(final_path):
            # produce the captioned version first (keeps clean original too)
            captioned = burn_subtitles(final_path, keep_original=True)
            # find srt if produced
            srt = os.path.join(os.getcwd(), "assets", "final", "captions_en.srt")
            if not os.path.exists(srt):
                srt = os.path.join(os.getcwd(), "assets", "final", "final_short.srt")
            print("🎬 FINAL OUTPUT:", captioned)
            if AUTO_UPLOAD:
                do_upload(captioned, srt if os.path.exists(srt) else None)
    else:
        print("❌ no scenes")

asyncio.run(main())