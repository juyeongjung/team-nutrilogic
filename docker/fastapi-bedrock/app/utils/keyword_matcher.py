# fastapi-bedrock/app/utils/keyword_matcher.py

"""
Helper to extract symptom and ingredient keywords from a user message using Claude.

This module defines a function that leverages Claude to parse a free-form
user message and return a list of symptom names and ingredient names
mentioned in the input. It constructs a prompt providing Claude with
the full list of known symptoms (with descriptions) and nutrient names,
then expects a strict JSON response.
"""

import json
import re
from typing import Dict, List
from app.services.claude import invoke_claude


def extract_symptoms_and_ingredients(
    message: str, symptoms: List[Dict], nutrients: List[Dict]
) -> Dict[str, List[str]]:
    """
    Use Claude to identify which symptoms and ingredient names appear in a message.

    Parameters
    ----------
    message: str
        The user's message to analyze.
    symptoms: List[Dict]
        A list of symptom records (each containing at least a ``name`` and
        optional ``description``) to provide context.
    nutrients: List[Dict]
        A list of health functional ingredient records (each containing a ``name`` key) 
        including vitamins, minerals, herbs, probiotics, fermented materials, etc.

    Returns
    -------
    Dict[str, List[str]]
        A dictionary with two keys: ``"symptoms"`` and ``"ingredients"``, each
        mapping to a list of names detected in the message. If Claude
        returns invalid JSON, both lists will be empty.
    """
    # 증상 목록을 더 구조화된 형태로 준비
    symptom_list = "\n".join(
        [f"- {s['name']}: {s.get('description', '증상 설명 없음')}" for s in symptoms]
    )
    
    # 영양 성분 목록을 더 읽기 쉬운 형태로 구성 (건강기능식품 원료 포함)
    ingredient_list = ", ".join(n["name"] for n in nutrients)

    # Enhanced prompt with better Korean enforcement
    prompt = f"""You are a professional Korean supplement consultant from Nutrilogic. Analyze the user's message and extract health symptoms and supplement ingredients.

## User Message (in Korean):
"{message}"

## Reference Data:
**Available Symptoms**: 
{symptom_list}

**Available Ingredients**: 
{ingredient_list}

## Extraction Rules:
1. **Symptoms**: Include only symptoms explicitly mentioned by the user. For slang terms like "쫄" (scared/anxious), consider if it could be health-related (anxiety, stress)
2. **Ingredients**: Include ingredients that are:
   - Explicitly mentioned by the user, OR
   - Directly beneficial for the mentioned symptoms
3. **Non-health messages**: If the message is general conversation (greetings, weather, etc.), return empty arrays
4. **Accuracy**: Use exact names from reference lists when possible, but you may include relevant items not in the lists
5. **Language constraint**: ALL extracted terms must be in Korean only. Never include English terms.
6. **Slang handling**: If user uses slang that could be health-related, interpret appropriately

## Critical Instructions for Korean Response:
- Extract and return Korean terms ONLY
- If you find English ingredient names, translate them to Korean
- All symptom and ingredient names in your response must be in Korean
- Do not mix languages in your response
- NEVER use English words in the JSON response

## Output Format:
Return ONLY this JSON structure with Korean terms. NO other text before or after:
{{
  "symptoms": [...],
  "ingredients": [...]
}}"""

    try:
        # 강력한 JSON 강제를 위해 system prompt 스타일 사용
        response_text = invoke_claude(prompt, temperature=0.1).strip()
        
        print(f"[DEBUG] Claude raw response: {response_text}")
        
        # 강제로 JSON 부분만 추출
        response_text = _extract_json_aggressively(response_text)
        
        result = json.loads(response_text)
        validated_result = _validate_and_normalize_response(result)
        
        # Additional Korean validation
        validated_result = _ensure_korean_only(validated_result)
        
        print(f"[DEBUG] Final result: {validated_result}")
        return validated_result
        
    except json.JSONDecodeError as e:
        print(f"[Claude extraction error] JSON parsing failed: {e}")
        print(f"Claude raw response: {response_text}")
        
        # JSON 파싱 실패 시 텍스트에서 직접 추출 시도
        fallback_result = _fallback_extraction(response_text, symptoms, nutrients)
        return fallback_result
        
    except Exception as e:
        print(f"[Claude extraction error] Unexpected error: {e}")
        return {"symptoms": [], "ingredients": []}


