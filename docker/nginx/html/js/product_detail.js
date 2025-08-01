//product_detail.js - 제품 상세 페이지 JavaScript 파일

// URL에서 productId 추출 (URL 파라미터에서 제품 ID를 가져옴)
function getProductId() {
  const params = new URLSearchParams(window.location.search);
  return params.get('productId');
}

// 영양성분표 렌더링 (제품의 영양성분 정보를 화면에 표시)
function renderNutritionFacts(nutriFact) {
  const container = document.getElementById('nutrition-content');
  container.innerHTML = '';
  const div = document.createElement('div');
  div.className = 'nutrition-item';
  div.innerHTML = (nutriFact || '').replace(/\n/g, '<br>');
  container.appendChild(div);
}

// 효능 목록 렌더링 (제품의 효능/주의사항 정보를 리스트 형태로 표시)
function renderBenefits(warningsText) {
  const container = document.getElementById('benefits-list');
  container.innerHTML = '';
  if (!warningsText) return;
  warningsText.split('\n').forEach(w => {
    if (w.trim()) {
      const li = document.createElement('li');
      li.textContent = w.trim();
      container.appendChild(li);
    }
  });
}

// 섭취 방법 렌더링 (제품의 섭취 방법을 단계별로 표시)
function renderUsageSteps(usageText) {
  const container = document.getElementById('usage-steps');
  container.innerHTML = '';
  if (!usageText) return;
  usageText.split('\n').forEach(u => {
    if (u.trim()) {
      const li = document.createElement('li');
      li.textContent = u.trim();
      container.appendChild(li);
    }
  });
}

// 즐겨찾기 상태를 메모리에서만 관리 (서버와 동기화되는 즐겨찾기 제품 ID 목록)
let favoriteIds = [];


// 서버에서 즐겨찾기 목록 불러오기 (localStorage의 사용자 정보를 기반으로 서버에서 즐겨찾기 목록을 가져옴)
async function loadFavoritesFromServer() {
    const user = JSON.parse(localStorage.getItem('user') || 'null');
    if (!user || !user.email) {
        favoriteIds = [];
        updateFavoriteStar();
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
    updateFavoriteStar();
}

// 별 UI 업데이트 (favoriteIds 배열을 기준으로 현재 제품의 즐겨찾기 상태를 별표로 표시)
function updateFavoriteStar() {
    const productId = String(getProductId());
    const starEl = document.querySelector('.favorite-star');
    if (starEl) {
        if (favoriteIds.map(String).includes(productId)) {
            starEl.textContent = '★';
            starEl.style.color = '#ffd700';
        } else {
            starEl.textContent = '☆';
            starEl.style.color = '#ccc';
        }
    }
}

// 제품 상세 렌더링 (API에서 제품 정보를 가져와서 화면에 표시)
async function renderProductDetail() {
  const id = getProductId();
  if (!id) {
    console.error("잘못된 접근: productId 없음");
    return;
  }

  try {
    const response = await fetch(`${API_BASE_URL}/products/${id}`);
    if (!response.ok) throw new Error('제품 정보를 불러올 수 없습니다.');
    const data = await response.json();

    if (data.error) {
      document.querySelector('.main-container').innerHTML =
        `<div style="text-align:center; color:red; padding:40px;">${data.error}</div>`;
      return;
    }

    // 상세 데이터 렌더링 (제품 이미지, 제목, 제조사, 주의사항, 링크 등)
    document.getElementById('product-img').src = data.image_url || 'images/vitamin_supplements.jpg';
    document.getElementById('product-title').textContent = data.product_name;
    document.getElementById('product-manufacturer').textContent = data.brand || '제조사 없음';
    document.getElementById('product-warning').textContent = data.product_warning || '';
    document.getElementById('product-link').href = data.product_url || '#';

    renderNutritionFacts(data.nutri_fact);
    renderUsageSteps(data.product_take);
    renderBenefits(data.benefit);
    document.getElementById('nutrient-warnings').textContent = data.warnings || '해당 정보가 없습니다.';
    document.getElementById('nutrient-interactions').textContent = data.interactions || '해당 정보가 없습니다.';

  } catch (err) {
    console.error('제품 상세 로딩 오류:', err);
    document.querySelector('.main-container').innerHTML =
      `<div style="text-align:center; color:red; padding:40px;">불러오기 오류</div>`;
  }
}

// 페이지 로드 시 처리 (제품 상세 정보 로드 및 즐겨찾기 기능 초기화)
document.addEventListener('DOMContentLoaded', async () => {
    const productId = getProductId();
    if (!productId) {
        console.error("잘못된 접근: productId 없음");
        return;
    }

    await renderProductDetail();
    
    // 로그인된 사용자만 즐겨찾기 기능 사용 가능 (localStorage에서 사용자 정보 확인)
    const user = JSON.parse(localStorage.getItem('user') || 'null');
    if (user && user.email) {
        await loadFavoritesFromServer(); // 즐겨찾기 목록 불러오기 및 별 상태 반영
    }

    const starEl = document.querySelector('.favorite-star');
    if (!starEl) return;

    // 클릭 이벤트 등록 (즐겨찾기 별표 클릭 시 서버와 통신하여 즐겨찾기 토글)
    starEl.addEventListener('click', async (e) => {
        e.stopPropagation();
        
        // 즐겨찾기 클릭 시에만 로그인 체크
        const currentUser = JSON.parse(localStorage.getItem('user') || 'null');
        if (!currentUser || !currentUser.email) {
            alert('즐겨찾기 기능을 사용하려면 로그인이 필요합니다.');
            window.location.href = 'signup.html';
            return;
        }
        
        if (favoriteIds.includes(productId)) {
            // 즐겨찾기 해제 (서버에서 DELETE 요청)
            await fetch(`${API_BASE_URL}/favorites`, {
                method: 'DELETE',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email: currentUser.email, provider: currentUser.provider, product_id: productId })
            });
        } else {
            // 즐겨찾기 추가 (서버에서 POST 요청)
            await fetch(`${API_BASE_URL}/favorites`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email: currentUser.email, provider: currentUser.provider, product_id: productId })
            });
        }
        await loadFavoritesFromServer(); // 서버에서 즐겨찾기 목록을 다시 불러와서 별 상태 갱신
    });
});
