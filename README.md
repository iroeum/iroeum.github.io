# 이로움 · 미니 다이어리

인디게임을 사랑하는 스트리머 [이로움(@i_roeum)](https://www.youtube.com/@i_roeum)의 소개 페이지입니다.

- 라이브: https://iroeum.github.io/ (저장소: https://github.com/iroeum/iroeum.github.io)
- 반응형 정적 웹앱 (모바일 ~767px · 데스크톱 768px~), 설치 가능한 PWA(manifest)
- 전부 상대 경로 — 커스텀 도메인을 붙여도 그대로 동작합니다.

## 구조

```
index.html              단일 반응형 페이지 (인라인 CSS/JS)
manifest.webmanifest    PWA 매니페스트
favicon.png             64×64 파비콘
apple-touch-icon.png    180×180 iOS 홈 화면 아이콘
assets/
  avatar.jpg            프로필 이미지
  chick-fullbody.png    상단 전신 병아리 스탠드 원화 (투명 누끼, 498×679 · 부위 분리 소스)
  chick-body.png        스탠드 몸통·머리 베이스 레이어 (498×679)
  chick-wing-l.png      왼쪽 날개 레이어 — 피벗 (226,584) (498×679)
  chick-wing-r.png      오른쪽 날개 레이어 — 피벗 (286,584) (498×679)
  chick-tail.png        꼬리 레이어 — 피벗 (325,605) (498×679)
  og-image.png          1200×630 OG 카드
  icons/                PWA 아이콘 (192 · 512 · maskable 512)
  videos/               최신 영상 썸네일 3장
  games/                인디게임 도감 게임·회차 썸네일
  fonts/                Pretendard · Nanum Pen Script · Caveat · Space Mono (로컬 웹폰트)
data/
  videos.json           02 RECENT VIDEOS — 최신 영상 3편 (YouTube RSS 자동 갱신)
  games.json            03 GAME SHELF — 게임 11종 + 회차 목록 (YouTube RSS 자동 누적)
scripts/
  update_videos.py      data/videos.json 갱신 + data/games.json 새 회차 누적·비공개/삭제 회차 정리 (하루 1회)
```

## 링크

- YouTube https://www.youtube.com/@i_roeum
- Chzzk https://chzzk.naver.com/c4a6aa20400241ab474f1c2d9e50bf6f
- X https://x.com/i_roeum
- Toonation https://toon.at/donate/i_roeum
- 팬카페 이로운 둥지 https://cafe.naver.com/iroeum
- 문의 i_roeum@naver.com
