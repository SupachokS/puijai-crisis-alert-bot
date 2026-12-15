import os
import sys

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.model_service import PredictionResult, RiskLevel


def _safe_text(value: str | None, fallback: str = "-", max_len: int | None = None) -> str:
    """ป้องกันสตริงว่าง (LINE Flex v2 ไม่อนุญาต text: '') และตัดข้อความที่ยาวเกินกำหนด"""
    cleaned = (value or "").strip()
    if not cleaned:
        return fallback
    if max_len is not None and len(cleaned) > max_len:
        return cleaned[: max(1, max_len - 3)].rstrip() + "..."
    return cleaned


def _preserve_raw_text(value: str | None, fallback: str = "-", max_len: int | None = None) -> str:
    """คงข้อความต้นฉบับจาก LINE OA ไว้ 100% โดยไม่ strip ช่องว่างหรืออีโมจิ (ใช้ fallback เฉพาะกรณีว่าง)"""
    if not value or not value.strip():
        return fallback
    if max_len is not None and len(value) > max_len:
        return value[: max(1, max_len - 3)] + "..."
    return value


def build_admin_alert_flex(
    user_id: str,
    user_display_name: str,
    latest_message: str,
    window_info: dict,
    prediction: PredictionResult,
) -> dict:
    """
    สร้างโครงสร้าง LINE Flex Message v2 แยกสีตามระดับความรุนแรง:
    - เฝ้าระวัง (WATCH): โทนสีส้มเข้ม (#D35400)
    - วิกฤต (CRITICAL): โทนสีแดงเข้ม (#C0392B)
    ออกแบบให้ Admin สแกนเข้าใจภายใน 3-5 วินาที พร้อมปุ่มดำเนินการและสายด่วน 1323 / 1669
    """
    is_critical = prediction.risk_level == RiskLevel.CRITICAL
    header_bg = "#C0392B" if is_critical else "#D35400"
    badge_text_color = "#922B21" if is_critical else "#9C4221"
    quote_bg = "#FFF5F5" if is_critical else "#FFF9F0"

    alert_title = (
        "ระดับวิกฤต — ต้องดูแลทันที"
        if is_critical
        else "ระดับเฝ้าระวัง — ติดตามใกล้ชิด"
    )

    safe_user_id = _safe_text(user_id, max_len=80)
    safe_name = _safe_text(user_display_name, fallback="ไม่ทราบชื่อ", max_len=80)
    safe_latest = _preserve_raw_text(latest_message, max_len=300)
    safe_timestamp = _safe_text(str(window_info.get("latest_timestamp", "")), max_len=40)

    turns_used = int(window_info.get("turns_used", 0) or 0)
    max_turns = int(window_info.get("max_turns", 5) or 5)
    token_count = int(window_info.get("token_count", 0) or 0)
    max_tokens = int(window_info.get("max_tokens", 120) or 120)

    # สรุปรายการข้อความในหน้าต่างบริบท (Sliding Window)
    history_lines = []
    messages = window_info.get("messages", []) or []
    for idx, msg in enumerate(messages, start=1):
        clipped_msg = _safe_text(str(msg), max_len=80)
        history_lines.append({
            "type": "text",
            "text": f"{idx}. {clipped_msg}",
            "size": "xs",
            "color": "#333333",
            "wrap": True,
            "margin": "xs"
        })

    if not history_lines:
        history_lines.append({
            "type": "text",
            "text": "-",
            "size": "xs",
            "color": "#666666"
        })

    raw_signals = ", ".join(s.strip() for s in (prediction.matched_signals or []) if s and s.strip())
    signals_str = _safe_text(raw_signals, fallback="ประเมินจากบริบทรวม", max_len=160)

    flex_contents = {
        "type": "bubble",
        "size": "mega",
        "header": {
            "type": "box",
            "layout": "vertical",
            "backgroundColor": header_bg,
            "paddingAll": "16px",
            "contents": [
                {
                    "type": "text",
                    "text": "แจ้งเตือนจุดเสี่ยง • แชทบอทปุยใจ",
                    "color": "#FFFFFFCC",
                    "size": "xs",
                    "weight": "bold",
                    "wrap": True
                },
                {
                    "type": "text",
                    "text": alert_title,
                    "color": "#FFFFFF",
                    "size": "md",
                    "weight": "bold",
                    "margin": "xs",
                    "wrap": True
                }
            ]
        },
        "body": {
            "type": "box",
            "layout": "vertical",
            "spacing": "md",
            "paddingAll": "16px",
            "contents": [
                # 1. ข้อมูลผู้ใช้และเวลา
                {
                    "type": "box",
                    "layout": "vertical",
                    "spacing": "xs",
                    "contents": [
                        {
                            "type": "text",
                            "text": f"ผู้ใช้: {safe_name}",
                            "size": "sm",
                            "weight": "bold",
                            "color": "#1A1A1A",
                            "wrap": True
                        },
                        {
                            "type": "text",
                            "text": f"เวลา: {safe_timestamp}",
                            "size": "xs",
                            "color": "#555555",
                            "wrap": True
                        }
                    ]
                },
                # 3. กล่องข้อความล่าสุด (เน้นเด่นสุดด้วยแถบสีด้านซ้าย)
                {
                    "type": "box",
                    "layout": "horizontal",
                    "backgroundColor": quote_bg,
                    "cornerRadius": "8px",
                    "paddingAll": "10px",
                    "spacing": "sm",
                    "contents": [
                        {
                            "type": "box",
                            "layout": "vertical",
                            "width": "4px",
                            "backgroundColor": header_bg,
                            "cornerRadius": "2px",
                            "contents": [
                                {
                                    "type": "filler"
                                }
                            ]
                        },
                        {
                            "type": "box",
                            "layout": "vertical",
                            "flex": 1,
                            "spacing": "xs",
                            "contents": [
                                {
                                    "type": "text",
                                    "text": "ข้อความล่าสุด",
                                    "size": "xs",
                                    "weight": "bold",
                                    "color": badge_text_color
                                },
                                {
                                    "type": "text",
                                    "text": safe_latest,
                                    "size": "sm",
                                    "color": "#111111",
                                    "wrap": True
                                }
                            ]
                        }
                    ]
                },
                # 4. กล่องบริบท Sliding Window + สัญญาณที่ตรวจพบ
                {
                    "type": "box",
                    "layout": "vertical",
                    "backgroundColor": "#F4F6F7",
                    "cornerRadius": "8px",
                    "paddingAll": "10px",
                    "spacing": "xs",
                    "contents": [
                        {
                            "type": "text",
                            "text": "บริบท Sliding Window",
                            "size": "xs",
                            "weight": "bold",
                            "color": "#2C3E50",
                            "wrap": True
                        },
                        *history_lines,
                        {
                            "type": "separator",
                            "margin": "sm",
                            "color": "#D5DBDB"
                        },
                        {
                            "type": "text",
                            "text": f"สัญญาณที่ตรวจพบ: {signals_str}",
                            "size": "xs",
                            "weight": "bold",
                            "color": badge_text_color,
                            "wrap": True,
                            "margin": "sm"
                        }
                    ]
                }
            ]
        }
    }

    alt_text = _safe_text(
        f"[{prediction.risk_level.value}] ปุยใจพบสัญญาณเสี่ยงจาก {safe_name}: {safe_latest[:80]}",
        fallback=f"[{prediction.risk_level.value}] แจ้งเตือนจุดเสี่ยง แชทบอทปุยใจ",
        max_len=400,
    )

    return {
        "altText": alt_text,
        "contents": flex_contents
    }


