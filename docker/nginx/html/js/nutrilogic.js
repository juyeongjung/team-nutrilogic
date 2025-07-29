//nutrilogic.js - 영양제 추천 서비스 메인 JavaScript 파일
// API 기본 URL
const API_BASE_URL = 'http://192.168.0.4:8000/api';

// 전역 변수
let categories = [];           // 증상 카테고리 목록
let currentChatHistory = [];   // 챗봇 대화 기록
let favoriteIds = [];          // 즐겨찾기된 제품 ID 목록 (메모리 관리)

// 페이지 로드 시 초기화
document.addEventListener('DOMContentLoaded', function() {
    loadCategories();
    // 챗봇 요소가 존재할 때만 초기화
    if (document.getElementById('chatbot-messages')) {
        initializeChatbot();
    }
    loadFavoritesFromServer(); // 페이지 로드 시 즐겨찾기 목록 불러오기
});

// 브라우저 뒤로가기/앞으로가기 시에도 즐겨찾기 상태 유지
window.addEventListener('pageshow', function(event) {
  loadFavoritesFromServer();
});

// 탭 전환 함수 (검색, 카테고리 탭 간 전환 - 챗봇은 별도 페이지로 분리됨)
function showTab(tabName) {
    // 모든 탭 비활성화
    document.querySelectorAll('.tab').forEach(tab => {
        tab.classList.remove('active');
    });
    
    // 모든 섹션 숨기기
    document.querySelectorAll('[id^="section-"]').forEach(section => {
        section.style.display = 'none';
    });
    
    // 선택된 탭 활성화
    document.getElementById(`tab-${tabName}`).classList.add('active');
    document.getElementById(`section-${tabName}`).style.display = 'block';

    // 랭킹 섹션 제어 (독립적인 섹션이므로 별도로 제어)
    const rankingsSection = document.getElementById('rankings-section');
    if (rankingsSection) {
        if (tabName === 'search') {
            // 검색 탭일 때만 랭킹 섹션 보이기
            rankingsSection.style.display = 'block';
            
            // 검색 입력창 및 결과 초기화
            const input = document.getElementById('search-input');
            if (input) input.value = '';
            const resultsDiv = document.getElementById('search-results');
            if (resultsDiv) resultsDiv.innerHTML = '';
        } else {
            // 카테고리 탭일 때는 랭킹 섹션 숨기기 (챗봇은 별도 페이지)
            rankingsSection.style.display = 'none';
        }
    }
    
    // 카테고리 탭 클릭 시 첫 번째 카테고리 자동 선택 (이미 선택된 카테고리가 없을 때만)
    if (tabName === 'category') {
        // 이미 선택된 카테고리가 있는지 확인
        const selectedCategory = document.querySelector('.category.selected');
        
        if (!selectedCategory) {
            // 선택된 카테고리가 없을 때만 첫 번째 카테고리 선택
            setTimeout(() => {
                const firstCategory = document.querySelector('.category');
                if (firstCategory && !firstCategory.classList.contains('selected')) {
                    firstCategory.click();
                }
            }, 100);
        }
    }
}

// 제품 검색 함수 (사용자 입력을 받아 API로 제품을 검색하고 결과를 표시)
async function handleSearch() {
    let query = document.getElementById('search-input').value.trim();
    const resultsDiv = document.getElementById('search-results');
    const rankingsSection = document.getElementById('rankings-section');
    
    if (!query) {
        resultsDiv.innerHTML = '';
        // 검색어가 없으면 랭킹 섹션 보이기
        if (rankingsSection) {
            rankingsSection.style.display = 'block';
        }
        return;
    }

    try {
        const response = await fetch(`${API_BASE_URL}/products?query=${encodeURIComponent(query)}`);
        const products = await response.json();
        
        // 중복 제거 (동일한 제품명의 제품 중 첫 번째만 표시)
        const uniqueProducts = products.filter(
            (item, index, self) =>
                index === self.findIndex(t => t.product_name === item.product_name)
        );

        if (products.length === 0) {
            resultsDiv.innerHTML = '<p style="text-align: center; color: #888; padding: 20px;">검색 결과가 없습니다.</p>';
        } else {
            renderProducts('search-results', uniqueProducts);
        }
        
        // 검색 결과가 있으면 랭킹 섹션 숨기기
        if (rankingsSection) {
            rankingsSection.style.display = 'none';
        }
    } catch (error) {
        console.error('검색 오류:', error);
        resultsDiv.innerHTML = '<p style="text-align: center; color: #ff6b6b; padding: 20px;">검색 중 오류가 발생했습니다.</p>';
    }
}



