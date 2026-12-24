"""#461: a withdrawn recorded-deaths file is not served from the ordinary cache when the store
cannot say which file is newest. The served slot after a restart is tested in
test_restart_after_refusal.py."""

import pytest

from views_crafdapi.managers.dataset_service import DatasetService

pytestmark = pytest.mark.layer2_data

ENTRY = {"file_id": "h1", "source_kind": "legacy"}


def test_when_the_listing_failed_a_kept_history_is_served(monkeypatch):
    monkeypatch.delenv("APPWRITE_CRAFD_QUARANTINED_FILE_IDS", raising=False)
    monkeypatch.delenv("APPWRITE_CRAFD_APPROVED_FILE_IDS", raising=False)
    assert DatasetService._legacy_identity_ok("historical", ENTRY, None)
    assert DatasetService._identity_ok("historical", ENTRY, None, manifest_known=False)


def test_when_the_listing_failed_a_withdrawn_history_is_not_served(monkeypatch):
    monkeypatch.setenv("APPWRITE_CRAFD_QUARANTINED_FILE_IDS", "x9, h1")
    assert not DatasetService._legacy_identity_ok("historical", ENTRY, None)
    assert not DatasetService._identity_ok("historical", ENTRY, None, manifest_known=False)


def test_when_the_listing_failed_a_history_off_the_approval_list_is_not_served(monkeypatch):
    monkeypatch.setenv("APPWRITE_CRAFD_APPROVED_FILE_IDS", "mani_A,h2")
    assert not DatasetService._legacy_identity_ok("historical", ENTRY, None)
    assert not DatasetService._identity_ok("historical", ENTRY, None, manifest_known=False)
