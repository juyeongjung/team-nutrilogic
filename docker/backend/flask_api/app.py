from flask import Flask, request, jsonify, redirect, session
from flask_cors import CORS
from datetime import datetime
import pymysql
import uuid
import logging
import sys
import os
import requests
import json
from dotenv import load_dotenv
from flask_session import Session

# =============================================================================
# 환경 설정
# =============================================================================

# 환경변수 로드 (.env 파일에서 설정값 읽기), DB 정보 변경 완료
load_dotenv()

# 로깅 설정 (서버 로그 출력 형식)
logging.basicConfig(
    stream=sys.stdout, # 로그 메시지를 어디로 출력할지 지정, 터미널/콘솔로 출력
    level=logging.INFO, # 로그 레벨 설정, INFO 레벨 이상의 메시지만 출력
    format="%(asctime)s - %(levelname)s - %(message)s" # 로그 메시지 형식 지정
)

# Flask 앱 초기화
app = Flask(__name__)
CORS(app)  # 프론트엔드에서 요청 허용 (Cross-Origin Resource Sharing)

# =============================================================================
# 세션 및 보안 설정
# =============================================================================

# 세션 설정 (사용자 로그인 상태 관리)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key')
app.config['SESSION_TYPE'] = 'filesystem'
Session(app)

# =============================================================================
# OAuth 설정 (소셜 로그인)
# =============================================================================

# 각 소셜 로그인 서비스의 클라이언트 ID와 시크릿
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID')
GOOGLE_CLIENT_SECRET = os.getenv('GOOGLE_CLIENT_SECRET')
KAKAO_CLIENT_ID = os.getenv('KAKAO_CLIENT_ID')
KAKAO_CLIENT_SECRET = os.getenv('KAKAO_CLIENT_SECRET')
NAVER_CLIENT_ID = os.getenv('NAVER_CLIENT_ID')
NAVER_CLIENT_SECRET = os.getenv('NAVER_CLIENT_SECRET')

# =============================================================================
# 데이터베이스 연결 함수
# =============================================================================