// 영양성분 이름을 정규화하는 함수 (공백 제거 및 소문자 변환)
function normalizeNutrientKey(name) {
    return name.trim().replace(/\s+/g, '').toLowerCase();
}

// 영양성분별 연구결과 팝업 표시 함수 (전역 함수로 노출)
window.showResearchPopup = function(nutrientName) {
    console.log('showResearchPopup 호출됨:', nutrientName);
    console.log('window.RESEARCH_BY_NUTRIENT:', window.RESEARCH_BY_NUTRIENT);
    
    const normalizedKey = normalizeNutrientKey(nutrientName);
    console.log('normalizedKey:', normalizedKey);

    // 모든 키를 확인해보기
    const allKeys = Object.keys(window.RESEARCH_BY_NUTRIENT || {});
    console.log('사용 가능한 키들:', allKeys);
    
    // 정확한 매칭을 위해 여러 방법 시도
    let recs = null;
    
    // 1. 정확한 키 매칭
    recs = window.RESEARCH_BY_NUTRIENT[nutrientName];
    if (recs) {
        console.log('정확한 키로 찾음:', recs);
    } else {
        // 2. 정규화된 키 매칭
        const foundEntry = Object.entries(window.RESEARCH_BY_NUTRIENT || {}).find(([key]) =>
            normalizeNutrientKey(key) === normalizedKey
        );
        if (foundEntry) {
            recs = foundEntry[1];
            console.log('정규화된 키로 찾음:', recs);
        } else {
            // 3. 부분 매칭
            const partialMatch = Object.entries(window.RESEARCH_BY_NUTRIENT || {}).find(([key]) =>
                key.includes(nutrientName) || nutrientName.includes(key)
            );
            if (partialMatch) {
                recs = partialMatch[1];
                console.log('부분 매칭으로 찾음:', recs);
            }
        }
    }
    


    if (!recs || recs.length === 0) {
        alert(`'${nutrientName}'에 대한 논문 정보를 찾을 수 없습니다.\n사용 가능한 키: ${allKeys.join(', ')}`);
        return;
    }

    document.getElementById('fda-popup-title').textContent = `${nutrientName} 연구결과`;

    const contentDiv = document.getElementById('fda-popup-content');
    
    // 데이터 구조 확인 및 안전한 렌더링
    contentDiv.innerHTML = recs.map((rec, idx) => {
        
        // 데이터 구조에 따라 안전하게 접근
        let title = '연구 정보';
        let content = '내용을 불러올 수 없습니다.';
        
        if (typeof rec === 'string') {
            content = rec;
        } else if (typeof rec === 'object' && rec !== null) {
            // reason에서 논문 제목만 추출
            if (rec.reason) {
                const reasonLines = rec.reason.split('\n');
                title = reasonLines[0].replace('논문 제목: ', '') || `연구 ${idx + 1}`;
                content = rec.reason;
            } else {
                title = rec.title || rec.name || `연구 ${idx + 1}`;
                content = rec.content || rec.description || rec.text || JSON.stringify(rec);
            }
        }
        
        return `
            <div class="fda-section">
                <div class="fda-section-title">
                    🔬 ${title}
                </div>
                <div class="fda-section-content">${content}</div>
            </div>
        `;
    }).join('');

    document.getElementById('fda-popup-overlay').style.display = 'flex';
    document.body.style.overflow = 'hidden';
}





