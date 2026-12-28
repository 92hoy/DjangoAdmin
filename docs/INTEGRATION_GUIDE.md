# 기존 서비스(쇼핑몰 / ERP) 이식 및 연동 가이드

이 문서는 운영 중인 쇼핑몰·상품 서비스·ERP 데이터베이스에 **Portable Django Admin**을 최소 공수로 안전하게 부착하기 위한 실전 가이드입니다.

---

## 0. 어떤 방식으로 붙일지 고르기

| 상황 | 방식 |
| --- | --- |
| 대상 서비스가 Django가 아니거나, 코드를 건드리지 않고 DB에만 붙이고 싶다 | **A. 별도 어드민** (1~2장) |
| 대상 서비스가 이미 Django 프로젝트다 | **B. `core/` 넣기** (3장) |

---

## 1. 방식 A: 이식 아키텍처 원칙

운영 중인 DB 스키마를 건드리지 않기 위해 **Admin Core DB(`default`)** 와 **기존 서비스 DB(`legacy`)** 를 물리적/논리적으로 분리합니다.

- `default` DB: `auth`, `sessions`, `admin`, `core_adminauditlog`, `core_systemsetting`
- `legacy` DB: 기존 서비스의 상품·주문·재고·회원 테이블 (`managed = False`)
- `core.db_routers.DomainDatabaseRouter`: `LEGACY_DB_APPS`에 지정된 앱의 모든 읽기/쓰기를 `legacy` DB로 자동 라우팅하며, `LEGACY_DB_ALLOW_MIGRATE=False` 상태에서는 `legacy` DB에 대한 마이그레이션을 원천 차단합니다.

---

## 2. 방식 A: 5단계 이식 절차

### Step 1. 환경 변수 설정 (`.env`)

```dotenv
# Admin Core 전용 DB (신규 경량 DB 권장)
DATABASE_URL=postgres://admin_user:STRONG_PASSWORD@admin-db:5432/portable_admin

# 기존 운영 서비스 DB (가능하면 최소 권한 계정을 사용)
LEGACY_DATABASE_URL=postgres://admin_app_user:STRONG_PASSWORD@legacy-db:5432/shop_prod

# legacy DB로 라우팅할 Django 앱 라벨 (콤마 구분)
LEGACY_DB_APPS=legacy_shop

# 화면에 올릴 도메인 앱 (샘플 앱 대신 내 앱만 사용)
DOMAIN_APPS=apps.legacy_shop

# [중요] 운영 DB 스키마 변경 방지 잠금 - 반드시 False 유지
LEGACY_DB_ALLOW_MIGRATE=False

# 기존 서비스와 세션/CSRF 쿠키 및 URL 경로 충돌 방지
ADMIN_URL_PREFIX=ops-admin/
SESSION_COOKIE_NAME=portable_admin_sessionid
CSRF_COOKIE_NAME=portable_admin_csrftoken

# Django 앞에 있는 리버스 프록시 수 (Nginx 하나면 1). IP 제한과 요청 제한의 기준이 됩니다.
TRUSTED_PROXY_COUNT=1
```

> **Tip:** 리버스 프록시(Nginx 등) 환경에서 같은 도메인을 공유하더라도 쿠키 이름과 URL 프리픽스가 분리되어 있어 기존 서비스의 로그인 세션과 충돌하지 않습니다.

> `DOMAIN_APPS`와 `LEGACY_DB_APPS`는 Step 2에서 앱을 만든 뒤에 켜세요. 앱이 없으면 `manage.py`가 실행되지 않습니다.

### Step 2. 신규 도메인 앱 생성 및 기존 테이블 역공학 (`inspectdb`)

```bash
mkdir -p apps/legacy_shop
python manage.py startapp legacy_shop apps/legacy_shop
python manage.py inspectdb --database=legacy products orders > apps/legacy_shop/models.py
```

`inspectdb`로 생성된 모델은 반드시 아래 두 가지를 점검하세요:

> `inspectdb`는 컬럼을 추측합니다. 기존 서비스의 회원 ID를 담는 정수형 `updated_by` 같은 컬럼은 자동으로 채우지 않고 일반 입력 필드로 남깁니다. 기본값이 없는 `created_at` / `updated_at`은 저장할 때 자동으로 채웁니다.

