# unified-pool: 스크리너 + 노드 풀 일체형

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> 신중하게 사용하세요. 이 도구는 무료 자원봉사 노드를 선별하며, 안정성과 순도는 보장되지 않고 유료 프록시 서비스나 자체 회선을 완전히 대체할 수 없습니다. 중요한 계정을 이 풀에 의존하지 마세요. 노드는 언제든 만료될 수 있으니 사용 전에 새로고침하세요.

📡 Telegram 모니터링 그룹: https://t.me/pool_filter_watch

🌐 状态页 / Status: https://cheneva283-ops.github.io/pool-filter/ —— 매 새로고침마다 브로드캐스트(성공/주거/데이터센터/미국 노드 수 등). 참여하면 풀 상태를 실시간으로 볼 수 있습니다.

## 초보자 3단계 시작

1. **Python 3.10+ 설치**: Windows는 [python.org](https://www.python.org/downloads/)에서 다운로드(*Add python.exe to PATH* 체크). Linux는 보통 기본 탑재, 없으면 `sudo apt install python3`.
2. **원클릭 실행**: Windows는 `windows/` 폴더에서 `run.bat` 더블클릭. Linux는 `linux/` 폴더에서 `./run.sh` 실행. 코드 수정 불필요.
3. **결과 확인**: 같은 폴더의 `output/` 열기——`mihomo.yaml`을 Mihomo/Clash에 가져오고, `index.html` 더블클릭으로 상태 페이지, `proxyip.txt`가 선별된 ProxyIP입니다.

매개변수(국가별 노드 수, 동시성 등)를 바꾸려면 `config.json`의 숫자만 편집하면 됩니다.

## 이게 뭔가요

하나의 저장소에서 「수집 → 실측 → 선별 → 게시」 완성:

| 층 | 하는 일 |
|---|---|
| 수집 | VPN Gate 공식 중계표(OpenVPN 설정 파싱, TCP만) + ProxyIP 공개 후보(`ProxyIP.US.CMLiussss.net`, `proxyip.leilaomi.cc.cd`의 DNS 레코드 해석, 단일 소스 실패 시 자동 건너뜀) |
| 실측 | 동시 TCP 연결성 및 지연 측정 |
| 선별 | ip-api 일괄 조회로 ASN / hosting / proxy 플래그를 확인해 주거 속성 추정. 종합 점수 = 주거 40 + 지연 30 + 소스 점수 20 + 세션 10(미국 +5). 국가별 제한 내보내기 |
| 게시 | `mihomo.yaml`(OpenVPN 착지 그룹 🏠 주거 착지), `proxyip.txt`, `stats.json`, `index.html` 상태 페이지 |

## 디렉터리 구조

```
unified/
├── pool.py            # 핵심 코드(유일한 소스 파일, 순수 표준 라이브러리)
├── config.json        # 설정(숫자만 편집)
├── windows/           # Windows판: pool.py 사본 + run.bat + 使用说明.txt
├── linux/             # Linux판: pool.py 사본 + run.sh + 使用说明.txt
└── .github/workflows/pool.yml   #정기 새로고침(정시 보장 안 됨, 아래 참조), gh-pages/unified/에 게시
```

`windows/`와 `linux/` 안의 `pool.py`는 루트 핵심 코드의 사본으로, 폴더째 복사해 쓰기 편하게 한 것입니다.
코드를 바꿀 때는 루트 `pool.py`를 수정한 뒤 두 사본에도 동기화하세요(세 개를 일치시킬 것).

## 두 플랫폼 실행 방법

- **Windows**: Python 3.10+ 설치(PATH 체크) → `windows/run.bat` 더블클릭 → `windows/output/` 확인.
- **Linux**: `cd linux && ./run.sh`(처음에 권한 없으면 `chmod +x run.sh`) → `linux/output/` 확인.
- 루트에서 직접 `python pool.py` / `python3 pool.py`도 가능, 출력은 `output/`로.
- 환경 변수로 설정 덮어쓰기 가능. 예: `MAX_PER_COUNTRY=10 python3 pool.py`(Windows는 먼저 `set MAX_PER_COUNTRY=10` 후 실행).

## GitHub Actions 자동 새로고침

`.github/workflows/pool.yml` cron은 3시간마다(UTC 41분, 즉 베이징 시간 3시간마다 :41) 실행되며 수동 트리거도 가능합니다. 주의: GitHub Actions schedule은 공식적으로 best-effort이며, 고부하 시 지연(실측 1~3시간 늦음)되거나 해당 회차가 통째로 버려질 수 있습니다. 정시성도 매회 실행도 보장되지 않습니다. 새로고침 적시성이 중요하면 자체 호스팅하거나 외부 타이머로 workflow를 트리거하세요.
산출물은 `gh-pages` 브랜치의 `unified/` 하위 디렉터리에 게시됩니다(`keep_files: true`).
같은 브랜치 아래 SSTP 풀과 ovpn 풀 파일은 덮어쓰지 않습니다. 전제 조건: 저장소 Pages 소스가 `gh-pages` 브랜치일 것.
게시 후 상태 페이지 주소는 `https://<사용자>.github.io/<저장소>/unified/` 형태입니다.

## 제한(먼저 밝힙니다)

- **주거 판정은 추정**: ASN 귀속과 hosting/proxy 플래그로 판단하며, 네이티브·깨끗함·저위험을 보장하지 않습니다.
- **노드는 쉽게 만료**: VPN Gate는 자원봉사 중계라 언제든 오프라인이 됩니다. 사용 전에 새로고침하세요. GitHub 정기 새로고침은 정시가 보장되지 않아(위 참조) 풀이 예상보다 오래됐을 수 있습니다.
- **ProxyIP는 Cloudflare 호스팅 대상에만 유효**: 대상 사이트가 CF 뒤에 없으면 ProxyIP 출구를 타지 않습니다. 공개 후보는 대부분 데이터센터 대역이라 주거 추정은 참고용입니다.
- **VPN Gate 로그 정책**: 공식적으로 연결 로그를 수개월 보관합니다. 은행, 중요 계정 등 민감한 용도에는 쓰지 마세요.
- **클라이언트 요구 사항**: OpenVPN 착지는 최신 Mihomo 코어(openvpn 아웃바운드 지원)가 필요하고 TCP / IPv4만 됩니다. Shadowrocket/FlClash는 이 착지 방식을 지원하지 않습니다.
- 수집이나 실측이 전부 실패하면 프로그램은 종료 코드 2로 끝나고 기존 산출물을 덮어쓰지 않아, 좋은 풀이 빈 풀로 날아가는 것을 막습니다.