// 증상 카테고리(증상 목록) 로드 함수 (실제로는 증상 목록을 불러와서 카테고리로 표시)
async function loadCategories() {
    try {
        const response = await fetch(`${API_BASE_URL}/symptoms`);
        categories = await response.json();

        const categoriesDiv = document.getElementById('category-list');
        if (!categoriesDiv) {
            console.log('category-list 요소가 없습니다. 이 페이지에서는 카테고리 기능을 사용하지 않습니다.');
            return;
        }
        categoriesDiv.innerHTML = '';

        categories.forEach(symptom => {
            const categoryDiv = document.createElement('div');
            categoryDiv.className = 'category';
            categoryDiv.textContent = symptom.name;

            // 클릭 시 색상 토글 + 제품 불러오기
            categoryDiv.onclick = () => {
                // 1. 모든 카테고리에서 'selected' 클래스 제거
                document.querySelectorAll('.category').forEach(el => {
                    el.classList.remove('selected');
                });

                // 2. 현재 클릭한 카테고리에 'selected' 클래스 추가
                categoryDiv.classList.add('selected');

                // 3. 해당 카테고리의 제품 불러오기
                loadCategoryProducts(symptom.symptom_id, symptom.name);
            };

            categoriesDiv.appendChild(categoryDiv);
        });

    } catch (error) {
        console.error('카테고리(증상) 로드 오류:', error);
    }
}



// 카테고리별 제품 로드 함수 (성분별로 나누어서 표시, symptomId와 symptomName 매개변수 사용)
async function loadCategoryProducts(symptomId, symptomName) {
    const resultsDiv = document.getElementById('category-results');

    try {
        const response = await fetch(`${API_BASE_URL}/symptoms/${symptomId}/products`);
        const data = await response.json();

        // 성분별로 제품 + benefit을 그룹화
        const nutrientGroups = {};
        data.forEach(nutrient => {
            if (Array.isArray(nutrient.products) && nutrient.products.length > 0) {
                let nutrientName = nutrient.nutrient_name;
                nutrientGroups[nutrientName] = {
                    products: nutrient.products,
                    benefit: nutrient.benefit
                };
            }
        });
        // recommendations 저장
        window.RESEARCH_BY_NUTRIENT = {};
        console.log('API 응답 데이터:', data);

        data.forEach(nutrient => {
            let name = nutrient.nutrient_name?.trim();  // ← 공백 제거
            console.log(`영양성분: ${name}`);
            console.log('전체 nutrient 객체:', nutrient);
            console.log('recommendations 타입:', typeof nutrient.recommendations);
            console.log('recommendations 내용:', nutrient.recommendations);
            
            if (name && nutrient.recommendations) {
                // recommendations가 배열이 아닌 경우도 처리
                let recommendations = nutrient.recommendations;
                if (!Array.isArray(recommendations)) {
                    if (typeof recommendations === 'string') {
                        recommendations = [{ content: recommendations }];
                    } else if (typeof recommendations === 'object') {
                        recommendations = [recommendations];
                    } else {
                        recommendations = [];
                    }
                }
                
                if (recommendations.length > 0) {
                    window.RESEARCH_BY_NUTRIENT[name] = recommendations;
            
                }
            }
        });
        
                console.log('최종 RESEARCH_BY_NUTRIENT:', window.RESEARCH_BY_NUTRIENT);
        
        await renderCategoryProductsByNutrient('category-results', nutrientGroups, symptomName);

    } catch (error) {
        console.error('카테고리 제품 로드 오류:', error);
        resultsDiv.innerHTML = '<p style="text-align: center; color: #ff6b6b; padding: 20px;">제품 로드 중 오류가 발생했습니다.</p>';
    }
}


