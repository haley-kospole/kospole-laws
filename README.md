# 한스레 관련법령

한국스포츠레저(주) 공공기관 관련 법령·지침 모음 (사규 한눈에와 같은 화면).

- 01 공공기관 운영 · 02 체육진흥투표권 · 03 공공기관 공통: 국가법령정보센터 현행 법령(legalize-kr 사본), 직전 개정본 포함, 매일 자동 갱신
- 04 공공기관 지침: 알리오 공시 원문 6종 전 버전 (`guides/<알리오 목록번호>.txt`). 자동 갱신 아님.

## 새 지침 개정 추가
1. 알리오 원문(HWP)을 텍스트로 변환해 `guides/<번호>.txt`로 저장
2. `build_laws.py`의 `VERS` 목록에 `(번호, 계열, 개정일, 구분, 알리오 boardNo)` 한 줄 추가
3. `python build_laws.py <legalize-kr 폴더> index.html`

## 수동 실행
`git clone --filter=blob:none https://github.com/legalize-kr/legalize-kr.git` 후
`python build_laws.py <그 폴더> index.html`
