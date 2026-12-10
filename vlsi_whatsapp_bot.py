import os, json, time, base64, random, textwrap, requests
from PIL import Image, ImageDraw, ImageFont
from google import genai

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
WA_TOKEN = os.environ["WA_TOKEN"]
ALL_THREE_GROUPS = [g.strip() for g in os.environ["WA_TARGET_ID"].split(",") if g.strip()]
TWO_QUIZ_GROUPS = [g.strip() for g in os.environ.get("WA_QUIZ_TARGET_IDS", os.environ["WA_TARGET_ID"]).split(",") if g.strip()]
POST_TYPE = os.environ.get("WA_POST_TYPE", "topic_card")

BASE_URL = "https://" + "/".join(["gate.whapi.cloud"])
HEADERS = {"Authorization": f"Bearer {WA_TOKEN}", "Content-Type": "application/json"}

TOPICS = [
    "Static Timing Analysis: Setup vs Hold Time Equations & Slack",
    "Floorplanning: Macro Placement Rules, Halo & Blockages",
    "Power Planning: Static vs Dynamic IR Drop & Electromigration",
    "Placement: Cell Padding, Pin Density & Congestion Fixes",
    "Clock Tree Synthesis (CTS): Skew, Latency, NDR & Useful Skew",
    "Routing & Signoff: Antenna Effect, Crosstalk & DRC/LVS Checks",
    "Synopsys ICC2 & Cadence Innovus Essential TCL Commands"
]

past_q = open("wa_history.txt", encoding="utf-8").read().splitlines()[-35:] if os.path.exists("wa_history.txt") else []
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

def broadcast(endpoint, target_ids, base_payload):
    for gid in target_ids:
        payload = dict(base_payload, to=gid)
        r = requests.post(f"{BASE_URL}/{endpoint}", headers=HEADERS, json=payload, timeout=25)
        print(f"Sent ({endpoint}) to {gid}: {r.status_code} {r.text[:140]}", flush=True)
        time.sleep(3)

