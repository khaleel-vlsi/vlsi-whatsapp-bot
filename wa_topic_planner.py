import os, json
from datetime import datetime, timezone
from google import genai

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
QUEUE_FILE = "wa_500_topics.json"
ARCHIVE_FILE = "wa_completed_archive.jsonl"

CURRICULUM_TRACKS = [
    ("FOUNDATIONS", "CMOS physics, digital logic, Verilog RTL, synthesis, and DFT basics"),
    ("TIMING & STA", "Setup, hold, OCV, POCV, CRPR, crosstalk, and PrimeTime or Tempus signoff"),
    ("FLOORPLAN & POWER", "Sanity checks, macro placement, halo, IR drop, Voltus, and StarRC extraction"),
    ("PLACEMENT & CTS", "Congestion fixes, cell padding, clock skew, NDR rules, and useful skew"),
    ("ROUTING & SIGNOFF", "Detail routing, antenna fixes, DRC, LVS, Formality, and ECO flows"),
    ("ICC2 & FC FLOWS", "Synopsys ICC2 and Fusion Compiler commands, attributes, and lab debugging"),
    ("INNOVUS FLOWS", "Cadence Innovus PNR execution, dbGet queries, and TCR flow optimization"),
    ("TCL & LINUX", "Industrial TCL automation scripts, Linux commands, and GVIM shortcuts"),
    ("INTERVIEW PREP", "Real semiconductor tapeout interview questions for freshers and experienced engineers"),
    ("CAREER & TOOLS", "Resume building, certification prep, and direct ATS semiconductor job workflows")
]

def get_models(client):
    pref = ["models/gemini-3.5-flash-lite", "models/gemini-3.5-flash", "models/gemini-3.0-flash"]
    disc = [m.name for m in client.models.list() if "gemini" in m.name and "flash" in m.name and "2.5" not in m.name and "image" not in m.name and "audio" not in m.name]
    return list(dict.fromkeys(pref + disc))

def ensure_wa_500_queue():
    if os.path.exists(QUEUE_FILE):
        data = json.load(open(QUEUE_FILE, encoding="utf-8"))
        has_card = any(not t.get("card_done") for t in data.get("topics", []))
        has_quiz = any(not t.get("quiz_done") for t in data.get("topics", []))
        if has_card and has_quiz:
            return data

    archived_titles = []
    if os.path.exists(QUEUE_FILE):
        old_data = json.load(open(QUEUE_FILE, encoding="utf-8"))
        with open(ARCHIVE_FILE, "a", encoding="utf-8") as af:
            for t in old_data.get("topics", []):
                af.write(json.dumps(t, ensure_ascii=False) + "\n")
    if os.path.exists(ARCHIVE_FILE):
        for line in open(ARCHIVE_FILE, encoding="utf-8"):
            if line.strip():
                archived_titles.append(json.loads(line).get("topic", ""))

    client = genai.Client(api_key=GEMINI_API_KEY)
    models = get_models(client)
    all_500 = []
    seen_lower = {x.lower() for x in archived_titles}

    for idx_d, (badge, desc) in enumerate(CURRICULUM_TRACKS):
        avoid_hint = f"Never repeat: {', '.join(archived_titles[-60:])}" if archived_titles else ""
        prompt = f"""Generate 50 unique ASIC physical design topics for '{badge}' covering {desc}.
{avoid_hint}
Return ONLY valid JSON: list of 50 strings."""
        for m_name in models:
            try:
                raw = client.models.generate_content(model=m_name, contents=prompt).text
                items = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
                for item in items:
                    clean_t = str(item).strip()
                    if clean_t and clean_t.lower() not in seen_lower:
                        seen_lower.add(clean_t.lower())
                        all_500.append({"id": len(all_500) + 1, "badge": badge, "topic": clean_t, "card_done": False, "quiz_done": False})
                print(f"Batch {idx_d+1}/10 ({badge}): {len(all_500)} WhatsApp topics ready", flush=True)
                break
            except Exception:
                continue

    payload = {"generated_at": datetime.now(timezone.utc).isoformat(), "total_topics": len(all_500), "topics": all_500[:500]}
    json.dump(payload, open(QUEUE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return payload
