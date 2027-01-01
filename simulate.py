import json
import os
from google import genai
import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")

headers = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation",
}


def get_world_state():
  url = f"{SUPABASE_URL}/rest/v1/world_state?id=eq.1"
  res = requests.get(url, headers=headers)
  res.raise_for_status()
  data = res.json()
  return data[0] if data else None


def get_pending_god_commands():
  url = f"{SUPABASE_URL}/rest/v1/god_commands?processed=eq.false&order=created_at.asc"
  res = requests.get(url, headers=headers)
  res.raise_for_status()
  return res.json()


def mark_commands_processed(command_ids):
  for cid in command_ids:
    url = f"{SUPABASE_URL}/rest/v1/god_commands?id=eq.{cid}"
    requests.patch(url, headers=headers, json={"processed": True})


def update_world_state(new_state):
  url = f"{SUPABASE_URL}/rest/v1/world_state?id=eq.1"
  res = requests.patch(url, headers=headers, json=new_state)
  res.raise_for_status()


def add_event_log(tick, message, event_type="simulation"):
  url = f"{SUPABASE_URL}/rest/v1/event_logs"
  payload = {"tick": tick, "message": message, "event_type": event_type}
  requests.post(url, headers=headers, json=payload)


def main():
  world = get_world_state()
  if not world:
    print("World state not found!")
    return

  commands = get_pending_god_commands()
  commands_text = (
      "\n".join([f"- {c['command_type']}: {c['payload']}" for c in commands])
      if commands
      else "None"
  )

  current_tick = world.get("tick", 0) + 1
  survivors = world.get("survivors", [])
  weather = world.get("weather", "Sunny")
  resources = world.get("resources", {})

  prompt = f"""
You are the simulation engine for an autonomous Island Survival Simulation.
Current Tick (1 tick = 1 hour): {current_tick}
Current Weather: {weather}
Resources: {json.dumps(resources)}
Survivors: {json.dumps(survivors)}
God Commands to apply this tick:
{commands_text}

Simulate the next 1 hour on the island. Update each survivor's stats (hp, hunger, thirst, energy, stress, morale, x, y, action). Apply any god commands. Keep hunger/thirst increasing gradually over time unless they eat/drink.
Return ONLY valid JSON with this exact structure (no markdown code blocks, just raw JSON):
{{
  "weather": "string",
  "resources": {{ "food": int, "water": int, "wood": int }},
  "survivors": [ ...updated survivor objects... ],
  "events": [ "short Burmese description of what happened this hour" ]
}}
"""

  client = genai.Client(api_key=GEMINI_API_KEY)
  response = client.models.generate_content(
      model="gemini-3.5-flash-lite",
      contents=prompt,
  )

  text = response.text.strip()
  if text.startswith("```"):
    text = text.split("\n", 1)[1]
    if text.endswith("```"):
      text = text.rsplit("```", 1)[0]
  result = json.loads(text.strip())

  new_state = {
      "tick": current_tick,
      "weather": result.get("weather", weather),
      "resources": result.get("resources", resources),
      "survivors": result.get("survivors", survivors),
  }
  update_world_state(new_state)

  for ev in result.get("events", []):
    add_event_log(current_tick, ev, "simulation")

  if commands:
    mark_commands_processed([c["id"] for c in commands])

  print(f"Tick {current_tick} completed successfully!")


if __name__ == "__main__":
  main()
