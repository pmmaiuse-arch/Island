import os, json, requests
from google import genai

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"] # service_role key ကိုသုံးပါ
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation"
}

INITIAL_PEOPLE = [
    {"id": "aung", "name": "ကိုအောင်", "role": "Engineer", "emoji": "🧔🏻", "zone": "A4", "health": 91, "hunger": 34, "thirst": 25, "energy": 82, "stress": 22, "morale": 76, "action": "စခန်းကို စစ်ဆေးနေသည်", "status": "HEALTHY"},
    {"id": "su", "name": "မစု", "role": "Doctor", "emoji": "👩🏻‍⚕️", "zone": "A4", "health": 96, "hunger": 29, "thirst": 22, "energy": 88, "stress": 18, "morale": 82, "action": "ကျန်းမာရေး စစ်ဆေးနေသည်", "status": "HEALTHY"},
    {"id": "kyaw", "name": "ကိုကျော်", "role": "Strategist", "emoji": "🧑🏻", "zone": "A4", "health": 89, "hunger": 38, "thirst": 31, "energy": 76, "stress": 28, "morale": 68, "action": "ကမ်းခြေတစ်ဝိုက် ကြည့်ရှုနေသည်", "status": "HEALTHY"}
]

INITIAL_REL = {
    "aung-su": {"trust": 65, "suspicion": 12},
    "su-aung": {"trust": 72, "suspicion": 8},
    "aung-kyaw": {"trust": 42, "suspicion": 45},
    "kyaw-aung": {"trust": 38, "suspicion": 52},
    "su-kyaw": {"trust": 48, "suspicion": 26},
    "kyaw-su": {"trust": 51, "suspicion": 30}
}

def get_or_init_state():
    r = requests.get(f"{SUPABASE_URL}/rest/v1/world_state?id=eq.1", headers=HEADERS)
    data = r.json()
    if not data:
        init = {
            "id": 1, "day": 1, "minute": 360, "weather": "Clear", "shelter": 18,
            "resources": {"food": 12, "water": 18, "wood": 9, "leaves": 7, "medicine": 2, "tools": 1},
            "known_zones": ["A4", "A5", "B4"],
            "people": INITIAL_PEOPLE,
            "relationships": INITIAL_REL,
            "god_rules": []
        }
        requests.post(f"{SUPABASE_URL}/rest/v1/world_state", headers=HEADERS, json=init)
        return init
    return data[0]

def get_pending_commands():
    r = requests.get(f"{SUPABASE_URL}/rest/v1/god_commands?processed=eq.false", headers=HEADERS)
    return r.json()

def mark_commands_done(cmds):
    for c in cmds:
        requests.patch(f"{SUPABASE_URL}/rest/v1/god_commands?id=eq.{c['id']}", headers=HEADERS, json={"processed": True})

def main():
    state = get_or_init_state()
    cmds = get_pending_commands()
    cmd_texts = [f"{c['command_type']}: {c['payload']}" for c in cmds]

    # ၁ Tick = AI ကမ္ဘာ ၁ နာရီ (၆၀ မိနစ်)
    new_minute = state["minute"] + 60
    new_day = (new_minute // 1440) + 1
    time_str = f"{(new_minute // 60) % 24:02d}:00"

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
You are the simulation engine for an autonomous island survival world in Burmese (Myanmar language).
Advance the simulation by 1 hour.
Current State:
Day: {new_day}, Time: {time_str}, Weather: {state['weather']}, Shelter: {state['shelter']}%
Resources: {json.dumps(state['resources'])}
People: {json.dumps(state['people'], ensure_ascii=False)}
God Rules: {json.dumps(state['god_rules'], ensure_ascii=False)}
New God Commands/Events: {json.dumps(cmd_texts, ensure_ascii=False)}

Return ONLY valid JSON with this exact structure (no markdown, no explanation):
{{
  "weather": "Clear" or "Rain" or "Storm",
  "shelter": 0-100 integer,
  "resources": {{"food": int, "water": int, "wood": int, "leaves": int, "medicine": int, "tools": int}},
  "people": [ same 3 objects updated with realistic health/hunger/thirst/energy/stress/morale/action/status/zone ],
  "logs": [ {{"tag": "SURVIVAL|DIALOGUE|CAMP|MYSTERY|WEATHER|GOD", "message": "Burmese text"}} ]
}}
"""
    res = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    raw = res.text.strip().removeprefix("```json").removesuffix("```").strip()
    out = json.loads(raw)

    # Rule အသစ်ပါရင် ထည့်သိမ်း
    god_rules = state["god_rules"]
    for c in cmds:
        if c["command_type"] == "rule":
            god_rules.append(c["payload"])
    if cmds:
        mark_commands_done(cmds)

    updated = {
        "day": new_day,
        "minute": new_minute,
        "weather": out.get("weather", state["weather"]),
        "shelter": out.get("shelter", state["shelter"]),
        "resources": out.get("resources", state["resources"]),
        "people": out.get("people", state["people"]),
        "god_rules": god_rules
    }
    requests.patch(f"{SUPABASE_URL}/rest/v1/world_state?id=eq.1", headers=HEADERS, json=updated)

    for l in out.get("logs", []):
        requests.post(f"{SUPABASE_URL}/rest/v1/event_logs", headers=HEADERS, json={
            "day": new_day, "time_str": time_str, "tag": l.get("tag", "OBSERVATION"), "message": l.get("message", "")
        })

if __name__ == "__main__":
    main()
