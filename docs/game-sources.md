# 게임 요구 사양 자료

## 2026년 12월 18일 게임 목록

[게임 개요](../data/games/games.csv)와 [사양표](../data/games/game_requirements.csv)는 한글 게임명으로 연결합니다. [사양 문서](../data/games/게임_사양.md)에 수집 범위와 출처가 있습니다.

- 가져온 게임 100종 중 기존 8종은 게임명과 별명을 유지합니다. 기존에만 있던 7종을 합치면 107종입니다.
- 사양 253행 중 PC 238행(최소 116, 권장 107, 고사양 15)을 비교에 사용합니다. 모바일 15행은 원본에 보관합니다. 도깨비와 라그나로크M 클래식은 PC 기준 미공개, 일랜시아 모바일은 런처만 확인됩니다. 서비스 종료로 기재된 두 게임은 과거 사양으로 표시합니다.
- 같은 단계의 자료는 공식, Steam, 위키, 리뷰 순으로 우선합니다. 같은 공식 자료끼리 겹치는 마비노기 모바일은 날짜가 명시된 FAQ, 뱀피르는 모델명이 명시된 PC 페이지를 사용합니다. 일부 게임은 Steam판을 따로 선택할 수 있습니다.
- 마인크래프트 기본값은 Java, GTA 5는 인핸스드, 리니지2M은 한국입니다. 화면에서 버전을 선택하거나 상담에서 버전을 지정할 수 있습니다. 스팀판이나 다른 에디션을 고르면 해당 기준만 사용합니다.
- 목표 조건이 따로 있는 경우 기본 사양과 구분해 적용합니다. 예를 들어 로스트아크의 UHD 기준과 배틀그라운드의 144 FPS 기준은 메모리 32GB입니다. 표시한 조건은 게임사가 제시한 요구 사양입니다. 실제 플레이의 FPS는 측정 자료가 있어야 확인할 수 있습니다.
- 자료 날짜는 수록본 기준입니다. 게임 정보와 출처에 개별 사양의 기준일이 있을 때만 함께 표시합니다. 모델 범주별 성능 등급은 내부 비교용 추정치입니다. RAM이나 VRAM의 미공개 수치는 별도로 가정하지 않습니다.

## 기존 15종의 참고 링크

2026-12-17 확인 · Windows PC 기준. 이번 게임 목록과 겹치는 항목의 판정과 링크는 새로 수록한 사양표를 따릅니다.

각 게임의 최소·권장 조건을 확인할 수 있는 페이지입니다. CPU와 그래픽카드는 원문에 있는 선택지 중 대표 예시를 표시합니다. 대안별 VRAM이 다를 때는 가장 낮은 명시 용량을 비교 기준으로 사용합니다. 별도 요구값이 없으면 빈칸으로 둡니다.