1. `class Meta:`에 **`managed = False`** 와 정확한 `db_table`이 지정되어 있는지 확인
2. `ForeignKey`에 `on_delete=models.DO_NOTHING` 또는 기존 DB 제약조건에 맞는 옵션 사용
3. `apps/legacy_shop/apps.py`의 `name = "apps.legacy_shop"`으로 수정

### Step 3. 앱 활성화와 역할 동기화

`.env`의 `DOMAIN_APPS`, `LEGACY_DB_APPS`를 켠 뒤 실행합니다. `config/`나 `core/` 코드는 수정하지 않습니다.

```bash
python manage.py migrate       # default DB에만 적용됩니다
```

- **사이드바:** `BasePortableAdmin`으로 등록한 모델이 자동으로 나타납니다. 아이콘은 `sidebar_icon`으로 바꿉니다.
- **REST API:** 앱에 `api/urls.py`가 있으면 `/api/v1/<앱 라벨>/`에 자동으로 연결됩니다.
- **역할 권한:** Step 4까지 마친 뒤 `python manage.py sync_roles`를 실행하면 기본 역할에 새 앱 권한이 들어갑니다. 특정 역할만 넓히려면 앱의 `ready()`에서 `core.rbac.register_role_rules()`를 호출하세요.

### Step 4. `BasePortableAdmin` 상속으로 핵심 기능 즉시 장착

```python
from django.contrib import admin
from core.admin import BasePortableAdmin
from apps.legacy_shop.models import LegacyProduct


@admin.register(LegacyProduct)
class LegacyProductAdmin(BasePortableAdmin):
    list_display = ("sku", "name", "price", "status_badge")
    search_fields = ("sku", "name")
    list_filter = ("status",)
    export_fields = ("sku", "name", "price", "status")

    @admin.display(description="Status")
    def status_badge(self, obj):
        tone = "success" if obj.status == "ACTIVE" else "warning"
        return self.render_badge(obj.status, tone)
```

상속만으로 다음 기능이 자동 적용됩니다:
- `AdminAuditLog` 변경 전/후 Diff 자동 기록 및 민감 필드 마스킹
- `show_full_result_count = False` 등 대용량 레거시 테이블 안전 페이징
- UTF-8 BOM 스트리밍 CSV (한글 Excel 호환) / JSON 다운로드 액션
- 모델에 `is_deleted`, `all_objects`가 있으면 Soft Delete / Restore 자동 활성화 (없으면 자동 비활성화)

### Step 5. 커스텀 대시보드 KPI / 차트 플러그인 등록

`core/` 코드를 수정하지 않고 도메인 앱 내부에서 위젯을 등록할 수 있습니다:

```python
# apps/legacy_shop/dashboard.py
from django.urls import reverse

from core.admin.site import dashboard_registry


def _shop_kpis():
    from apps.legacy_shop.models import LegacyOrder
    return [
        {
            "title": "Today Orders",
            "value": f"{LegacyOrder.objects.count():,}",
            "subtitle": "From legacy production DB",
            "badge": "SHOP",
            "tone": "info",
            "icon": "shopping_bag",
            "url": reverse("admin:legacy_shop_legacyorder_changelist"),
            "permission": "legacy_shop.view_legacyorder",  # 없으면 모든 스태프에게 보입니다
        }
    ]


def register_shop_widgets():
    dashboard_registry.register_kpi("legacy_shop_kpis", _shop_kpis)
```

`register_shop_widgets()`는 `apps/legacy_shop/apps.py`의 `ready()`에서 호출합니다.

마지막으로 `python manage.py check_portability`를 실행해 주소 하드코딩, 라우터, 사이드바 문제를 점검하세요.

---

## 3. 방식 B: 기존 Django 프로젝트에 `core/` 넣기

커스텀 User 모델(이메일 로그인 포함)을 쓰는 프로젝트도 지원합니다. Django 5.2가 필요합니다.

**1) 설치**: `core/` 폴더를 복사하거나 패키지로 설치합니다.

```bash
pip install "git+https://github.com/92hoy/DjangoAdmin.git"
```

> 프로젝트에 이미 `core`라는 앱이 있으면 이름이 충돌합니다. 이 경우 방식 A를 사용하세요.

**2) `settings.py`**

