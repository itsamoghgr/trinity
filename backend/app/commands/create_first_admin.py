"""Creates the very first admin and prints their invite link. Run once, after the first migration.

Someone has to be an admin before anyone can approve access requests in the portal.

    docker compose run --rm backend python -m app.commands.create_first_admin \
        --email someone@company.com --full-name "Their Name"
"""

import argparse
import asyncio
import sys

from app.core.configuration import get_settings
from app.core.database import engine, session_factory
from app.core.errors import TrinityError
from app.modules.audit_logs.repository import AuditLogRepository
from app.modules.audit_logs.service import AuditLogService
from app.modules.auth.repository import AuthRepository
from app.modules.auth.service import AuthService
from app.modules.roles.repository import RoleRepository
from app.modules.roles.service import RoleService
from app.modules.users.repository import UserRepository
from app.modules.users.service import UserService


async def create_first_admin(email: str, full_name: str) -> None:
    settings = get_settings()
    async with session_factory() as database_session:
        audit_log_service = AuditLogService(AuditLogRepository(database_session))
        role_service = RoleService(RoleRepository(database_session), audit_log_service)
        auth_service = AuthService(AuthRepository(settings), settings)
        user_service = UserService(UserRepository(database_session), role_service, auth_service, audit_log_service)

        invite = await user_service.create_first_admin(email, full_name)
        await database_session.commit()
    await engine.dispose()

    print(f"Created admin {invite.user.full_name} <{invite.user.email}>.")
    print("Send them this one-time link to set their password:")
    print(invite.invite_link)


def main() -> None:
    argument_parser = argparse.ArgumentParser(description="Create the first Trinity admin.")
    argument_parser.add_argument("--email", required=True)
    argument_parser.add_argument("--full-name", required=True)
    arguments = argument_parser.parse_args()

    try:
        asyncio.run(create_first_admin(arguments.email, arguments.full_name))
    except TrinityError as error:
        print(f"Error: {error.message}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
