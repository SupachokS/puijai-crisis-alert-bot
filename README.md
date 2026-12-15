# ระบบตรวจจับจุดเสี่ยงภาวะวิกฤตและแจ้งเตือนเข้า LINE ส่วนตัวของ Admin (แชทบอทปุยใจ)

โครงงาน: **การตรวจจับจุดเสี่ยงภาวะวิกฤตจากบริบทข้อความสนทนาภาษาไทยด้วยโมเดล WangchanBERTa สำหรับแชทบอทปุยใจบนแพลตฟอร์ม LINE**

---

## โครงสร้างไฟล์ในโปรเจกต์
```
puijai_crisis_alert_bot/
├── .env.example             # ไฟล์ตัวอย่างสำหรับกรอก Key ต้นทาง (LINE OA) และปลายทาง (Admin User ID)
├── requirements.txt         # รายการไลบรารีที่ใช้ติดตั้ง
├── test_demo.py             # สคริปต์รันทดสอบจำลอง 3 ระดับ (ปกติ -> เฝ้าระวัง -> วิกฤต) ทันทีโดยไม่ต้องต่อเน็ต
├── README.md                # คู่มือการติดตั้ง ตั้งค่า Webhook และวิธีเปลี่ยนเป็นโมเดลจริง
└── app/
    ├── __init__.py
    ├── config.py            # โหลดค่าตัวแปร Key ต้นทาง/ปลายทาง และขนาด Sliding Window
    ├── context_window.py    # จัดการตัดคำภาษาไทย (PyThaiNLP) และ Sliding Window (จำนวนคำ + รอบสนทนา)
    ├── model_service.py     # Mock WangchanBERTa (3 ระดับ: ปกติ / เฝ้าระวัง / วิกฤต) พร้อมช่องเสียบโมเดลจริง
    ├── flex_templates.py    # สร้างการ์ดข้อความ Flex Message แยกสีส้ม (เฝ้าระวัง) และสีแดง (วิกฤต)
    ├── line_notifier.py     # ส่ง Reply หาผู้ใช้ และส่ง Push Flex Message หา Admin ผ่าน 1 LINE OA
    └── main.py              # FastAPI Server (/webhook/line และ /api/simulate)
```

---

## ขั้นตอนการใช้งานแบบจับมือทำ

### 1. ติดตั้งไลบรารี
```bash
pip install -r requirements.txt
```

### 2. ตั้งค่า Key ต้นทางและปลายทาง
คัดลอกไฟล์ `.env.example` ให้เป็นชื่อ `.env` แล้วใส่ค่าดังนี้:
1. **`LINE_CHANNEL_ACCESS_TOKEN`** (ต้นทาง): นำมาจากหน้า **LINE Developers Console** > เลือก Channel ของแชทบอทปุยใจ > แท็บ **Messaging API** > กด Issue ที่ Channel access token (long-lived)
2. **`LINE_CHANNEL_SECRET`** (ต้นทาง): นำมาจากแท็บ **Basic settings** > หัวข้อ Channel secret
3. **`ADMIN_LINE_USER_IDS`** (ปลายทาง): รหัส LINE ส่วนตัวของ Admin (ขึ้นต้นด้วยตัว `U...` ความยาว 33 ตัวอักษร **ไม่ใช่ LINE ID ที่ตั้งชื่อเอง**)
   - **วิธีดูรหัส Admin ง่ายที่สุด:** ให้ Admin แอดเป็นเพื่อนกับ LINE OA ปุยใจ แล้วหลังจากผูก Webhook เสร็จ ให้ Admin ทักแชทบอทพิมพ์คำว่า `/myid` บอทจะตอบกลับรหัส `U...` ให้คัดลอกมาวางในไฟล์ `.env` ทันที! (หากมี Admin หลายคน ให้คั่นด้วยลูกน้ำ `,`)

### 3. รันเซิร์ฟเวอร์ FastAPI
```bash
uvicorn app.main:app --reload --port 8000
```
- ทดสอบผ่านหน้าเว็บจำลองทันทีได้ที่: `http://127.0.0.1:8000/docs` (กดเรียก `POST /api/simulate`)
- หรือรันสคริปต์จำลองในเครื่อง: `python test_demo.py`

### 4. ผูก Webhook เข้ากับ LINE OA ปุยใจ
1. นำลิงก์ HTTPS ของเซิร์ฟเวอร์ที่คุณเชื่อมต่อไว้ ไปกรอกใน **LINE Developers Console** > แท็บ **Messaging API** > ช่อง **Webhook URL**:
   ```
   https://<YOUR_DOMAIN>/webhook/line
   ```
2. เปิดสวิตช์ **Use webhook** และปิด **Auto-reply messages** ในตั้งค่า LINE OA เพื่อไม่ให้ข้อความอัตโนมัติตีกัน

### 5. วิธีเปลี่ยนจาก Mock Model เป็นโมเดล WangchanBERTa จริงในอนาคต
เปิดไฟล์ `app/model_service.py` แล้วนำ comment ใน `__init__` ออกเพื่อโหลดโมเดลที่ Fine-tune เสร็จแล้วด้วย `AutoTokenizer` และ `AutoModelForSequenceClassification` จาก HuggingFace Transformers โดยตัวแปร `combined_context` จาก `SlidingWindowManager` ถูกเตรียมข้อความที่ผ่านการควบคุมจำนวนคำและรอบสนทนาส่งเข้า `predict()` ไว้ให้พร้อมแล้ว
