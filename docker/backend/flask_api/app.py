from flask import Flask, request, jsonify
from flask_cors import CORS
from datetime import datetime
import pymysql
import uuid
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

# Health check endpoint for Argo CD
@app.route('/health')
def health_check():    
    return jsonify({        
                    'status': 'healthy',        
                    'service': 'backend',        
                    'timestamp': datetime.now().isoformat()    
                    }), 200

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

# 기능 5. Oauth 정보 받아오기 (Provider별 분리 처리)
@app.route('/api/users', methods=['POST'])
def save_user():
    data = request.get_json()

    email = data.get('email')
    username = data.get('username', '') or data.get('name', '')
    provider = data.get('provider', '')
    birthdate = data.get('birthdate')
    birthyear = data.get('birthyear')
    gender = data.get('gender')
    age = data.get('age')  # 기본적으로 프론트에서 보내는 값

    print(f"[USER API] 요청 데이터: {data}")

    # birthdate 형식 보정: "MM-DD" → "YYYY-MM-DD"
    if birthdate and len(birthdate) == 5 and birthdate.count('-') == 1:
        try:
            month, day = birthdate.split('-')
            year = birthyear if birthyear and str(birthyear).isdigit() else str(datetime.now().year)
            birthdate = f"{year}-{month.zfill(2)}-{day.zfill(2)}"
        except Exception as e:
            print(f"[WARN] birthdate 변환 실패: {e}")
            birthdate = None

    # 출생연도 기반 나이 자동 계산 (age가 없거나 문자열인 경우)
    if not age and birthyear and str(birthyear).isdigit():
        try:
            birthyear_int = int(birthyear)
            current_year = datetime.now().year
            age = current_year - birthyear_int
        except:
            age = None

    if not email:
        return jsonify({'error': 'email은 필수입니다.'}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 수정: 이메일 + Provider 조합으로 확인 (Provider별 분리)
            cursor.execute("SELECT user_id FROM users WHERE email = %s AND provider = %s", (email, provider))
            existing_user = cursor.fetchone()

            if existing_user:
                # 기존 사용자 → UPDATE (같은 Provider)
                sql_update = """
                    UPDATE users
                    SET
                        username = COALESCE(%s, username),
                        birthdate = COALESCE(%s, birthdate),
                        birthyear = COALESCE(%s, birthyear),
                        age = COALESCE(%s, age),
                        gender = COALESCE(%s, gender)
                    WHERE email = %s AND provider = %s
                """
                cursor.execute(sql_update, (username, birthdate, birthyear, age, gender, email, provider))
                conn.commit()
                print(f"[USER API] 기존 사용자 업데이트 완료: {email} ({provider})")
                return jsonify({'message': '사용자 업데이트 완료', 'user_id': existing_user['user_id']})
            else:
                # 신규 사용자 → INSERT (새로운 Provider)
                user_id = str(uuid.uuid4())
                sql_insert = """
                    INSERT INTO users (user_id, username, email, password_hash, provider, birthdate, birthyear, age, gender)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                cursor.execute(sql_insert, (user_id, username, email, None, provider, birthdate, birthyear, age, gender))
                conn.commit()
                print(f"[USER API] 새 사용자 등록 완료: {email} ({provider})")
                return jsonify({'message': '신규 사용자 등록 완료', 'user_id': user_id})
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] 사용자 저장 실패: {e}")
        return jsonify({'error': 'DB 저장 실패'}), 500
    finally:
        conn.close()


# 기능 5-2. 사용자 정보 업데이트 (PUT) - Provider별 분리 처리
@app.route('/api/users', methods=['PUT'])
def update_user():
    data = request.get_json()
    
    email = data.get('email')
    provider = data.get('provider')  # Provider 정보 추가
    birthyear = data.get('birthyear')
    birthdate = data.get('birthdate')
    age = data.get('age')
    gender = data.get('gender')

    if not email or not provider:
        return jsonify({'error': 'email과 provider는 필수입니다.'}), 400

    print(f"[USER UPDATE API] 요청 데이터: {data}")

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 수정: 이메일 + Provider 조합으로 사용자 찾기
            cursor.execute("SELECT user_id FROM users WHERE email = %s AND provider = %s", (email, provider))
            existing_user = cursor.fetchone()

            if not existing_user:
                return jsonify({'error': '존재하지 않는 사용자'}), 404

            # 사용자 정보 업데이트
            sql_update = """
                UPDATE users
                SET
                    birthyear = COALESCE(%s, birthyear),
                    birthdate = COALESCE(%s, birthdate),
                    age = COALESCE(%s, age),
                    gender = COALESCE(%s, gender)
                WHERE email = %s AND provider = %s
            """
            cursor.execute(sql_update, (birthyear, birthdate, age, gender, email, provider))
            conn.commit()
            
            print(f"[USER UPDATE API] 사용자 정보 업데이트 완료: {email} ({provider})")
            return jsonify({'message': '사용자 정보 업데이트 완료'})
            
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] 사용자 정보 업데이트 실패: {e}")
        return jsonify({'error': 'DB 업데이트 실패'}), 500
    finally:
        conn.close()


# 기능 5-3. 이메일 + Provider로 사용자 조회 (GET)
@app.route('/api/users/<email>/<provider>', methods=['GET'])
def get_user_by_email_provider(email, provider):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT user_id, username, email, provider, birthdate, birthyear, age, gender, created_at
                FROM users 
                WHERE email = %s AND provider = %s
            """, (email, provider))
            user = cursor.fetchone()
            
            if user:
                return jsonify(user)
            else:
                return jsonify({'error': '사용자를 찾을 수 없습니다'}), 404
    except Exception as e:
        print(f"[ERROR] 사용자 조회 실패: {e}")
        return jsonify({'error': 'DB 조회 실패'}), 500
    finally:
        conn.close()


