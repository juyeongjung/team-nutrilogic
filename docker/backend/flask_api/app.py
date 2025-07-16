from flask import Flask, request, jsonify
from flask_cors import CORS
import pymysql
import logging
import sys

logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

app = Flask(__name__)
CORS(app)  # 프론트에서 요청 허용

def get_db_connection():
    return pymysql.connect(
        host='192.168.0.4',
        user='nutrilogic',
        password='nutrilogic123',
        database='nutrilogic',
        cursorclass=pymysql.cursors.DictCursor
    )

# 기능 1. search
@app.route('/api/products')
def search_products():
    query = request.args.get('query', '').strip()
    if not query:
        return jsonify([])

    conn = get_db_connection()
    with conn.cursor() as cursor:
        sql = """
            SELECT
                p.product_id,
                p.name AS product_name,
                p.brand,
                p.image_url,
                p.product_url,
                p.nutri_fact,
                p.product_take,
                p.product_warning,
                n.name AS nutrient_name
            FROM products p
            JOIN nutrients n ON p.nutrient_id = n.nutrient_id
            WHERE p.name LIKE %s OR n.name LIKE %s
        """
        search_term = f'%{query}%'
        cursor.execute(sql, (search_term, search_term))
        results = cursor.fetchall()
    conn.close()
    return jsonify(results)

@app.route('/api/symptoms')
def get_symptoms():
    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute("SELECT symptom_id, name FROM symptoms")
        symptoms = cursor.fetchall()
    conn.close()
    return jsonify(symptoms)

# 기능 2. category
@app.route('/api/symptoms/<int:symptom_id>/products')
def get_products_by_symptom(symptom_id):
    # DB 연결
    conn = get_db_connection()
    with conn.cursor() as cursor:
        # 2-1. 증상에 해당하는 영양성분(nutrients), 효능(benefit), 관련 제품 정보(product) 조회
        sql = """
            SELECT
                n.nutrient_id,
                n.name AS nutrient_name,
                ni.benefit,
                p.product_id,
                p.name AS product_name,
                p.brand,
                p.image_url,
                p.product_url
            FROM nutrients n
            LEFT JOIN nutri_info ni ON n.nutrient_id = ni.nutrient_id
            LEFT JOIN products p ON p.nutrient_id = n.nutrient_id
            WHERE n.symptoms_id = %s
        """
        cursor.execute(sql, (symptom_id,))
        rows = cursor.fetchall()  # nutrient + product + benefit 정보가 포함된 다중 행

        # 2-2. 위에서 얻은 nutrient_id 목록으로, 해당 영양성분 관련 추천정보(recommendations) 모두 조회
        nutrient_ids = list(set([row["nutrient_id"] for row in rows]))  # 중복 제거
        recommendations_map = {}

        if nutrient_ids:
            # 동적 SQL IN 절 구성
            format_strings = ','.join(['%s'] * len(nutrient_ids))
            rec_sql = f"""
                SELECT
                    nutrient_id,
                    pmid,
                    title,
                    abstract,
                    journal,
                    pub_date,
                    reason,
                    trust_score
                FROM recommendations
                WHERE nutrient_id IN ({format_strings})
                ORDER BY trust_score DESC
            """
            cursor.execute(rec_sql, nutrient_ids)
            rec_rows = cursor.fetchall()

            # nutrient_id 별로 추천정보를 리스트로 저장
            for rec in rec_rows:
                nid = rec["nutrient_id"]
                if nid not in recommendations_map:
                    recommendations_map[nid] = []
                recommendations_map[nid].append({
                    #"pmid": rec["pmid"],
                    #"title": rec["title"],
                    #"abstract": rec["abstract"],
                    #"journal": rec["journal"],
                    #"pub_date": str(rec["pub_date"]),
                    "reason": rec["reason"],
                    "trust_score": rec["trust_score"]
                })

    conn.close()

    # 2-3. 결과 구조화 단계 (nutrient_id를 기준으로 계층적 JSON 구조로 정리)
    # 이유: 프론트에서 "영양성분 → 제품 목록 + 추천 목록" 구조로 보기 편하게 하기 위해
    result = {}
    for row in rows:
        nid = row["nutrient_id"]
        # nutrient_id별로 처음 등장 시 초기화
        if nid not in result:
            result[nid] = {
                "nutrient_id": nid,
                "nutrient_name": row["nutrient_name"],
                "benefit": row["benefit"],
                "products": [],
                "recommendations": recommendations_map.get(nid, [])  # 없으면 빈 리스트
            }
        # 제품 정보가 있다면 products 리스트에 추가
        if row["product_id"]:
            result[nid]["products"].append({
                "product_id": row["product_id"],
                "product_name": row["product_name"],
                "brand": row["brand"],
                "image_url": row["image_url"],
                #"product_url": row["product_url"]
            })

    # 값만 꺼내서 리스트로 반환
    return jsonify(list(result.values()))


