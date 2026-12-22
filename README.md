# 한스레 관련법령

한국스포츠레저(주) 공공기관 관련 법령·지침 모음 (사규 한눈에와 같은 화면).

- 01 공공기관 운영 · 02 체육진흥투표권 · 03 공공기관 공통: 국가법령정보센터 현행 법령(legalize-kr 사본), 직전 개정본 포함, 매일 자동 갱신
- 04 공공기관 지침: 알리오 공시 원문 6종 전 버전. 매일 알리오 게시판을 확인해 새 개정본을 자동 추가

## 지침 자동 갱신
`update_guides.py`가 알리오 새 게시물을 `guides/`에 저장하고 `guides/versions.json`에 기록합니다.
원문을 읽지 못하면 추가하지 않고 Actions 실행을 실패로 표시합니다.
다른 지침도 받으려면 `versions.json`의 `계열`에 이름과 약칭을 추가하세요.

## 수동 실행
`git clone --filter=blob:none https://github.com/legalize-kr/legalize-kr.git` 후
`python build_laws.py <그 폴더> index.html`
