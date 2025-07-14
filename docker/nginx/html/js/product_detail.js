// 샘플 상세 정보 데이터
const productDetails = {
  1: {
    img: 'images/vitamin_c.jpg',
    name: '비타민 D3 2000IU',
    manufacturer: '헬스케어',
    desc: '비타민 D는 뼈 건강과 면역 기능에 중요한 역할을 합니다.',
    info: '비타민 D3 2000IU, 60캡슐, 1일 1회 섭취 권장',
    usage: '하루 1캡슐을 식사와 함께 섭취하세요.',
    warning: '과다 섭취 시 고칼슘혈증이 발생할 수 있습니다.',
    link: 'https://www.example.com/product/1'
  },
  2: {
    img: 'images/vitamin_supplements.jpg',
    name: '칼슘 마그네슘 복합체',
    manufacturer: '뉴트리션',
    desc: '칼슘과 마그네슘은 뼈와 근육 건강에 필수적인 미네랄입니다.',
    info: '칼슘 500mg, 마그네슘 250mg, 60정, 1일 2회 섭취 권장',
    usage: '하루 2정(아침, 저녁)을 충분한 물과 함께 섭취하세요.',
    warning: '신장 질환이 있는 분은 섭취 전 전문가와 상담하세요.',
    link: 'https://www.example.com/product/2'
  },
  3: {
    img: 'images/vitamin_supplements.jpg',
    name: '오메가-3 1000mg',
    manufacturer: '바이오팜',
    desc: '오메가-3 지방산은 혈관 건강과 두뇌 기능에 도움을 줍니다.',
    info: '오메가-3 1000mg, 60캡슐, 1일 1회 섭취 권장',
    usage: '하루 1캡슐을 식사와 함께 섭취하세요.',
    warning: '혈액 응고 장애가 있는 분은 섭취 전 전문가와 상담하세요.',
    link: 'https://www.example.com/product/3'
  }
};
// URL에서 productId 추출
function getProductId() {
  const params = new URLSearchParams(window.location.search);
  return params.get('productId');
}
function renderProductDetail() {
  const id = getProductId();
  const data = productDetails[id];
  if (!data) {
    document.querySelector('.container').innerHTML = '<div style="color:#c62828;font-weight:bold;">제품 정보를 찾을 수 없습니다.</div>';
    return;
  }
  document.getElementById('product-img').src = data.img;
  document.getElementById('product-title').textContent = data.name;
  document.getElementById('product-manuf').textContent = data.manufacturer;
  document.getElementById('product-desc').textContent = data.desc;
  document.getElementById('product-info').textContent = data.info;
  document.getElementById('product-usage').textContent = data.usage;
  document.getElementById('product-warning').textContent = data.warning;
  document.getElementById('product-link').href = data.link;
}
window.onload = renderProductDetail; 