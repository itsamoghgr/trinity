"""Builds the Mac accounts repository and service. One service for the whole node-agent: it remembers what
went wrong with each account, and when each home folder was last measured (the loop and the endpoint share it)."""

from functools import lru_cache

from app.core.configuration import get_settings
from app.modules.mac_accounts.repository import MacAccountRepository
from app.modules.mac_accounts.service import MacAccountService


@lru_cache
def get_mac_account_service() -> MacAccountService:
    settings = get_settings()
    return MacAccountService(MacAccountRepository(settings), settings.mac_accounts_interval_in_seconds)