# 기능 6-1. 즐겨찾기 추가 API (Provider별 분리 처리)
@app.route('/api/favorites', methods=['POST'])
def add_favorite():
    data = request.json
    email = data.get('email')
    provider = data.get('provider')  # Provider 정보 추가
    product_id = data.get('product_id')

    if not email or not product_id or not provider:
        return jsonify({'error': '이메일, Provider 또는 제품 ID 누락'}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 수정: 이메일 + Provider 조합으로 사용자 찾기
            cursor.execute("SELECT user_id FROM users WHERE email = %s AND provider = %s", (email, provider))
            user = cursor.fetchone()

            if not user:
                return jsonify({'error': '존재하지 않는 사용자'}), 404

            user_id = user['user_id']

            # 중복 확인
            cursor.execute("""
                SELECT 1 FROM user_favorites
                WHERE user_id = %s AND product_id = %s
            """, (user_id, product_id))
            if cursor.fetchone():
                return jsonify({'message': '이미 즐겨찾기 되어 있음'})

            # 즐겨찾기 추가
            cursor.execute("""
                INSERT INTO user_favorites (user_id, product_id, created_at)
                VALUES (%s, %s, NOW())
            """, (user_id, product_id))
        conn.commit()
        return jsonify({'message': '즐겨찾기 추가 완료'})
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


# 6-2. 즐겨찾기 목록 조회 (Provider별 분리 처리)
@app.route('/api/favorites', methods=['GET'])
def get_favorites():
    email = request.args.get('email')
    provider = request.args.get('provider')  # Provider 정보 추가
    
    if not email or not provider:
        return jsonify({'error': 'email, provider 필수'}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 수정: 이메일 + Provider 조합으로 사용자 찾기
            cursor.execute("SELECT user_id FROM users WHERE email = %s AND provider = %s", (email, provider))
            user = cursor.fetchone()
            if not user:
                return jsonify([])

            user_id = user['user_id']

            cursor.execute("""
                SELECT p.product_id, p.name AS product_name, p.brand, p.image_url,
                       n.name AS nutrient_name, uf.created_at
                FROM user_favorites uf
                JOIN products p ON uf.product_id = p.product_id
                LEFT JOIN nutrients n ON p.nutrient_id = n.nutrient_id
                WHERE uf.user_id = %s
                ORDER BY uf.created_at DESC
            """, (user_id,))
            return jsonify(cursor.fetchall())
    finally:
        conn.close()


# 6-3. 즐겨찾기 삭제 (Provider별 분리 처리)
@app.route('/api/favorites', methods=['DELETE'])
def delete_favorite():
    data = request.get_json()
    email = data.get('email')
    provider = data.get('provider')  # Provider 정보 추가
    product_id = data.get('product_id')

    if not email or not product_id or not provider:
        return jsonify({'error': 'email, provider, product_id 필수'}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 수정: 이메일 + Provider 조합으로 사용자 찾기
            cursor.execute("SELECT user_id FROM users WHERE email = %s AND provider = %s", (email, provider))
            user = cursor.fetchone()
            if not user:
                return jsonify({'error': '존재하지 않는 사용자'}), 404

            user_id = user['user_id']

            # 즐겨찾기 삭제
            cursor.execute("""
                DELETE FROM user_favorites
                WHERE user_id = %s AND product_id = %s
            """, (user_id, product_id))
        conn.commit()
        return jsonify({'message': '즐겨찾기 삭제됨'})
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


# 기능 7. 랭킹 시스템 API (제품명 기준 합산)
@app.route('/api/rankings', methods=['GET'])
def get_rankings():
    category = request.args.get('category', 'overall')  # overall, demographic, nutrient
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            if category == 'overall':
                # 전체 랭킹 (제품명 기준 합산)
                sql = """
                    SELECT 
                        MIN(p.product_id) AS product_id,
                        p.name AS product_name,
                        MIN(p.brand) AS brand,
                        MIN(p.image_url) AS image_url,
                        MIN(n.name) AS nutrient_name,
                        uf_count.favorite_count AS favorite_count
                    FROM products p
                    LEFT JOIN nutrients n ON p.nutrient_id = n.nutrient_id
                    LEFT JOIN (
                        SELECT p2.name, COUNT(uf.user_id) AS favorite_count
                        FROM user_favorites uf
                        JOIN products p2 ON uf.product_id = p2.product_id
                        GROUP BY p2.name
                    ) uf_count ON p.name = uf_count.name
                    WHERE uf_count.name IS NOT NULL
                    GROUP BY p.name, uf_count.favorite_count
                    HAVING uf_count.favorite_count > 0
                    ORDER BY uf_count.favorite_count DESC, p.name ASC
                    LIMIT 5
                """
                cursor.execute(sql)
                
            elif category == 'demographic':
                # 성별/연령대별 랭킹 (제품명 기준 합산)
                gender = request.args.get('gender', '')  # M, F, 또는 빈값(전체)
                age_group = request.args.get('age_group', '')  # 10대, 20대, 30대, 40대, 50대, 60대+
                
                # 연령대 조건 생성
                age_condition = ""
                if age_group == '10대':
                    age_condition = "AND u.age BETWEEN 10 AND 19"
                elif age_group == '20대':
                    age_condition = "AND u.age BETWEEN 20 AND 29"
                elif age_group == '30대':
                    age_condition = "AND u.age BETWEEN 30 AND 39"
                elif age_group == '40대':
                    age_condition = "AND u.age BETWEEN 40 AND 49"
                elif age_group == '50대':
                    age_condition = "AND u.age BETWEEN 50 AND 59"
                elif age_group == '60대+':
                    age_condition = "AND u.age >= 60"
                
                # 성별 조건 생성
                gender_condition = ""
                if gender in ['M', 'F']:
                    gender_condition = f"AND u.gender = '{gender}'"
                
                sql = f"""
                    SELECT 
                        MIN(p.product_id) AS product_id,
                        p.name AS product_name,
                        MIN(p.brand) AS brand,
                        MIN(p.image_url) AS image_url,
                        MIN(n.name) AS nutrient_name,
                        uf_count.favorite_count AS favorite_count
                    FROM products p
                    LEFT JOIN nutrients n ON p.nutrient_id = n.nutrient_id
                    LEFT JOIN (
                        SELECT p2.name, COUNT(uf.user_id) AS favorite_count
                        FROM user_favorites uf
                        JOIN products p2 ON uf.product_id = p2.product_id
                        JOIN users u ON uf.user_id = u.user_id
                        WHERE 1=1 {gender_condition} {age_condition}
                        GROUP BY p2.name
                    ) uf_count ON p.name = uf_count.name
                    WHERE uf_count.name IS NOT NULL
                    GROUP BY p.name, uf_count.favorite_count
                    HAVING uf_count.favorite_count > 0
                    ORDER BY uf_count.favorite_count DESC, p.name ASC
                    LIMIT 5
                """
                cursor.execute(sql)
                
            elif category == 'nutrient':
                # 영양성분별 랭킹
                nutrient_name = request.args.get('nutrient', '')  # 특정 영양성분명
                
                if nutrient_name:
                    # 특정 영양성분의 제품 랭킹 (제품명 기준 합산)
                    sql = """
                        SELECT 
                            MIN(p.product_id) AS product_id,
                            p.name AS product_name,
                            MIN(p.brand) AS brand,
                            MIN(p.image_url) AS image_url,
                            MIN(n.name) AS nutrient_name,
                            uf_count.favorite_count AS favorite_count
                        FROM products p
                        LEFT JOIN nutrients n ON p.nutrient_id = n.nutrient_id
                        LEFT JOIN (
                            SELECT p2.name, COUNT(uf.user_id) AS favorite_count
                            FROM user_favorites uf
                            JOIN products p2 ON uf.product_id = p2.product_id
                            GROUP BY p2.name
                        ) uf_count ON p.name = uf_count.name
                        WHERE n.name LIKE %s AND uf_count.name IS NOT NULL
                        GROUP BY p.name, uf_count.favorite_count
                        HAVING uf_count.favorite_count > 0
                        ORDER BY uf_count.favorite_count DESC, p.name ASC
                        LIMIT 5
                    """
                    cursor.execute(sql, (f'%{nutrient_name}%',))
                else:
                    # 모든 영양성분별 랭킹 (영양성분명으로 그룹화)
                    sql = """
                        SELECT 
                            MIN(n.nutrient_id) AS nutrient_id,
                            n.name AS nutrient_name,
                            SUM(uf_count.favorite_count) AS total_favorites,
                            COUNT(DISTINCT p.name) AS product_count
                        FROM nutrients n
                        LEFT JOIN products p ON n.nutrient_id = p.nutrient_id
                        LEFT JOIN (
                            SELECT p2.name, COUNT(uf.user_id) AS favorite_count
                            FROM user_favorites uf
                            JOIN products p2 ON uf.product_id = p2.product_id
                            GROUP BY p2.name
                        ) uf_count ON p.name = uf_count.name
                        WHERE uf_count.name IS NOT NULL
                        GROUP BY n.name
                        HAVING SUM(uf_count.favorite_count) > 0
                        ORDER BY SUM(uf_count.favorite_count) DESC, n.name ASC
                        LIMIT 5
                    """
                    cursor.execute(sql)
            
            results = cursor.fetchall()
            return jsonify(results)
            
    except Exception as e:
        print(f"[ERROR] 랭킹 조회 실패: {e}")
        return jsonify({'error': '랭킹 조회 실패'}), 500
    finally:
        conn.close()


# 기능 7-2. 랭킹 카테고리별 옵션 조회
@app.route('/api/rankings/options', methods=['GET'])
def get_ranking_options():
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 성별 옵션
            cursor.execute("SELECT DISTINCT gender FROM users WHERE gender IS NOT NULL")
            genders = [row['gender'] for row in cursor.fetchall()]
            
            # 영양성분 옵션
            cursor.execute("SELECT nutrient_id, name FROM nutrients ORDER BY name")
            nutrients = cursor.fetchall()
            
            return jsonify({
                'genders': genders,
                'age_groups': ['10대', '20대', '30대', '40대', '50대', '60대+'],
                'nutrients': nutrients
            })
    except Exception as e:
        print(f"[ERROR] 랭킹 옵션 조회 실패: {e}")
        return jsonify({'error': '옵션 조회 실패'}), 500
    finally:
        conn.close()


if __name__ == '__main__':
    app.run(host="0.0.0.0", port=8000, debug=True, use_reloader=False)