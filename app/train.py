import pandas as pandas
from datasets import Dataset
from transformers import (
    AutoTokenizer, 
    AutoModelForSequenceClassification, 
    TrainingArguments, 
    Trainer
)

# 1. โหลด Tokenizer และโมเดลพื้นฐาน (สมมติแบ่งเป็น 2 กลุ่ม: 0 = ปกติ, 1 = เสี่ยงภาวะวิกฤต)
MODEL_NAME = "airesearch/wangchanberta-base-att-spm-uncased"
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME, num_labels=2)

# 2. โหลดและเตรียมข้อมูล (Tokenization)
df = pandas.read_csv("data/dataset.csv") # คอลัมน์: 'text', 'label'
dataset = Dataset.from_pandas(df)

def tokenize_function(examples):
    return tokenizer(examples["text"], padding="max_length", truncation=True, max_length=128)

tokenized_datasets = dataset.map(tokenize_function, batched=True)

# 3. ตั้งค่าการเทรนและบันทึกโมเดล
training_args = TrainingArguments(
    output_dir="./results",
    num_train_epochs=3,
    per_device_train_batch_size=16,
    learning_rate=2e-5,
)

trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=tokenized_datasets,
)

trainer.train()
model.save_pretrained("./model_saved")
tokenizer.save_pretrained("./model_saved")