# 기능 3. chat bot
@app.route('/api/recommend', methods=['POST'])
def recommend():
    data = request.json
    symptom_text = data.get('text', '')

    conn = get_db_connection()
    with conn.cursor() as cursor:
        # 모든 증상 가져오기
        cursor.execute("SELECT symptom_id, name FROM symptoms")
        symptom_rows = cursor.fetchall()

        # 증상 이름이 자연어 텍스트에 포함되어 있으면 매칭
        matched_symptoms = []
        for s in symptom_rows:
            if s['name'] in symptom_text:
                matched_symptoms.append(s)

        if not matched_symptoms:
            return jsonify({"matched_symptoms": [], "products": []})

        symptom_ids = [s['symptom_id'] for s in matched_symptoms]
        format_strings = ','.join(['%s'] * len(symptom_ids))

        sql = f"""
            SELECT DISTINCT
                p.product_id,
                p.name AS product_name,
                p.brand AS manufacturer,
                p.image_url,
                p.product_url,
                p.nutri_fact,
                p.product_take,
                p.product_warning,
                n.name AS nutrient_name
            FROM nutrients n
            JOIN products p ON p.nutrient_id = n.nutrient_id
            WHERE n.symptoms_id IN ({format_strings})
            ORDER BY p.created_at DESC
            LIMIT 5
        """
        cursor.execute(sql, symptom_ids)
        products = cursor.fetchall()

    conn.close()
    return jsonify({
        "matched_symptoms": [s['name'] for s in matched_symptoms],
        "products": products
    })

# 기능 4. product page
@app.route('/api/products/<product_id>')
def get_product_detail(product_id):
    conn = get_db_connection()
    with conn.cursor() as cursor:
        # 4-1. 제품 정보 가져오기
        sql_product = """
            SELECT
                p.product_id,
                p.name AS product_name,
                p.brand,
                p.image_url,
                p.product_url,
                p.nutri_fact,
                p.product_take,
                p.product_warning,
                n.nutrient_id
            FROM products p
            JOIN nutrients n ON p.nutrient_id = n.nutrient_id
            WHERE p.product_id = %s
        """
        cursor.execute(sql_product, (product_id,))
        product = cursor.fetchone()

        if not product:
            conn.close()
            return jsonify({"error": "Product not found"}), 404

        nutrient_id = product['nutrient_id']

        # 4-2. 해당 제품의 영양성분 관련 warnings, interactions 가져오기
        sql_nutri_info = """
            SELECT warnings, interactions
            FROM nutri_info
            WHERE nutrient_id = %s
        """
        cursor.execute(sql_nutri_info, (nutrient_id,))
        nutri_info = cursor.fetchone()

    conn.close()

    # 4-3. JSON 구조로 결합 후 반환
    return jsonify({
        "product_id": product["product_id"],
        "product_name": product["product_name"],
        "brand": product["brand"],
        "image_url": product["image_url"],
        "product_url": product["product_url"],
        "nutri_fact": product["nutri_fact"],
        "product_take": product["product_take"],
        "product_warning": product["product_warning"],
        "nutrient_id": nutrient_id,
        "warnings": nutri_info["warnings"] if nutri_info else None,
        "interactions": nutri_info["interactions"] if nutri_info else None
    })

# 기능 5. Oauth 정보 받아오기
@app.route('/api/users', methods=['POST'])
def save_user():
    data = request.json
    name = data.get('name')
    email = data.get('email')
    provider = data.get('provider')  # 'google', 'kakao', 'naver' 등

    if not (name and email and provider):
        return jsonify({'error': 'Missing required fields'}), 400

    conn = get_db_connection()
    with conn.cursor() as cursor:
        sql = """
            INSERT INTO users (name, email, provider)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE name=%s
        """
        cursor.execute(sql, (name, email, provider, name))
        conn.commit()
    conn.close()
    return jsonify({'message': 'User saved'})


if __name__ == '__main__':
    app.run(host="0.0.0.0", port=8000, debug=True, use_reloader=False)
