from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

THAI_TZ = timezone(timedelta(hours=7))

# พยายามใช้ตัวตัดคำภาษาไทย PyThaiNLP หากติดตั้งไว้ หากยังไม่มีให้ใช้วิธีนับคำเบื้องต้นแทน
try:
    from pythainlp.tokenize import word_tokenize
    HAS_PYTHAINLP = True
except ImportError:
    HAS_PYTHAINLP = False


def tokenize_thai(text: str) -> List[str]:
    """ตัดคำภาษาไทยเพื่อนับจำนวนคำ (Token Length) ตามขอบเขตงานวิจัย"""
    if not text or not text.strip():
        return []
    if HAS_PYTHAINLP:
        tokens = word_tokenize(text, engine="newmm", keep_whitespace=False)
        return [t for t in tokens if t.strip()]
    # Fallback กรณียังไม่ได้ลง pythainlp
    return [ch for ch in text.split() if ch.strip()]


class SlidingWindowManager:
    """
    จัดการหน้าต่างข้อมูลข้อความสนทนา (Sliding Window) แยกตามผู้ใช้แต่ละคน
    ควบคุมทั้งจำนวนรอบการสนทนา (Conversation Turns) และปริมาณคำสูงสุด (Token Length)
    """
    def __init__(self, max_turns: int = 5, max_tokens: int = 120):
        self.max_turns = max_turns
        self.max_tokens = max_tokens
        # เก็บประวัติแยกตาม user_id -> deque ของ dict {"text", "tokens", "timestamp"}
        self.sessions: Dict[str, deque] = {}

    def add_user_message(self, user_id: str, text: str) -> dict:
        cleaned = (text or "").strip()
        if not cleaned:
            return self.get_window_context(user_id)

        if user_id not in self.sessions:
            self.sessions[user_id] = deque(maxlen=self.max_turns)

        tokens = tokenize_thai(cleaned)
        self.sessions[user_id].append({
            "text": cleaned,
            "tokens": tokens,
            "token_count": len(tokens),
            "timestamp": datetime.now(THAI_TZ).strftime("%d/%m/%Y %H:%M:%S น.")
        })

        return self.get_window_context(user_id)

    def get_window_context(self, user_id: str) -> dict:
        """
        ดึงบริบทข้อความล่าสุดโดยตัดให้ไม่เกินจำนวนรอบ (max_turns)
        และไม่เกินจำนวนคำสูงสุด (max_tokens) นับจากข้อความล่าสุดย้อนกลับไป
        """
        history = list(self.sessions.get(user_id, []))
        selected_turns = []
        total_tokens = 0

        # ไล่จากข้อความใหม่สุดย้อนไปหาเก่าสุด เพื่อรักษาบริบทปัจจุบันให้ครบที่สุด
        for item in reversed(history):
            item_tokens = item["tokens"]
            if total_tokens + len(item_tokens) <= self.max_tokens:
                selected_turns.append(item)
                total_tokens += len(item_tokens)
            else:
                # หากคำเกินเพดาน ให้ตัดเฉพาะคำท้ายสุดของรอบนั้นเท่าที่พอดี
                remaining = self.max_tokens - total_tokens
                if remaining > 0:
                    partial_tokens = item_tokens[-remaining:]
                    selected_turns.append({
                        "text": "".join(partial_tokens),
                        "tokens": partial_tokens,
                        "token_count": len(partial_tokens),
                        "timestamp": item["timestamp"]
                    })
                    total_tokens += len(partial_tokens)
                break

        selected_turns.reverse()
        combined_text = " | ".join(turn["text"] for turn in selected_turns)

        return {
            "user_id": user_id,
            "turns_used": len(selected_turns),
            "max_turns": self.max_turns,
            "token_count": total_tokens,
            "max_tokens": self.max_tokens,
            "combined_context": combined_text,
            "messages": [turn["text"] for turn in selected_turns],
            "latest_timestamp": selected_turns[-1]["timestamp"] if selected_turns else ""
        }

    def clear_user_session(self, user_id: str) -> None:
        if user_id in self.sessions:
            del self.sessions[user_id]
