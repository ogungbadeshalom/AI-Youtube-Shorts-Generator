import os
import json
import urllib.request
from google import genai
from dotenv import load_dotenv

load_dotenv()

def _get_client():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set. Create a .env file or set the environment variable before running.")
    return genai.Client(api_key=api_key)

# --- Fallback LLM (DeepSeek via OpenAI-compatible endpoint) ---
FALLBACK_BASE = os.getenv("FALLBACK_BASE_URL", "https://freeinference.org/v1")
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "deepseek-v4-flash")
# use this box's hermes key as fallback (same freeinference provider)
_FALLBACK_KEY = os.getenv("FALLBACK_API_KEY", "")

def _fallback_llm(prompt, max_tokens=4000):
    """Call DeepSeek (OpenAI-compatible chat completions). Returns text or None."""
    key = _FALLBACK_KEY
    if not key:
        # read from hermes config if not in .env
        try:
            import yaml
            cfg = yaml.safe_load(open(os.path.expanduser("~/.hermes/config.yaml")))
            key = cfg.get("model", {}).get("api_key", "")
        except Exception:
            key = ""
    if not key:
        print("   ⚠️ no fallback API key available")
        return None
    payload = {
        "model": FALLBACK_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.8,
    }
    req = urllib.request.Request(
        FALLBACK_BASE.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + key,
            # Cloudflare blocks urllib's default UA (error 1010); send a browser-like one
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            resp = json.load(r)
        return resp["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"   ⚠️ fallback LLM failed: {e}")
        return None

def _extract_json(text):
    """Clean markdown fences and parse JSON from an LLM response."""
    if not text:
        return None
    t = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(t)
    except Exception:
        return None

class ContentBrain:
    def get_trending_topic(self):
        """
        In a full build, this would scrape Google Trends or Twitter.
        For now, we ask Gemini to pick a viral niche topic.
        """
        prompts = "Give me 1 specific, viral, and engaging topic for a Short Documentary. It should be a 'Engaging Did you know' fact or a 'Fun/intriguing Engaging News'. return ONLY the topic name."
        client = _get_client()
        response = client.models.generate_content(model=os.getenv('GEMINI_MODEL', 'gemini-2.0-flash'), contents=prompts)
        topic = response.text.strip()
        print(f"🎯 Selected Topic: {topic}")
        return topic

    def generate_script(self, topic):
        """
        Generates a structured JSON script with visual cues.
        """
        print(f"📝 Writing script for: {topic}...")
        prompt = f"""
    You are the lead scriptwriter for a high-retention "Dark History / Hidden History" YouTube Shorts channel.
    Topic: {topic}

    ### GOAL:
    Create a short documentary script with cold open hooks and a curiosity/open-loop structure.
    Every sentence must have a "Visual Switch" — we need TWO different stock videos per scene (A/B split).

    ### 1. SCRIPT REQUIREMENTS (The Voiceover):
    - **Perspective:** Strictly **3rd Person** ("In 1944...", "The city was never meant to survive.", "Historians still argue about...").
    - **Tone:** Cinematic, mysterious, weighted. Like a History Documentary but faster. Use power words but no fluff.
    - **Structure:** 8-9 Scenes.
    - **Flow (retention-optimized):** HOOK (pattern interrupt, first 2s) -> OPEN LOOP (mystery/question to answer) -> ESCALATE (stakes/scale) -> PAYOFF (satisfying reveal) -> haunting OUTRO.
    - **Last scene = END-CTA (critical):** The final scene's narration MUST end with a soft, reason-based follow ask that feels natural in the haunting outro voice. Phrase: "If you want more of the stories they never taught you, follow for the next one." Do NOT say "like and subscribe" as a hard list, and do NOT put any CTA before the final scene. Keep it to ONE gentle ask at the very end.
    - Do NOT just state facts. Create tension and a reveal.

    ### 2. VISUAL REQUIREMENTS (Dual Visuals):
    - For EVERY scene, provide TWO distinct search terms:
      - **visual_1:** Matches the *start* of the sentence.
      - **visual_2:** Matches the *end* of the sentence or reaction/context.
    - **Strictly Literal, broad nouns for stock footage:** use "ancient ruins," "old war footage," "abandoned city," "dark forest fog," "old photograph archive," "candle light," "storm clouds."

    ### OUTPUT FORMAT (Strict JSON):
    [
        {{
            "id": 1,
            "text": "In 1944, an entire city simply vanished from the maps. No invasion. No fire. No warning.",
            "visual_1": "old map world war archive",
            "visual_2": "abandoned city ruins fog",
            "mood": "ominous"
        }},
        {{
            "id": 2,
            "text": "And historians still don't agree on why the records were erased.",
            "visual_1": "archives documents boxes",
            "visual_2": "person silhouette thinking dark",
            "mood": "mysterious"
        }}
    ]
    """
    #     prompt = f"""
    # You are a master visual storyteller creating a viral YouTube Short.
    # Topic: {topic}
    
    # ### CRITICAL REQUIREMENTS:
    # 1. **Perspective:** Strictly **3rd Person** (e.g., "Scientists discovered..." or "The world changed..."). No "I" or "You".
    # 2. **Tone:** Cinematic, high-stakes, and slightly exaggerated.
    #    - Use **Power Words**: Instead of "big," use "colossal." Instead of "scary," use "terrifying."
    #    - The vibe should be "Mystery Documentary" (like Vox or National Geographic but faster).
    # 3. **Length:** Exactly **8 scenes** (no more). Total read time MUST be **35-42 seconds** — HARD MAX 45 seconds. Keep every line concise; do not exceed this. The final total video MUST be under 60 seconds.
    # 4. **Visual Strategy:** Keywords must be optimized for Pexels Stock Footage.
    #    - Use simple, broad nouns: "storm clouds", "ancient ruins", "laboratory microscope".
    #    - Avoid complex actions or specific people.
    
    # ### STRUCTURE GUIDE:
    # - **Scene 1 (The Hook):** A mind-blowing statement or paradox. Grab attention immediately.
    # - **Scene 2-3 (The Mystery):** Establish why this is strange, dangerous, or important.
    # - **Scene 4-7 (The Climax):** The "Wait, what?" moment. The biggest twist or fact.
    # - **Scene 8-9 (The Mic Drop):** A final haunting thought or powerful conclusion.
    
    # ### OUTPUT FORMAT (Strict JSON):
    # [
    #     {{
    #         "id": 1,
    #         "text": "Deep beneath the Antarctic ice, something IMPOSSIBLE has just been detected.",
    #         "keywords": "glacier aerial drone cinematic",
    #         "mood": "ominous" 
    #     }},
    #     {{
    #         "id": 2,
    #         "text": "For centuries, maps showed this area as empty... they were wrong.",
    #         "keywords": "old map ancient paper table",
    #         "mood": "mystery"
    #     }}
    # ]
    # """
    

        # --- Primary: Gemini ---
        script_data = None
        try:
            client = _get_client()
            response = client.models.generate_content(model=os.getenv('GEMINI_MODEL', 'gemini-2.0-flash'), contents=prompt)
            script_data = _extract_json(response.text)
            if script_data:
                print("   ✅ script from GEMINI")
        except Exception as e:
            print(f"   ⚠️ GEMINI failed ({e}) — trying DeepSeek fallback...")

        # --- Fallback: DeepSeek (OpenAI-compatible) ---
        if not script_data:
            print("   🔄 Falling back to DeepSeek...")
            raw = _fallback_llm(prompt)
            script_data = _extract_json(raw)
            if script_data:
                print("   ✅ script from DEEPSEEK (fallback)")

        # Validate shape
        if script_data and isinstance(script_data, list) and len(script_data) > 0:
            return script_data
        print("❌ No valid script from Gemini or DeepSeek.")
        return None
        
# --- TESTING THE MODULE ---
if __name__ == "__main__":
    brain = ContentBrain()
    topic = brain.get_trending_topic()
    script = brain.generate_script(topic)
    
    # Save to file to verify
    with open("script.json", "w") as f:
        json.dump(script, f, indent=4)
        print("✅ Script saved to script.json")