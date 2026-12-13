# 투고처 조사: Simulation Modelling Practice and Theory (SIMPAT)

조사일: 2026-12-13. 방법: 웹 검색 결과의 요약문. dblp.org와 api.crossref.org는 이 작업 환경의 네트워크에서 막혀 열지 못했다. 그래서 아래의 모든 항목은 원문 쪽에서 확인하지 않은 것이다. 투고 전에 책임자가 저널 쪽과 DBLP(`https://dblp.org/db/journals/simpra/`)에서 확인해야 한다.

## 저널

| 항목 | 내용 | 확인 |
|---|---|---|
| 범위 | 모델링과 시뮬레이션 일반에 크게 기여하거나 응용 분야에서 쓰는 논문. 이론(검증 방법, 분산 줄이기)과 응용(네트워크, 제조, 보건, AI와 IoT, 분산과 실시간 시뮬레이션, 고성능 계산의 도구) | 검색 요약만 |
| 초록 | 250단어 이하 | 검색 요약만 |
| Highlights | 권장. 3에서 5개, 저마다 85자 이하, 따로 올린다 | 검색 요약만 |
| 영향력 지수 | 출처마다 다르다(4.6과 3.5). CiteScore 9.8에서 9.9. 게재율 7%라는 표시가 있다 | 확인 못 함 |
| SCIE | 영향력 지수가 있으므로 Clarivate 색인으로 보인다. Master Journal List는 열지 못했다 | 확인 못 함 |
| 공개 접근 | 혼합형. APC 약 2,900 미국 달러 | 검색 요약만 |
| 길이 제한, 코드 공개 정책, LaTeX 틀 | 찾지 못했다. Elsevier의 elsarticle 틀을 쓴다고 가정했다 | 확인 못 함 |

## SIMPAT에 실린 가까운 논문 (2023 이후 4편, 그 전의 선례 3편)

| 논문 | 해 | 평가의 모양 |
|---|---|---|
| An Environment for Developing Simulatable AADL-DEVS Models (vol. 123, 102690) | 2023 | 사례 하나 |
| Cyber-physical system modeling with Modelica using message passing communication | 2022 또는 2023 | 확인 못 함 |
| A discrete event approach to micro-scale traffic modeling in urban environment | 2024 | 이산 시간 기준과의 비교(상태 변화 수, 계산 시간) |
| Intelligent system modeling using GenAI | 2025 | 정량 비교 |
| Asymmetric Cell-DEVS models with the Cadmium simulator (vol. 121) | 2022 | 사례 모델 |
| Capocchi and Zeigler, Discrete-Event Simulation Model Generation based on Activity Metrics (vol. 103) | 2020 | SES 족에서 모델 고르기. SIMPAT에서 가장 가까운 SES 선례 |
| CML-DEVS: A specification language for DEVS conceptual models (vol. 57) | 2015 | 언어와 변환 규칙 |

2023년 이후 SIMPAT의 SES 논문은 찾지 못했다. 찾지 못했다는 것이지 없다는 것은 아니다.

## 다른 곳의 SES 관련 문헌 (인용 후보, 원문 미확인)

- Folkerts, Pawletta and Durak (2023), SNE 33(1): 변이의 명세와 자동 선택의 SES 확장
- Model Generation for Multiple Simulators Using SES/MB and FMI (2021), SNE 31(1)
- Wainer and Govind (2024), SIMULATION: DEVS 연구 20년의 개관
- C2AC roadmap (2024), ACM TOMACS: 상속과 위임만으로는 의미가 맞는 합성이 되지 않을 수 있다는 논의, 변이를 제품 계열로 보는 틀
- eUDEVS (2024), arXiv 2407.08281: SES와 가지치기를 쓴다
- Folkerts, Pawletta, Deatcu and Zeigler (2020), SpringSim: 반응형 자동 가지치기
- Durak, Pawletta, Oğuztüzün and Zeigler (2017), SpringSim: SES/MB 틀

## 판단 (조사 에이전트와 나의 판단)

- SIMPAT는 형식 정의와 시제품 도구, 사례 한두 개, 때로 성능 수치를 붙인 논문을 싣는다. 전수 검증은 드물어 차별점이 될 수 있다.
- 최근 실린 것은 응용과 AI 쪽으로 기운다. 형식만 있는 논문은 맞지 않는다. 실행 사례와 규모 실험이 중심이어야 한다.
- SIMULATION(SAGE)은 SES와 DEVS 공동체가 읽는 곳이라 심사자가 SES를 안다. SoSyM은 상속의 뜻을 언어 공학으로 내세울 때 맞고, 객체지향과 제품 계열 모델링(feature model, delta-oriented)과의 비교를 요구할 것이다.
