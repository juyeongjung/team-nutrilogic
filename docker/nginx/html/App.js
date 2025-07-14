import React, { useState } from 'react';
import { Search, MessageCircle, Grid, Star, FileText, ShoppingCart } from 'lucide-react';

const categories = [
  { id: 1, name: '비타민', count: 45 },
  { id: 2, name: '미네랄', count: 32 },
  { id: 3, name: '오메가-3', count: 18 },
  { id: 4, name: '프로바이오틱스', count: 25 },
  { id: 5, name: '항산화제', count: 30 },
  { id: 6, name: '관절/뼈 건강', count: 22 },
  { id: 7, name: '면역력', count: 35 }
];
const sampleProducts = [
  {
    id: 1,
    name: '비타민 D3 2000IU',
    manufacturer: '헬스케어',
    price: 25000,
    rating: 4.5,
    nutrients: ['비타민 D'],
    image: '🟡',
    evidence: '높은 신뢰도'
  },
  {
    id: 2,
    name: '칼슘 마그네슘 복합체',
    manufacturer: '뉴트리션',
    price: 35000,
    rating: 4.2,
    nutrients: ['칼슘', '마그네슘'],
    image: '🟢',
    evidence: '중간 신뢰도'
  },
  {
    id: 3,
    name: '오메가-3 1000mg',
    manufacturer: '바이오팜',
    price: 45000,
    rating: 4.7,
    nutrients: ['오메가-3 지방산'],
    image: '🔵',
    evidence: '높은 신뢰도'
  }
];
const symptoms = [
  '피로감', '관절통', '소화불량', '면역력 저하', '골다공증', '우울감', '수면장애'
];