def build_topic_card_image(badge, title, bullets, out_path="vlsi_topic_card.png"):
    W, H = 1080, 1080
    img = Image.new("RGB", (W, H), (10, 16, 30))
    draw = ImageDraw.Draw(img)

    for x in range(0, W, 60):
        draw.line([(x, 0), (x, H)], fill=(18, 28, 48), width=1)
    for y in range(0, H, 60):
        draw.line([(0, y), (W, y)], fill=(18, 28, 48), width=1)
    draw.rectangle((28, 28, W - 28, H - 28), outline=(0, 210, 255), width=4)
    draw.rectangle((28, 28, W - 28, 44), fill=(0, 210, 255))

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    reg_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    f_badge = ImageFont.truetype(font_path, 28) if os.path.exists(font_path) else ImageFont.load_default()
    f_title = ImageFont.truetype(font_path, 52) if os.path.exists(font_path) else ImageFont.load_default()
    f_body = ImageFont.truetype(reg_path, 34) if os.path.exists(reg_path) else ImageFont.load_default()
    f_foot = ImageFont.truetype(font_path, 30) if os.path.exists(font_path) else ImageFont.load_default()

    draw.rounded_rectangle((70, 85, 580, 145), radius=12, fill=(0, 180, 230))
    draw.text((325, 115), badge.upper()[:28], fill=(10, 16, 30), font=f_badge, anchor="mm")

    title_lines = textwrap.wrap(title, width=28)[:3]
    y_cur = 195
    for line in title_lines:
        draw.text((70, y_cur), line, fill=(255, 255, 255), font=f_title)
        y_cur += 68

    draw.line([(70, y_cur + 15), (W - 70, y_cur + 15)], fill=(0, 210, 255), width=3)
    y_cur += 55

    for b in bullets[:4]:
        wrapped_b = textwrap.wrap(b, width=46)[:3]
        draw.ellipse((74, y_cur + 10, 92, y_cur + 28), fill=(255, 210, 55))
        for bl in wrapped_b:
            draw.text((112, y_cur), bl, fill=(225, 235, 245), font=f_body)
            y_cur += 46
        y_cur += 22

    draw.rectangle((28, H - 125, W - 28, H - 28), fill=(16, 32, 58))
    draw.text((W // 2, H - 76), "Full Notes, TCL Scripts & Mock Tests: vlsiphysicaldesignocean.com", fill=(0, 225, 255), font=f_foot, anchor="mm")
    img.save(out_path)
    return out_path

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
        f"🌐 Full PD Notes, Interview Q&As & TCL Scripts are available on our website — go through it:\n👉 https://vlsiphysicaldesignocean.com"
    )
    broadcast("messages/text", TWO_QUIZ_GROUPS, {"body": msg})

elif POST_TYPE == "quiz":
    prompt = f"""Create 1 tricky ASIC Physical Design interview MCQ on '{topic}'. Avoid repeating: {past_q[-10:]}.
IMPORTANT: Keep "question" under 190 characters and each option in "options" under 85 characters so it fits cleanly inside a native WhatsApp Poll.
Return ONLY valid JSON: {{"question": "...", "options": ["A) ...", "B) ...", "C) ...", "D) ..."], "correct_option": "B) ...", "explanation": "3-line practical physical design explanation"}}"""
    data = ask_gemini(prompt)
    json.dump(data, open("last_wa_quiz.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    with open("wa_history.txt", "a", encoding="utf-8") as hf:
        hf.write(data["question"] + "\n")

    poll_title = f"🧠 VLSI PD Quiz ({topic.split(':')[0].strip()}):\n{data['question']}"[:250]
    clean_options = [opt[:95] for opt in data["options"][:4]]

    for gid in TWO_QUIZ_GROUPS:
        poll_payload = {
            "to": gid,
            "title": poll_title,
            "options": clean_options,
            "count": 1
        }
        r = requests.post(f"{BASE_URL}/messages/poll", headers=HEADERS, json=poll_payload, timeout=25)
        print(f"Poll sent to {gid}: {r.status_code} {r.text[:140]}", flush=True)
        # Fallback to formatted text MCQ if a specific group rejects native polls
        if r.status_code != 200:
            opts_block = "\n".join(clean_options)
            fallback_msg = f"*{poll_title}*\n\n{opts_block}\n\n👇 _Answer drops tonight at 10:00 PM IST!_"
            requests.post(f"{BASE_URL}/messages/text", headers=HEADERS, json={"to": gid, "body": fallback_msg}, timeout=25)
        time.sleep(3)

else:
    prompt = f"""Explain 1 core ASIC Physical Design concept on '{topic}' for VLSI engineers. Avoid repeating: {past_q[-10:]}.
Return ONLY valid JSON:
- "badge": 2-3 word category tag (e.g. "STA TIMING", "CTS & CLOCKS", "ICC2 / INNOVUS")
- "card_title": crisp 4-to-7 word technical title for the image card
- "bullets": list of 4 short, high-value engineering points (max 85 chars each)
- "caption": engaging 3-line WhatsApp explanation ending with: "Our website has all the complete Physical Design notes, interview Q&As, and TCL scripts — go through it: https://vlsiphysicaldesignocean.com" """
    data = ask_gemini(prompt)
    with open("wa_history.txt", "a", encoding="utf-8") as hf:
        hf.write(data.get("card_title", topic) + "\n")

    card_file = build_topic_card_image(data.get("badge", "VLSI PD"), data.get("card_title", topic), data.get("bullets", []))
    with open(card_file, "rb") as img_f:
        b64_img = "data:image/png;base64," + base64.b64encode(img_f.read()).decode("utf-8")

    caption = data.get("caption", f"*{data.get('card_title')}*\n\nOur website has all the complete Physical Design notes, interview Q&As, and TCL scripts — go through it:\n👉 https://vlsiphysicaldesignocean.com")
    broadcast("messages/image", ALL_THREE_GROUPS, {"media": b64_img, "caption": caption})
