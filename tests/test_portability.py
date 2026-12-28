"""Mount the kit the two supported ways, in throwaway projects and separate processes."""

import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
IGNORE = shutil.ignore_patterns(".git", ".venv", "*.sqlite3", "staticfiles", "__pycache__", ".env")


def _run(cwd: Path, *args: str, settings: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "LEGACY_", "ADMIN_"))}
    env |= {"DJANGO_SETTINGS_MODULE": settings, "PYTHONPATH": str(cwd)}
    result = subprocess.run(
        [sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, f"{args}\n{result.stdout}\n{result.stderr}"
    return result.stdout


LEGACY_SCHEMA = """
CREATE TABLE products (
    id integer PRIMARY KEY AUTOINCREMENT, sku varchar(50) NOT NULL, price integer NOT NULL,
    created_at datetime NOT NULL, updated_at datetime NOT NULL, updated_by integer);
INSERT INTO products VALUES (1, 'A1', 1000, '2025-01-01 00:00:00', '2025-01-01 00:00:00', 7);
"""

LEGACY_ADMIN = """
from django.contrib import admin
from core.admin import BasePortableAdmin
from apps.legacy_shop.models import Products

@admin.register(Products)
class ProductsAdmin(BasePortableAdmin):
    list_display = ("sku", "price")
"""

LEGACY_SCENARIO = """
import re, sqlite3, django
django.setup()
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client
from core.models import AdminAuditLog

User = get_user_model()
client = Client()
client.force_login(User.objects.create_superuser("root", password="x"))
base = "/ops-admin/legacy_shop/products/"
form = {"sku": "A1", "price": 2000, "updated_by": 7}
assert client.post(base + "1/change/", form).status_code == 302
assert client.post(base + "add/", {**form, "sku": "B2"}).status_code == 302

rows = sqlite3.connect("shop.sqlite3").execute(
    "SELECT sku, price, updated_by, created_at, updated_at FROM products ORDER BY id").fetchall()
assert [r[:3] for r in rows] == [("A1", 2000, 7), ("B2", 2000, 7)], rows
assert rows[0][3].startswith("2025-01-01") and not rows[0][4].startswith("2025-01-01"), rows
assert all(rows[1]), rows
assert set(AdminAuditLog.objects.values_list("action", flat=True)) == {"CREATE", "UPDATE"}

html = client.get("/ops-admin/").content.decode()
assert "/admin/core" not in html.replace("/ops-admin/", "")
links = set(re.findall(r'href="(/ops-admin/[^"#]*)"', html)) - {"/ops-admin/logout/"}
assert base in links
assert {url: 200 for url in links} == {url: client.get(url).status_code for url in links}

manager = User.objects.create_user("ops", password="x", is_staff=True)
manager.groups.add(Group.objects.get(name="OperationsManager"))
client.force_login(manager)
assert client.get(base).status_code == 200
"""


def test_attach_to_another_service_database(tmp_path):
    """Integration guide, mode A: standalone admin on top of an existing database."""
    project = tmp_path / "admin"
    shutil.copytree(ROOT, project, ignore=IGNORE)
    with sqlite3.connect(project / "shop.sqlite3") as db:
        db.executescript(LEGACY_SCHEMA)
    (project / ".env").write_text(
        f"LEGACY_DATABASE_URL=sqlite:///{project / 'shop.sqlite3'}\n"
        "LEGACY_DB_APPS=legacy_shop\nDOMAIN_APPS=apps.legacy_shop\nADMIN_URL_PREFIX=ops-admin/\n"
    )
    app = project / "apps" / "legacy_shop"
    app.mkdir()
    (app / "__init__.py").touch()
    (app / "apps.py").write_text(
        "from django.apps import AppConfig\n\n"
        "class LegacyShopConfig(AppConfig):\n    name = 'apps.legacy_shop'\n"
    )

    settings = "config.settings.local"
    models = _run(project, "manage.py", "inspectdb", "--database=legacy", "products", settings=settings)
    (app / "models.py").write_text(models)
    (app / "admin.py").write_text(LEGACY_ADMIN)

    _run(project, "manage.py", "migrate", settings=settings)
    _run(project, "manage.py", "sync_roles", settings=settings)
    assert "All portability checks passed!" in _run(
        project, "manage.py", "check_portability", settings=settings
    )
    _run(project, "-c", LEGACY_SCENARIO, settings=settings)


HOST_SETTINGS = """
from core.conf import CORE_APPS, CORE_MIDDLEWARE, TEMPLATE_DIR, UNFOLD_APPS, build_unfold_settings

SECRET_KEY = "test"
DEBUG = True
ALLOWED_HOSTS = ["testserver"]
ROOT_URLCONF = "shop.urls"
USE_TZ = True
STATIC_URL = "/static/"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "host.sqlite3"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
HOST_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "accounts",
]
INSTALLED_APPS = [*UNFOLD_APPS, *HOST_APPS, *CORE_APPS]
AUTH_USER_MODEL = "accounts.Member"
MIDDLEWARE = [
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    *CORE_MIDDLEWARE,
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [TEMPLATE_DIR],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
UNFOLD = build_unfold_settings(title="Host")
"""

HOST_URLS = """
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

urlpatterns = [
    path("backoffice/", admin.site.urls),
    path("internal/core/", include("core.api.urls")),
    path("api/v1/shop/", lambda request: HttpResponse("ok")),
]
"""

# Email login and no `username` column at all: the furthest common setup from Django's User
HOST_MODELS = """
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models

class MemberManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save()
        return user

class Member(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    USERNAME_FIELD = "email"
    objects = MemberManager()

class Product(models.Model):
    name = models.CharField(max_length=20)
    created_by = models.ForeignKey(Member, null=True, blank=True, on_delete=models.SET_NULL)
"""

HOST_ADMIN = """
from django.contrib import admin
from core.admin import BasePortableAdmin
from accounts.models import Member, Product

@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ("email",)

admin.site.register(Product, BasePortableAdmin)
"""

HOST_SCENARIO = """
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from accounts.models import Product
from core.models import AdminAuditLog

Member = get_user_model()
boss = Member.objects.create_user("boss@example.com", "x", is_staff=True, is_superuser=True)
client = Client()
client.force_login(boss)
for path in ("", "accounts/member/", "accounts/product/", "auth/group/", "core/adminauditlog/"):
    response = client.get(f"/backoffice/{path}")
    assert response.status_code == 200, (path, response.status_code)
assert "Recent Audit Activity" in client.get("/backoffice/").content.decode()

assert client.post("/backoffice/accounts/product/add/", {"name": "A"}).status_code == 302
assert Product.objects.get().created_by == boss
assert AdminAuditLog.objects.get(action="CREATE").actor_username == "boss@example.com"

# The host sets no DRF defaults (which means AllowAny); core must still protect itself
for path in ("audit-logs/", "settings/", "dashboard/summary/"):
    assert Client().get(f"/internal/core/{path}").status_code in (401, 403), path
login = {"username": "boss@example.com", "password": "x"}
token = Client().post("/internal/core/auth/token/", login).json()["token"]
api = Client(headers={"Authorization": f"Token {token}"})
assert api.get("/internal/core/settings/").status_code == 200

# The allowlist covers admin + core only, never the host's own routes
settings.ADMIN_ALLOWED_IPS = ["10.0.0.1"]
assert client.get("/backoffice/").status_code == 403
assert client.get("/internal/core/settings/").status_code == 403
assert client.get("/api/v1/shop/").status_code == 200
"""


def test_embed_core_in_project_with_custom_user(tmp_path):
    """Integration guide, mode B: `core/` installed into an existing Django project."""
    shutil.copytree(ROOT / "core", tmp_path / "core", ignore=IGNORE)
    for package, files in {
        "shop": {"settings.py": HOST_SETTINGS, "urls.py": HOST_URLS},
        "accounts": {"models.py": HOST_MODELS, "admin.py": HOST_ADMIN},
    }.items():
        (tmp_path / package).mkdir()
        (tmp_path / package / "__init__.py").touch()
        for name, content in files.items():
            (tmp_path / package / name).write_text(content)

    django_admin = ("-m", "django")
    settings = "shop.settings"
    _run(tmp_path, *django_admin, "makemigrations", "accounts", settings=settings)
    _run(tmp_path, *django_admin, "makemigrations", "--check", "core", settings=settings)
    _run(tmp_path, *django_admin, "migrate", settings=settings)
    _run(tmp_path, *django_admin, "sync_roles", settings=settings)
    _run(tmp_path, *django_admin, "check_portability", settings=settings)
    _run(tmp_path, "-c", HOST_SCENARIO, settings=settings)


def test_check_portability_reports_hardcoded_admin_url(tmp_path):
    from core.management.commands.check_portability import find_hardcoded_admin_urls

    (tmp_path / "dashboard.py").write_text('URL = "/admin/shop/order/"\n')
    (tmp_path / "page.html").write_text('<a href="/admin/shop/">x</a>\n')
    assert len(find_hardcoded_admin_urls(tmp_path)) == 2


@pytest.mark.parametrize("sample_app", ["apps.commerce", "apps.erp"])
def test_sample_apps_work_alone(tmp_path, sample_app):
    project = tmp_path / "admin"
    shutil.copytree(ROOT, project, ignore=IGNORE)
    (project / ".env").write_text(f"DOMAIN_APPS={sample_app}\n")
    _run(project, "manage.py", "migrate", settings="config.settings.local")
    _run(project, "manage.py", "check_portability", settings="config.settings.local")