function App() {
  const [activeTab, setActiveTab] = useState('search');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [chatMessages, setChatMessages] = useState([]);
  const [currentMessage, setCurrentMessage] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [recommendations, setRecommendations] = useState([]);

  // 검색 기능
  const handleSearch = (query) => {
    setSearchQuery(query);
    if (!query.trim()) {
      setSearchResults([]);
      return;
    }
    const results = sampleProducts.filter(product => 
      product.name.toLowerCase().includes(query.toLowerCase()) ||
      product.nutrients.some(nutrient => nutrient.toLowerCase().includes(query.toLowerCase()))
    );
    setSearchResults(results);
  };
  // 카테고리별 필터링
  const handleCategorySelect = (categoryName) => {
    setSelectedCategory(categoryName);
    const filteredProducts = sampleProducts.filter(product => {
      if (categoryName === '비타민') return product.nutrients.some(n => n.includes('비타민'));
      if (categoryName === '미네랄') return product.nutrients.some(n => ['칼슘', '마그네슘'].includes(n));
      if (categoryName === '오메가-3') return product.nutrients.some(n => n.includes('오메가-3'));
      return true;
    });
    setSearchResults(filteredProducts);
  };
  // 챗봇 기능
  const handleChatSubmit = (e) => {
    e.preventDefault();
    if (!currentMessage.trim()) return;
    const userMessage = { type: 'user', content: currentMessage };
    setChatMessages(prev => [...prev, userMessage]);
    setTimeout(() => {
      const detectedSymptoms = symptoms.filter(symptom => 
        currentMessage.toLowerCase().includes(symptom)
      );
      let botResponse = '';
      let recommendedProducts = [];
      if (detectedSymptoms.length > 0) {
        botResponse = `감지된 증상: ${detectedSymptoms.join(', ')}\n\n`;
        if (detectedSymptoms.includes('피로감')) {
          recommendedProducts.push(sampleProducts[0]);
        }
        if (detectedSymptoms.includes('관절통')) {
          recommendedProducts.push(sampleProducts[1]);
        }
        if (detectedSymptoms.includes('면역력 저하')) {
          recommendedProducts.push(sampleProducts[2]);
        }
        botResponse += `추천 영양제:\n${recommendedProducts.map(p => `• ${p.name} (${p.evidence})`).join('\n')}`;
        setRecommendations(recommendedProducts);
      } else {
        botResponse = '증상을 좀 더 구체적으로 설명해주세요. 예: "요즘 피로감이 심하고 관절이 아파요"';
      }
      const botMessage = { type: 'bot', content: botResponse };
      setChatMessages(prev => [...prev, botMessage]);
    }, 1000);
    setCurrentMessage('');
  };

  // 로고 경로 및 대체 텍스트 처리
  const logoUrl = process.env.PUBLIC_URL
    ? process.env.PUBLIC_URL + '/assets/nutrilogic_logo.png'
    : '/assets/nutrilogic_logo.png';

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#f5f3ea] to-[#e6f3ff]">
      {/* 헤더 */}
      <div className="bg-white shadow-sm border-b">
        <div className="max-w-4xl mx-auto px-4 flex items-center py-4 justify-between">
          <div className="flex items-center space-x-3">
            <div style={{width:60, height:60, background:'#f5f3ea', borderRadius:16, display:'flex', alignItems:'center', justifyContent:'center', border:'1px solid #e0e0d0'}}>
              <img
                src={logoUrl}
                alt="Nutri Logic Logo"
                style={{width:50, height:50, objectFit:'contain'}}
                onError={e => {e.target.style.display='none';}}
              />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-[#35523a] leading-tight">Nutri Logic</h1>
              <div className="text-xs text-[#35523a] tracking-widest font-semibold">SUPPLEMENT RECOMMENDATIONS</div>
            </div>
          </div>
        </div>
      </div>
      {/* 탭 네비게이션 */}
      <div className="max-w-4xl mx-auto px-4 py-4">
        <div className="flex space-x-1 bg-white rounded-lg p-1 shadow-sm">
          <button
            onClick={() => setActiveTab('search')}
            className={`flex items-center space-x-2 px-4 py-2 rounded-md font-medium transition-colors ${
              activeTab === 'search' 
                ? 'bg-[#35523a] text-white shadow-sm' 
                : 'text-[#35523a] hover:text-green-900'
            }`}
          >
            <Search className="w-4 h-4" />
            <span>검색</span>
          </button>
          <button
            onClick={() => setActiveTab('category')}
            className={`flex items-center space-x-2 px-4 py-2 rounded-md font-medium transition-colors ${
              activeTab === 'category' 
                ? 'bg-[#35523a] text-white shadow-sm' 
                : 'text-[#35523a] hover:text-green-900'
            }`}
          >
            <Grid className="w-4 h-4" />
            <span>카테고리</span>
          </button>
          <button
            onClick={() => setActiveTab('chatbot')}
            className={`flex items-center space-x-2 px-4 py-2 rounded-md font-medium transition-colors ${
              activeTab === 'chatbot' 
                ? 'bg-[#35523a] text-white shadow-sm' 
                : 'text-[#35523a] hover:text-green-900'
            }`}
          >
            <MessageCircle className="w-4 h-4" />
            <span>증상 상담</span>
          </button>
        </div>
      </div>
      {/* 메인 콘텐츠 */}
      <div className="max-w-4xl mx-auto px-4 pb-8">
        {/* 검색 탭 */}
        {activeTab === 'search' && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg shadow-sm p-6">
              <h2 className="text-xl font-semibold mb-4 text-[#35523a]">제품 및 영양성분 검색</h2>
              <div className="relative">
                <Search className="absolute left-3 top-3 w-5 h-5 text-[#b2bfae]" />
                <input
                  type="text"
                  placeholder="제품명 또는 영양성분을 입력하세요 (예: 비타민 D, 칼슘)"
                  value={searchQuery}
                  onChange={(e) => handleSearch(e.target.value)}
                  className="w-full pl-10 pr-4 py-3 border border-[#d6e2d6] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#35523a]"
                />
              </div>
            </div>
            {/* 검색 결과 */}
            {searchResults.length > 0 && (
              <div className="bg-white rounded-lg shadow-sm p-6">
                <h3 className="text-lg font-semibold mb-4 text-[#35523a]">검색 결과 ({searchResults.length}개)</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {searchResults.map((product) => (
                    <ProductCard key={product.id} product={product} />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {/* 카테고리 탭 */}
        {activeTab === 'category' && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg shadow-sm p-6">
              <h2 className="text-xl font-semibold mb-4 text-[#35523a]">카테고리별 영양제</h2>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                {categories.map((category) => (
                  <button
                    key={category.id}
                    onClick={() => handleCategorySelect(category.name)}
                    className={`p-4 rounded-lg border transition-all ${
                      selectedCategory === category.name
                        ? 'bg-[#e6f3ee] border-[#35523a] text-[#35523a] font-bold'
                        : 'bg-gray-50 border-gray-200 hover:bg-gray-100'
                    }`}
                  >
                    <div className="font-medium">{category.name}</div>
                    <div className="text-sm text-gray-500">{category.count}개</div>
                  </button>
                ))}
              </div>
            </div>
            {/* 카테고리 선택 결과 */}
            {selectedCategory && searchResults.length > 0 && (
              <div className="bg-white rounded-lg shadow-sm p-6">
                <h3 className="text-lg font-semibold mb-4 text-[#35523a]">{selectedCategory} 카테고리 ({searchResults.length}개)</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {searchResults.map((product) => (
                    <ProductCard key={product.id} product={product} />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {/* 챗봇 탭 */}
        {activeTab === 'chatbot' && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg shadow-sm p-6">
              <h2 className="text-xl font-semibold mb-4 text-[#35523a]">증상 기반 영양제 상담</h2>
              <div className="h-80 overflow-y-auto border rounded-lg p-4 mb-4 bg-[#f5f3ea]">
                {chatMessages.length === 0 ? (
                  <div className="text-center text-[#35523a] mt-20">
                    <MessageCircle className="w-12 h-12 mx-auto mb-3 text-[#b2bfae]" />
                    <p>안녕하세요! 현재 겪고 계신 증상을 알려주세요.</p>
                    <p className="text-sm mt-2">예: "요즘 피로감이 심하고 관절이 아파요"</p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {chatMessages.map((message, index) => (
                      <div key={index} className={`flex ${message.type === 'user' ? 'justify-end' : 'justify-start'}`}>
                        <div className={`max-w-xs px-4 py-2 rounded-lg ${
                          message.type === 'user'
                            ? 'bg-[#35523a] text-white'
                            : 'bg-white border shadow-sm text-[#35523a]'
                        }`}>
                          <pre className="whitespace-pre-wrap text-sm">{message.content}</pre>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <form className="flex space-x-2" onSubmit={handleChatSubmit}>
                <input
                  type="text"
                  value={currentMessage}
                  onChange={(e) => setCurrentMessage(e.target.value)}
                  placeholder="증상을 설명해주세요..."
                  className="flex-1 px-4 py-2 border border-[#d6e2d6] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#35523a]"
                />
                <button
                  type="submit"
                  className="px-6 py-2 bg-[#35523a] text-white rounded-lg hover:bg-green-700 transition-colors"
                >
                  전송
                </button>
              </form>
            </div>
            {/* 추천 결과 */}
            {recommendations.length > 0 && (
              <div className="bg-white rounded-lg shadow-sm p-6">
                <h3 className="text-lg font-semibold mb-4 text-[#35523a]">AI 추천 영양제</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {recommendations.map((product) => (
                    <ProductCard key={product.id} product={product} showEvidence={true} />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function ProductCard({ product, showEvidence = false }) {
  return (
    <div className="border rounded-lg p-4 hover:shadow-md transition-shadow bg-white">
      <div className="flex items-start justify-between mb-3">
        <div className="text-3xl">{product.image}</div>
        <div className="flex items-center space-x-1">
          <Star className="w-4 h-4 text-yellow-400 fill-current" />
          <span className="text-sm text-gray-600">{product.rating}</span>
        </div>
      </div>
      <h3 className="font-semibold text-[#35523a] mb-1">{product.name}</h3>
      <p className="text-sm text-gray-600 mb-2">{product.manufacturer}</p>
      <div className="mb-3">
        <div className="flex flex-wrap gap-1">
          {product.nutrients.map((nutrient, index) => (
            <span key={index} className="px-2 py-1 bg-[#e6f3ee] text-[#35523a] text-xs rounded">
              {nutrient}
            </span>
          ))}
        </div>
      </div>
      {showEvidence && (
        <div className="mb-3 p-2 bg-green-50 rounded border-l-4 border-green-400">
          <div className="flex items-center space-x-1">
            <FileText className="w-4 h-4 text-green-600" />
            <span className="text-sm text-green-800">{product.evidence}</span>
          </div>
        </div>
      )}
      <div className="flex items-center justify-between">
        <span className="text-lg font-bold text-[#35523a]">{product.price.toLocaleString()}원</span>
        <button className="flex items-center space-x-1 px-3 py-1 bg-[#35523a] text-white rounded text-sm hover:bg-green-700 transition-colors">
          <ShoppingCart className="w-4 h-4" />
          <span>담기</span>
        </button>
      </div>
    </div>
  );
}

export default App; 