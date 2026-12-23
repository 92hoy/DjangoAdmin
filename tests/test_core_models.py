"""Unit tests for core models, soft-delete lifecycle, and SystemSetting typing."""

import pytest

from apps.commerce.models import Product
from core.models import SystemSetting


@pytest.mark.django_db
def test_soft_delete_and_restore(sample_product):
    assert Product.objects.filter(pk=sample_product.pk).exists()
    assert Product.all_objects.filter(pk=sample_product.pk).exists()

    sample_product.soft_delete()
    assert not Product.objects.filter(pk=sample_product.pk).exists()
    assert Product.all_objects.filter(pk=sample_product.pk).exists()
    assert Product.all_objects.deleted().filter(pk=sample_product.pk).exists()

    sample_product.restore()
    assert Product.objects.filter(pk=sample_product.pk).exists()
    assert sample_product.deleted_at is None


@pytest.mark.django_db
def test_queryset_delete_is_soft_delete(sample_product):
    Product.objects.filter(pk=sample_product.pk).delete()
    assert Product.objects.count() == 0
    assert Product.all_objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("key", "raw", "vtype", "expected"),
    [
        ("test.str", "hello", SystemSetting.ValueType.STRING, "hello"),
        ("test.int", "42", SystemSetting.ValueType.INTEGER, 42),
        ("test.bool.true", "true", SystemSetting.ValueType.BOOLEAN, True),
        ("test.bool.false", "0", SystemSetting.ValueType.BOOLEAN, False),
        ("test.json", '{"enabled": true, "limit": 5}', SystemSetting.ValueType.JSON, {"enabled": True, "limit": 5}),
    ],
)
def test_system_setting_typed_values(key, raw, vtype, expected):
    SystemSetting.objects.create(key=key, value=raw, value_type=vtype)
    assert SystemSetting.get_value(key) == expected


@pytest.mark.django_db
def test_system_setting_fallback_default():
    assert SystemSetting.get_value("missing.key", default="fallback") == "fallback"
    SystemSetting.objects.create(key="bad.int", value="not-an-int", value_type=SystemSetting.ValueType.INTEGER)
    assert SystemSetting.get_value("bad.int", default=99) == 99