```python
from core.conf import CORE_APPS, CORE_MIDDLEWARE, TEMPLATE_DIR, UNFOLD_APPS, build_unfold_settings

INSTALLED_APPS = [*UNFOLD_APPS, *기존_앱_목록, *CORE_APPS]   # Unfold는 django.contrib.admin보다 앞
MIDDLEWARE = [*기존_미들웨어, *CORE_MIDDLEWARE]              # AuthenticationMiddleware보다 뒤
TEMPLATES[0]["DIRS"].append(TEMPLATE_DIR)
UNFOLD = build_unfold_settings(title="우리 서비스 어드민")

# 선택
ADMIN_ALLOWED_IPS = ["10.0.0.0/8"]
TRUSTED_PROXY_COUNT = 1
```

IP 제한은 어드민과 Core API에만 적용됩니다. 다른 경로도 막으려면 `ADMIN_IP_PROTECTED_PREFIXES`에 추가하세요.

**3) `urls.py`** (API가 필요할 때만)

```python
path("api/admin/core/", include("core.api.urls")),
```

**4) 적용**

```bash
python manage.py migrate
python manage.py sync_roles
python manage.py check_portability
```

기존 `ModelAdmin`은 그대로 동작합니다. 감사 로그, 휴지통, 내보내기가 필요한 모델만 `BasePortableAdmin`으로 바꾸면 됩니다.

---

## 4. 현실적인 이식 주의점 체크리스트

| 점검 항목 | 이유 | 권장 대응 |
| --- | --- | --- |
| `LEGACY_DB_ALLOW_MIGRATE` | 운영 DB에 `migrate`가 실행되면 대형 테이블 락/스키마 충돌 위험 | 항상 `False` 유지, `check_portability`로 검증 |
| 대용량 테이블 `COUNT(*)` | 수백만 행 테이블에서 Admin 목록 조회 시 지연 발생 | `LegacyTableSafeMixin`은 전체 건수 조회를 생략하지만 페이지 계산용 `COUNT(*)` 한 번은 남으므로, 매우 큰 테이블은 커스텀 `paginator` 지정 |
| 크로스 DB 외래키(FK) | `default` DB와 `legacy` DB 간 JOIN/FK 불가 | `core`와 `legacy`, 또는 도메인 앱 간에는 ID/SKU 문자열로 느슨하게 결합 |
| 세션/CSRF 쿠키 충돌 | 동일 도메인 내 기존 서비스 로그아웃/CSRF 오류 유발 | `SESSION_COOKIE_NAME`, `CSRF_COOKIE_NAME`, `ADMIN_URL_PREFIX` 고유 지정 |
| 권한 최소화 | 어드민 계정이 실수로 운영 데이터를 영구 삭제할 위험 | `core/rbac.py`의 `sync_roles`로 역할별 최소 권한(RBAC) 부여 |
| 비밀값 관리 | 퍼블릭/공유 저장소 유출 위험 | `.env` 커밋 금지, `production.py`에서 `DJANGO_SECRET_KEY` 필수 검증 |
| 정적 파일 서빙 | 운영(`DEBUG=False`)에서 CSS/JS 누락 | `collectstatic` + `WhiteNoise` 기본 내장 |
| 이식성 검증 자동화 | 리팩터링 중 `core/` → `apps/` 역방향 의존성 유입 방지 | CI/배포 전 `python manage.py check_portability` 실행 |
| IP/CIDR 접근 제어 | 어드민·API가 외부 공용망에 무방비 노출될 위험 | `ADMIN_ALLOWED_IPS`에 사내/VPN CIDR 지정 (헬스체크 자동 예외). 프록시 뒤라면 `TRUSTED_PROXY_COUNT`를 맞추고, 프록시를 거치지 않는 직접 접속은 방화벽으로 차단 |
| CSV 수식 인젝션 | Excel에서 다운로드한 CSV 실행 시 수식(`=`, `+`, `-`, `@`) 악용 위험 | `export.py`의 `sanitize_csv_cell()`로 자동 이스케이프 |
| API 브루트포스 방어 | 토큰 발급 엔드포인트 무차별 대입 시도 위험 | `API_THROTTLE_AUTH=10/min` + 실패 이력 `AUTH_TOKEN` 감사 로그 기록 |
| 감사 로그 용량 관리 | 장기 운영 시 `core_adminauditlog` 테이블 비대화 | 정기 크론에서 `python manage.py prune_audit_logs --days 90` 실행 |
| 운영 배포 점검 | HSTS/Cookie/Secret 설정 누락 | `manage.py check --deploy --fail-level WARNING` 및 `bandit -r config core apps -ll` 통과 확인 |
