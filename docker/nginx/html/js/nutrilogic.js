// API 기본 URL
const API_BASE_URL = 'http://localhost:5000/api';

// 전역 변수
let categories = [];
let currentChatHistory = [];

// 페이지 로드 시 초기화
document.addEventListener('DOMContentLoaded', function() {
    loadCategories();
    initializeChatbot();
});

// 탭 전환 함수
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
}

// 제품 검색 함수
async function handleSearch() {
    const query = document.getElementById('search-input').value.trim();
    const resultsDiv = document.getElementById('search-results');
    
    if (!query) {
        resultsDiv.innerHTML = '';
        return;
    }
    
    try {
        const response = await fetch(`${API_BASE_URL}/products?query=${encodeURIComponent(query)}`);
        const products = await response.json();
        
        if (products.length === 0) {
            resultsDiv.innerHTML = '<p style="text-align: center; color: #888; padding: 20px;">검색 결과가 없습니다.</p>';
            return;
        }
        
        renderProducts('search-results', products);
    } catch (error) {
        console.error('검색 오류:', error);
        resultsDiv.innerHTML = '<p style="text-align: center; color: #ff6b6b; padding: 20px;">검색 중 오류가 발생했습니다.</p>';
    }
}

// 카테고리 로드 함수
async function loadCategories() {
    try {
        const response = await fetch(`${API_BASE_URL}/categories`);
        categories = await response.json();
        
        const categoriesDiv = document.getElementById('category-list');
        categoriesDiv.innerHTML = categories.map(category => 
            `<div class="category" onclick="loadCategoryProducts(${category.category_id}, '${category.category_name}')" style="cursor: pointer;">
                ${category.category_name}
            </div>`
        ).join('');
    } catch (error) {
        console.error('카테고리 로드 오류:', error);
    }
}

// 카테고리별 제품 로드 함수
async function loadCategoryProducts(categoryId, categoryName) {
    const resultsDiv = document.getElementById('category-results');
    
    try {
        const response = await fetch(`${API_BASE_URL}/categories/${categoryId}/products`);
        const products = await response.json();
        
        renderProducts('category-results', products, categoryName);
    } catch (error) {
        console.error('카테고리 제품 로드 오류:', error);
        resultsDiv.innerHTML = '<p style="text-align: center; color: #ff6b6b; padding: 20px;">제품 로드 중 오류가 발생했습니다.</p>';
    }
}

// 제품 목록 렌더링 함수
function renderProducts(targetId, products, categoryTitle) {
  const target = document.getElementById(targetId);
  if (!products || products.length === 0) {
    target.innerHTML = '<div style="color:#888;text-align:center;padding:24px 0;">검색 결과가 없습니다.</div>';
    return;
  }
  let title = '';
  if (categoryTitle) title = `<div class='section-title'>${categoryTitle} 카테고리 (${products.length}개)</div>`;
  // 현재 카테고리명 URL 파라미터로 전달
  const catParam = categoryTitle ? `&category=${encodeURIComponent(categoryTitle)}` : '';
  // 즐겨찾기 상태(데모: localStorage)
  const favs = JSON.parse(localStorage.getItem('favorites') || '{}');
  target.innerHTML = title + `<div class=\"products\">` + products.map(product => `
    <div class=\"product-card\" style=\"cursor:pointer;position:relative;\" onclick=\"window.location.href='product_detail.html?productId=${product.id}${catParam}'\">
      <span class=\"favorite-star\" data-id=\"${product.id}\" style=\"position:absolute;top:10px;right:10px;z-index:2;cursor:pointer;font-size:1.6rem;user-select:none;\" onclick=\"event.stopPropagation();handleFavoriteClick(event, ${product.id})\">${favs[product.id] ? '★' : '☆'}</span>
      <div class=\"product-emoji\">${product.image}</div>
      <div class=\"product-name\">${product.name}</div>
      <div class=\"product-manuf\">${product.manufacturer}</div>
      <div class=\"product-nutrients\">${product.nutrients.map(n => `<span class='nutrient'>${n}</span>`).join('')}</div>
      <div class=\"product-price\">${product.price.toLocaleString()}원</div>
      <div class=\"product-rating\">★ ${product.rating}</div>
    </div>
  `).join('') + `</div>`;
  // 별 클릭 이벤트 등록
  document.querySelectorAll('.favorite-star').forEach(star => {
    star.onclick = function(e) { handleFavoriteClick(e, star.getAttribute('data-id')); };
  });
}

// 즐겨찾기 클릭 핸들러
function handleFavoriteClick(e, productId) {
  e.stopPropagation();
  if (!localStorage.getItem('isLoggedIn')) {
    window.open('signup.html', '_blank');
    return;
  }
  // 즐겨찾기 토글
  let favs = JSON.parse(localStorage.getItem('favorites') || '{}');
  favs[productId] = !favs[productId];
  localStorage.setItem('favorites', JSON.stringify(favs));
  renderProducts('search-results', []);
  renderProducts('category-results', []);
}

// 제품 이모지 매핑 함수
function getProductEmoji(productName) {
    const name = productName.toLowerCase();
    if (name.includes('비타민') || name.includes('vitamin')) return '💊';
    if (name.includes('칼슘') || name.includes('calcium')) return '🦴';
    if (name.includes('마그네슘') || name.includes('magnesium')) return '⚡';
    if (name.includes('오메가') || name.includes('omega')) return '🐟';
    if (name.includes('프로바이오틱') || name.includes('probiotics')) return '🦠';
    if (name.includes('콜라겐') || name.includes('collagen')) return '✨';
    if (name.includes('철분') || name.includes('iron')) return '🩸';
    if (name.includes('아연') || name.includes('zinc')) return '🛡️';
    return '💊';
}

// 가격 포맷팅 함수
function formatPrice(price) {
    if (!price) return '가격 문의';
    return `${price.toLocaleString()}원`;
}

// 챗봇 초기화 함수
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

// 챗봇 메시지 전송 함수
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

// 챗봇 메시지 렌더링 함수
function renderChatMessages() {
    const messagesDiv = document.getElementById('chatbot-messages');
    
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

// 펄스 애니메이션 CSS 추가
const style = document.createElement('style');
style.textContent = `
    @keyframes pulse {
        0% { opacity: 1; }
        50% { opacity: 0.5; }
        100% { opacity: 1; }
    }
`;
document.head.appendChild(style);

// 디바운스 함수 (검색 성능 최적화)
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

// 검색 입력에 디바운스 적용
document.addEventListener('DOMContentLoaded', function() {
    const searchInput = document.getElementById('search-input');
    if (searchInput) {
        searchInput.oninput = debounce(handleSearch, 300);
    }
});


