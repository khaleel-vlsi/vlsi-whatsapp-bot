import os, json, random, requests
from google import genai

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
WA_TOKEN = os.environ["WA_TOKEN"]
WA_TARGET_ID = os.environ["WA_TARGET_ID"]
POST_TYPE = os.environ.get("WA_POST_TYPE", "qa")

BASE_URL = "https://" + "/".join(["gate.whapi.cloud"])
HEADERS = {"Authorization": f"Bearer {WA_TOKEN}", "Content-Type": "application/json"}

TOPICS = [
    "Static Timing Analysis (Setup, Hold, CRPR, OCV/AOCV/POCV, Skew)",
    "Floorplanning & Power Planning (Macro placement, Halo, IR Drop, Electromigration)",
    "Placement & Congestion Optimization (Cell padding, Pin density, High Fanout Nets)",
    "Clock Tree Synthesis (CTS, Latency, NDR rules, Useful Skew, Clock Gating)",
    "Routing & Physical Verification (Antenna effect, Crosstalk, DRC/LVS Signoff)",
    "Synopsys ICC2 & Cadence Innovus TCL Commands & Sanity Checks"
]

past_q = open("wa_history.txt", encoding="utf-8").read().splitlines()[-30:] if os.path.exists("wa_history.txt") else []
topic = random.choice(TOPICS)
client = genai.Client(api_key=GEMINI_API_KEY)

def ask_gemini(prompt):
    preferred = ["models/gemini-3.5-flash-lite", "models/gemini-3.5-flash", "models/gemini-3.0-flash"]
    discovered = [m.name for m in client.models.list() if "gemini" in m.name and "flash" in m.name and "2.5" not in m.name and "image" not in m.name and "audio" not in m.name]
    for m_name in preferred + discovered:
        try:
            raw = client.models.generate_content(model=m_name, contents=prompt).text
            return json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
        except Exception:
            continue
    raise RuntimeError("Gemini busy; will retry next scheduled slot.")

if POST_TYPE == "reveal":
    if not os.path.exists("last_wa_quiz.json"):
        print("No pending quiz to reveal.")
        raise SystemExit(0)
    q = json.load(open("last_wa_quiz.json", encoding="utf-8"))
    msg = (
        f"*✅ VLSI DAILY QUIZ — ANSWER & BREAKDOWN*\n\n"
        f"*Question:* {q['question']}\n"
        f"*Correct Option:* *{q['correct_option']}*\n\n"
        f"*Engineering Explanation:*\n{q['explanation']}\n\n"
        f"🌐 Full PD Notes & TCL Scripts: https://vlsiphysicaldesignocean.com"
    )
    r = requests.post(f"{BASE_URL}/messages/text", headers=HEADERS, json={"to": WA_TARGET_ID, "body": msg}, timeout=20)
    print("Reveal posted:", r.status_code, r.text[:150])

elif POST_TYPE == "quiz":
    prompt = f"""Create 1 tricky ASIC Physical Design interview MCQ on '{topic}'. Avoid repeating: {past_q[-10:]}.
Return ONLY valid JSON: {{"question": "concise technical question", "options": ["A) ...", "B) ...", "C) ...", "D) ..."], "correct_option": "B) ...", "explanation": "3-line practical physical design explanation"}}"""
    data = ask_gemini(prompt)
    json.dump(data, open("last_wa_quiz.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    with open("wa_history.txt", "a", encoding="utf-8") as hf:
        hf.write(data["question"] + "\n")

    opts_block = "\n".join(data["options"][:4])
    msg = (
        f"*🧠 VLSI PHYSICAL DESIGN DAILY QUIZ*\n"
        f"_Topic: {topic.split('(')[0].strip()}_\n\n"
        f"*Q:* {data['question']}\n\n"
        f"{opts_block}\n\n"
        f"👇 *Test yourself! Answer & detailed explanation drops tonight at 10:00 PM IST.*"
    )
    r = requests.post(f"{BASE_URL}/messages/text", headers=HEADERS, json={"to": WA_TARGET_ID, "body": msg}, timeout=20)
    print("Evening Quiz posted:", r.status_code, r.text[:150])

else:
    prompt = f"""Write 1 high-value ASIC Physical Design Interview Question & Answer on '{topic}' for VLSI engineers. Avoid repeating: {past_q[-10:]}.
Format cleanly for WhatsApp using *bold* headers and short bullet points (under 850 characters).
Return ONLY valid JSON: {{"question_title": "...", "message": "*💡 VLSI PHYSICAL DESIGN Q&A*\\n_Topic: {topic.split('(')[0].strip()}_\\n\\n*Q:* ...\\n\\n*A:* ...\\n\\n🌐 Deep-dive guides: https://vlsiphysicaldesignocean.com"}}"""
    data = ask_gemini(prompt)
    with open("wa_history.txt", "a", encoding="utf-8") as hf:
        hf.write(data.get("question_title", topic) + "\n")
    r = requests.post(f"{BASE_URL}/messages/text", headers=HEADERS, json={"to": WA_TARGET_ID, "body": data["message"]}, timeout=20)
    print("Morning Q&A posted:", r.status_code, r.text[:150])
