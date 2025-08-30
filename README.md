# 🌿 NutriLogic

사용자 맞춤형 영양 성분 추천 서비스  
데이터 기반으로 논리적인 건강/영양 분석과 추천을 제공합니다.

---

## 📌 프로젝트 개요

- **NutriLogic = Nutrition + Logic**
- 데이터 기반으로 과학적인 건강/영양 분석 및 추천
- 개인 맞춤형 영양 솔루션을 제공하는 **스마트 분석 플랫폼**

---

## 🎯 프로젝트 목표

일반 소비자들이 겪는 다양한 증상을 입력하면  
데이터 기반으로 안전한 영양 성분을 **AI가 분석**하고,  
사용자 맞춤형 영양 성분을 추천해주는 **맞춤형 서비스** 구축

---

## 🛠️ 제안 내용

1. 사용자 검색 기반 영양 성분 추천  
2. 카테고리별 영양 성분 추천  
3. 챗봇을 통한 증상 입력 시, AI 기반 영양 성분 추천  
4. 카테고리별 제품 추천 사유 및 근거 논문 제공  
5. 제품별 섭취방법, 주의사항 및 상호작용 성분 제시  

---

## 🔑 핵심 기능

### 🔍 사용자 검색 시스템
- **영양 성분 기반 검색** : 성분 입력 시 해당 제품 리스트 제공  
- **제품명 기반 검색** : DB 키워드 검색을 통한 결과 제공  

### 💊 증상 기반 AI 추천 시스템
- 사용자 입력 증상 키워드 기반 성분 매칭  
- 부작용 및 상호작용 성분 고지  
- 개인 건강 프로필 기반 필터링  
- PubMed, NIH/FDA 데이터 기반 논문 분석  

### 📂 카테고리별 영양 성분 추천
- 카테고리: 면역기능, 혈관 & 혈액순환, 혈당, 체지방, 콜레스테롤, 피로감, 간 건강 등  
- 카테고리별 성분 추천 및 논문 근거 제공  

### 🧾 안전하고 신뢰할 수 있는 정보 제공
- 추천 근거: 학술 논문, 연구 보고서, 공인 데이터베이스  
- 제품 섭취법 안내: 권장 복용량, 복용 시간(식전/식후 등), 주의사항  
- 성분 간 상호작용 및 효능 설명  

---

## 🚀 기대 효과
- 개인 맞춤형 영양 성분 추천을 통한 **과학적 건강 관리**  
- AI 기반 분석으로 **신뢰성 있는 영양 솔루션 제공**  
- 데이터 기반 플랫폼으로 **확장성 있는 서비스 구조 확보**

---

## 🏗️ 서비스 기술 스택

### Development
- **Language** : Python  
- **Frontend** : HTML, CSS, JavaScript  
- **Backend** : Flask, FastAPI  
- **Database** : MySQL, MariaDB, Redis  
- **Build/CI/CD** : Docker, GitLab, ArgoCD  
- **AI** : Amazon Bedrock, Gemini  

### Orchestration & Service Management
- **Kubernetes / Amazon EKS / KEDA / Docker Compose**  
- **Service Proxy** : NGINX  
- **API Gateway** : AWS API Gateway  
- **Collaboration** : Slack, Notion, Jira  
- **Stress Test** : k6  

### Provisioning & Runtime
- **Container Runtime** : Docker, containerd  
- **Networking** : Calico CNI  
- **Automation** : Ansible, Terraform, Helm  
- **Registry & Security** : GitLab Image Registry, AWS WAF, IAM, Session Manager  

### Monitoring & Analysis
- **Monitoring** : Prometheus, Grafana, CloudWatch  
- **Logging** : Fluent Bit, Elasticsearch, Kibana  

### Infra & Deployment
- **Platform** : AWS  
- **OS** : Ubuntu  
- **Virtualization** : VMware vSphere  
- **Backend Runtime** : Uvicorn, Gunicorn  

---

## 📌 License
This project is licensed under the MIT License.
