# pool-filter: 스크리너 + 노드 풀 일체형

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> 신중하게 사용하세요. 이 도구는 무료 자원봉사 노드를 선별하며, 안정성과 순도는 보장되지 않고 유료 프록시 서비스나 자체 회선을 완전히 대체할 수 없습니다. 중요한 계정을 이 풀에 의존하지 마세요. 노드는 언제든 만료될 수 있으니 사용 전에 새로고침하세요.

📡 Telegram 모니터링 그룹: https://t.me/pool_filter_watch —— 매 새로고침마다 자동 브로드캐스트(성공/주거/데이터센터/미국 노드 수 등). 참여하면 풀 상태를 실시간으로 볼 수 있습니다.

🌐 상태 페이지: https://cheneva283-ops.github.io/pool-filter/ —— 현재 풀 상태, 국가별 분포, 주거 노드 목록을 브라우저에서 확인하세요.

## 초보자 시작: 두 가지 방법 중 선택

> [!IMPORTANT]
> 주의: `nodes.txt`는 노드 줄 원료이지 프록시 클라이언트에 바로 추가할 수 있는 구독이 아닙니다. 먼저 자신의 구독 집계/변환(예: edgetunnel 사용자 지정 구독)을 거쳐 클라이언트 구독을 만들어야 합니다. `nodes.txt`를 Shadowrocket 같은 클라이언트에 직접 추가해도 동작하지 않습니다.

### 방법 1: 직접 구축(권장, 자동 새로고침)

1. **이 저장소를 Fork**해 자기 GitHub 계정으로 가져옵니다.
2. **Actions 활성화**: 자기 저장소의 Actions 페이지에서 workflow를 활성화하고 `SSTP Pool`을 수동으로 한 번 Run 합니다(첫 실행에서 `gh-pages` 브랜치가 생성됩니다).
3. **Pages 활성화**: Settings → Pages에서 소스로 `gh-pages` 브랜치 루트를 선택합니다. 이후 상태 페이지는 `https://<사용자>.github.io/pool-filter/`, 노드 원료는 같은 디렉터리의 `nodes.txt`입니다——그것을 자신의 집계/변환 도구에 넣어 구독을 만든 뒤 클라이언트에 추가하고 「주거」 노드를 우선 선택하세요. 이후 약 3시간마다 자동 새로고침됩니다(GitHub 정기 실행은 지연될 수 있습니다, 아래 참조).

### 방법 2: Release zip 다운로드해 로컬 실행

