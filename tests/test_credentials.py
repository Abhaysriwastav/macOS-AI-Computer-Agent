from __future__ import annotations

import pytest
from computer_agent.safety.credentials import (
    clear_in_memory_credentials,
    delete_email_credentials,
    get_email_credentials,
    store_email_credentials,
)


class MockKeyringBackend:
    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}

    def set_password(self, service: str, username: str, password: str) -> None:
        self.store[(service, username)] = password

    def get_password(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) in self.store:
            del self.store[(service, username)]


def test_store_and_get_email_credentials() -> None:
    backend = MockKeyringBackend()
    clear_in_memory_credentials()

    stored = store_email_credentials(
        account="user@example.com",
        password="supersecretpassword",
        smtp_host="smtp.example.com",
        smtp_port=465,
        imap_host="imap.example.com",
        imap_port=993,
        use_tls=True,
        backend=backend,
    )
    assert stored is True

    # Retrieve specifying account
    creds = get_email_credentials(account="user@example.com", backend=backend)
    assert creds is not None
    assert creds["account"] == "user@example.com"
    assert creds["password"] == "supersecretpassword"
    assert creds["smtp_host"] == "smtp.example.com"
    assert creds["smtp_port"] == 465

    # Retrieve default account
    default_creds = get_email_credentials(backend=backend)
    assert default_creds is not None
    assert default_creds["account"] == "user@example.com"

    # Delete credentials
    deleted = delete_email_credentials("user@example.com", backend=backend)
    assert deleted is True

    # After deletion, should return None
    assert get_email_credentials(account="user@example.com", backend=backend) is None


def test_fallback_in_memory_credentials() -> None:
    clear_in_memory_credentials()

    class FailingBackend:
        def set_password(self, service: str, username: str, password: str) -> None:
            raise RuntimeError("Keychain locked")

        def get_password(self, service: str, username: str) -> str | None:
            raise RuntimeError("Keychain locked")

        def delete_password(self, service: str, username: str) -> None:
            raise RuntimeError("Keychain locked")

    failing = FailingBackend()

    # Even if system keychain errors, fallback keeps operating
    stored = store_email_credentials("backup@example.com", "pass123", backend=failing)
    assert stored is True

    creds = get_email_credentials("backup@example.com", backend=failing)
    assert creds is not None
    assert creds["account"] == "backup@example.com"
    assert creds["password"] == "pass123"

    delete_email_credentials("backup@example.com", backend=failing)
    assert get_email_credentials("backup@example.com", backend=failing) is None