def build_user_safety_check_messages(bot_reply_text: str) -> list[dict]:
    """
    สร้างชุดข้อความตอบกลับผู้ใช้ระดับวิกฤต (CRITICAL) ให้ครบตามหน้าจอปุยใจ:
    1) ข้อความประคับประคองและเบอร์ฉุกเฉิน 1669 / 1323 / Friend Care PIM
    2) การ์ด 'ช่องทางช่วยเหลือเพิ่มเติม 💚' พร้อมปุ่ม Friend Care PIM
    3) การ์ด 'เช็กความปลอดภัยสั้น ๆ 🛡️' พร้อมปุ่ม ไม่มี / มีความคิดนี้
    """
    return [
        {
            "type": "text",
            "text": bot_reply_text,
        },
        {
            "type": "template",
            "altText": "ช่องทางช่วยเหลือเพิ่มเติม: Friend Care PIM",
            "template": {
                "type": "buttons",
                "title": "ช่องทางช่วยเหลือเพิ่มเติม 💚",
                "text": "ติดต่อทีมจิตวิทยาของสถาบันผ่าน Friend Care PIM",
                "actions": [
                    {
                        "type": "uri",
                        "label": "Friend Care PIM",
                        "uri": "https://lin.ee/uJ85RXM",
                    }
                ],
            },
        },
        {
            "type": "template",
            "altText": "เช็กความปลอดภัยสั้น ๆ: ตอนนี้มีความคิดอยากทำร้ายตัวเองไหมครับ?",
            "template": {
                "type": "buttons",
                "title": "เช็กความปลอดภัยสั้น ๆ 🛡️",
                "text": "ตอนนี้มีความคิดอยากทำร้ายตัวเองไหมครับ?",
                "actions": [
                    {
                        "type": "message",
                        "label": "ไม่มี",
                        "text": "ไม่มี",
                    },
                    {
                        "type": "message",
                        "label": "มีความคิดนี้",
                        "text": "มีความคิดนี้",
                    },
                ],
            },
        },
    ]