def get_db_connection():
    """
    MySQL 데이터베이스 연결을 반환하는 함수
    
    Returns:
        pymysql.Connection: MySQL 데이터베이스 연결 객체
    """
    return pymysql.connect(
        host=os.getenv('DB_HOST'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        database=os.getenv('DB_NAME'),
        port=int(os.getenv('DB_PORT')),
        cursorclass=pymysql.cursors.DictCursor  # 결과를 딕셔너리 형태로 반환
    )

# =============================================================================
# 헬스 체크 엔드포인트 (Argo CD용)
# =============================================================================

@app.route('/health')
def health_check():    
    """
    서버 상태 확인 엔드포인트
    Argo CD에서 서비스 상태를 모니터링하기 위해 사용
    
    Returns:
        JSON: 서버 상태 정보
    """
    return jsonify({        
                    'status': 'healthy',        
                    'service': 'backend',        
                    'timestamp': datetime.now().isoformat()    
                    }), 200

# 기능 1: 제품 검색 API
@app.route('/api/products')
def search_products():
    query = request.args.get('query', '').strip()
    if not query:
        return jsonify([])

    conn = get_db_connection()
    with conn.cursor() as cursor:
        # 제품명과 영양성분명으로 검색하는 SQL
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


# 기능 3. chat bot  ==> fast api로 구현되어있음 (분리)
# @app.route('/api/recommend', methods=['POST'])
# def recommend():
#     data = request.json
#     symptom_text = data.get('text', '')

#     conn = get_db_connection()
#     with conn.cursor() as cursor:
#         # 모든 증상 가져오기
#         cursor.execute("SELECT symptom_id, name FROM symptoms")
#         symptom_rows = cursor.fetchall()

#         # 증상 이름이 자연어 텍스트에 포함되어 있으면 매칭
#         matched_symptoms = []
#         for s in symptom_rows:
#             if s['name'] in symptom_text:
#                 matched_symptoms.append(s)

#         if not matched_symptoms:
#             return jsonify({"matched_symptoms": [], "products": []})

#         symptom_ids = [s['symptom_id'] for s in matched_symptoms]
#         format_strings = ','.join(['%s'] * len(symptom_ids))

#         sql = f"""
#             SELECT DISTINCT
#                 p.product_id,
#                 p.name AS product_name,
#                 p.brand AS manufacturer,
#                 p.image_url,
#                 p.product_url,
#                 p.nutri_fact,
#                 p.product_take,
#                 p.product_warning,
#                 n.name AS nutrient_name
#             FROM nutrients n
#             JOIN products p ON p.nutrient_id = n.nutrient_id
#             WHERE n.symptoms_id IN ({format_strings})
#             ORDER BY p.created_at DESC
#             LIMIT 5
#         """
#         cursor.execute(sql, symptom_ids)
#         products = cursor.fetchall()

#     conn.close()
#     return jsonify({
#         "matched_symptoms": [s['name'] for s in matched_symptoms],
#         "products": products
#     })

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

        # 4-2. 해당 제품의 영양성분 관련 warnings, interactions, benefit 가져오기
        sql_nutri_info = """
            SELECT warnings, interactions, benefit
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
        "interactions": nutri_info["interactions"] if nutri_info else None,
        "benefit": nutri_info["benefit"] if nutri_info else None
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


# =============================================================================
# OAuth URL 생성 함수들 (소셜 로그인)
# =============================================================================

def get_google_auth_url():
    """
    Google OAuth 인증 URL을 생성하는 함수
    
    Returns:
        str: Google OAuth 인증 URL
    """
    redirect_uri = 'https://www.nutrilogic.shop/api/auth/google/callback'
    scope = 'email profile'  # 이메일과 프로필 정보 권한 요청
    return f"https://accounts.google.com/o/oauth2/v2/auth?client_id={GOOGLE_CLIENT_ID}&redirect_uri={redirect_uri}&response_type=code&scope={scope}"

def get_kakao_auth_url():
    """
    Kakao OAuth 인증 URL을 생성하는 함수
    
    Returns:
        str: Kakao OAuth 인증 URL
    """
    redirect_uri = 'https://www.nutrilogic.shop/api/auth/kakao/callback'
    scope = 'profile_nickname,account_email'  # 닉네임과 이메일 권한 요청
    return f"https://kauth.kakao.com/oauth/authorize?client_id={KAKAO_CLIENT_ID}&redirect_uri={redirect_uri}&response_type=code&scope={scope}"

def get_naver_auth_url():
    """
    Naver OAuth 인증 URL을 생성하는 함수
    
    Returns:
        str: Naver OAuth 인증 URL
    """
    redirect_uri = 'https://www.nutrilogic.shop/api/auth/naver/callback'
    return f"https://nid.naver.com/oauth2.0/authorize?client_id={NAVER_CLIENT_ID}&redirect_uri={redirect_uri}&response_type=code"

# =============================================================================
# OAuth 로그인 엔드포인트들 (프론트엔드에서 호출)
# =============================================================================

@app.route('/api/auth/google/login')
def google_login():
    auth_url = get_google_auth_url()
    return jsonify({'auth_url': auth_url})

@app.route('/api/auth/kakao/login')
def kakao_login():
    auth_url = get_kakao_auth_url()
    return jsonify({'auth_url': auth_url})

@app.route('/api/auth/naver/login')
def naver_login():
    auth_url = get_naver_auth_url()
    return jsonify({'auth_url': auth_url})


# =============================================================================
# OAuth 콜백 공통 처리 함수
# =============================================================================

def process_oauth_callback(provider, token_url, token_data, user_info_url, user_info_processor):
    """
    OAuth 콜백을 공통적으로 처리하는 함수
    모든 소셜 로그인(Google, Kakao, Naver)에서 공통으로 사용
    
    Args:
        provider (str): 소셜 로그인 제공자 ('google', 'kakao', 'naver')
        token_url (str): 토큰 교환을 위한 URL
        token_data (dict): 토큰 교환에 필요한 데이터
        user_info_url (str): 사용자 정보를 가져올 URL
        user_info_processor (function): 사용자 정보를 처리하는 함수
        
    Returns:
        redirect: 성공 시 프론트엔드로 리다이렉트, 실패 시 오류 JSON
    """
    code = request.args.get('code')
    if not code:
        return jsonify({'error': 'Authorization code not found'}), 400
    
    try:
        # 1단계: 인증 코드를 액세스 토큰으로 교환
        response = requests.post(token_url, data=token_data)
        token_info = response.json()
        
        if 'access_token' not in token_info:
            print(f"[{provider.upper()} OAUTH] 토큰 교환 실패: {token_info}")
            return jsonify({'error': 'Failed to get access token'}), 400
        
        # 2단계: 액세스 토큰으로 사용자 정보 가져오기
        headers = {'Authorization': f"Bearer {token_info['access_token']}"}
        user_response = requests.get(user_info_url, headers=headers)
        user_info = user_response.json()
        
        # 디버깅을 위한 로그 추가
        print(f"[{provider.upper()} OAUTH] 사용자 정보 응답: {user_info}")
        
        # 3단계: 사용자 정보 가공 (provider별 처리)
        email, username = user_info_processor(user_info)
        
        # 이메일과 사용자명이 제대로 추출되었는지 확인
        if not email:
            print(f"[{provider.upper()} OAUTH] 이메일 추출 실패: {user_info}")
            return jsonify({'error': 'Failed to extract email from user info'}), 400
        
        if not username:
            print(f"[{provider.upper()} OAUTH] 사용자명 추출 실패, 기본값 사용: {user_info}")
            username = f"{provider.title()} 사용자"
        
        print(f"[{provider.upper()} OAUTH] 추출된 정보 - 이메일: {email}, 사용자명: {username}")
        
        # 4단계: DB에 사용자 정보 저장
        conn = get_db_connection()
        try:
            with conn.cursor() as cursor:
                # 기존 사용자 확인
                cursor.execute("SELECT * FROM users WHERE email = %s AND provider = %s", (email, provider))
                existing_user = cursor.fetchone()
                
                if existing_user:
                    # 기존 사용자: username만 업데이트 (기존 정보 보존)
                    sql_update = """
                        UPDATE users
                        SET username = COALESCE(%s, username)
                        WHERE email = %s AND provider = %s
                    """
                    cursor.execute(sql_update, (username, email, provider))
                    conn.commit()
                    print(f"[{provider.upper()} OAUTH] 기존 사용자 업데이트 완료: {email}")
                    
                    # 기존 사용자 정보로 NULL 값 체크 (추가 정보 입력 필요 여부)
                    missing_info = []
                    if not existing_user.get('birthyear'): missing_info.append('출생연도')
                    if not existing_user.get('birthdate'): missing_info.append('생일')
                    if not existing_user.get('gender'): missing_info.append('성별')
                    if not existing_user.get('age'): missing_info.append('연령')
                    
                else:
                    # 새 사용자 등록 (NULL 값으로 저장)
                    user_id = str(uuid.uuid4())
                    sql_insert = """
                        INSERT INTO users (user_id, username, email, password_hash, provider)
                        VALUES (%s, %s, %s, %s, %s)
                    """
                    cursor.execute(sql_insert, (user_id, username, email, None, provider))
                    conn.commit()
                    print(f"[{provider.upper()} OAUTH] 새 사용자 등록 완료: {email}")
                    
                    # 새 사용자는 모든 추가 정보가 NULL
                    missing_info = ['출생연도', '생일', '성별', '연령']
                
        except Exception as e:
            conn.rollback()
            print(f"[ERROR] {provider.title()} OAuth DB 저장 실패: {e}")
            return jsonify({'error': 'DB 저장 실패'}), 500
        finally:
            conn.close()
        
        # 5단계: 사용자 정보를 URL 파라미터로 전달할 데이터 준비
        user_data = {
            'email': email,
            'name': username,  # name 필드로 통일
            'username': username,
            'provider': provider
        }
        
        # 세션에 사용자 정보 저장
        session['user_info'] = user_info
        session['provider'] = provider
        
        # 6단계: NULL 값 체크 후 적절한 페이지로 리다이렉트 (사용자 정보 포함)
        if missing_info:
            # 추가 정보가 필요한 경우 프로필 완성 페이지로
            print(f"[{provider.upper()} OAUTH] 부족한 정보: {missing_info}, profile_complete.html로 리다이렉트")
            user_data_str = json.dumps(user_data)
            return redirect(f'https://www.nutrilogic.shop/profile_complete.html?userData={requests.utils.quote(user_data_str)}')
        else:
            # 모든 정보가 완료된 경우 메인 페이지로
            print(f"[{provider.upper()} OAUTH] 모든 정보 완료, index.html로 리다이렉트")
            user_data_str = json.dumps(user_data)
            return redirect(f'https://www.nutrilogic.shop/index.html?userData={requests.utils.quote(user_data_str)}')
        
    except Exception as e:
        print(f"[ERROR] {provider.upper()} OAuth 콜백 처리 실패: {e}")
        return jsonify({'error': f'OAuth callback failed: {str(e)}'}), 500

# =============================================================================
# 사용자 정보 처리 함수들 (각 소셜 로그인별)
# =============================================================================

def process_google_user_info(user_info):
    """
    Google 사용자 정보를 처리하는 함수
    Google OAuth API 응답에서 이메일과 사용자명을 추출
    
    Args:
        user_info (dict): Google OAuth API 응답 데이터
        
    Returns:
        tuple: (email, username) - 추출된 이메일과 사용자명
    """
    email = user_info.get('email')
    username = user_info.get('name', '')
    return email, username

def process_kakao_user_info(user_info):
    """
    Kakao 사용자 정보를 처리하는 함수
    Kakao OAuth API 응답에서 이메일과 닉네임을 추출
    Kakao는 다양한 필드에서 정보를 가져올 수 있어 안전한 처리가 필요
    
    Args:
        user_info (dict): Kakao OAuth API 응답 데이터
        
    Returns:
        tuple: (email, username) - 추출된 이메일과 사용자명
    """
    print(f"[KAKAO] 원본 사용자 정보: {user_info}")
    
    # 카카오 계정 정보에서 이메일 추출
    kakao_account = user_info.get('kakao_account', {})
    email = kakao_account.get('email')
    
    # 이메일이 없으면 다른 방법으로 시도
    if not email:
        print(f"[KAKAO] kakao_account.email이 없음, 다른 방법 시도")
        # 카카오 API 응답 구조에 따라 다른 필드 확인
        email = user_info.get('email') or user_info.get('account_email')
    
    # properties에서 닉네임 추출
    properties = user_info.get('properties', {})
    username = properties.get('nickname')
    
    # 닉네임이 없으면 다른 방법으로 시도
    if not username:
        print(f"[KAKAO] properties.nickname이 없음, 다른 방법 시도")
        username = (properties.get('profile_nickname') or 
                   kakao_account.get('profile', {}).get('nickname') or
                   user_info.get('nickname') or
                   user_info.get('name'))
    
    # 여전히 사용자명이 없으면 기본값 사용
    if not username:
        print(f"[KAKAO] 사용자명을 찾을 수 없음, 기본값 사용")
        username = "카카오 사용자"
    
    print(f"[KAKAO] 최종 추출 결과 - 이메일: {email}, 사용자명: {username}")
    return email, username

def process_naver_user_info(user_info):
    """
    Naver 사용자 정보를 처리하는 함수
    Naver OAuth API 응답에서 이메일과 사용자명을 추출
    
    Args:
        user_info (dict): Naver OAuth API 응답 데이터
        
    Returns:
        tuple: (email, username) - 추출된 이메일과 사용자명
    """
    email = user_info.get('response', {}).get('email')
    username = user_info.get('response', {}).get('name', '')
    return email, username

# =============================================================================
# OAuth 콜백 엔드포인트들 (소셜 로그인 서비스에서 호출)
# =============================================================================

@app.route('/api/auth/google/callback')
def google_callback():
    """
    Google OAuth 콜백 처리 엔드포인트
    Google 로그인 완료 후 이 엔드포인트로 리다이렉트됨
    
    Query Parameters:
        code (str): Google에서 발급한 인증 코드
        
    Returns:
        redirect: 성공 시 프론트엔드로 리다이렉트, 실패 시 오류 JSON
    """
    token_url = 'https://oauth2.googleapis.com/token'
    token_data = {
        'client_id': GOOGLE_CLIENT_ID,
        'client_secret': GOOGLE_CLIENT_SECRET,
        'code': request.args.get('code'),
        'grant_type': 'authorization_code',
        'redirect_uri': 'https://www.nutrilogic.shop/api/auth/google/callback'
    }
    user_info_url = 'https://www.googleapis.com/oauth2/v2/userinfo'
    return process_oauth_callback('google', token_url, token_data, user_info_url, process_google_user_info)

@app.route('/api/auth/kakao/callback')
def kakao_callback():
    """
    Kakao OAuth 콜백 처리 엔드포인트
    Kakao 로그인 완료 후 이 엔드포인트로 리다이렉트됨
    
    Query Parameters:
        code (str): Kakao에서 발급한 인증 코드
        
    Returns:
        redirect: 성공 시 프론트엔드로 리다이렉트, 실패 시 오류 JSON
    """
    token_url = 'https://kauth.kakao.com/oauth/token'
    token_data = {
        'grant_type': 'authorization_code',
        'client_id': KAKAO_CLIENT_ID,
        'client_secret': KAKAO_CLIENT_SECRET,
        'code': request.args.get('code'),
        'redirect_uri': 'https://www.nutrilogic.shop/api/auth/kakao/callback'
    }
    user_info_url = 'https://kapi.kakao.com/v2/user/me'
    return process_oauth_callback('kakao', token_url, token_data, user_info_url, process_kakao_user_info)

@app.route('/api/auth/naver/callback')
def naver_callback():
    """
    Naver OAuth 콜백 처리 엔드포인트
    Naver 로그인 완료 후 이 엔드포인트로 리다이렉트됨
    
    Query Parameters:
        code (str): Naver에서 발급한 인증 코드
        
    Returns:
        redirect: 성공 시 프론트엔드로 리다이렉트, 실패 시 오류 JSON
    """
    token_url = 'https://nid.naver.com/oauth2.0/token'
    token_data = {
        'grant_type': 'authorization_code',
        'client_id': NAVER_CLIENT_ID,
        'client_secret': NAVER_CLIENT_SECRET,
        'code': request.args.get('code'),
        'redirect_uri': 'https://www.nutrilogic.shop/api/auth/naver/callback'
    }
    user_info_url = 'https://openapi.naver.com/v1/nid/me'
    return process_oauth_callback('naver', token_url, token_data, user_info_url, process_naver_user_info)

# =============================================================================
# 사용자 정보 조회 엔드포인트
# =============================================================================

# @app.route('/api/auth/me')    ==> 안쓰이는 api
# def get_current_user():
#     """
#     현재 로그인한 사용자 정보 조회 엔드포인트
#     세션에 저장된 사용자 정보를 반환
    
#     Returns:
#         JSON: 현재 로그인한 사용자 정보와 제공자
#     """
#     if 'user_info' not in session:
#         return jsonify({'error': 'Not logged in'}), 401
    
#     return jsonify({
#         'user_info': session['user_info'],
#         'provider': session['provider']
#     })

# =============================================================================
# 앱 실행 (메인 실행 부분)
# =============================================================================

if __name__ == '__main__':
    """
    Flask 앱 실행
    환경변수에서 설정을 읽어와서 서버를 시작
    """
    debug_mode = os.getenv('DEBUG').lower() == 'true'
    host = os.getenv('HOST')
    port = int(os.getenv('PORT'))
    
    print(f"=== Nutri Logic Backend API 시작 ===")
    print(f"Host: {host}")
    print(f"Port: {port}")
    print(f"Debug Mode: {debug_mode}")
    print(f"=====================================")
    
    app.run(host=host, port=port, debug=debug_mode, use_reloader=False)