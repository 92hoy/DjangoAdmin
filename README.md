<div align="center">

# Portable Django Admin

**어떤 쇼핑몰 · 상품 페이지 · ERP에도 최소 공수로 붙일 수 있도록 설계된 이식성/확장성 중심 Django Admin 스타터 킷**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2%20LTS-092E20?logo=django&logoColor=white)
![Django Unfold](https://img.shields.io/badge/UI-Django%20Unfold-4F46E5)
![DRF](https://img.shields.io/badge/API-DRF%20%2B%20OpenAPI%203-A30000)
![Tests](https://img.shields.io/badge/Tests-pytest-10B981)
![Bandit](https://img.shields.io/badge/Security-Bandit%20Clean-0EA5E9)
![Ruff](https://img.shields.io/badge/Lint-Ruff%20Clean-D7FF64?logo=ruff&logoColor=black)

</div>

---

## 프로젝트 개요

이미 운영 중인 서비스(쇼핑몰, 커머스 백오피스, 물류/ERP 등)에 어드민을 새로 붙여야 할 때 **매번 감사 로그, 권한 관리(RBAC), 엑셀 다운로드, 소프트 삭제, 멀티 DB 라우팅, REST API, 대시보드를 처음부터 다시 만드는 공수**를 없애기 위해 제작한 범용 Django Admin 템플릿입니다.

### 핵심 설계 원칙

1. **Core / Domain 완전 분리**: 서비스에 무관한 **어드민 코어(`core/`)** 는 도메인 앱(`apps/`)을 절대 import 하지 않습니다. (`check_portability` 커맨드로 자동 검증)
2. **플러그인형 확장**: 새 도메인 앱은 `BaseDomainModel`, `BasePortableAdmin`, `AuditedModelViewSetMixin`, `dashboard_registry`, `demo_seed_registry`만 상속/등록하면 즉시 어드민·API·대시보드·목데이터 시딩까지 연결됩니다.
3. **기존 운영 DB 안전 보호**: `DomainDatabaseRouter` + `LEGACY_DB_ALLOW_MIGRATE=False` 잠금으로 기존 DB 스키마를 절대 건드리지 않습니다.
4. **충돌 방지 격리**: `ADMIN_URL_PREFIX`, `SESSION_COOKIE_NAME`, `CSRF_COOKIE_NAME`을 환경 변수로 분리하여 동일 도메인 내 기존 서비스와 안전하게 공존합니다.

---

## 미리보기 (Screenshots)

### 1. 통합 운영 대시보드 (`/admin/`)
KPI 카드, Chart.js 실시간 차트, 런타임/레거시 DB 연결 상태, 최근 감사 로그 피드가 하나의 화면에 통합됩니다.

![Dashboard](docs/images/dashboard.png)

### 2. 상품 관리 목록 (`BasePortableAdmin` 적용 화면)
상태 배지, 재고 부족 알림, 필터, 검색, 일괄 상태 변경, CSV(한글 Excel UTF-8 BOM)/JSON 내보내기, Soft Delete/복구가 기본 제공됩니다.

![Product List](docs/images/product_list.png)

### 3. 불변 감사 로그 (`/admin/core/adminauditlog/`)
모든 생성/수정/삭제/내보내기/일괄 작업 이력과 변경 전·후 JSON Diff(민감 필드 자동 마스킹)를 읽기 전용으로 조회합니다.

![Audit Log](docs/images/audit_log.png)

### 4. OpenAPI / Swagger UI (`/api/docs/`)
Core · Commerce · ERP 전 도메인 REST API 문서가 자동 생성됩니다.

![API Docs](docs/images/api_docs.png)

---

## 기술 스택 (Tech Stack)

| 영역 | 기술 | 선정 이유 |
| --- | --- | --- |
| **Framework** | Python 3.12 · Django 5.2 LTS | 검증된 ORM, Admin 생태계, 안정적인 보안 패치 |
| **Admin UI** | `django-unfold` (Tailwind + Material Icons) | 기본 Django Admin을 모던 SaaS 백오피스 UX로 전환 |
| **Charts** | Chart.js 4.4 | 플러그인 레지스트리 데이터로 대시보드 차트 즉시 렌더링 |
| **REST API** | Django REST Framework · `django-filter` | 필터/검색/정렬/페이지네이션 표준화 |
| **API Docs** | `drf-spectacular` (OpenAPI 3.0) | Swagger UI 및 ReDoc 자동 생성 |
| **Config** | `django-environ` | `.env` 기반 환경 분리, 멀티 DB URL 파싱 |
| **Static Files** | WhiteNoise | 별도 정적 서버 없이도 `DEBUG=False` 환경 서빙 지원 |
| **QA / Lint** | `pytest` · `pytest-django` · `ruff` | 빠른 단위/통합 테스트 및 일관된 코드 스타일 검증 |
| **Container** | Docker · Docker Compose | 어디서나 동일한 원커맨드 실행 환경 |

---

## 아키텍처 (Architecture)

```mermaid
flowchart TB
    Client["운영자 브라우저 / 외부 시스템"] --> URLs["config/urls.py<br/>(조건부 라우팅 · PREFIX 격리)"]
    URLs --> AdminUI["Django Unfold Admin<br/>(/admin/)"]
    URLs --> RESTAPI["DRF REST API & Swagger<br/>(/api/v1/, /api/docs/)"]

    AdminUI --> Core["Admin Core (core/)<br/>BasePortableAdmin · AuditLog · SystemSetting<br/>SoftDelete · Streaming Export · RBAC<br/>DashboardRegistry · DemoSeedRegistry"]
    RESTAPI --> Core

    Commerce["Commerce Sample (apps/commerce/)<br/>Category · Product · Order"] -.->|"상속 / 위젯 등록"| Core
    ERP["ERP Sample (apps/erp/)<br/>Supplier · Warehouse · InventoryTx"] -.->|"상속 / 위젯 등록"| Core

    Core --> Router["core/db_routers.py<br/>DomainDatabaseRouter"]
    Router --> DefaultDB[("default DB<br/>(Core · Auth · AuditLog · Sessions)")]
    Router --> LegacyDB[("legacy DB (Optional)<br/>(기존 쇼핑몰/ERP DB · migrate 잠금)")]
```

> `apps/commerce`와 `apps/erp`는 서로를 전혀 import하지 않습니다. (`InventoryTransaction.sku`도 FK 대신 느슨한 문자열 키를 사용)  
> 두 샘플 앱을 `DOMAIN_APPS`에서 제거해도 `core/`와 사이드바는 에러 없이 정상 기동됩니다.

---

## 데이터베이스 구조 (ERD)

```mermaid
erDiagram
    AUTH_USER ||--o{ ADMIN_AUDIT_LOG : "actor"
    AUTH_USER ||--o{ SYSTEM_SETTING : "updated_by"

    CATEGORY ||--o{ CATEGORY : "parent"
    CATEGORY ||--o{ PRODUCT : "category"
    ORDER ||--|{ ORDER_ITEM : "items"
    PRODUCT ||--o{ ORDER_ITEM : "product"

    WAREHOUSE ||--o{ INVENTORY_TRANSACTION : "warehouse"
    SUPPLIER ||--o{ INVENTORY_TRANSACTION : "supplier"

    ADMIN_AUDIT_LOG {
        bigint id PK
        string action
        string actor_username
        string app_label
        string model_name
        string object_id
        json changes
        inet ip_address
        datetime created_at
    }

    SYSTEM_SETTING {
        bigint id PK
        string key UK
        text value
        string value_type
        boolean is_public
    }

    PRODUCT {
        bigint id PK
        string sku UK
        string name
        decimal price
        int stock_quantity
        string status
        boolean is_deleted
    }

    ORDER {
        bigint id PK
        string order_number UK
        string customer_name
        string status
        decimal total_amount
        datetime ordered_at
        boolean is_deleted
    }

    INVENTORY_TRANSACTION {
        bigint id PK
        string reference_no UK
        string sku "Loose coupling (no FK)"
        string tx_type
        int quantity
        decimal unit_cost
        datetime transacted_at
    }
```

---

## 프로젝트 디렉토리 구조

```text
DjangoAdmin/
├── config/                    # 프로젝트 설정, URL 라우팅, DOMAIN_APPS 설정
│   ├── settings/
│   │   ├── base.py            # 공통 설정 (Unfold, DRF, 동적 사이드바, 쿠키 격리)
│   │   ├── local.py           # 로컬 개발 환경
│   │   └── production.py      # 운영 보안 강화 (SECRET_KEY 필수, Secure Cookie, HSTS)
│   └── urls.py                # DOMAIN_APPS의 api/urls.py 자동 마운트
├── core/                      # [핵심] 서비스 독립적 어드민 코어 (apps/ import 금지)
│   ├── conf.py                # 다른 프로젝트 settings에서 쓰는 이식용 설정 모음
│   ├── db_routers.py          # DomainDatabaseRouter (레거시 DB 안전 분리)
│   ├── domains.py             # 설치된 도메인 앱 자동 탐색
│   ├── admin/
│   │   ├── mixins.py          # Audit, SoftDelete, Export, LegacySafe, Badge 믹스인
│   │   ├── base.py            # BasePortableAdmin 통합 베이스 클래스
│   │   ├── navigation.py      # 등록된 모델 기반 사이드바 자동 생성
│   │   ├── site.py            # DashboardRegistry & Unfold callback
│   │   └── admin_views.py     # AdminAuditLog(읽기 전용), SystemSetting, User/Group
│   ├── api/                   # HealthCheck, AuditLog, Setting, Dashboard Summary API
│   ├── management/commands/
│   │   ├── sync_roles.py      # 선언형 RBAC 그룹/권한 멱등 동기화
│   │   ├── check_portability.py # 아키텍처 분리 및 이식 안전성 자동 검증
│   │   └── seed_demo.py       # DemoSeedRegistry 기반 목데이터 생성
│   ├── services/
│   │   ├── tracking.py        # 작성자/시각 자동 기록 (레거시 컬럼 안전 처리)
│   │   ├── audit.py           # Diff 계산 + 민감 필드 마스킹 감사 로그 서비스
│   │   └── export.py          # UTF-8 BOM 스트리밍 CSV / JSON 다운로드 서비스
│   ├── templates/admin/index.html # 커스텀 통합 대시보드 템플릿
│   ├── fixtures/mock_data.json # dumpdata로 추출된 재사용 가능 샘플 픽스처
│   ├── middleware.py          # contextvars 기반 요청 컨텍스트 (Actor/IP/UA)
│   ├── models.py              # BaseDomainModel, SoftDelete, AdminAuditLog, SystemSetting
│   ├── rbac.py                # 5종 기본 역할 프리셋 (SuperAdmin ~ Auditor)
│   └── seed.py                # 플러그인형 DemoSeedRegistry
├── apps/                      # [플러그인] 샘플 도메인 앱 (언제든 교체/제거 가능)
│   ├── commerce/              # 쇼핑몰 샘플: Category, Product, Order, OrderItem
│   └── erp/                   # ERP 샘플: Supplier, Warehouse, InventoryTransaction
├── docs/
│   ├── INTEGRATION_GUIDE.md   # 기존 쇼핑몰/ERP DB 이식 실전 메뉴얼
│   └── images/                # README용 실제 실행 화면 스크린샷
├── tests/                     # pytest 단위/통합/보안/안정성/이식 테스트
├── Dockerfile                 # Non-root 유저 + HEALTHCHECK 하드닝
├── docker-compose.yml         # 로컬 개발 실행용
├── docker-compose.prod.yml    # 운영 스택 (Gunicorn + PostgreSQL 16 + Redis 7)
├── requirements-prod.txt
├── .env.example
└── pyproject.toml
```

---

## 빠른 시작 (Quick Start)

### 1. 저장소 클론 및 가상환경 설정

```bash
git clone https://github.com/92hoy/DjangoAdmin.git
cd DjangoAdmin

# Python 3.12 가상환경 생성 및 활성화
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 패키지 설치
pip install -r requirements.txt
```

### 2. 환경 변수 준비

```bash
cp .env.example .env
```

> 기본값으로 SQLite를 사용하므로 로컬 실행 시 별도 DB 설치 없이 바로 기동됩니다.

### 3. DB 마이그레이션 및 목데이터/역할 시딩

```bash
python manage.py migrate
python manage.py seed_demo      # sync_roles + 샘플 데이터 + 데모 계정 생성
```

> (선택) `seed_demo` 대신 픽스처 파일만 로드하려면:  
> `python manage.py loaddata core/fixtures/mock_data.json`

### 4. 서버 실행

```bash
python manage.py runserver
```

### 5. Docker Compose로 실행하기

```bash
# 로컬 개발용 (SQLite + 자동 시딩)
docker compose up --build

# 운영 스택 (Gunicorn + PostgreSQL 16 + Redis 7)
# .env에 POSTGRES_PASSWORD, DJANGO_SECRET_KEY(50자 이상), DJANGO_ALLOWED_HOSTS 설정 필수
docker compose -f docker-compose.prod.yml up --build -d
```

---

## 접속 주소 및 로컬 데모 계정

### 주요 URL

| 기능 | 주소 | 설명 |
| --- | --- | --- |
| **Admin 대시보드** | http://127.0.0.1:8000/admin/ | 통합 KPI, 차트, 최근 감사 로그, 모듈 관리 |
| **Swagger UI** | http://127.0.0.1:8000/api/docs/ | 인터랙티브 OpenAPI 문서 및 API 테스트 |
| **ReDoc** | http://127.0.0.1:8000/api/redoc/ | 읽기 전용 REST API 명세 |
| **OpenAPI Schema** | http://127.0.0.1:8000/api/schema/ | 원본 OpenAPI 3.0 YAML/JSON 스키마 |
| **Health Check** | http://127.0.0.1:8000/api/v1/health/ | DB / 레거시 DB / 캐시 연결 상태 확인 (인증 불필요) |

### 로컬 데모 계정 (`seed_demo` 생성)

> **주의:** 아래 계정은 **로컬 개발/데모 전용**입니다. 운영 환경에서는 절대 `seed_demo`를 실행하지 마세요.

| 역할 (RBAC Group) | ID | 비밀번호 | 권한 범위 |
| --- | --- | --- | --- |
| `SuperAdmin` | `admin` | `admin1234!` | 코어 및 전체 도메인 모든 권한 |
| `OperationsManager` | `ops_manager` | `demo1234!` | 커머스/ERP 운영 및 감사 로그/설정 열람 |
| `Auditor` | `auditor` | `demo1234!` | 감사 로그·설정·도메인 전체 읽기 전용 |

---

## Core 내장 핵심 모듈 (v1.2)

| 모듈 | 주요 기능 |
| --- | --- |
| **`AuditLoggingMixin` / `audit.py`** | `CREATE`, `UPDATE`(필드별 Diff), `DELETE`, `SOFT_DELETE`, `RESTORE`, `EXPORT`, `BULK_ACTION`, `SECURITY_BLOCK`, `AUTH_TOKEN` 자동 기록. 민감 필드 `***MASKED***` 마스킹 |
| **`AdminIPAllowlistMiddleware`** | `ADMIN_ALLOWED_IPS`에 IP/CIDR 지정 시 어드민과 API 접근 통제 (헬스체크 예외, 차단 시 `SECURITY_BLOCK` 기록). 프록시 뒤라면 `TRUSTED_PROXY_COUNT`를 실제 프록시 수로 설정해야 하며, 기본값 0은 `X-Forwarded-For`를 무시 |
| **`RequestContextMiddleware`** | `contextvars` 기반 Actor/IP/UA 추적 + 모든 응답에 **`X-Request-ID`** 상관관계 ID 부여(업스트림 헤더 검증 후 재사용) |
| **`TokenObtainView` / `TokenRevokeView`** | Staff 관리자 전용 API 토큰 발급·폐기 (`ScopedRateThrottle` 적용, 감사 로그에 토큰 원문 미저장) |
| **`SoftDeleteMixin` / `SoftDeleteAdminMixin`** | `is_deleted`, `deleted_at`, `soft_delete()`, `restore()`, `all_objects.deleted()`/`.alive()`. 상세 화면 삭제 버튼과 `delete()`도 휴지통 이동이며, 영구 삭제는 코드에서 `hard_delete()`로만 가능. Admin 필터(`Active`/`Deleted`/`All`) 및 복구 지원 |
| **`ExportMixin` / `export.py`** | `StreamingHttpResponse` + 한글 Excel **UTF-8 BOM** + **CSV Formula Injection(DDE) 방어**(`=`, `+`, `-`, `@`, `\t`, `\r` 자동 이스케이프) |
| **`LegacyTableSafeMixin`** | `show_full_result_count = False`, `list_per_page = 30`, `list_max_show_all = 200`으로 대용량 레거시 테이블 지연 방지 |
| **`SystemSetting` (캐시 내장)** | 타입 변환 조회(`get_value`) + 캐시(TTL 300s, `REDIS_URL` 설정 시 Redis) 및 `save()`/`delete()` 시 즉시 무효화. `is_secret`이거나 키 이름이 비밀값처럼 보이면 화면·API·내보내기·감사 로그에서 마스킹 |
| **`prune_audit_logs`** | 오래된 감사 로그 보관주기 관리 (`python manage.py prune_audit_logs --days 90 --dry-run`) |
| **`DashboardRegistry`** | `core/` 수정 없이 도메인 앱에서 `register_kpi()` / `register_chart()`로 위젯 동적 등록 |
| **`core/rbac.py` + `sync_roles`** | `SuperAdmin`, `OperationsManager`, `CatalogEditor`, `CSViewer`, `Auditor` 5개 역할 프리셋 멱등 동기화. 새 도메인 앱에도 자동 적용되며 `register_role_rules()`로 확장 |
| **`AuditedModelViewSetMixin`** | DRF `ModelViewSet`에 어드민과 같은 모델 권한 검사, 감사 로그, `created_by` / `updated_by` 자동 추적 연결 |

---

## REST API 엔드포인트

> `/api/v1/health/`와 `/api/v1/core/auth/token/`을 제외한 모든 API는 Staff 세션 또는 `Authorization: Token <KEY>` 인증이 필요하고, 모델 API는 어드민과 같은 `view`/`add`/`change`/`delete` 권한을 검사합니다.  
> 기본 Rate Limit: `anon 30/min`, `user 120/min`, `auth_token 10/min` (`.env`에서 조정 가능)

| Method | Endpoint | 설명 | 태그 |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health/` | 서비스·DB·레거시 DB·캐시 헬스체크 (Public) | System |
| `POST` | `/api/v1/core/auth/token/` | Staff 관리자 API 토큰 발급 (Rate-limited) | Core |
| `POST` | `/api/v1/core/auth/token/revoke/` | 호출자 API 토큰 즉시 폐기 | Core |
| `GET` | `/api/v1/core/dashboard/summary/` | 등록된 전체 KPI, 차트, 시스템 상태 JSON | Core |
| `GET` | `/api/v1/core/audit-logs/` | 불변 감사 로그 조회 (읽기 전용, 쓰기 405 차단) | Core |
| `GET/POST/PATCH/DELETE` | `/api/v1/core/settings/` | 런타임 시스템 설정 CRUD (감사 로그 + 캐시 무효화) | Core |
| `GET/POST/PATCH/DELETE` | `/api/v1/commerce/categories/` | 상품 카테고리 CRUD | Commerce |
| `GET/POST/PATCH/DELETE` | `/api/v1/commerce/products/` | 상품 SKU CRUD | Commerce |
| `GET/POST/PATCH/DELETE` | `/api/v1/commerce/orders/` | 주문 및 주문 상품 CRUD | Commerce |
| `GET/POST/PATCH/DELETE` | `/api/v1/erp/suppliers/` | 공급사 마스터 CRUD | ERP |
| `GET/POST/PATCH/DELETE` | `/api/v1/erp/warehouses/` | 물류창고 CRUD | ERP |
| `GET/POST/PATCH/DELETE` | `/api/v1/erp/inventory-transactions/` | 입출고/조정 재고 원장 CRUD | ERP |

---

## 테스트 · 보안 · 안정성 검증

```bash
# 1. 전체 테스트 (단위 + 통합 + 보안 + 안정성 + 이식)
pytest -v

# 2. 코드 린트 및 스타일 검증
ruff check .

# 3. 정적 보안 취약점 스캔 (Bandit)
bandit -r config core apps -ll -q

# 4. Django 시스템 & 배포 보안 체크 (경고 0건 목표)
python manage.py check
DJANGO_SETTINGS_MODULE=config.settings.production \
  DJANGO_SECRET_KEY="$(python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())')" \
  DJANGO_ALLOWED_HOSTS=admin.example.com \
  python manage.py check --deploy --fail-level WARNING

# 5. 아키텍처 분리 및 이식 안전성 자동 검증
python manage.py check_portability
```

---

## 기존 서비스(쇼핑몰/ERP) 이식 가이드

다른 서비스의 DB에 별도 어드민으로 붙이는 방식(A)과 기존 Django 프로젝트에 `core/`를 넣는 방식(B)을 모두 지원하며, 두 방식 모두 `tests/test_portability.py`가 실제 프로젝트를 만들어 검증합니다. 절차와 주의점은 [docs/INTEGRATION_GUIDE.md](docs/INTEGRATION_GUIDE.md)에서 확인할 수 있습니다.

---

## 보안 및 퍼블릭 저장소 운영 수칙

- `.env`, `db.sqlite3`, `.venv/`, `staticfiles/`, `__pycache__/`는 `.gitignore`로 원천 제외되어 있습니다.
- `config/settings/production.py`에서는 `DJANGO_SECRET_KEY`와 `DJANGO_ALLOWED_HOSTS`가 환경 변수에 없으면 기동을 거부합니다.
- 운영 환경 배포 시 반드시 `DJANGO_SETTINGS_MODULE=config.settings.production`을 지정하고 강력한 랜덤 시크릿 키를 설정하세요.