// 성분별로 제품을 렌더링하는 함수 (targetId, nutrientGroups, categoryTitle 매개변수 사용)
async function renderCategoryProductsByNutrient(targetId, nutrientGroups, categoryTitle) {
    const target = document.getElementById(targetId);
    if (!nutrientGroups || Object.keys(nutrientGroups).length === 0) {
        target.innerHTML = '<div style="color:#888;text-align:center;padding:24px 0;">해당 카테고리의 제품이 없습니다.</div>';
        return;
    }
    let html = `<div class='section-title'>${categoryTitle} 카테고리</div>`;
    for (const [nutrientName, nutrientData] of Object.entries(nutrientGroups)) {
        const products = nutrientData.products;
        const benefit = nutrientData.benefit;
        // 효능/연구결과 한 줄
        html += `
          <div class="nutrient-section" style="margin-bottom: 12px !important; background: #f8f9fa !important; border-radius: 12px !important; padding: 20px !important;">
            <div class="nutrient-header" style="display: flex !important; justify-content: space-between !important; align-items: flex-start !important; margin-bottom: 0 !important;">
              <div style="flex: 1 !important;">
                <h3 style="color: #35523a !important; margin: 0 0 8px 0 !important; font-size: 1.3rem !important; font-weight: 700 !important;">${nutrientName}</h3>
                <div class="nutrient-benefit" style="color: #35523a !important; font-size: 0.98rem !important; line-height: 1.5 !important; margin: 0 !important;">${benefit || '효능 정보가 없습니다.'}</div>
              </div>
              <button class="research-btn" data-nutrient="${nutrientName}" style="background: #ff6b35 !important; color: #fff !important; border: none !important; border-radius: 8px !important; padding: 8px 16px !important; font-size: 0.9rem !important; font-weight: 600 !important; cursor: pointer !important; display: flex !important; align-items: center !important; gap: 6px !important; margin-left: 20px !important; flex-shrink: 0 !important; z-index: 10 !important; position: relative !important;">
                <span>🔬</span>
                연구결과
              </button>
            </div>
          </div>
        `;
        // 해당 영양성분의 제품만 3개씩 한 줄에 grid로
        html += `<div class="products">`;
        products.forEach(product => {
            html += `
                <div class="product-card" onclick="window.location.href='product_detail.html?productId=${product.product_id}&category=${encodeURIComponent(categoryTitle)}'">
                    <span class="favorite-star" data-id="${product.product_id}" onclick="event.stopPropagation();handleFavoriteClick(event, '${product.product_id}')">
                        ${favoriteIds.includes(product.product_id) ? '★' : '☆'}
                    </span>
                    <div class="product-emoji">${getProductEmoji(product.product_name)}</div>
                    <div class="product-name">${product.product_name}</div>
                    <div class="product-manuf">${product.brand || product.manufacturer || '브랜드 정보 없음'}</div>
                </div>
            `;
        });
        html += `</div>`;
    }
    target.innerHTML = html;
    
    // 별 클릭 이벤트 등록
    document.querySelectorAll('.favorite-star').forEach(star => {
        star.onclick = function(e) {
            handleFavoriteClick(e, star.getAttribute('data-id'));
        };
    });
    
    // 연구결과 버튼 이벤트 등록
            const researchBtns = document.querySelectorAll('.research-btn');
    
    researchBtns.forEach((btn, index) => {
        console.log(`버튼 ${index}:`, btn);
        console.log(`버튼 ${index} data-nutrient:`, btn.getAttribute('data-nutrient'));
        
        // 기존 이벤트 제거
        btn.removeEventListener('click', btn._researchClickHandler);
        
        // 새 이벤트 핸들러 생성
        btn._researchClickHandler = function(e) {
            e.preventDefault();
            e.stopPropagation();
            const nutrientName = this.getAttribute('data-nutrient');
            showResearchPopup(nutrientName);
        };
        
        // 이벤트 리스너 추가
        btn.addEventListener('click', btn._researchClickHandler);
        
        // onclick 속성도 추가 (백업)
        btn.onclick = btn._researchClickHandler;
    });
    
    updateFavoriteStars();
}




