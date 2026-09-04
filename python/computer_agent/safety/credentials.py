from __future__ import annotations

import json
import os
from typing import Any

try:
    import keyring
except ImportError:
    keyring = None  # type: ignore

DEFAULT_EMAIL_SERVICE = "computer_agent_email"
DEFAULT_ACCOUNT_KEY = "__default_account__"

# In-memory fallback dictionary for test or headless environments
_FALLBACK_KEYRING_STORE: dict[tuple[str, str], str] = {}


def _get_keyring_backend(backend: Any = None) -> Any:
    if backend is not None:
        return backend
    return keyring


def store_email_credentials(
    account: str,
    password: str,
    smtp_host: str = "localhost",
    smtp_port: int = 587,
    imap_host: str = "localhost",
    imap_port: int = 993,
    use_tls: bool = True,
    service_name: str = DEFAULT_EMAIL_SERVICE,
    backend: Any = None,
    set_as_default: bool = True,
) -> bool:
    """Securely stores email server configuration and password in the macOS Keychain."""
    if not account:
        raise ValueError("Account username/email must be provided")

    payload = {
        "account": account,
        "password": password,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "imap_host": imap_host,
        "imap_port": imap_port,
        "use_tls": use_tls,
    }
    serialized = json.dumps(payload)
    kr = _get_keyring_backend(backend)

    success = False
    if kr is not None:
        try:
            kr.set_password(service_name, account, serialized)
            if set_as_default:
                kr.set_password(service_name, DEFAULT_ACCOUNT_KEY, account)
            success = True
        except Exception:
            # Fallback to in-memory store if system keychain is locked or unavailable
            pass

    if not success:
        _FALLBACK_KEYRING_STORE[(service_name, account)] = serialized
        if set_as_default:
            _FALLBACK_KEYRING_STORE[(service_name, DEFAULT_ACCOUNT_KEY)] = account
        success = True

    return success


def get_email_credentials(
    account: str | None = None,
    service_name: str = DEFAULT_EMAIL_SERVICE,
    backend: Any = None,
) -> dict[str, Any] | None:
    """Retrieves email configuration and password from the macOS Keychain."""
    kr = _get_keyring_backend(backend)
    target_account = account

    if not target_account:
        # Try retrieving default account name
        default_acc: str | None = None
        if kr is not None:
            try:
                default_acc = kr.get_password(service_name, DEFAULT_ACCOUNT_KEY)
            except Exception:
                default_acc = None
        if not default_acc:
            default_acc = _FALLBACK_KEYRING_STORE.get((service_name, DEFAULT_ACCOUNT_KEY))
        if not default_acc:
            default_acc = os.environ.get("COMPUTER_AGENT_EMAIL_ACCOUNT")

        target_account = default_acc

    if not target_account:
        return None

    raw: str | None = None
    if kr is not None:
        try:
            raw = kr.get_password(service_name, target_account)
        except Exception:
            raw = None

    if not raw:
        raw = _FALLBACK_KEYRING_STORE.get((service_name, target_account))

    if not raw:
        return None

    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except Exception:
        # If stored as plain password
        return {
            "account": target_account,
            "password": raw,
            "smtp_host": "localhost",
            "smtp_port": 587,
            "imap_host": "localhost",
            "imap_port": 993,
            "use_tls": True,
        }

    return None


def delete_email_credentials(
    account: str,
    service_name: str = DEFAULT_EMAIL_SERVICE,
    backend: Any = None,
) -> bool:
    """Deletes email credentials from macOS Keychain."""
    kr = _get_keyring_backend(backend)
    deleted = False

    if kr is not None:
        try:
            kr.delete_password(service_name, account)
            deleted = True
        except Exception:
            pass

    fallback_key = (service_name, account)
    if fallback_key in _FALLBACK_KEYRING_STORE:
        del _FALLBACK_KEYRING_STORE[fallback_key]
        deleted = True

    default_key = (service_name, DEFAULT_ACCOUNT_KEY)
    if _FALLBACK_KEYRING_STORE.get(default_key) == account:
        del _FALLBACK_KEYRING_STORE[default_key]

    return deleted


def clear_in_memory_credentials() -> None:
    """Clears all in-memory fallback credentials (useful for testing)."""
    _FALLBACK_KEYRING_STORE.clear()
