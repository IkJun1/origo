# 문서 목록

Origo의 설계 문서다. 처음 보는 사람은 위에서부터 읽는다. 설계 문서는 세계·몸·지능을 A·B·C로 줄여 쓴다(A1, A2… 같은 번호는 ARCHITECTURE 11절의 결정 번호다). (The design documents are in Korean. An English overview is in the [root README](../README.md).)

| 문서 | 내용 |
|---|---|
| [REQUIREMENTS.md](REQUIREMENTS.md) | 무엇을 만드는가: 실험 목록(EXP01~12), 세계 요구(W·K·S·M·F·T·C·O·A·G·I·P), 완료 판정 |
| [B_REQUIREMENTS.md](B_REQUIREMENTS.md) | 몸: 몸 수준, 감각 사양(낮음·기본·사람), 생리, 몸 → 지능 계약 |
| [ACCURACY_TARGET.md](ACCURACY_TARGET.md) | 정확도 등급(시험 허용치를 정하는 기준) |
| [MANIPULATION_LEVELS.md](MANIPULATION_LEVELS.md) | 손으로 하는 일의 제어 수준(손가락 없이 쥐기·감기 등) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 구조: 프로세스·모듈·데이터 흐름, 측정, 결정 기록(11절), 요구별 시험 대조(13.3절) |
| [WORKING.md](WORKING.md) | 작업 안내: 목표, 결정 위임, 현재 상태, 작업 원칙, 관례 |

## 배경 자료

재계획(2026-11-12) 때 엔진을 고르며 남긴 기록이다. 지금 코드를 이해하는 데는 필요 없다.

| 문서 | 내용 |
|---|---|
| [LESSONS_LEARNED.md](LESSONS_LEARNED.md) | 지난 구현에서 배운 것(결정이 뒤집힌 이유) |
| [ENGINE_SURVEY.md](ENGINE_SURVEY.md) | 엔진 조사(1차 출처) |
| [ENGINE_MEASUREMENTS.md](ENGINE_MEASUREMENTS.md) | 엔진 실측(MuJoCo·SAPIEN·Jolt) |

지난 구현(`legacy/`)과 측정 코드(`stage2/`·`stage3/`)는 git 태그 `archive`에 있다. 예: `git show archive:legacy/docs/DEV_MEMORY.md`. 문서 안의 `legacy/…`·`stage2/…`·`stage3/…` 경로는 그 태그 안의 경로다.

[images/](images/)는 README 그림이다.