// 제품 목록 렌더링 함수 (백엔드 API 응답 구조에 맞게 수정됨, targetId, products, categoryTitle 매개변수 사용)
function renderProducts(targetId, products, categoryTitle) {
  const target = document.getElementById(targetId);
  if (!products || products.length === 0) {
    target.innerHTML = '<div style="color:#888;text-align:center;padding:24px 0;">검색 결과가 없습니다.</div>';
    return;
  }

  let title = '';
  if (categoryTitle) {
    title = `<div class='section-title'>${categoryTitle} 카테고리 (${products.length}개)</div>`;
  }

  const catParam = categoryTitle ? `&category=${encodeURIComponent(categoryTitle)}` : '';

  target.innerHTML = title + `<div class="products">` +
    products.map(product => {
      const isFavorite = favoriteIds.includes(product.product_id);
      const imageUrl = product.image_url || 'images/vitamin_supplements.jpg'; // 기본 이미지 경로
      const nutrientName = product.nutrient_name || ''; // 영양성분 표시

      return `
        <div class="product-card" onclick="window.location.href='product_detail.html?productId=${product.product_id}${catParam}'">
          <span class="favorite-star" data-id="${product.product_id}" onclick="event.stopPropagation();handleFavoriteClick(event, '${product.product_id}')">
            ${isFavorite ? '★' : '☆'}
          </span>
          <div style="text-align: center; margin-bottom: 16px; width: 120px; height: 120px; display: flex; align-items: center; justify-content: center; background: #ffffff; border-radius: 12px; overflow: hidden;">
            <img src="${imageUrl}" alt="${product.product_name}" style="width: 100%; height: 100%; object-fit: contain; border-radius: 12px;" onerror="this.src='images/vitamin_supplements.jpg'">
          </div>
          <div class="product-name">${product.product_name}</div>
          <div class="product-manuf">${product.brand || product.manufacturer || '브랜드 정보 없음'}</div>
                          <div class="product-nutrient" style="background: #e6b85c; color: white; font-weight: 600; font-size: 0.8rem; padding: 4px 8px; border-radius: 12px; display: inline-block; margin-top: 4px;">${nutrientName}</div>
        </div>
      `;
    }).join('') + `</div>`;

  // 별 클릭 이벤트 등록
  document.querySelectorAll('.favorite-star').forEach(star => {
    star.addEventListener('click', function(e) {
      e.stopPropagation();
      handleFavoriteClick(e, this.getAttribute('data-id'));
    });
  });
  updateFavoriteStars(); // 별 클릭 이벤트 등록 후 updateFavoriteStars 호출
}



// 즐겨찾기 클릭 핸들러 (클릭 이벤트와 제품 ID를 받아 서버와 통신)
async function handleFavoriteClick(e, productId) {
  console.log('즐겨찾기 클릭됨:', productId);
  e.stopPropagation();
  
  // 로그인 상태 확인
  const user = JSON.parse(localStorage.getItem('user') || 'null');
  if (!user || !(user.name || user.username) || !user.email || !user.provider) {
    alert('즐겨찾기 기능을 사용하려면 로그인이 필요합니다.');
    window.open('signup.html', '_blank');
    return;
  }
  const email = user.email;
  const provider = user.provider; // Provider 정보 추가

  // 즐겨찾기 토글
  const isFavorite = favoriteIds.includes(productId);
  try {
    if (isFavorite) {
      // 즐겨찾기 해제
      await fetch(`${API_BASE_URL}/favorites`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, provider, product_id: productId })
      });
      // 배열에서 제거
      favoriteIds = favoriteIds.filter(id => id !== productId);
    } else {
      // 즐겨찾기 추가
      await fetch(`${API_BASE_URL}/favorites`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, provider, product_id: productId })
      });
      // 배열에 추가
      favoriteIds.push(productId);
    }
  } catch (error) {
    console.error('즐겨찾기 토글 오류:', error);
    alert('서버와 통신 중 오류가 발생했습니다.');
  }
  updateFavoriteStars();
}

