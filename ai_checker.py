"""
AI-based checker for open-ended EGE answers (tasks 17-25).
Uses Groq API (free, no credit card, works in Russia).
Get your free API key at: https://console.groq.com
"""

import re
import json
import httpx


async def check_open_answer(
    question: str,
    user_answer: str,
    ideal_answer: str,
    criteria: str,
    max_score: int,
    api_key: str
) -> dict:
    if not api_key:
        return _fallback(ideal_answer, criteria, max_score, "Не задан GROQ_API_KEY")

    prompt = f"""Ты — опытный эксперт ЕГЭ по обществознанию.
Проверь ответ ученика на задание из части 2 ЕГЭ. Оцени строго по критериям.
Отвечай ТОЛЬКО валидным JSON без markdown, без пояснений, без лишних слов:
{{"score": <число от 0 до {max_score}>, "comment": "<подробный комментарий на русском>"}}

ЗАДАНИЕ:
{question}

ЭТАЛОННЫЙ ОТВЕТ:
{ideal_answer}

КРИТЕРИИ (максимум {max_score} баллов):
{criteria}

ОТВЕТ УЧЕНИКА:
{user_answer}"""

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 600,
                }
            )

        data = resp.json()
        raw = data["choices"][0]["message"]["content"].strip()
        raw = re.sub(r"```(?:json)?", "", raw).strip("` \n")

        match = re.search(r'\{.*\}', raw, re.DOTALL)
        if not match:
            return _fallback(ideal_answer, criteria, max_score, "Не удалось разобрать ответ ИИ")

        parsed = json.loads(match.group())
        score = max(0, min(int(parsed.get("score", 0)), max_score))
        comment = parsed.get("comment", "")

        emoji = "✅" if score == max_score else ("⚠️" if score > 0 else "❌")
        return {
            "score": score,
            "feedback": (
                f"{emoji} *Оценка ИИ-эксперта:* {score}/{max_score} балл(а/ов)\n\n"
                f"💬 *Комментарий:*\n{comment}\n\n"
                f"📋 *Эталонный ответ:*\n_{ideal_answer}_"
            )
        }

    except Exception as e:
        return _fallback(ideal_answer, criteria, max_score, str(e))


def _fallback(ideal_answer, criteria, max_score, reason=""):
    return {
        "score": 0,
        "feedback": (
            f"⚠️ *ИИ-проверка недоступна.* Сравни ответ с эталонным самостоятельно.\n\n"
            f"📋 *Эталонный ответ:*\n{ideal_answer}\n\n"
            f"📊 *Критерии:*\n{criteria}\n\n"
            f"📝 *Поставь себе балл от 0 до {max_score} самостоятельно.*"
        )
    }
