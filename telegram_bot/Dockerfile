FROM python:3.12-slim

WORKDIR /app

RUN addgroup --system bot && adduser --system --ingroup bot bot

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . ./telegram_bot

USER bot

CMD ["python", "-m", "telegram_bot.bot"]
