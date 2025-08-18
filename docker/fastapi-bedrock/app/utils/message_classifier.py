# fastapi-bedrock/app/utils/keyword_matcher.py

"""
AI-based intent classification for health consultation versus general conversation.

This module provides helper functions to determine whether a user's message is
seeking health‑related advice (``health_consultation``) or is simply casual
chat (``general_conversation``).  It leverages the Claude language model to
interpret the overall context of the message rather than relying on simple
keyword matching.  A secondary helper generates friendly small‑talk replies
for general conversation messages.
"""

import re
import json
from app.services.claude import invoke_claude


def classify_message_intent(message: str) -> str:
    """
    Classify a user message as either ``health_consultation`` or
    ``general_conversation`` using Claude.

    The classification prompt instructs the model to consider the overall
    meaning of the message.  Examples are provided to bias the model
    appropriately.  The function returns one of the two supported intent
    strings.  In the event of an error or unclear response, it defaults
    conservatively to ``general_conversation``.

    Parameters
    ----------
    message: str
        The user's raw input message.

    Returns
    -------
    str
        One of ``"health_consultation"`` or ``"general_conversation"``.
    """
    prompt = f"""Classify this Korean message as either health consultation or general conversation.

Message: "{message}"

Classification Rules:
- **health_consultation**: Any message about physical symptoms, health concerns, supplement questions, wellness issues, or requests for health advice
- **general_conversation**: Greetings, weather, casual chat, non-health questions

Examples:
- "속이 아파요" (I have stomach pain) → health_consultation
- "오늘 컨디션이 이상해요" (My condition is strange today) → health_consultation
- "잠을 잘 못자고 있어요" (I can't sleep well) → health_consultation
- "비타민 뭐가 좋아요?" (What vitamins are good?) → health_consultation
- "안녕하세요" (Hello) → general_conversation
- "오늘 날씨 어때요?" (How's the weather today?) → general_conversation
- "회사는 어디에 있나요?" (Where is your company located?) → general_conversation

Important: Respond with ONLY one word: "health_consultation" or "general_conversation" """
    
    try:
        # Ask Claude to classify the intent.  A low temperature biases
        # toward deterministic output.  ``max_tokens`` is kept small
        # because the expected response is a single word.
        response = invoke_claude(prompt, temperature=0.1, max_tokens=50)
        if not response:
            # If Claude returns an empty response, default to general
            return "general_conversation"
        normalized = response.strip().lower()
        # Normalise and interpret the response.  Use substring checks to
        # guard against extraneous whitespace or quotes.
        if "health_consultation" in normalized:
            return "health_consultation"
        if "general_conversation" in normalized:
            return "general_conversation"
        # Unexpected output; warn and fall back
        print(f"[Warning] Unclear classification response: {response}")
        return "general_conversation"
    except Exception as e:
        # On error, log and fall back to general conversation
        print(f"[Error] Classification failed: {e}")
        return "general_conversation"


def handle_general_conversation(message: str) -> str:
    """
    Generate a friendly reply to a general conversation message.

    This helper instructs Claude to act as a customer service representative
    for Nutrilogic.  Replies are kept concise and professional while
    welcoming the user to ask for health or supplement consultations.  The
    response is always returned in Korean.  If Claude cannot be reached,
    a fixed fallback reply is returned.

    Parameters
    ----------
    message: str
        The user's input message deemed to be general conversation.

    Returns
    -------
    str
        A polite, conversational reply.
    """
    prompt = f"""You are a friendly customer service representative from Nutrilogic, a health supplement company.

User message (in Korean): "{message}"

Instructions:
1. Respond naturally and helpfully to their message
2. Keep your response concise and friendly
3. If appropriate, gently mention that you're also available for health and supplement consultations
4. Critical: Respond ONLY in Korean - no English or other languages allowed
5. Use natural, conversational Korean tone

Your response should be in Korean only."""
    
    try:
        response = invoke_claude(prompt, temperature=0.3, max_tokens=1000)
        if not response:
            return (
                "안녕하세요! 무엇을 도와드릴까요? 건강이나 영양제 관련 상담이 필요하시면 언제든 말씀해 주세요."
            )
        
        # Validate Korean response
        if response and _contains_korean(response):
            return response.strip()
        else:
            # Fallback to default Korean response if no Korean detected
            return "안녕하세요! 무엇을 도와드릴까요? 건강이나 영양제 관련 상담이 필요하시면 언제든 말씀해 주세요."
            
    except Exception as e:
        # Log error and provide a sensible default.
        print(f"[Error] General conversation failed: {e}")
        return (
            "안녕하세요! 무엇을 도와드릴까요? 건강이나 영양제 관련 상담이 필요하시면 언제든 말씀해 주세요."
        )


def handle_message_routing(message: str) -> dict[str, str]:
    """
    Determine routing based on message intent.

    This function wraps ``classify_message_intent`` and returns a simple
    routing structure indicating how the calling code should handle the
    message.  When the intent is ``health_consultation``, the caller
    should proceed with symptom extraction and product recommendation.
    Otherwise, the caller should treat the message as general chat.

    Parameters
    ----------
    message: str
        The user's input message to classify.

    Returns
    -------
    dict[str, str]
        A dictionary containing ``intent`` and ``route`` keys.  ``route`` will
        be either ``"symptom_extraction"`` for health consultations or
        ``"general_chat"`` for casual conversation.
    """
    intent = classify_message_intent(message)
    if intent == "health_consultation":
        return {"intent": "health_consultation", "route": "symptom_extraction"}
    else:
        return {"intent": "general_conversation", "route": "general_chat"}


def _contains_korean(text: str) -> bool:
    """텍스트에 한글이 포함되어 있는지 확인"""
    import re
    return bool(re.search(r'[가-힣]', text))