def _extract_json_aggressively(response_text: str) -> str:
    """Claude 응답에서 강제로 JSON 추출"""
    import re
    
    # 1. 중괄호로 시작하는 JSON 찾기
    json_match = re.search(r'\{[^{}]*"symptoms"[^{}]*"ingredients"[^{}]*\}', response_text)
    if json_match:
        return json_match.group()
    
    # 2. 더 관대한 JSON 패턴 찾기
    json_match = re.search(r'\{.*?"symptoms".*?"ingredients".*?\}', response_text, re.DOTALL)
    if json_match:
        return json_match.group()
    
    # 3. 최후의 수단: 직접 구성
    print(f"[WARNING] No JSON found in response: {response_text}")
    return '{"symptoms": [], "ingredients": []}'


def _validate_and_normalize_response(result: Dict) -> Dict[str, List[str]]:
    """응답 구조 검증 및 정규화"""
    validated = {"symptoms": [], "ingredients": []}
    
    # symptoms 키 확인 및 정규화
    if "symptoms" in result and isinstance(result["symptoms"], list):
        validated["symptoms"] = [str(symptom).strip() for symptom in result["symptoms"] 
                               if symptom and str(symptom).strip()]
    
    # ingredients 키 확인 및 정규화  
    if "ingredients" in result and isinstance(result["ingredients"], list):
        validated["ingredients"] = [str(ingredient).strip() for ingredient in result["ingredients"]
                                  if ingredient and str(ingredient).strip()]
    
    return validated


def _ensure_korean_only(result: Dict[str, List[str]]) -> Dict[str, List[str]]:
    """영어 단어 제거 및 한국어 전용 보장"""
    import re
    
    def filter_korean_terms(terms: List[str]) -> List[str]:
        korean_terms = []
        for term in terms:
            # 영어 단어가 포함된 항목 제거
            if re.search(r'[a-zA-Z]+', term):
                print(f"[WARNING] Removing English term: {term}")
                continue
            # 한글이 포함된 항목만 유지
            if re.search(r'[가-힣]', term):
                korean_terms.append(term)
        return korean_terms
    
    return {
        "symptoms": filter_korean_terms(result["symptoms"]),
        "ingredients": filter_korean_terms(result["ingredients"])
    }


def _fallback_extraction(response_text: str, symptoms: List[Dict], nutrients: List[Dict]) -> Dict[str, List[str]]:
    """JSON 파싱 실패 시 보수적인 키워드 매칭"""
    print("[Fallback extraction] Using conservative keyword matching")
    
    result = {"symptoms": [], "ingredients": []}
    response_lower = response_text.lower()
    
    # 증상 키워드 매칭 - 정확한 매칭만
    for symptom in symptoms:
        symptom_name = symptom['name'].lower()
        # 정확한 이름이나 핵심 키워드만 매칭
        if (symptom_name in response_lower or 
            (len(symptom_name) > 3 and any(word in response_lower for word in symptom_name.split() if len(word) > 2))):
            result["symptoms"].append(symptom['name'])
    
    # 성분은 Claude가 추출하지 못한 경우에만 매우 보수적으로 매칭
    for nutrient in nutrients:
        nutrient_name = nutrient['name'].lower()
        if nutrient_name in response_lower:
            result["ingredients"].append(nutrient['name'])
    
    # 중복 제거
    result["symptoms"] = list(set(result["symptoms"]))
    result["ingredients"] = list(set(result["ingredients"]))
    
    # 한국어만 유지
    result = _ensure_korean_only(result)
    
    print(f"[Fallback] Extracted: {result}")
    return result


def _contains_korean(text: str) -> bool:
    """텍스트에 한글이 포함되어 있는지 확인"""
    import re
    return bool(re.search(r'[가-힣]', text))


def _is_english_only(text: str) -> bool:
    """영어만으로 구성된 텍스트인지 확인"""
    import re
    return bool(re.match(r'^[a-zA-Z\s]+$', text))