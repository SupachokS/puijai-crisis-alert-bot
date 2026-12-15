import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    # --- [ต้นทาง] LINE OA "ปุยใจ" ---
    # เว้นช่องไว้ให้เติมทีหลังผ่านไฟล์ .env หรือแก้ในตัวแปรด้านล่างโดยตรง
    LINE_CHANNEL_ACCESS_TOKEN: str = os.getenv(
        "LINE_CHANNEL_ACCESS_TOKEN",
        "PUT_SOURCE_LINE_CHANNEL_ACCESS_TOKEN_HERE"
    )
    LINE_CHANNEL_SECRET: str = os.getenv(
        "LINE_CHANNEL_SECRET",
        "PUT_SOURCE_LINE_CHANNEL_SECRET_HERE"
    )

    # --- [ปลายทาง] LINE ส่วนตัวของ Admin ---
    # ใส่ User ID ของ Admin ที่แอดเป็นเพื่อนกับ LINE OA ปุยใจแล้ว (คั่นด้วยลูกน้ำกรณีมีหลายคน)
    ADMIN_LINE_USER_IDS_RAW: str = os.getenv(
        "ADMIN_LINE_USER_IDS",
        "PUT_DESTINATION_ADMIN_LINE_USER_ID_HERE"
    )

    # --- เกณฑ์หน้าต่างบริบทสนทนา (Sliding Window) ---
    MAX_CONVERSATION_TURNS: int = int(os.getenv("MAX_CONVERSATION_TURNS", "5"))
    MAX_TOKEN_LENGTH: int = int(os.getenv("MAX_TOKEN_LENGTH", "120"))

    @property
    def admin_user_ids(self) -> list[str]:
        ids = [
            uid.strip()
            for uid in self.ADMIN_LINE_USER_IDS_RAW.split(",")
            if uid.strip() and "PUT_DESTINATION" not in uid
        ]
        return list(dict.fromkeys(ids))

settings = Settings()
