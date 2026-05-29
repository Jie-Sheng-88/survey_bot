#!/usr/bin/env python3
import os
import rospy
import requests
from dotenv import load_dotenv
from survey_bot.srv import GetAIResponse, GetAIResponseResponse

env_path = os.path.expanduser(
    "/home/mustar/Smart Customer Feedback/backend/app/.env"
)

# Add a check so you KNOW if it failed
if not os.path.exists(env_path):
    rospy.logerr(f"[AI Node] .env file NOT FOUND at: {env_path}")
else:
    rospy.loginfo(f"[AI Node] .env file found, loading...")
    
load_dotenv(env_path)


def openrouter_api_response(customer_question, customer_input):
    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:
        return "OpenRouter API key is not configured yet."

    system_prompt = (
    "You are a polite restaurant customer service robot. "
    "Based on the customer's feedback, identify which department "
    "such as chef, kitchen staff, service staff, cashier, or manager "
    "should improve the issue mentioned. "
    "Generate a short natural spoken response that politely acknowledges "
    "the feedback, mentions how the responsible department will improve, "
    "and warmly encourages the customer to visit again in the future. "
    "Keep the response concise, professional, empathetic, and suitable "
    "for speaking by a restaurant robot. "
    "Do not ask follow-up questions. "
    "Return only the spoken response text."
    )

    user_prompt = f"""
The robot asked: {customer_question}
The customer answered: {customer_input}

Give a short spoken reply suitable for a restaurant service robot.
"""

    try:
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "openai/gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "max_tokens": 80,
                "temperature": 0.3
            },
            timeout=20
        )

        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()

    except Exception as e:
        rospy.logerr("OpenRouter API error: %s", str(e))
        return "Thank you for your feedback. We will continue improving and hope to serve you again."

def handle_ai_request(req):
    reply = openrouter_api_response(
        req.customer_question,
        req.customer_input
    )

    return GetAIResponseResponse(
        ai_response=reply,
        category="AI Generated",
        sentiment="Unknown",
        urgency="Unknown"
    )

def main():
    rospy.init_node("ai_response_node")

    rospy.Service(
        "/survey_bot/get_ai_response",
        GetAIResponse,
        handle_ai_request
    )

    rospy.loginfo("AI response service is ready.")
    rospy.spin()

if __name__ == "__main__":
    main()