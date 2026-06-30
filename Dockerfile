FROM python:3.11-slim

WORKDIR /app

# pip 24 (bazaviy image'dagi) pandas/asyncpg wheel'larini topa olmaydi —
# yangilab olamiz, shunda manbadan build qilish (gcc/g++) shart bo'lmaydi.
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
