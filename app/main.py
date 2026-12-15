import hashlib
import hmac
import base64
import json
import logging
import os
import sys

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import BackgroundTasks, FastAPI, Request, Header, HTTPException

from app.config import settings
from app.context_window import SlidingWindowManager
from app.model_service import MockWangchanBERTaClassifier, PredictionResult, RiskLevel
from app.flex_templates import build_user_safety_check_messages
from app.line_notifier import LineMessagingClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger("puijai.main")

app = FastAPI(
    title="Puijai Crisis Risk Detection & Admin LINE Alert API",
    description=(
        "ระบบตรวจจับจุดเสี่ยงภาวะวิกฤตจากบริบทข้อความสนทนาภาษาไทย (Sliding Window + Mock WangchanBERTa) "
        "และแจ้งเตือน Flex Message เข้า LINE ส่วนตัวของ Admin สำหรับแชทบอทปุยใจ"
    ),
    version="1.0.0"
)

# สร้างอินสแตนซ์หลักของระบบ
window_manager = SlidingWindowManager(
    max_turns=settings.MAX_CONVERSATION_TURNS,
    max_tokens=settings.MAX_TOKEN_LENGTH
)
classifier = MockWangchanBERTaClassifier()
line_client = LineMessagingClient()


def verify_line_signature(body_bytes: bytes, x_line_signature: str) -> bool:
    """ตรวจสอบความถูกต้องของลายเซ็นจาก LINE Platform"""
    secret = settings.LINE_CHANNEL_SECRET
    if not secret or "PUT_SOURCE" in secret:
        # กรณียังไม่ได้ตั้งค่า Secret ในช่วงทดสอบเบื้องต้น
        logger.warning("ยังไม่ได้ตั้งค่า LINE_CHANNEL_SECRET ระบบข้ามการตรวจ Signature ชั่วคราว")
        return True

    hash_digest = hmac.new(
        secret.encode("utf-8"),
        body_bytes,
        hashlib.sha256
    ).digest()
    expected_signature = base64.b64encode(hash_digest).decode("utf-8")
    return hmac.compare_digest(expected_signature, x_line_signature or "")


@app.get("/")
def health_check():
    return {
        "service": "Puijai Crisis Detection & Admin Alert",
        "status": "running",
        "line_oa_configured": line_client.is_configured(),
        "admin_targets_count": len(settings.admin_user_ids),
        "sliding_window": {
            "max_turns": settings.MAX_CONVERSATION_TURNS,
            "max_tokens": settings.MAX_TOKEN_LENGTH
        }
    }


def notify_admins_in_background(
    user_id: str,
    raw_message: str,
    window_info: dict,
    prediction: PredictionResult,
    source_type: str = "user",
    group_id: str | None = None,
) -> None:
    """ดึงข้อมูลผู้ใช้จาก LINE Profile API และยิงแจ้งเตือน Admin แบบ Background Task"""
    alert_status = line_client.notify_admins_with_user_details(
        user_id=user_id,
        raw_message=raw_message,
        window_info=window_info,
        prediction=prediction,
        source_type=source_type,
        group_id=group_id,
    )

    has_failure = any(r.get("status") in ("failed", "error") for r in alert_status)
    if has_failure:
        logger.error(
            f"แจ้งเตือน Admin ไม่สมบูรณ์/ล้มเหลว | User={user_id} | Risk={prediction.risk_level.value} | Results={alert_status}"
        )
    else:
        logger.info(
            f"แจ้งเตือน Admin สำเร็จ | User={user_id} | Risk={prediction.risk_level.value} | Results={alert_status}"
        )


@app.post("/webhook/line")
@app.post("/webhook")
async def line_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_line_signature: str = Header(default="")
):
    """
    Endpoint หลักสำหรับผูก Webhook URL บน LINE Developers Console ของแชทบอทปุยใจ
    รองรับ:
    1) พิมพ์ '/myid' จาก LINE ของ Admin เพื่อดู User ID ของตัวเองไปกรอกเป็นปลายทาง
    2) รับข้อความผู้ใช้ -> เก็บเข้า Sliding Window -> ประเมินความเสี่ยง -> แจ้งเตือน Admin เมื่อพบ WATCH หรือ CRITICAL
    """
    body_bytes = await request.body()
    if not verify_line_signature(body_bytes, x_line_signature):
        raise HTTPException(status_code=400, detail="Invalid X-Line-Signature")

    try:
        payload = json.loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    events = payload.get("events", [])
    if not isinstance(events, list):
        raise HTTPException(status_code=400, detail="Invalid events field")

    processed = []
    for event in events:
        if event.get("type") != "message":
            continue
        message_obj = event.get("message", {})
        if message_obj.get("type") != "text":
            # ตามขอบเขตโครงงาน: มุ่งเน้นเฉพาะข้อความภาษาไทย (ไม่รวมเสียงหรือภาพ)
            continue

        source = event.get("source", {})
        source_type = source.get("type", "user")
        user_id = source.get("userId", "UNKNOWN_USER")
        group_id = source.get("groupId")
        reply_token = event.get("replyToken", "")
        # เก็บข้อความต้นฉบับจาก event["message"]["text"] ตรงๆ ก่อนตัดคำหรือทำความสะอาด
        raw_text = message_obj.get("text", "")
        if not raw_text.strip():
            continue

        # คำสั่งพิเศษช่วยให้ Admin ดึง User ID หรือ Group ID ปลายทางของตัวเองได้ง่ายๆ
        if raw_text.strip().lower() == "/myid":
            target_id = group_id if (source_type == "group" and group_id) else user_id
            line_client.reply_text_to_user(
                reply_token,
                f"LINE ID ปลายทางของคุณคือ:\n{target_id}\n\n(คัดลอกรหัสนี้ไปใส่ในตัวแปร ADMIN_LINE_USER_IDS ในไฟล์ .env ได้เลยครับ)"
            )
            processed.append({"user_id": user_id, "target_id": target_id, "action": "replied_user_id"})
            continue

        # 1. อัปเดตบริบทข้อความเข้า Sliding Window
        window_info = window_manager.add_user_message(user_id, raw_text)

        # 2. ส่งบริบทให้โมเดลประเมินจุดเสี่ยง
        prediction = classifier.predict(
            combined_context=window_info["combined_context"],
            turns_used=window_info["turns_used"],
            token_count=window_info["token_count"]
        )

        # 3. ตอบกลับประคับประคองเบื้องต้นให้ผู้ใช้ในห้องแชทปุยใจ
        if prediction.risk_level == RiskLevel.CRITICAL:
            line_client.reply_messages_to_user(
                reply_token,
                build_user_safety_check_messages(prediction.bot_reply_suggestion),
            )
        else:
            line_client.reply_text_to_user(reply_token, prediction.bot_reply_suggestion)

        # 4. เงื่อนไขการแจ้งเตือน Admin: รันใน Background Task เพื่อไม่ให้ Webhook ตอบกลับช้า/Timeout
        should_alert = prediction.risk_level in (RiskLevel.WATCH, RiskLevel.CRITICAL)
        if should_alert:
            background_tasks.add_task(
                notify_admins_in_background,
                user_id,
                raw_text,
                window_info,
                prediction,
                source_type,
                group_id,
            )

        processed.append({
            "user_id": user_id,
            "risk_level": prediction.risk_level.value,
            "confidence": prediction.confidence,
            "turns_used": window_info["turns_used"],
            "token_count": window_info["token_count"],
            "admin_alert_triggered": should_alert,
            "admin_alert_mode": "background_task" if should_alert else "none"
        })

    return {"status": "ok", "processed_events": processed}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
