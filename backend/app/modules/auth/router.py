"""HTTP endpoints for authentication.

There are none yet: logging in, setting a password and 2FA happen between the browser
and Supabase Auth directly. Other modules protect their endpoints with get_current_user
and require_permission from the users module, which use AuthService to check the token.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/auth", tags=["auth"])
