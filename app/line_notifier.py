import logging
import os
import sys
import requests
from typing import List

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from app.flex_templates import build_admin_alert_flex
from app.model_service import PredictionResult

logger = logging.getLogger("puijai.line_notifier")

LINE_PUSH_API_URL = "https://api.line.me/v2/bot/message/push"
LINE_REPLY_API_URL = "https://api.line.me/v2/bot/message/reply"
LINE_PROFILE_API_URL = "https://api.line.me/v2/bot/profile/{user_id}"
LINE_GROUP_MEMBER_PROFILE_API_URL = "https://api.line.me/v2/bot/group/{group_id}/member/{user_id}"


class LineMessagingClient:
    """
    จัดการการรับ-ส่งข้อความผ่าน 1 LINE Official Account (แชทบอทปุยใจ)
    - ตอบกลับผู้ใช้ (Reply Message)
    - ยิง Push Flex Message เข้า LINE ส่วนตัวของ Admin ทุกคนที่ตั้งค่าไว้
    """
    def __init__(self):
        self.access_token = settings.LINE_CHANNEL_ACCESS_TOKEN

    def _headers(self) -> dict:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.access_token}"
        }

    def is_configured(self) -> bool:
        return (
            bool(self.access_token)
            and "PUT_SOURCE" not in self.access_token
        )

    def get_user_profile(
        self,
        user_id: str,
        source_type: str = "user",
        group_id: str | None = None,
    ) -> dict:
        """ดึงข้อมูลโปรไฟล์ผู้ใช้จาก LINE Profile API (displayName, userId, statusMessage)"""
        default_profile = {
            "userId": user_id,
            "displayName": "ผู้ใช้งาน (โหมดทดสอบ)" if not self.is_configured() else "ไม่ทราบชื่อ",
            "statusMessage": "",
        }
        if not self.is_configured() or not user_id:
            return default_profile
        if source_type == "group" and group_id:
            url = LINE_GROUP_MEMBER_PROFILE_API_URL.format(group_id=group_id, user_id=user_id)
        else:
            url = LINE_PROFILE_API_URL.format(user_id=user_id)
        try:
            resp = requests.get(
                url,
                headers=self._headers(),
                timeout=5
            )
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "userId": data.get("userId", user_id),
                    "displayName": data.get("displayName", "ไม่ทราบชื่อ"),
                    "statusMessage": data.get("statusMessage", ""),
                }
        except Exception as exc:
            logger.warning(f"ดึงโปรไฟล์ผู้ใช้ไม่สำเร็จ: {exc}")
        return default_profile

    def get_user_display_name(
        self,
        user_id: str,
        source_type: str = "user",
        group_id: str | None = None,
    ) -> str:
        return self.get_user_profile(user_id, source_type=source_type, group_id=group_id).get(
            "displayName", "ไม่ทราบชื่อ"
        )

    def reply_messages_to_user(self, reply_token: str, messages: List[dict]) -> bool:
        """ส่งข้อความตอบกลับผู้ใช้ (รองรับทั้งข้อความ Text และการ์ด Template/Flex สูงสุด 5 รายการ)"""
        if not self.is_configured() or not reply_token or reply_token == "00000000000000000000000000000000":
            logger.info("[Dry-Run] ข้ามการส่ง Reply จริง (ยังไม่ได้ใส่คีย์ต้นทาง หรือเป็น Webhook ทดสอบ)")
            return False

        payload = {
            "replyToken": reply_token,
            "messages": messages[:5]
        }
        try:
            resp = requests.post(LINE_REPLY_API_URL, headers=self._headers(), json=payload, timeout=10)
            if resp.status_code != 200:
                logger.error(f"ส่ง Reply ไม่สำเร็จ ({resp.status_code}): {resp.text}")
                return False
            return True
        except Exception as exc:
            logger.error(f"ส่ง Reply ล้มเหลว (network/timeout): {exc}")
            return False

    def reply_text_to_user(self, reply_token: str, text: str) -> bool:
        return self.reply_messages_to_user(reply_token, [{"type": "text", "text": text}])

    def push_plain_text_to_admin(self, admin_id: str, text: str) -> dict:
        """ส่งข้อความแจ้งเตือนแบบ Text ธรรมดา (ใช้เป็นระบบสำรองเมื่อข้อความยาวหรือ Flex ส่งไม่ผ่าน)"""
        payload = {
            "to": admin_id,
            "messages": [{"type": "text", "text": text[:5000]}]
        }
        try:
            resp = requests.post(LINE_PUSH_API_URL, headers=self._headers(), json=payload, timeout=10)
            return {
                "admin_id": admin_id,
                "status": "sent" if resp.status_code == 200 else "failed",
                "http_status": resp.status_code,
                "mode": "plain_text",
                "response": resp.text if resp.status_code != 200 else "OK"
            }
        except Exception as exc:
            return {
                "admin_id": admin_id,
                "status": "error",
                "mode": "plain_text",
                "detail": str(exc)
            }

    def push_flex_alert_to_admins(
        self,
        flex_payload: dict,
        fallback_text: str | None = None,
    ) -> List[dict]:
        """
        ส่งแจ้งเตือน Flex Message จาก LINE OA ปุยใจ เข้าแชทส่วนตัว/กลุ่มของ Admin ปลายทางทุกคน
        (หมายเหตุ: Admin ต้องแอดเป็นเพื่อน หรือเชิญบอทเข้ากลุ่มไว้ก่อน)
        """
        admin_ids = settings.admin_user_ids
        results = []

        if not self.is_configured() or not admin_ids:
            logger.warning(
                "[Dry-Run] ยังไม่ได้ใส่ LINE_CHANNEL_ACCESS_TOKEN ต้นทาง หรือ ADMIN_LINE_USER_IDS ปลายทาง "
                "ระบบบันทึกผลแจ้งเตือนจำลองไว้ให้แทน"
            )
            return [{
                "admin_id": "DRY_RUN_NO_KEY",
                "status": "simulated",
                "detail": "กรุณาเติมคีย์ต้นทางและ User ID ของ Admin ปลายทางในไฟล์ .env เพื่อส่งเข้า LINE จริง"
            }]

        for admin_id in admin_ids:
            payload = {
                "to": admin_id,
                "messages": [
                    {
                        "type": "flex",
                        "altText": flex_payload["altText"],
                        "contents": flex_payload["contents"]
                    }
                ]
            }
            try:
                resp = requests.post(
                    LINE_PUSH_API_URL,
                    headers=self._headers(),
                    json=payload,
                    timeout=10
                )
                if resp.status_code != 200 and fallback_text:
                    logger.warning(f"ส่ง Flex ไม่สำเร็จ ({resp.status_code}) กำลังสลับส่งแบบ Text แทน")
                    results.append(self.push_plain_text_to_admin(admin_id, fallback_text))
                else:
                    results.append({
                        "admin_id": admin_id,
                        "status": "sent" if resp.status_code == 200 else "failed",
                        "http_status": resp.status_code,
                        "response": resp.text if resp.status_code != 200 else "OK"
                    })
            except Exception as exc:
                if fallback_text:
                    results.append(self.push_plain_text_to_admin(admin_id, fallback_text))
                else:
                    results.append({
                        "admin_id": admin_id,
                        "status": "error",
                        "detail": str(exc)
                    })

        return results

    def notify_admins_with_user_details(
        self,
        user_id: str,
        raw_message: str,
        window_info: dict,
        prediction: PredictionResult,
        source_type: str = "user",
        group_id: str | None = None,
    ) -> List[dict]:
        """ดึงข้อมูลผู้ใช้จาก LINE Profile API แล้วประกอบข้อความ + รายละเอียด + การ์ด Flex ส่งเข้า Admin"""
        profile = self.get_user_profile(user_id, source_type=source_type, group_id=group_id)
        display_name = profile.get("displayName", "ไม่ทราบชื่อ")
        signals_str = ", ".join(prediction.matched_signals) if prediction.matched_signals else "-"
        turns_used = int(window_info.get("turns_used", 0) or 0)
        token_count = int(window_info.get("token_count", 0) or 0)
        timestamp = window_info.get("latest_timestamp", "-")

        plain_alert = (
            f"[แจ้งเตือนคำเสี่ยง - ปุยใจ]\n"
            f"ระดับความเสี่ยง: {prediction.label_th}\n"
            f"ชื่อผู้ใช้ LINE: {display_name}\n"
            f"เวลา: {timestamp}\n"
            f"คำเสี่ยงที่ตรวจพบ: {signals_str}\n"
            f"--------------------\n"
            f"ข้อความต้นฉบับจาก LINE OA:\n"
            f"{raw_message}"
        )

        if len(raw_message) > 1500:
            admin_ids = settings.admin_user_ids
            if not self.is_configured() or not admin_ids:
                return self.push_flex_alert_to_admins(
                    build_admin_alert_flex(
                        user_id=user_id,
                        user_display_name=display_name,
                        latest_message=raw_message,
                        window_info=window_info,
                        prediction=prediction,
                    ),
                    fallback_text=plain_alert,
                )
            return [self.push_plain_text_to_admin(admin_id, plain_alert) for admin_id in admin_ids]

        flex_msg = build_admin_alert_flex(
            user_id=user_id,
            user_display_name=display_name,
            latest_message=raw_message,
            window_info=window_info,
            prediction=prediction,
        )
        return self.push_flex_alert_to_admins(flex_msg, fallback_text=plain_alert)
