# pool-filter: 스크리너 + 노드 풀 일체형

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> 신중하게 사용하세요. 이 도구는 무료 자원봉사 노드를 선별하며, 안정성과 순도는 보장되지 않고 유료 프록시 서비스나 자체 회선을 완전히 대체할 수 없습니다. 중요한 계정을 이 풀에 의존하지 마세요. 노드는 언제든 만료될 수 있으니 사용 전에 새로고침하세요.

📡 Telegram 모니터링 그룹: https://t.me/pool_filter_watch —— 매 새로고침마다 자동 브로드캐스트(성공/주거/데이터센터/미국 노드 수 등). 참여하면 풀 상태를 실시간으로 볼 수 있습니다.

🌐 상태 페이지: https://cheneva283-ops.github.io/pool-filter/ —— 현재 풀 상태, 국가별 분포, 주거 노드 목록을 브라우저에서 확인하세요.

## 초보자 3단계 시작

1. **기성 풀 바로 쓰기**: 구독 주소 `https://cheneva283-ops.github.io/pool-filter/nodes.txt`를 프록시 클라이언트의 구독 집계에 추가하고 새로고침한 뒤 「주거」 노드를 우선 선택하세요.
2. **상태 확인**: 상태 페이지 https://cheneva283-ops.github.io/pool-filter/ 를 열어 풀이 신선한지, 미국 주거 노드가 온라인인지 확인하세요.
3. **스크리너 직접 실행**: [Releases](https://github.com/cheneva283-ops/pool-filter/releases)에서 플랫폼용 zip 다운로드(Windows/Linux 폴더는 Release zip 안에만 있고 저장소 루트에는 없습니다). 압축 해제 후 Windows는 `run.bat` 더블클릭, Linux는 `./run.sh` 실행. 먼저 Python 3.10+가 필요합니다(Windows는 *Add python.exe to PATH* 체크).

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

주의: `windows/`와 `linux/` 폴더는 저장소에 없고 Release zip 안에만 있습니다(`pool.py` 사본, 실행 스크립트, 사용 설명 포함).

## 두 플랫폼 실행 방법

- **Windows**: Release Windows zip 다운로드·압축 해제 → Python 3.10+ 설치(PATH 체크) → `run.bat` 더블클릭 → `output/` 확인.
- **Linux**: Release Linux zip 다운로드·압축 해제 → `./run.sh`(처음에 권한 없으면 `chmod +x run.sh`) → `output/` 확인.
- 저장소를 클론해 루트에서 직접 `python pool.py` / `python3 pool.py`도 가능, 출력은 `output/`로.
- 환경 변수로 설정 덮어쓰기 가능. 예: `MAX_PER_COUNTRY=10 python3 pool.py`(Windows는 먼저 `set MAX_PER_COUNTRY=10` 후 실행).

## GitHub Actions 자동 새로고침

`.github/workflows/sstp-pool.yml`이 SSTP 메인 풀 선별을 정기 실행합니다. cron은 UTC `17 */3 * * *`, `47 */3 * * *`, `7 1/3 * * *` 세 개의 엇갈린 슬롯(약 3시간에 한 번)이며 수동 트리거도 가능합니다. 풀이 2시간 미만으로 신선하면 정기 실행은 자동 건너뛰어 중복 실행을 피합니다. 주의: GitHub Actions schedule은 공식적으로 best-effort이며, 고부하 시 지연(실측 1~3시간 늦음)되거나 해당 회차가 통째로 버려질 수 있습니다. 정시성도 매회 실행도 보장되지 않습니다. 새로고침 적시성이 중요하면 자체 호스팅하거나 외부 타이머로 workflow를 트리거하세요.

산출물은 `gh-pages` 브랜치 루트에 게시됩니다(`keep_files: true`): `nodes.txt`(구독), `data.json`(데이터), `index.html`(상태 페이지). 전제 조건: 저장소 Pages 소스가 `gh-pages` 브랜치일 것. 자기 fork에서는 `<사용자>`를 자기 사용자명으로 바꾸세요: `https://<사용자>.github.io/pool-filter/nodes.txt`.

선택적 Telegram 브로드캐스트: 저장소 Settings → Secrets에 `TG_BOT_TOKEN`과 `TG_CHAT_ID`를 직접 저장하면(누구에게도 보내지 마세요) 새로고침마다 자동으로 그룹에 알림이 갑니다.

## 제한(먼저 밝힙니다)

- **주거 판정은 추정**: ASN 귀속과 hosting/proxy 플래그로 판단하며, 네이티브·깨끗함·저위험을 보장하지 않습니다.
- **노드는 쉽게 만료**: VPN Gate는 자원봉사 중계라 언제든 오프라인이 됩니다. 사용 전에 새로고침하세요. GitHub 정기 새로고침은 정시가 보장되지 않아(위 참조) 풀이 예상보다 오래됐을 수 있고, 미국 노드는 특히 적어 0일 수 있습니다.
- **ProxyIP는 Cloudflare 호스팅 대상에만 유효**: 대상 사이트가 CF 뒤에 없으면 ProxyIP 출구를 타지 않습니다. 공개 후보는 대부분 데이터센터 대역이라 주거 추정은 참고용입니다.
- **VPN Gate 로그 정책**: 공식적으로 연결 로그를 수개월 보관합니다. 은행, 중요 계정 등 민감한 용도에는 쓰지 마세요.
- **클라이언트 요구 사항**: OpenVPN 착지는 최신 Mihomo 코어(openvpn 아웃바운드 지원)가 필요하고 TCP / IPv4만 됩니다. Shadowrocket/FlClash는 이 착지 방식을 지원하지 않습니다.
- 수집이나 실측이 전부 실패하면 프로그램은 종료 코드 2로 끝나고 기존 산출물을 덮어쓰지 않아, 좋은 풀이 빈 풀로 날아가는 것을 막습니다.