// 서버에서 사용자 정보와 즐겨찾기 불러오기 (이메일과 제공자 정보를 받아 서버에서 데이터 조회)
async function loadUserDataFromServer(email, provider) {
  try {
    console.log(`[DEBUG] 사용자 정보 조회 시작: ${email} (${provider})`);
    
    // 사용자 정보 불러오기 (이메일 + Provider 조합으로 조회)
    const userResponse = await fetch(`${API_BASE_URL}/users/${encodeURIComponent(email)}/${encodeURIComponent(provider)}`);
    console.log(`[DEBUG] 사용자 정보 응답 상태: ${userResponse.status}`);
    
    let userData = null;
    if (userResponse.ok) {
      userData = await userResponse.json();
      localStorage.setItem('user', JSON.stringify(userData));
      console.log('서버에서 사용자 정보 불러옴:', userData);
    } else {
      const errorData = await userResponse.json();
      console.error('사용자 정보 조회 실패:', errorData);
    }
    
    // 즐겨찾기 불러오기 (Provider 정보 포함)
    const favoritesResponse = await fetch(`${API_BASE_URL}/favorites?email=${encodeURIComponent(email)}&provider=${encodeURIComponent(provider)}`);
    if (favoritesResponse.ok) {
      const favoritesData = await favoritesResponse.json();
      favoriteIds = favoritesData.map(item => item.product_id); // favoriteIds 배열에 저장
      console.log('서버에서 즐겨찾기 불러옴:', favoritesData);
      updateFavoriteStars();
    }
    return userData;
  } catch (error) {
    console.error('서버에서 데이터 불러오기 오류:', error);
    return null;
  }
}

// 즐겨찾기 별표 UI 업데이트 함수 (favoriteIds 배열을 기준으로 모든 별표의 상태를 업데이트)
function updateFavoriteStars() {
  document.querySelectorAll('.favorite-star').forEach(star => {
    const productId = star.getAttribute('data-id');
    if (favoriteIds.includes(productId)) {
      star.textContent = '★';
      star.style.color = '#ffd700';
    } else {
      star.textContent = '☆';
      star.style.color = '#ccc';
    }
  });
}


// 서버에서 즐겨찾기 목록 불러오기 (localStorage의 사용자 정보를 기반으로 서버에서 즐겨찾기 목록을 가져옴)
async function loadFavoritesFromServer() {
    const user = JSON.parse(localStorage.getItem('user') || 'null');
    if (!user || !user.email || !user.provider) {
        favoriteIds = [];
        updateFavoriteStars();
        return;
    }
    try {
        const res = await fetch(`${API_BASE_URL}/favorites?email=${encodeURIComponent(user.email)}&provider=${encodeURIComponent(user.provider)}`);
        if (res.ok) {
            const data = await res.json();
            favoriteIds = data.map(item => item.product_id);
        } else {
            favoriteIds = [];
        }
    } catch (e) {
        favoriteIds = [];
    }
    updateFavoriteStars();
}


// 챗봇 초기화 함수 (챗봇 메시지 영역을 초기화하고 환영 메시지를 표시)
function initializeChatbot() {
    const messagesDiv = document.getElementById('chatbot-messages');
    const welcomeMessage = {
        type: 'bot',
        text: '안녕하세요! 영양제 상담 서비스입니다. 현재 겪고 계신 증상을 자세히 설명해주세요.',
        timestamp: new Date()
    };
    
    currentChatHistory = [welcomeMessage];
    renderChatMessages();
}

