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
    if not api_key:
        return _no_key_response(ideal_answer, criteria)

    prompt = f"""Ты — опытный эксперт ЕГЭ по обществознанию.
Проверь ответ ученика на задание из части 2 ЕГЭ. Оцени строго по критериям.
Отвечай ТОЛЬКО в формате JSON без markdown и лишних слов:
{{"score": <число от 0 до {max_score}>, "comment": "<комментарий на русском>"}}

ЗАДАНИЕ:
{question}

ЭТАЛОННЫЙ ОТВЕТ:
{ideal_answer}

КРИТЕРИИ (максимум {max_score} баллов):
{criteria}

ОТВЕТ УЧЕНИКА:
{user_answer}

Только JSON:"""

    # Try Gemini first, fall back to showing ideal answer
    for model in ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-pro"]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={api_key}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 600}
        }
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(url, json=payload)
            data = resp.json()

            # Debug: log full response if unexpected
            if "candidates" not in data:
                error_msg = data.get("error", {}).get("message", str(data))
                continue  # try next model

            raw = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            raw = re.sub(r"```(?:json)?", "", raw).strip("` \n")

            match = re.search(r'\{.*\}', raw, re.DOTALL)
            if not match:
                continue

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
        except Exception:
            continue

    # All models failed — show ideal answer without AI score
    return _no_ai_response(ideal_answer, criteria, max_score)


def _no_key_response(ideal_answer, criteria):
    return {
        "score": 0,
        "feedback": (
            "⚠️ *ИИ-проверка недоступна* (не задан GEMINI_API_KEY).\n\n"
            f"📋 *Эталонный ответ:*\n{ideal_answer}\n\n"
            f"📊 *Критерии:*\n{criteria}"
        )
    }


def _no_ai_response(ideal_answer, criteria, max_score):
    return {
        "score": 0,
        "feedback": (
            "⚠️ *ИИ-проверка временно недоступна.* Сравни свой ответ с эталонным самостоятельно.\n\n"
            f"📋 *Эталонный ответ:*\n{ideal_answer}\n\n"
            f"📊 *Критерии оценивания:*\n{criteria}\n\n"
            f"📝 *Поставь себе балл от 0 до {max_score} самостоятельно.*"
        )
    }
