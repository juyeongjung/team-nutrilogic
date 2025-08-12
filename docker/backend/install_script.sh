#!/bin/bash

# APT 설치 (3회 재시도)
for i in {1..3}; do
    apt-get clean
    rm -rf /var/lib/apt/lists/*
    if apt-get update && apt-get install -y vim wget curl; then
        break
    fi
    echo "APT attempt $i failed, retrying..."
    sleep 3
done

# 1. Miniconda 설치
wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
chmod +x Miniconda3-latest-Linux-x86_64.sh
./Miniconda3-latest-Linux-x86_64.sh -b -p $HOME/miniconda3

# 2. conda 초기화 및 활성화
source ~/miniconda3/etc/profile.d/conda.sh
conda init

# 이 프로젝트는 비상업적인 교육 및 포트폴리오 용도로만 사용됩니다.
# 2-1. Conda ToS 동의는 해당 목적 하에 수행됩니다.
~/miniconda3/bin/conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main
~/miniconda3/bin/conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r

# 3. 가상환경 생성
conda create -y -n flask python=3.12

# 3. 패키지 설치
~/miniconda3/bin/conda run -n flask conda install -y flask flask-restful flask-cors pymysql
~/miniconda3/bin/conda run -n flask pip install flask_sqlalchemy mysql-connector-python httpie gunicorn python-dotenv flask-session requests

echo 'all install successfully!!'