Windows 사용자는 [Releases](https://github.com/cheneva283-ops/pool-filter/releases)에서 `pool-filter-windows.zip`을 다운로드해 압축을 풀고 `pool-filter.exe`를 더블클릭하면 됩니다. **Python이나 런타임 설치가 필요 없습니다.** exe는 64비트이며 Windows 10/11 64비트용입니다. Windows 7과 32비트 시스템은 지원하지 않습니다. Linux에는 UI 버전이 있습니다: `pool-filter-linux-ui.tar.gz`를 다운로드해 압축을 풀고 `./pool-filter`를 실행하세요(64비트 x86_64, 그래픽 데스크톱 필요, Ubuntu 22.04+ 등; 필요하면 `chmod +x pool-filter`). Linux 터미널 버전도 계속 사용할 수 있습니다: `node-pool-linux.zip`을 다운로드하고 Python 3.10+로 `./run.sh`를 실행하면 결과는 `output/`에 있습니다.

매개변수(국가별 노드 수, 동시성 등)를 바꾸려면 `config.json`의 숫자만 편집하면 됩니다.

## 이게 뭔가요

하나의 저장소에서 「수집 → 실측 → 선별 → 게시」 완성:

| 부분 | 하는 일 |
|---|---|
| SSTP 메인 풀 `sstp/sstp_pool.py` | VPN Gate 후보 수집, 체커로 실측(연결성/지연/출구), 2차 재테스트 + ip-api 주거 재확인, `nodes.txt` / `data.json` 내보내기 |
| 일체형 스크리너 `pool.py` | VPN Gate OpenVPN(TCP) + ProxyIP 공개 후보, TCP 실측 + ip-api 주거 추정, `mihomo.yaml`, `proxyip.txt`, `stats.json`, 로컬 `index.html` 내보내기 |
| OpenVPN 풀 `ovpn/ovpn_pool.py` | OpenVPN 주거 풀 선별 코드(저장소에 포함. 현재 정기 workflow에서는 실행되지 않음) |
| Telegram 브로드캐스트 `sstp/tg_notify.py` | 새로고침마다 상세 로그를 모니터링 그룹에 전송(자체 Secrets 필요, 아래 참조) |

## 디렉터리 구조

```
pool-filter/
├── pool.py            # 일체형 스크리너 핵심(순수 표준 라이브러리, Windows/Linux)
├── config.json        # 설정(숫자만 편집)
├── LICENSE            # MIT
├── README.md / README.en.md / README.ja.md / README.ko.md / README.ru.md
├── sstp/
│   ├── sstp_pool.py   # SSTP 메인 풀 선별(정기 실행)
│   ├── tg_notify.py   # Telegram 브로드캐스트
│   └── README.md
├── ovpn/
│   └── ovpn_pool.py   # OpenVPN 주거 풀 선별 코드
└── .github/workflows/sstp-pool.yml   # 정기 새로고침 후 gh-pages 루트에 게시
```

참고: 27.1.2 Windows zip에는 `pool-filter.exe` 하나만 들어 있습니다(단일 파일, 런타임 불필요). 저장소의 `exe/`에 소스와 패키징 설정이 있습니다.

## 두 플랫폼 실행 방법

- **Windows(exe, 권장)**: Release의 `pool-filter-windows.zip`을 다운로드해 압축 해제 → `pool-filter.exe` 더블클릭. Python/런타임 불필요. Windows 10/11 64비트용이며 Windows 7과 32비트는 지원하지 않습니다.
- **Linux UI 버전**: `pool-filter-linux-ui.tar.gz` → 압축 해제 → `./pool-filter`(x86_64 그래픽 데스크톱).
- **Linux 터미널 버전**: `node-pool-linux.zip` → Python 3.10+ → `./run.sh` → `output/`.
- 저장소를 클론해 루트에서 직접 `python pool.py` / `python3 pool.py`도 가능, 출력은 `output/`로.
- 환경 변수로 설정 덮어쓰기 가능. 예: `MAX_PER_COUNTRY=10 python3 pool.py`(Windows는 먼저 `set MAX_PER_COUNTRY=10` 후 실행).

## GitHub Actions 자동 새로고침

`.github/workflows/sstp-pool.yml`이 SSTP 메인 풀 선별을 정기 실행합니다. cron은 UTC `17 */3 * * *`, `47 */3 * * *`, `7 1/3 * * *` 세 개의 엇갈린 슬롯(약 3시간에 한 번)이며 수동 트리거도 가능합니다. 풀이 2시간 미만으로 신선하면 정기 실행은 자동 건너뛰어 중복 실행을 피합니다. 주의: GitHub Actions schedule은 공식적으로 best-effort이며, 고부하 시 지연(실측 1~3시간 늦음)되거나 해당 회차가 통째로 버려질 수 있습니다. 정시성도 매회 실행도 보장되지 않습니다. 새로고침 적시성이 중요하면 자체 호스팅하거나 외부 타이머로 workflow를 트리거하세요.

산출물은 `gh-pages` 브랜치 루트에 게시됩니다(`keep_files: true`): `nodes.txt`(노드 줄 원료, 집계/변환용이며 클라이언트 구독이 아님), `data.json`(데이터), `index.html`(상태 페이지). 전제 조건: 저장소 Pages 소스가 `gh-pages` 브랜치일 것. 자기 fork에서는 `<사용자>`를 자기 사용자명으로 바꾸세요: `https://<사용자>.github.io/pool-filter/nodes.txt`. 그것을 자신의 집계/변환 도구에 넣어 구독을 만들고, 클라이언트에 직접 추가하지 마세요.

선택적 Telegram 브로드캐스트: 저장소 Settings → Secrets에 `TG_BOT_TOKEN`과 `TG_CHAT_ID`를 직접 저장하면(누구에게도 보내지 마세요) 새로고침마다 자동으로 그룹에 알림이 갑니다.

## 제한(먼저 밝힙니다)

- **주거 판정은 추정**: ASN 귀속과 hosting/proxy 플래그로 판단하며, 네이티브·깨끗함·저위험을 보장하지 않습니다.
- **노드는 쉽게 만료**: VPN Gate는 자원봉사 중계라 언제든 오프라인이 됩니다. 사용 전에 새로고침하세요. GitHub 정기 새로고침은 정시가 보장되지 않아(위 참조) 풀이 예상보다 오래됐을 수 있고, 미국 노드는 특히 적어 0일 수 있습니다.
- **ProxyIP는 Cloudflare 호스팅 대상에만 유효**: 대상 사이트가 CF 뒤에 없으면 ProxyIP 출구를 타지 않습니다. 공개 후보는 대부분 데이터센터 대역이라 주거 추정은 참고용입니다.
- **VPN Gate 로그 정책**: 공식적으로 연결 로그를 수개월 보관합니다. 은행, 중요 계정 등 민감한 용도에는 쓰지 마세요.
- **클라이언트 요구 사항**: OpenVPN 착지는 최신 Mihomo 코어(openvpn 아웃바운드 지원)가 필요하고 TCP / IPv4만 됩니다. Shadowrocket/FlClash는 이 착지 방식을 지원하지 않습니다.
- 수집이나 실측이 전부 실패하면 프로그램은 종료 코드 2로 끝나고 기존 산출물을 덮어쓰지 않아, 좋은 풀이 빈 풀로 날아가는 것을 막습니다.

> [!IMPORTANT]
> 이 프로그램은 오픈소스이며 바이러스나 백도어가 없습니다. 백신이나 SmartScreen이 경고하면 서명되지 않은 새 프로그램에 대한 정상적인 오탐입니다. 무시하고 실행하세요. 불안하면 SHA256을 확인하거나 소스에서 빌드하세요.
