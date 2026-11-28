from datetime import datetime, timedelta, timezone
from app.db import get_connection, init_db

URGENCY_WEIGHTS = {"low": 1, "medium": 3, "high": 5}

# 20 distinct Chennai neighborhoods around 13.0827, 80.2707 (>500m apart)
# Distribution: statuses 6/4/4/3/3, categories 6/5/5/4, languages 8 en / 6 ta / 6 hi
SEED_COMPLAINTS = [
    ("leaking_pipe", "Main street water pipe bursting near bus stop", "en", 13.0418, 80.2341, "T. Nagar Bus Terminus", "T. Nagar Bus Terminus", "high", 5, 0.94, 3, 2, "submitted"),
    ("overflowing_tank", "அடையாறு மேல்நிலை நீர்த்தேக்கத் தொட்டி நிரம்பி வழிகிறது", "ta", 13.0012, 80.2565, "அடையாறு சிக்னல்", "Adyar Signal", "high", 3, 0.91, 2, 1, "submitted"),
    ("broken_tap", "मयलापुर मंदिर के पास सार्वजनिक नल टूटा हुआ है", "hi", 13.0368, 80.2676, "मयलापुर कपालेश्वर मंदिर", "Mylapore Kapaleeshwarar Temple", "medium", 2, 0.89, 1, 0, "submitted"),
    ("other_water", "Stagnant contaminated water near school gate", "en", 13.0850, 80.2101, "Anna Nagar Roundtana", "Anna Nagar Roundtana", "high", 1, 0.88, 2, 2, "submitted"),
    ("leaking_pipe", "வேளச்சேரி பிரதான சாலையில் குடிநீர் குழாய் உடைந்துள்ளது", "ta", 12.9815, 80.2180, "வேளச்சேரி ரயில் நிலையம்", "Velachery Railway Station", "medium", 4, 0.92, 1, 1, "submitted"),
    ("broken_tap", "गिंडी पार्क के बाहर पानी का नल लगातार बह रहा है", "hi", 13.0067, 80.2206, "गिंडी मेट्रो स्टेशन", "Guindy Metro Station", "low", 0, 0.85, 1, 0, "submitted"),
    ("overflowing_tank", "Overhead corporation tank overflowing since morning", "en", 13.0540, 80.2641, "Royapettah Clock Tower", "Royapettah Clock Tower", "high", 6, 0.95, 4, 3, "verified"),
    ("leaking_pipe", "கோடம்பாக்கம் பாலம் அருகே குழாய் கசிவு உள்ளது", "ta", 13.0521, 80.2255, "கோடம்பாக்கம் பாலம்", "Kodambakkam Bridge", "high", 5, 0.90, 3, 3, "verified"),
    ("other_water", "बेसेंट नगर बीच रोड पर पानी की लाइन से गंदा पानी आ रहा है", "hi", 13.0003, 80.2667, "बेसेंट नगर बस डिपो", "Besant Nagar Bus Depot", "medium", 4, 0.87, 2, 3, "verified"),
    ("broken_tap", "Community standpost tap handle missing near market", "en", 13.0588, 80.2756, "Triplicane High Road", "Triplicane High Road", "medium", 3, 0.93, 2, 3, "verified"),
    ("leaking_pipe", "Underground supply pipe leaking onto footpath", "en", 13.0732, 80.2609, "Egmore Railway Station", "Egmore Railway Station", "high", 7, 0.96, 5, 3, "forwarded_simulated"),
    ("overflowing_tank", "நுங்கம்பாக்கம் குடியிருப்பு பகுதியில் தண்ணீர் தொட்டி வழிகிறது", "ta", 13.0569, 80.2425, "நுங்கம்பாக்கம் நெடுஞ்சாலை", "Nungambakkam High Road", "medium", 6, 0.91, 2, 3, "forwarded_simulated"),
    ("broken_tap", "पोरूर जंक्शन के पास सार्वजनिक नल से पानी बर्बाद हो रहा है", "hi", 13.0382, 80.1565, "पोरूर टोल प्लाजा", "Porur Toll Plaza", "medium", 5, 0.86, 2, 3, "forwarded_simulated"),
    ("other_water", "Low water pressure and murky supply in lane 4", "en", 13.1187, 80.2332, "Perambur Market", "Perambur Market", "low", 4, 0.82, 1, 3, "forwarded_simulated"),
    ("leaking_pipe", "வண்ணாரப்பேட்டை சாலையில் குடிநீர் குழாய் உடைந்து நீர் வீணாகிறது", "ta", 13.1143, 80.2872, "வண்ணாரப்பேட்டை மெட்ரோ", "Washermanpet Metro", "high", 8, 0.94, 4, 4, "acknowledged"),
    ("overflowing_tank", "तिरुवनमियूर बस स्टॉप के पास पानी की टंकी भरकर बह रही है", "hi", 12.9830, 80.2594, "तिरुवनमियूर सिग्नल", "Thiruvanmiyur Signal", "medium", 7, 0.88, 2, 4, "acknowledged"),
    ("broken_tap", "Public drinking water tap damaged near pillar 14", "en", 13.0373, 80.2123, "Ashok Nagar Pillar", "Ashok Nagar Pillar", "low", 6, 0.90, 1, 4, "acknowledged"),
    ("leaking_pipe", "Leaking valve chamber flooding junction corner", "en", 13.0827, 80.2428, "Kilpauk Medical College", "Kilpauk Medical College", "high", 10, 0.97, 3, 4, "resolved"),
    ("overflowing_tank", "ஆழ்வார்பேட்டை குடிநீர் தொட்டி நிரம்பி தெருவில் ஓடுகிறது", "ta", 13.0335, 80.2531, "ஆழ்வார்பேட்டை சந்திப்பு", "Alwarpet Junction", "medium", 9, 0.92, 2, 4, "resolved"),
    ("other_water", "सैदापेट पुल के पास पानी जमा होने से परेशानी हो रही है", "hi", 13.0213, 80.2231, "सैदापेट मेट्रो", "Saidapet Metro", "low", 8, 0.84, 1, 4, "resolved"),
]

