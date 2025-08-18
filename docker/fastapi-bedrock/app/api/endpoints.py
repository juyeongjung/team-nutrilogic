"""
FastAPI API endpoints implementing the chatbot logic.

This module defines two POST endpoints:

* ``/claude`` – handles a user's initial request by extracting
  keywords, performing database lookups and returning recommended
  nutrient information. Product recommendations are collected but
  withheld until explicitly requested by the user.
* ``/followup`` – processes subsequent messages. It determines
  whether the user is affirming or denying previous suggestions or
  requesting product recommendations and responds accordingly.
"""

import time
import requests
import os

from fastapi import APIRouter
from typing import Dict, Any

from app.models import ChatRequest
from app.services import (
    get_db_connection,
    get_all_symptom_names_and_ids,
    get_all_nutrients,
    get_products_by_symptoms,
    get_nutrient_descriptions_by_names,
    get_products_by_nutrient_names,
    get_chat_context,
    set_chat_context,
    clear_chat_context,
)
from app.utils import extract_symptoms_and_ingredients, detect_intent_by_claude
from app.services.claude import invoke_claude
from dotenv import load_dotenv
load_dotenv()

# result = invoke_claude(prompt, temperature=0.3, max_tokens=200)


router = APIRouter()


@router.post("/claude")
async def chat_with_claude(payload: ChatRequest):
    """Handle an initial chat request from the user.

    This handler performs the following steps:

    1. Load all symptom and nutrient information from the database.
    2. Use Claude to extract which symptom and nutrient names are mentioned in the user's prompt.
    3. Query the database for nutrient descriptions and collect potential product recommendations.
       Products are not shown to the user until explicitly requested on a follow-up message.
    4. If any nutrient descriptions or products are found, return a message listing the
       recommended nutrients and inform the user how to view product recommendations. Otherwise,
       fall back to Claude for a free-form reply.
    """
    prompt = payload.message.strip()
    # Derive a user identifier from the request.  Clients may pass a user_id
    # attribute to maintain separate chat contexts; if none is provided or
    # the attribute is missing, default to a static ID for demonstration purposes.
    user_id = getattr(payload, "user_id", None) or "static-user"

    # Attempt to connect to the database. On failure we will use Claude directly.
    try:
        conn = get_db_connection()
    except Exception:
        # When the database cannot be reached, attempt to obtain a reply from
        # Claude.  Handle any invocation errors gracefully by falling back to
        # a polite default message.
        try:
            reply = invoke_claude(prompt)
        except Exception:
            reply = ""
        # If Claude returns an empty or whitespace response, provide a friendly fallback
        if not reply or not str(reply).strip():
            reply = "네, 무엇을 도와드릴까요? 궁금한 점이나 요청사항이 있다면 구체적으로 말씀해 주세요."
        context_data = {"recommendations": {}, "bot_message": reply}
        set_chat_context(user_id, context_data)
        return {
            "success": True,
            "source": "claude",
            "data": {
                "message": reply,
                "matched_symptoms": [],
                "matched_ingredients": [],
            },
        }

    # Load all known symptoms and nutrient names to provide to the keyword extractor.
    try:
        symptom_rows = get_all_symptom_names_and_ids(conn)
        nutrient_rows = get_all_nutrients(conn)
    except Exception:
        # On any error during DB queries, close the connection and fall back to Claude.
        conn.close()
        try:
            reply = invoke_claude(prompt)
        except Exception:
            reply = ""
        if not reply or not str(reply).strip():
            reply = "네, 무엇을 도와드릴까요? 궁금한 점이나 요청사항이 있다면 구체적으로 말씀해 주세요."
        context_data = {"recommendations": {}, "bot_message": reply}
        set_chat_context(user_id, context_data)
        return {
            "success": True,
            "source": "claude",
            "data": {
                "message": reply,
                "matched_symptoms": [],
                "matched_ingredients": [],
            },
        }

    # Use Claude to identify which symptoms and ingredients appear in the prompt.
    matched = extract_symptoms_and_ingredients(prompt, symptom_rows, nutrient_rows)
    matched_symptoms = matched.get("symptoms", []) or []
    matched_ingredients = matched.get("ingredients", []) or []

    # If no symptoms or ingredients were detected, treat this as a general
    # conversational message rather than a supplement inquiry.  In this case
    # we bypass further database lookups and directly ask Claude to produce
    # a polite, free‑form reply.  We also clear any previous chat context so
    # that subsequent messages are handled fresh.
    if not matched_symptoms and not matched_ingredients:
        # Close the DB connection we opened earlier
        try:
            conn.close()
        except Exception:
            pass
        # Ask Claude for a conversational reply.  Wrap the call in a try/except
        # so that any network or configuration errors result in a graceful
        # fallback.  If Claude cannot be reached or returns an empty string,
        # fall back to a simple polite prompt.
        try:
            reply = invoke_claude(prompt)
        except Exception:
            reply = ""
        if not reply or not str(reply).strip():
            reply = "안녕하세요! 무엇을 도와드릴까요?"
        # Clear any existing context for this user.  This prevents follow‑up
        # routing logic from treating the next message as part of the previous
        # conversation.
        clear_chat_context(user_id)
        # Store a minimal context so the last reply is available if the user
        # responds with a simple confirmation (e.g. "응").  An empty
        # ``recommendations`` ensures follow‑up will fall back to the default
        # behaviour.
        context_data = {"recommendations": {}, "bot_message": reply}
        set_chat_context(user_id, context_data)
        return {
            "success": True,
            "source": "claude",
            "data": {
                "message": reply,
                "matched_symptoms": [],
                "matched_ingredients": [],
            },
        }

    # Normalize common nutrient synonyms to improve database matching.  Users might refer
    # to the same nutrient using different names (e.g. 프로바이오틱스 vs 유산균).  This
    # mapping should be extended whenever new synonyms are added.  Keys are
    # lower‑cased for case‑insensitive matching.
    synonym_map = {
        # Digestive health synonyms
        "프로바이오틱스": "유산균",
        "프리바이오틱스": "유산균",
        "probiotics": "유산균",
        "probiotic": "유산균",
        # Maca synonyms – users may refer to Maca root using English or other variants
        "maca": "마카",
        "maca root": "마카",
        "마카루트": "마카",
        # Vitamin C synonyms – ensure ascorbic acid or spaced forms map correctly
        "vitamin c": "비타민C",
        "ascorbic acid": "비타민C",
        "비타민 c": "비타민C",
    }
    normalized_list: list[str] = []
    for ing in matched_ingredients:
        # Strip whitespace and lowercase for matching
        key = ing.strip().lower()
        canonical = synonym_map.get(key)
        # If the ingredient has a known canonical name, include both the canonical
        # name and the original to improve DB matching.  Otherwise, include the
        # original name only.
        if canonical:
            # Add canonical form first
            normalized_list.append(canonical)
            # Preserve the original form if it differs from the canonical. This
            # allows us to query the DB with both names (e.g. "vitamin c" and
            # "비타민C").
            if canonical != ing:
                normalized_list.append(ing)
        else:
            normalized_list.append(ing)
    # Remove duplicates while preserving order
    seen_norm = set()
    matched_ingredients = [x for x in normalized_list if not (x in seen_norm or seen_norm.add(x))]

    # Heuristic: automatically include probiotics (유산균) for digestive complaints.  If the
    # user's prompt or matched symptoms suggest digestive issues (e.g., gas, bloating,
    # stomach discomfort), and 유산균 is not already present, add it to the
    # ingredient list.  This ensures that common digestive supplements are
    # recommended even when not explicitly named.
    # Keywords indicating digestive discomfort.  Include variations such as
    # "더부룩" (bloating) to trigger probiotic recommendations even if
    # symptoms extraction misses them.
    digestive_keywords = [
        "소화", "소화기능", "소화불량", "가스", "복부", "위", "장", "더부룩", "더부룩함"
    ]
    prompt_lower = prompt.lower()
    has_digestive_word = any(k in prompt_lower for k in digestive_keywords)
    has_digestive_symptom = any(
        ("소화" in s or "장" in s) for s in matched_symptoms
    )
    if (has_digestive_word or has_digestive_symptom) and "유산균" not in matched_ingredients:
        matched_ingredients.append("유산균")

    # Map matched symptom names back to IDs for product lookup by symptoms.
    matched_symptom_ids = [
        row["symptom_id"] for row in symptom_rows if row["name"] in matched_symptoms
    ]

    # Perform database lookups for nutrient descriptions and potential product recommendations.
    try:
        products_by_symptoms = (
            list(get_products_by_symptoms(conn, matched_symptom_ids))
            if matched_symptom_ids
            else []
        )
        nutrient_infos = (
            list(get_nutrient_descriptions_by_names(conn, matched_ingredients))
            if matched_ingredients
            else []
        )

        nutrient_query_names: list[str] = []
        if matched_ingredients:
            import re
            for name in matched_ingredients:
                nutrient_query_names.append(name)
                variant = re.sub(r'([\uAC00-\uD7A3]+)([A-Za-z0-9])', r'\1 \2', name)
                if variant != name:
                    nutrient_query_names.append(variant)
            seen = set()
            nutrient_query_names = [x for x in nutrient_query_names if not (x in seen or seen.add(x))]

        products_by_nutrients = (
            list(get_products_by_nutrient_names(conn, nutrient_query_names))
            if nutrient_query_names
            else []
        )

    except Exception:
        # If any DB error occurs during lookups, close and fall back to Claude.
        conn.close()
        reply = invoke_claude(prompt)
        context_data = {"recommendations": {}, "bot_message": reply}
        set_chat_context(user_id, context_data)
        return {
            "success": True,
            "source": "claude",
            "data": {
                "message": reply,
                "matched_symptoms": matched_symptoms,
                "matched_ingredients": matched_ingredients,
            },
        }
    finally:
        # Ensure the connection is closed to avoid leaks.
        conn.close()

    # Determine whether we have any useful data to return.  We treat the result
    # as having data when we have at least one nutrient description **or**
    # at least one matched ingredient.  If both lists are empty, we fall back
    # to AI-based free-form reply.
    has_data = bool(nutrient_infos) or bool(matched_ingredients)

    if has_data:
        # Build a mapping of ingredient names to their descriptions from DB.
        desc_map: Dict[str, str] = {item["name"]: item.get("description", "") for item in nutrient_infos}
        # Keep track of which ingredients were originally found in the DB
        original_db_names = set(desc_map.keys())

        # For any matched ingredients not found in the DB, call Claude to
        # generate a short description.  If Claude returns nothing, fall back
        # to a simple placeholder.
        fallback_default = "해당 성분에 대한 설명은 준비 중입니다."
        for ing in matched_ingredients:
            if ing not in desc_map:
                try:
                    ai_prompt = (
                        f"해당 영양 성분 '{ing}'이 무엇인지 한 문장으로 간단히 설명해 주세요. "
                        "의학품은 제외하고 일반적인 건강보조 성분으로 가정합니다."
                    )
                    ai_desc = invoke_claude(ai_prompt).strip()
                except Exception:
                    ai_desc = ""
                desc_map[ing] = ai_desc or fallback_default
                nutrient_infos.append({"name": ing, "description": desc_map[ing]})

        # nutrient_infos 생성 부분에서 nutrient_id도 포함
        nutrient_infos = []
        for ing in matched_ingredients:
            nutrient_row = next((row for row in nutrient_rows if row["name"] == ing), None)
            nutrient_id = nutrient_row["nutrient_id"] if nutrient_row else ""
            desc = desc_map.get(ing, "")
            nutrient_infos.append({
                "name": ing,
                "description": desc,
                "nutrient_id": nutrient_id
            })

        # Determine which ingredients lack product data.  We only flag ingredients
        # that were not originally present in the DB (i.e. those whose
        # descriptions were generated via Claude) as missing product data.  For
        # ingredients that are present in the DB but have no associated products,
        # we will instead show a general notice that no product recommendations
        # exist, rather than listing them individually.
        product_nutrient_names = {p["nutrient_name"] for p in (products_by_symptoms + products_by_nutrients)}
        # Ingredients added via Claude (not in original DB) are those not in original_db_names
        unknown_ings = [ing for ing in matched_ingredients if ing not in original_db_names]
        missing_product_ings = [ing for ing in unknown_ings if ing not in product_nutrient_names]

        # Build a conversational message including the detected symptoms and nutrient descriptions.
        if matched_symptoms:
            msg = f"해당 증상은 {', '.join(matched_symptoms)}에 대한 문제로 보입니다. 이러한 영양 성분을 보충하는건 어떨까요?\n"
        else:
            msg = "관련 증상을 파악했습니다. 다음 영양 성분을 고려해보세요:\n"

        lines = [f"{name}: {desc_map[name]}" for name in matched_ingredients]
        msg += "\n".join(lines)

        # We no longer append a missing product notice here.  Missing product
        # information will be displayed later when the user requests the
        # recommendations.  This avoids cluttering the initial nutrient
        # explanation with database status details.

        # Inform the user about product recommendations if any exist.
        if products_by_symptoms or products_by_nutrients:
            msg += "\n위 영양성분과 관련된 영양제 추천이 있습니다.\n추천 영양제를 보여드릴까요?"
        else:
            # No products were found for any ingredient.  If there were no
            # products for DB-derived ingredients, we provide a general notice.
            msg += "\n해당 성분에 대한 영양제 추천 정보는 아직 없습니다."

        # Persist the context for follow-up requests. We store both products lists
        # separately so that follow-up logic can choose which to serve first.
        context_data = {
            "recommendations": {
                "products_by_symptoms": products_by_symptoms,
                "products_by_nutrients": products_by_nutrients,
                "nutrients": nutrient_infos,
            },
            "matched_symptoms": matched_symptoms,
            "matched_ingredients": matched_ingredients,
            "bot_message": msg,
        }
        set_chat_context(user_id, context_data)
        return {
            "success": True,
            "source": "db",
            "data": {
                "message": msg,
                "matched_symptoms": matched_symptoms,
                "matched_ingredients": matched_ingredients,
                "nutrients": nutrient_infos,
            },
        }


    # If we couldn't find any relevant DB data (no symptoms or ingredients),
    # return a polite prompt asking the user to provide more health-related details
    # rather than falling back to the language model.  This avoids confusing
    # answers to casual questions (e.g. "치킨먹고싶어") and keeps the chat
    # focused on nutritional guidance.  We also store this message in the
    # context so follow‑up intent detection works correctly.
    reply = (
        "안녕하세요! Nutrilogic 영양제 추천 AI입니다. 제공해주신 내용으로는 특정 건강 증상을 파악하기 어렵습니다. "
        "증상을 조금 더 구체적으로 말씀해주시면 관련된 영양 성분에 대해 간단한 조언을 드릴 수 있습니다. "
        "단, 이 조언은 의료 전문가의 진단이 아니므로 정확한 상담은 전문 의료인과 상의하시기 바랍니다."
    )
    context_data = {"recommendations": {}, "bot_message": reply}
    set_chat_context(user_id, context_data)
    return {
        "success": True,
        "source": "db",
        "data": {
            "message": reply,
            "matched_symptoms": matched_symptoms,
            "matched_ingredients": matched_ingredients,
        },
    }



