#!/bin/bash

echo 'auto install miniconda3, flaskapi, cors'

apt-get update && apt-get install -y vim wget

# 1. Miniconda 설치
wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
chmod +x Miniconda3-latest-Linux-x86_64.sh
./Miniconda3-latest-Linux-x86_64.sh -b -p /root/miniconda3

# 2. conda 초기화 및 활성화
source /root/miniconda3/etc/profile.d/conda.sh
conda init
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r
conda create -y -n flask python=3.12

# 3. 패키지 설치
conda run -n flask conda install -y flask flask-restful flask-cors pymysql
conda run -n flask pip install flask_sqlalchemy mysql-connector-python httpie

# 4. 프로젝트 디렉토리 생성
mkdir flask_api
cd flask_api

echo 'all install successfully!!'