STATUS_PIPELINE = ["submitted", "verified", "forwarded_simulated", "acknowledged", "resolved"]


def compute_priority(urgency: str, report_count: int, days_open: int) -> float:
    return float(URGENCY_WEIGHTS[urgency] + report_count * 2 + max(0, days_open))


def seed() -> int:
    init_db()
    now = datetime.now(timezone.utc).replace(microsecond=0)

    with get_connection() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
        if existing > 0:
            return 0

        for row in SEED_COMPLAINTS:
            cat, desc, lang, lat, lng, lm, lm_en, urg, days_ago, conf, r_cnt, v_cnt, status = row
            created_dt = now - timedelta(days=days_ago)
            created_at = created_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            priority = compute_priority(urg, r_cnt, days_ago)

            cur = conn.execute(
                """
                INSERT INTO complaints (
                    category, description, language, lat, lng, landmark, landmark_en,
                    urgency, created_at, confidence, report_count, verification_count,
                    priority_score, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (cat, desc, lang, lat, lng, lm, lm_en, urg, created_at, conf, r_cnt, v_cnt, priority, status),
            )
            cid = cur.lastrowid

            target_idx = STATUS_PIPELINE.index(status)
            for idx in range(target_idx + 1):
                st = STATUS_PIPELINE[idx]
                changed_at = (created_dt + timedelta(hours=idx * 4)).strftime("%Y-%m-%dT%H:%M:%SZ")
                if st == "submitted":
                    actor, note = "citizen_demo", "Initial report"
                elif st == "verified":
                    actor, note = "community_verify", "Verified by community"
                elif st == "forwarded_simulated":
                    actor, note = "admin_demo", "Forwarded (simulated) to Chennai Metro Water"
                else:
                    actor, note = "admin_demo", f"Status updated to {st}"
                conn.execute(
                    "INSERT INTO status_history (complaint_id, status, changed_at, changed_by, note) VALUES (?, ?, ?, ?, ?)",
                    (cid, st, changed_at, actor, note),
                )

    return len(SEED_COMPLAINTS)


if __name__ == "__main__":
    inserted = seed()
    print(f"Seeded {inserted} complaints." if inserted else "Database already seeded; skipped.")