@router.post("/followup")
async def handle_followup(request: ChatRequest):
    """Handle a follow-up user message based on stored conversation context.

    On each follow-up, this function will inspect the user's message and
    decide whether the user is requesting product recommendations, confirming or
    denying previous suggestions, or posing a brand new question. The
    appropriate response is then generated.
    """
    # Use the provided user_id to look up the chat context; fall back to a
    # default identifier when none is supplied or the attribute is missing.  This allows
    # clients to continue a conversation by reusing the same user_id in subsequent
    # requests.  ``getattr`` is used to avoid AttributeError when the model lacks a user_id.
    user_id = getattr(request, "user_id", None) or "static-user"
    user_input = request.message.strip()

    context = get_chat_context(user_id)
    # If no context exists, treat the message as a fresh chat.
    if not context:
        # No existing context means this isn't a follow‑up; delegate to the
        # main handler.  Do not clear context here since nothing is stored.
        return await chat_with_claude(request)

    # First detect if the user is explicitly asking for product recommendations.
    lowered = user_input.lower()
    product_keywords = ["영양제", "제품", "추천", "보여", "상품"]
    is_product_request = any(kw in lowered for kw in product_keywords)

    if is_product_request:
        recommendations = context.get("recommendations", {}) or {}
        # Prefer products_by_nutrients over products_by_symptoms if available.
        products = recommendations.get("products_by_nutrients") or recommendations.get(
            "products_by_symptoms"
        ) or recommendations.get("products")

        # If we don't already have products stored, attempt to look them up by nutrient names.
        if not products:
            nutrient_infos = recommendations.get("nutrients", [])
            nutrient_names = [n["name"] for n in nutrient_infos]
            try:
                conn = get_db_connection()
                products = get_products_by_nutrient_names(conn, nutrient_names)
                conn.close()
            except Exception:
                products = []
            if products:
                # Cache the newly fetched products in the conversation context.
                context["recommendations"]["products"] = products
                set_chat_context(user_id, context)
        # If we still have no products, inform the user that data is missing.
        if not products:
            # Identify which ingredients were requested but have no associated products
            recs = context.get("recommendations", {}) or {}
            all_products = recs.get("products_by_symptoms", []) + recs.get(
                "products_by_nutrients", []
            ) + recs.get("products", [])
            product_nutrients = {p["nutrient_name"] for p in all_products}
            missing_ings = [
                ing
                for ing in context.get("matched_ingredients", [])
                if ing not in product_nutrients
            ]
            if missing_ings:
                msg = ", ".join(missing_ings) + " 해당 영양제품은 현재 추천 데이터가 없습니다. 차후 업데이트로 추가하도록 하겠습니다."
            else:
                msg = "해당 영양소에 대한 추천 영양제 데이터가 없습니다. 차후 업데이트로 추가하도록 하겠습니다."
            # Clear the follow‑up context before responding so the next message
            # is treated as a new conversation.
            clear_chat_context(user_id)
            return {
                "success": False,
                "message": msg,
            }
        # Otherwise return the product list grouped by nutrient name.  We also track which
        # matched ingredients lack any associated products, so the client can show a
        # message for those nutrients.
        grouped: Dict[str, list] = {}
        for p in products:
            name = p.get("nutrient_name") or ""
            grouped.setdefault(name, []).append(p)
        matched_ings: list[str] = context.get("matched_ingredients", [])
        missing: list[str] = [ing for ing in matched_ings if ing not in grouped]
        # Clear context after returning product recommendations.  This ensures
        # subsequent messages start fresh and do not re‑enter the follow‑up flow.
        result = {
            "success": True,
            "data": {
                "grouped_products": grouped,
                "missing_nutrients": missing,
            },
        }
        clear_chat_context(user_id)
        return result

    # Otherwise, let Claude determine whether the user is confirming or denying.
    prev_reply = context.get("bot_message", "")
    intent = detect_intent_by_claude(user_input, prev_reply)

    if intent == "confirm":
        """
        When the user confirms they want recommendations, attempt to immediately
        return the cached product list rather than instructing them to send another
        command.  We look for any previously gathered products from symptoms or
        nutrient matches.  If products exist, we group them by nutrient name and
        return them.  If no products have been cached yet, fall back to the
        previous behaviour of echoing the nutrient suggestions.

        This change improves the user experience by delivering the product
        recommendations as soon as the user expresses consent (e.g. "응", "보여줘").
        """
        recommendations = context.get("recommendations", {}) or {}
        nutrient_infos = recommendations.get("nutrients", [])
        # collect any products cached on symptoms or nutrients or manual fetch
        all_products = (
            recommendations.get("products_by_nutrients", [])
            + recommendations.get("products_by_symptoms", [])
            + recommendations.get("products", [])
        )
        if all_products:
            # Group products by nutrient name for easier rendering on the client.
            grouped: Dict[str, list] = {}
            for p in all_products:
                nname = p.get("nutrient_name") or ""
                grouped.setdefault(nname, []).append(p)
            # Determine which matched ingredients lack associated products.
            matched_ings: list[str] = context.get("matched_ingredients", [])
            missing: list[str] = [ing for ing in matched_ings if ing not in grouped]
            result = {
                "success": True,
                "data": {
                    "grouped_products": grouped,
                    "missing_nutrients": missing,
                },
            }
            # Clear context after delivering the products.
            clear_chat_context(user_id)
            return result
        # If no products are cached, return the previous bot reply or, if empty,
        # compose a summary of the recommended nutrient descriptions.  This
        # maintains compatibility with the original behaviour while alerting the
        # user that product data may be missing.
        message_text = prev_reply or ""
        if not message_text and nutrient_infos:
            lines = [f"{item['name']}: {item.get('description', '')}" for item in nutrient_infos]
            message_text = "추천 영양성분 목록입니다:\n" + "\n".join(lines)
            if recommendations.get("products_by_nutrients") or recommendations.get(
                "products_by_symptoms"
            ):
                message_text += "\n위 영양성분과 관련된 영양제 추천이 있습니다. '영양제 추천해줘' 라고 입력하면 추천 목록을 보여드릴게요."
            else:
                message_text += "\n해당 성분에 대한 영양제 추천 정보는 아직 없습니다."
        result = {
            "success": True,
            "data": {
                "message": message_text,
                "nutrients": nutrient_infos,
            },
        }
        # Clear context after responding to the confirmation.
        clear_chat_context(user_id)
        return result

    if intent == "deny":
        # User declines the recommendations; ask for more input.
        # Clear context when the user denies the recommendations.
        clear_chat_context(user_id)
        return {
            "success": False,
            "message": "음.... 그러면 다른 증상이나 관심사를 말씀해주세요!",
        }

    # Any other case is treated as a new question.
    # For any other intent, treat this as a new question.  Clear the
    # existing context before delegating to the main handler.
    clear_chat_context(user_id)
    return await chat_with_claude(ChatRequest(message=user_input))
