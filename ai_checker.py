"""
AI-based checker for open-ended EGE answers (tasks 17-25).
Uses Google Gemini API (free tier, no credit card needed).

Get your free API key at: https://aistudio.google.com/app/apikey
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
    """
    Evaluate student's open answer using Google Gemini.
    Returns {"score": int, "feedback": str}
    """
    if not api_key:
        return {
            "score": 0,
            "feedback": (
                "⚠️ *ИИ-проверка недоступна* (не задан GEMINI_API_KEY).\n\n"
                f"📋 *Эталонный ответ:*\n{ideal_answer}\n\n"
                f"📊 *Критерии оценивания:*\n{criteria}"
            )
        }

    prompt = f"""Ты — опытный эксперт ЕГЭ по обществознанию.
Проверь ответ ученика на задание из части 2 ЕГЭ. Оцени строго по критериям.
Отвечай ТОЛЬКО в формате JSON без каких-либо других слов и без markdown-блоков:
{{"score": <число от 0 до {max_score}>, "comment": "<подробный комментарий на русском>"}}

ЗАДАНИЕ:
{question}

ЭТАЛОННЫЙ ОТВЕТ:
{ideal_answer}

КРИТЕРИИ ОЦЕНИВАНИЯ (максимум {max_score} балл(а/ов)):
{criteria}

ОТВЕТ УЧЕНИКА:
{user_answer}

Укажи в комментарии конкретно, что засчитано и что нет. Только JSON:"""

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={api_key}"
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 800
        }
    }

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, json=payload)

        data = response.json()

        # Extract text from Gemini response
        raw = data["candidates"][0]["content"]["parts"][0]["text"].strip()

        # Remove markdown code fences if present
        raw = re.sub(r"```(?:json)?", "", raw).strip("` \n")

        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group())
            score = max(0, min(int(parsed.get("score", 0)), max_score))
            comment = parsed.get("comment", "")
        else:
            score = 0
            comment = raw

        emoji = "✅" if score == max_score else ("⚠️" if score > 0 else "❌")

        feedback = (
            f"{emoji} *Оценка ИИ-эксперта:* {score}/{max_score} балл(а/ов)\n\n"
            f"💬 *Комментарий:*\n{comment}\n\n"
            f"📋 *Эталонный ответ:*\n_{ideal_answer}_"
        )
        return {"score": score, "feedback": feedback}

    except Exception as e:
        return {
            "score": 0,
            "feedback": (
                f"⚠️ *Ошибка проверки ИИ:* {str(e)}\n\n"
                f"📋 *Эталонный ответ:*\n{ideal_answer}\n\n"
                f"📊 *Критерии:*\n{criteria}"
            )
        }