- [배틀그라운드](https://support.pubg.com/hc/en-us/articles/115002108373-What-are-the-minimum-and-recommended-requirements-to-play-PUBG)
- [발로란트](https://playvalorant.com/en-gb/specs/)
- [리그 오브 레전드](https://support.riotgames.com/en-us/league-of-legends/performance/minimum-and-recommended-system-requirements-league-of-legends)
- [FC 온라인](https://fconline.nexon.com/pds/download)
- [오버워치 2](https://store.steampowered.com/app/2357570/Overwatch/)
- [사이버펑크 2077](https://store.steampowered.com/app/1091500/Cyberpunk_2077/)
- [카운터 스트라이크 2](https://store.steampowered.com/app/730/)
- [엘든 링](https://store.steampowered.com/app/1245620/)
- [에이펙스 레전드](https://store.steampowered.com/app/1172470/)
- [데스티니 가디언즈](https://store.steampowered.com/app/1085660/)
- [데드 바이 데이라이트](https://store.steampowered.com/app/381210/)
- [호그와트 레거시](https://store.steampowered.com/app/990080/)
- [검은 신화 오공](https://store.steampowered.com/app/2358720/)
- [시티즈 스카이라인](https://store.steampowered.com/app/255710/)
- [더 라스트 오브 어스 파트 1](https://store.steampowered.com/app/1888930/)

## 사양을 판정하는 방법

2026년 12월 18일 개발 소스 기준입니다. 기존 배포 파일에는 새 게임 목록이 포함되지 않습니다.

### 전용 그래픽 메모리

사양 수집이 허용된 상태에서 스캔할 때 각 장치를 따로 읽습니다. NVIDIA 카드는 [NVML의 물리 메모리 총량](https://docs.nvidia.com/deploy/nvml-api/latest/api/structnvmlMemory__t.html)을 우선합니다. Windows에서는 [DXGI 어댑터 설명](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_adapter_desc1)의 전용 메모리와 공유 가능 메모리를 분리합니다. DXGI 조회에서 빠진 장치는 Windows 드라이버의 64비트 용량을 참고합니다. 내장 그래픽에서 드라이버 예약분이 있으면 같은 모델의 고유한 드라이버 값이 더 크고 그 차이가 128MiB 및 전체의 25% 이내일 때만 이를 반영합니다. [WMI의 32비트 AdapterRAM](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-videocontroller)은 대용량 카드의 판정에 사용하지 않습니다.

메모리는 1GB를 1024MB로 표시합니다. 예약분으로 인한 작은 차이는 5%와 0.4GB 이내에서만 가까운 정수로 보정합니다. 예를 들어 16,311MiB는 16GB, 512MiB는 512MB로 보입니다. 저장장치는 기존의 1000GB 단위를 사용합니다. 외장 카드를 우선하고 같은 분류 안에서는 화면을 연결한 장치의 순서를 따릅니다. 같은 모델의 카드가 여러 장이면 이름만으로 용량을 복사하지 않습니다.

### 게임별 조건

- 현재 CPU·GPU와 게임사가 제시한 각 부품을 [게임 성능 등급표](../pcinsight/game_ratings.py)로 비교합니다. 검증된 성능 등급이 있으면 우선합니다. 모델이 일치하거나 실제 용량을 읽을 수 있으면 그 근거를 따로 사용합니다. 검색 유사도만으로 등급을 적용하지 않습니다.
- 게임사가 여러 대안을 제시하면 각 단계에서 확인되는 가장 낮은 등급을 사용합니다. 최소보다 한 단계 낮으면 ‘최소 근접’으로 두고, 두 단계 이상 낮으면 ‘최소 미달’입니다. 자료가 없는 모델은 전체 사양 충족으로 처리하지 않습니다.
- RAM과 전용 VRAM, 설치 공간은 실제 수치와 부족한 용량을 비교합니다. 내장 그래픽의 공유 한도는 합산하지 않습니다. [발로란트 고객지원](https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs)에 따라 전용 VRAM 조건은 외장 카드에만 적용합니다. 목표가 144 FPS 이상이면 별도로 공개된 144 FPS급 CPU·GPU 사양과 비교합니다. Windows 11의 TPM과 보안 부팅 상태는 검사하지 않습니다.
- 카운터 스트라이크 2의 GPU 조건은 [Direct3D 기능 수준](https://learn.microsoft.com/en-us/windows/win32/direct3d11/overviews-direct3d-11-devices-downlevel-intro)과 셰이더 모델에 맞춰 확인합니다. 최소 조건만 있는 게임에는 권장 판정을 만들지 않습니다.

### 성능 등급의 근거

등급은 여러 게임에서 관찰되는 상대적 위치를 20단계로 구분한 내부 추정값입니다. 아래 자료는 각 그룹의 기준 모델을 비교할 때 참고한 자료입니다. 등급 간격은 일정하지 않으며 개별 모델마다 실측한 수치가 아닙니다. 특히 모바일 부품은 전력 제한과 냉각, 내장 그래픽은 메모리 구성에 따라 달라집니다. 부품 카탈로그의 검증 등급과 분리하며 FPS나 가격으로 환산하지 않습니다.

| 비교 대상 | 참고한 자료 |
|---|---|
| 이전 세대 CPU | [Tom’s Hardware 세대별 비교](https://www.tomshardware.com/reviews/cpu-hierarchy%2C4312-2.html) · [GamersNexus i7-2600K](https://gamersnexus.net/hwreviews/3412-intel-i7-2600k-revisit-2018-benchmarks-vs-9900k-ryzen-more) · [Ryzen 1·2세대](https://gamersnexus.net/cpus/amd-ryzen-5-2600x-1600-af-2024-revisit-vs-5800x3d-7800x3d-more-cpu-benchmarks) |
| 데스크톱 CPU | [Tom’s Hardware 게임 순위](https://www.tomshardware.com/reviews/cpu-hierarchy%2C4312.html) · [GamersNexus 12세대](https://gamersnexus.net/cpus/intel-its-best-revisiting-i9-12900k-i7-12700k-i5-12600k-12400-i3-12100f-2024) · [Ryzen 3000과 X3D](https://gamersnexus.net/cpus/amd-r7-3700x-r5-3600-2024-revisit-benchmarks-vs-7800x3d-5700x3d-more) |
| 모바일 CPU | [AMD 8845HS 사양](https://www.amd.com/en/products/processors/laptop/ryzen-pro/8000-series/amd-ryzen-7-pro-8845hs.html) · [Notebookcheck 8845HS 비교](https://www.notebookcheck.net/AMD-Ryzen-7-PRO-8845HS-Processor-Benchmarks-and-Specs.1468261.0.html) |
| 이전 세대 GPU | [Tom’s Hardware 이전 세대](https://www.tomshardware.com/reviews/gpu-hierarchy%2C4388-2.html) · [구형 GPU](https://www.tomshardware.com/reviews/gpu-hierarchy%2C4388-3.html) · [GamersNexus GTX 1050 Ti](https://gamersnexus.net/hwreviews/2658-gtx-1050-ti-and-1050-review-benchmarks-vs-460-more) |
| 데스크톱 GPU | [Tom’s Hardware 게임 순위](https://www.tomshardware.com/reviews/gpu-hierarchy%2C4388.html) · [GamersNexus RTX 5060 Ti](https://gamersnexus.net/gpus/more-marketing-bs-nvidia-geforce-rtx-5060-ti-review-benchmarks-vs-gtx-1060-4060-ti-more) · [TechSpot RTX 5060 Ti 16GB](https://www.techspot.com/review/2979-nvidia-geforce-rtx-5060-ti-16gb/) |
| 내장·노트북 GPU | [Notebookcheck 780M·760M](https://www.notebookcheck.net/Testing-the-performance-of-AMD-Radeon-780M-760M-iGPUs-with-new-drivers.740311.0.html) · [780M 비교](https://www.notebookcheck.net/AMD-Radeon-780M-iGPU-analysis-AMD-s-new-RDNA-3-GPU-takes-on-its-competitors.714019.0.html) · [노트북 RTX 40 시리즈](https://www.notebookcheck.net/GeForce-RTX-4070-4060-4050-Laptop-Analysis-Nvidia-s-new-Mainstream-Laptop-GPUs-in-Review.696414.0.html) |
