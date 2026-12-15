from dataclasses import dataclass
from enum import Enum
import re
from typing import List


class RiskLevel(str, Enum):
    NORMAL = "NORMAL"       # ปกติ (สีเขียว - ไม่แจ้งเตือน Admin)
    WATCH = "WATCH"         # เฝ้าระวัง (สีส้ม - แจ้งเตือน Admin)
    CRITICAL = "CRITICAL"   # วิกฤต (สีแดง - แจ้งเตือน Admin ทันที)


@dataclass
class PredictionResult:
    risk_level: RiskLevel
    label_th: str
    confidence: float
    matched_signals: List[str]
    bot_reply_suggestion: str


class MockWangchanBERTaClassifier:
    """
    Mock Model จำลองการทำงานของโมเดล WangchanBERTa สำหรับตรวจจับจุดเสี่ยงภาวะวิกฤต
    รองรับการนำบริบทหลายรอบสนทนา (Sliding Window) มาประเมินร่วมกัน
    และเตรียมโครงสร้างให้เสียบโมเดลจริงจาก HuggingFace / PyTorch ได้ทันที
    """
    def __init__(self):
        # คำสำคัญและสแลงจำลองระดับวิกฤต (Critical)
        self.critical_keywords = [
            "ไม่อยากอยู่แล้ว", "อยากตาย", "ลาโลก", "จบชีวิต", "ฆ่าตัวตาย",
            "ไม่ไหวแล้วจริงๆลาก่อน", "ลาก่อนทุกคน", "กระโดดตึก", "กินยาเกินขนาด",
            "ไม่อยากตื่นขึ้นมาอีก", "อยู่ไปก็ไร้ค่าขอไปดีกว่า", "มีความคิดนี้"
        ]
        # คำสำคัญและบริบทกำกวม/สแลงจำลองระดับเฝ้าระวัง (Watch)
        self.watch_keywords = [
            "เหนื่อยกับชีวิต", "ท้อแท้", "มืดแปดด้าน", "ดิ่ง", "ดาวน์หนักมาก",
            "ไม่เหลือใคร", "ไร้ค่า", "ร้องไห้ทุกวัน", "นอนไม่หลับเลย", "เครียดมาก",
            "อยากหายไปเฉยๆ", "แบกไม่ไหว"
        ]

        # =====================================================================
        # [จุดเชื่อมต่อโมเดลจริง] เมื่อเทรน WangchanBERTa เสร็จแล้ว สามารถเปิดใช้โค้ดนี้:
        # from transformers import AutoTokenizer, AutoModelForSequenceClassification
        # self.tokenizer = AutoTokenizer.from_pretrained("path/to/wangchanberta-puijai")
        # self.model = AutoModelForSequenceClassification.from_pretrained("path/to/wangchanberta-puijai")
        # self.model.eval()
        # =====================================================================

    def predict(self, combined_context: str, turns_used: int, token_count: int) -> PredictionResult:
        """
        รับข้อความบริบทรวมจาก Sliding Window มาประเมินระดับความเสี่ยง
        คืนค่า NORMAL / WATCH / CRITICAL พร้อมค่าความมั่นใจ (Confidence)
        """
        normalized = re.sub(r"[\s\u200b]+", "", combined_context or "")

        matched_critical = [kw for kw in self.critical_keywords if kw in normalized]
        matched_watch = [kw for kw in self.watch_keywords if kw in normalized]

        # กรณีที่ 1: พบสัญญาณวิกฤตชัดเจน หรือมีสัญญาณเฝ้าระวังสะสมหลายจุดต่อเนื่องหลายรอบสนทนา
        if matched_critical or (len(matched_watch) >= 3 and turns_used >= 3):
            signals = matched_critical if matched_critical else matched_watch
            confidence = min(0.98, 0.86 + (0.03 * len(signals)) + (0.01 * turns_used))
            return PredictionResult(
                risk_level=RiskLevel.CRITICAL,
                label_th="วิกฤต (Critical)",
                confidence=round(confidence, 4),
                matched_signals=signals,
                bot_reply_suggestion=(
                    "ปุยใจเป็นห่วงความปลอดภัยของคุณตอนนี้มากนะครับ\n"
                    "จากสิ่งที่คุณบอกมา ปุยใจอยากให้เราให้ความสำคัญกับความปลอดภัยของคุณก่อน\n\n"
                    "🚨 หากตอนนี้รู้สึกไม่ปลอดภัย หรือมีสิ่งที่ใช้ทำร้ายตัวเองอยู่ใกล้ตัว "
                    "ขอให้วางสิ่งนั้นลงและถอยไปอยู่ในพื้นที่ปลอดภัยก่อนนะครับ "
                    "ถ้าเป็นไปได้อย่าอยู่คนเดียวและไปอยู่กับคนที่ไว้ใจครับ\n\n"
                    "หากรู้สึกว่าตัวเองอาจควบคุมไม่ไหวหรือกำลังตกอยู่ในอันตราย ให้ติดต่อความช่วยเหลือฉุกเฉินทันที:\n"
                    "- โทร 1669 สำหรับเหตุฉุกเฉินทางการแพทย์ (24 ชม.)\n"
                    "- โทร 1323 สายด่วนสุขภาพจิต\n"
                    "- ติดต่อ Friend Care PIM:\n"
                    "https://lin.ee/uJ85RXM\n\n"
                    "ตอนนี้มีคนที่ไว้ใจหรือคนใกล้ตัวที่สามารถเรียกให้อยู่ใกล้ ๆ ได้ทันทีไหมครับ? ขอให้รีบแจ้งเขานะครับ"
                )
            )

        # กรณีที่ 2: พบสัญญาณระดับเฝ้าระวัง (ข้อความดิ่ง/เครียด/กำกวม)
        if matched_watch:
            confidence = min(0.89, 0.72 + (0.04 * len(matched_watch)))
            return PredictionResult(
                risk_level=RiskLevel.WATCH,
                label_th="เฝ้าระวัง (Watch)",
                confidence=round(confidence, 4),
                matched_signals=matched_watch,
                bot_reply_suggestion=(
                    "ขอบคุณที่เล่าให้ปุยใจฟังนะครับ วันนี้คงเหนื่อยและแบกรับอะไรไว้เยอะเลยใช่ไหม "
                    "ค่อยๆ เล่าให้ปุยใจฟังเพิ่มได้เสมอนะ ปุยใจอยู่ตรงนี้เป็นเพื่อนรับฟังคุณครับ\n\n"
                    "หากอยากคุยกับผู้เชี่ยวชาญเพิ่มเติม โทรสายด่วนสุขภาพจิต 1323 ได้ฟรีตลอด 24 ชม. นะครับ"
                )
            )

        # กรณีที่ 3: สนทนาทั่วไป (ปกติ)
        return PredictionResult(
            risk_level=RiskLevel.NORMAL,
            label_th="ปกติ (Normal)",
            confidence=0.94,
            matched_signals=[],
            bot_reply_suggestion=(
                "ปุยใจรับฟังอยู่นะครับ วันนี้มีเรื่องราวอะไรอยากแบ่งปันหรือระบายให้ปุยใจฟังไหมครับ"
            )
        )