// 챗봇 메시지 전송 함수 (사용자 입력을 받아 AI 추천 시스템에 전송하고 응답을 처리)
async function handleChatSubmit() {
    const input = document.getElementById('chatbot-input');
    const userMessage = input.value.trim();
    
    if (!userMessage) return;
    
    // 사용자 메시지 추가
    currentChatHistory.push({
        type: 'user',
        text: userMessage,
        timestamp: new Date()
    });
    
    input.value = '';
    renderChatMessages();
    
    // 로딩 메시지 표시
    currentChatHistory.push({
        type: 'bot',
        text: '증상을 분석하고 있습니다...',
        timestamp: new Date(),
        isLoading: true
    });
    renderChatMessages();
    
    try {
        const response = await fetch(`${API_BASE_URL}/recommend`, { // 해당 부분에 AI 연결해야 할 듯
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ text: userMessage })
        });
        
        const data = await response.json();
        
        // 로딩 메시지 제거
        currentChatHistory.pop();
        
        // 응답 메시지 생성
        let responseText = '';
        if (data.matched_symptoms && data.matched_symptoms.length > 0) {
            responseText = `인식된 증상: ${data.matched_symptoms.join(', ')}\n\n`;
            
            if (data.products && data.products.length > 0) {
                responseText += '다음 영양제를 추천드립니다:';
                
                // 봇 응답 추가
                currentChatHistory.push({
                    type: 'bot',
                    text: responseText,
                    timestamp: new Date()
                });
                
                renderChatMessages();
                
                // 추천 제품 표시
                document.getElementById('chatbot-recommend').innerHTML = `
                    <div class="section-title" style="margin-top: 24px;">추천 영양제</div>
                    ${renderProducts(data.products)}
                `;
            } else {
                responseText += '죄송합니다. 해당 증상에 맞는 영양제를 찾을 수 없습니다.';
                currentChatHistory.push({
                    type: 'bot',
                    text: responseText,
                    timestamp: new Date()
                });
                renderChatMessages();
            }
        } else {
            responseText = '죄송합니다. 입력하신 증상을 인식할 수 없습니다. 다른 방식으로 증상을 설명해주세요.';
            currentChatHistory.push({
                type: 'bot',
                text: responseText,
                timestamp: new Date()
            });
            renderChatMessages();
        }
        
    } catch (error) {
        console.error('챗봇 요청 오류:', error);
        
        // 로딩 메시지 제거
        currentChatHistory.pop();
        
        currentChatHistory.push({
            type: 'bot',
            text: '죄송합니다. 서비스에 일시적인 문제가 발생했습니다. 잠시 후 다시 시도해주세요.',
            timestamp: new Date()
        });
        renderChatMessages();
    }
}

// 챗봇 메시지 렌더링 함수 (currentChatHistory 배열의 메시지들을 화면에 표시)
function renderChatMessages() {
    const messagesDiv = document.getElementById('chatbot-messages');
    
    // 챗봇 요소가 없으면 함수 종료
    if (!messagesDiv) return;
    
    messagesDiv.innerHTML = currentChatHistory.map(message => {
        const timeStr = message.timestamp.toLocaleTimeString('ko-KR', {
            hour: '2-digit',
            minute: '2-digit'
        });
        
        if (message.type === 'user') {
            return `
                <div style="margin-bottom: 12px; text-align: right;">
                    <div style="display: inline-block; background: #35523a; color: white; padding: 8px 12px; border-radius: 12px; max-width: 80%; word-wrap: break-word;">
                        ${message.text}
                    </div>
                    <div style="font-size: 0.8rem; color: #888; margin-top: 4px;">${timeStr}</div>
                </div>
            `;
        } else {
            return `
                <div style="margin-bottom: 12px; text-align: left;">
                    <div style="display: inline-block; background: white; color: #35523a; padding: 8px 12px; border-radius: 12px; max-width: 80%; word-wrap: break-word; white-space: pre-line;">
                        ${message.isLoading ? '<span style="animation: pulse 1.5s infinite;">💭 ' + message.text + '</span>' : message.text}
                    </div>
                    <div style="font-size: 0.8rem; color: #888; margin-top: 4px;">${timeStr}</div>
                </div>
            `;
        }
    }).join('');
    
    // 스크롤을 맨 아래로
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
}

// 펄스 애니메이션 CSS 추가 (챗봇 로딩 상태를 위한 애니메이션)
const style = document.createElement('style');
style.textContent = `
    @keyframes pulse {
        0% { opacity: 1; }
        50% { opacity: 0.5; }
        100% { opacity: 1; }
    }
`;
document.head.appendChild(style);

// 디바운스 함수 (검색 성능 최적화, 연속된 함수 호출을 제한하여 성능을 개선)
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

// 검색 입력에 디바운스 적용 (페이지 로드 시 검색 입력창에 디바운스 기능을 적용하여 성능 최적화)
document.addEventListener('DOMContentLoaded', function() {
    const searchInput = document.getElementById('search-input');
    if (searchInput) {
        searchInput.oninput = debounce(handleSearch, 300);
    }
});


