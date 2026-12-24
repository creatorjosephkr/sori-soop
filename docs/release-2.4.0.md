소리숲 2.4.0은 **macOS Apple Developer ID 공식 코드 서명 및 공증(Notarization)**을 적용해 Gatekeeper 차단 해제 과정 없이 바로 설치·실행할 수 있도록 개선한 업데이트입니다.

---

## 주요 변경 사항

- **macOS Apple Developer ID 서명 및 공증(Notarization) 적용**:
  - `SoriSoop.app`, 보조 설치 앱(`다른 폴더 열기.app`), 그리고 최종 `.dmg` 설치 이미지 전체에 Apple Developer ID 코드 서명, Hardened Runtime, 공증 및 스테이플링(Stapling)을 적용했습니다.
  - 이제 터미널에서 `spctl --master-disable`을 실행하거나 보안 설정을 변경하지 않고도 macOS에서 바로 설치하고 실행할 수 있습니다.
- **보조 설치 앱 네이티브화**:
  - DMG 내 `다른 폴더 열기.app`을 Apple Silicon(arm64) 네이티브 실행 파일로 전환해 공증 및 Gatekeeper 호환성을 높였습니다.

---

## 설치 방법 및 주의사항

### 맥(macOS) 설치 방법 및 주의사항

1. 아래 첨부 파일 중 `SoriSoop-2.4.0-macos-arm64.dmg` (**Apple Silicon M1/M2/M3/M4 전용**) 파일을 다운로드합니다.
2. `.dmg` 파일을 열고 `SoriSoop` 아이콘을 `Applications`(응용 프로그램) 폴더로 드래그하거나, 오른쪽 **`다른 폴더 열기`**를 통해 원하는 폴더에 설치한 뒤 바로 실행합니다.
   - Apple 공식 서명 및 공증이 완료된 앱이므로 별도의 보안 해제 명령어 없이 실행됩니다.
3. **주의사항**:
   - **지원 기기 (Intel Mac 미지원)**: macOS 버전은 **Apple Silicon(M1/M2/M3/M4) 전용**입니다.
   - **ACE-Music V1 Flash**는 최초 실행 시 모델 워밍업에 약 2분 이상 소요될 수 있으며, 통합 메모리 16GB 이상 환경을 권장합니다.
   - 내장 SSD 용량이 부족한 경우, 앱 실행 후 **`소리숲 설정 → 모델 저장 경로`** 에서 외장 SSD 경로를 먼저 지정한 뒤 모델을 설치하세요.

---

### 윈도우(Windows) 설치 방법 및 주의사항

1. 아래 첨부 파일 중 `SoriSoop-2.4.0-windows-x64-setup.exe` 파일을 다운로드해 실행합니다.
2. Windows Authenticode 서명이 없어 **Windows의 PC 보호(SmartScreen)** 경고 창이 표시될 수 있습니다. 아래 순서대로 진행해 주세요.
   - 경고 창에서 **`추가 정보`** 를 클릭합니다.
   - 하단에 나타나는 **`실행`** 버튼을 눌러 설치를 완료합니다.
3. **주의사항**:
   - 로컬 AI 모델은 엔진별로 수 GB~약 14GB의 디스크 공간이 필요합니다. C 드라이브 여유 공간이 부족하다면 앱 실행 후 **`소리숲 설정 → 모델 저장 경로`** 에서 D 드라이브나 외장 SSD 경로를 먼저 지정한 뒤 모델을 설치해 주세요.
   - NVIDIA GPU(VRAM 6GB 이상) 환경에서 가장 쾌적하게 동작합니다.
