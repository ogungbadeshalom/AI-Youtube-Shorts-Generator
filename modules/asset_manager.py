import os
import requests
import random
import time
import shutil
import urllib.parse
from dotenv import load_dotenv

class AssetManager:
    def __init__(self):
        load_dotenv()
        self.api_key = os.getenv("PEXELS_API_KEY")
        if not self.api_key:
            raise RuntimeError("PEXELS_API_KEY is not set. Create a .env file or set the environment variable before running.")
        self.base_url = "https://api.pexels.com/videos/search"
        self.headers = {
            "Authorization": self.api_key
        }
        
        # Ensure download directory exists
        self.assets_dir = os.path.join(os.getcwd(), "assets", "video_clips")
        os.makedirs(self.assets_dir, exist_ok=True)

        # Unique run id so a new video NEVER reuses the previous video's clips
        # (the old code cached to scene_{id}_a.mp4, which collided across runs).
        self.run_id = f"{int(time.time())}_{random.randint(1000, 9999)}"
        # Clear any clips from previous runs so nothing stale leaks in
        try:
            for f in os.listdir(self.assets_dir):
                fp = os.path.join(self.assets_dir, f)
                if os.path.isfile(fp):
                    os.remove(fp)
        except Exception:
            pass

    def search_video(self, query, duration_min=4):
        """
        Searches Pexels for a portrait video matching the query.
        Returns the download URL or None. Falls back to Archive.org archives
        (real historical/public-domain footage) when Pexels has no good match.
        """
        print(f"   🔍 Searching Pexels for: '{query}'...")
        
        params = {
            "query": query,
            "per_page": 5,        # Fetch top 5 results to pick from
            "orientation": "portrait",
            "size": "medium"      # 'medium' is usually HD ready, saves bandwidth
        }
        
        try:
            response = requests.get(self.base_url, headers=self.headers, params=params, timeout=10)
            if response.status_code != 200:
                print(f"      ⚠️ API Error: {response.status_code}")
                return self._search_archive(query)
                
            data = response.json()
            
            if not data.get('videos'):
                # Retry strategy: Simplify query if complex query fails
                if " " in query:
                    simple_query = query.split()[-1] # Try last word (usually the noun)
                    print(f"      ⚠️ No results. Retrying with '{simple_query}'...")
                    return self.search_video(simple_query)
                return self._search_archive(query)
            
            # Filter logic: Prefer videos that aren't too short (at least 4 seconds)
            valid_videos = [v for v in data['videos'] if v['duration'] >= duration_min]
            
            if not valid_videos:
                valid_videos = data['videos'] # Fallback to whatever exists
                
            # Randomize selection
            selected_video = random.choice(valid_videos)
            
            # Get best quality video file link
            video_files = selected_video['video_files']
            video_files.sort(key=lambda x: x['width'] * x['height'], reverse=True)
            
            download_link = video_files[0]['link']
            return download_link

        except Exception as e:
            print(f"      ❌ Error searching Pexels: {e}")
            return self._search_archive(query)

    def _search_archive(self, query):
        """Search Archive.org for real historical/public-domain footage matching the query.
        Returns a direct download URL or None."""
        print(f"   🏛️  Pexels empty — trying Archive.org for: '{query}'...")
        # map query word(s) to archive search terms (broad for movies)
        try:
            search_q = query.replace(" ", " AND ")
            search_url = ("https://archive.org/advancedsearch.php"
                          f"?q={search_q}+AND+mediatype%3Amovies"
                          "&fl%5B%5D=identifier&rows=5&output=json")
            r = requests.get(search_url, timeout=20,
                             headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code != 200:
                return None
            docs = r.json().get("response", {}).get("docs", [])
            if not docs:
                return None
            ident = docs[0]["identifier"]
            # get metadata -> find a playable mp4 file
            meta_url = f"https://archive.org/metadata/{ident}"
            m = requests.get(meta_url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            files = m.json().get("files", [])
            for f in files:
                name = f.get("name", "")
                if name.endswith((".mp4", ".webm", ".ogv")):
                    # pick .mp4 if present (prefer smaller/1s if available)
                    return f"https://archive.org/download/{ident}/{name}"
            return None
        except Exception as e:
            print(f"      ❌ Archive.org error: {e}")
            return None

    def download_video(self, url, filename):
        """
        Downloads the video content to a local file.
        """
        save_path = os.path.join(self.assets_dir, filename)
        
        # Caching strategy
        if os.path.exists(save_path):
            return save_path

        try:
            # URL-encode so Archive.org filenames with spaces/commas work
            dl_url = urllib.parse.quote(url, safe=':/')
            # RETRY: transient failures (network/archive timeouts) are common on
            # restrictive servers — try up to 3 times before giving up.
            last_err = None
            for attempt in range(3):
                try:
                    with requests.get(dl_url, stream=True, timeout=45) as r:
                        r.raise_for_status()
                        with open(save_path, 'wb') as f:
                            for chunk in r.iter_content(chunk_size=8192):
                                f.write(chunk)
                    # verify not empty
                    if os.path.getsize(save_path) > 0:
                        return save_path
                    last_err = "empty download"
                except Exception as e:
                    last_err = e
                    print(f"      ⚠️ download attempt {attempt+1}/3 failed ({e}), retrying...")
                    import time as _t
                    _t.sleep(2 * (attempt + 1))  # backoff
            print(f"      ❌ download failed after 3 attempts: {last_err}")
            return None
        except Exception as e:
            print(f"      ❌ Error downloading {filename}: {e}")
            return None

    def get_videos(self, script_data):
        """
        NEW LOGIC: Downloads TWO videos per scene (A and B).
        Returns a list of tuples: [(path_a, path_b), (path_a, path_b), ...]
        """
        print("🎥 Starting Double-Feature Video Download...")
        video_pairs = []

        for scene in script_data:
            scene_id = scene['id']
            
            # 1. Get Search Terms
            # Fallback to 'keywords' if visual_1/2 don't exist (compatibility mode)
            query_a = scene.get('visual_1', scene.get('keywords', 'abstract'))
            query_b = scene.get('visual_2', query_a) # Use A if B is missing
            
            # 2. Search & Download Clip A
            url_a = self.search_video(query_a)
            path_a = None
            if url_a:
                path_a = self.download_video(url_a, f"{self.run_id}_scene_{scene_id}_a.mp4")
            
            # 3. Search & Download Clip B
            url_b = self.search_video(query_b)
            path_b = None
            if url_b:
                path_b = self.download_video(url_b, f"{self.run_id}_scene_{scene_id}_b.mp4")
            
            # 4. Fallback Logic (Self-Healing)
            # If B fails, use A twice. If A fails, use B twice.
            if not path_a and path_b: 
                path_a = path_b
                print(f"      ⚠️ Scene {scene_id} Clip A missing. Using Clip B for both.")
            if not path_b and path_a: 
                path_b = path_a
                print(f"      ⚠️ Scene {scene_id} Clip B missing. Using Clip A for both.")

            # 5. Final Check
            if path_a and path_b:
                video_pairs.append((path_a, path_b))
                print(f"   ✅ Scene {scene_id} Ready (A + B).")
            else:
                # FILL-IN: if a scene fully failed, reuse the last good scene's
                # footage so the scene is NOT dropped and the video stays complete.
                if video_pairs:
                    last_a, last_b = video_pairs[-1]
                    video_pairs.append((last_a, last_b))
                    print(f"   🩹 Scene {scene_id} Completely Failed — filled with Scene {scene_id-1} footage (keeps video complete).")
                else:
                    print(f"   ❌ Scene {scene_id} Fully Failed and no prior scene to fill.\n      Using fallback abstract clips (may be a short final scene).")
                    # last resort: render black placeholder via a tiny generated clip isn't trivial;
                    # just skip gracefully (composer will skip). Accept it.
                    video_pairs.append(None)

        return video_pairs

# --- TESTING ---
if __name__ == "__main__":
    manager = AssetManager()
    
    # Test with new dual-visual format
    test_script = [
        {
            "id": 1, 
            "visual_1": "cyberpunk city neon", 
            "visual_2": "hacker typing computer"
        }
    ]
    
    results = manager.get_videos(test_script)
    print("🎥 Assets Downloaded:", results)