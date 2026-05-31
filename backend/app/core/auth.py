import firebase_admin
from firebase_admin import auth
from dotenv import load_dotenv
from fastapi import HTTPException, Request, status
import logging

logger = logging.getLogger(__name__)


def initialize_firebase():
    load_dotenv()
    if not firebase_admin._apps:
        firebase_admin.initialize_app()


async def get_current_uid(request: Request) -> str:
    """FastAPI dependency. Validates Firebase ID token and returns Firebase UID.
    NEVER accept user_id from request body or path params — only from verified JWT.
    """
    raw_header = request.headers.get("Authorization")

    if raw_header is None:
        logger.warning("auth header missing")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = raw_header.removeprefix("Bearer ").strip()
    try:
        decoded = auth.verify_id_token(token, check_revoked=True)
        logger.info("auth token verified", extra={"uid": decoded["uid"]})
        return decoded["uid"]
    except auth.ExpiredIdTokenError:
        logger.warning("auth token verification failed", extra={"error_class": "ExpiredIdTokenError"})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.RevokedIdTokenError:
        logger.warning("auth token verification failed", extra={"error_class": "RevokedIdTokenError"})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.UserDisabledError:
        logger.warning("auth token verification failed", extra={"error_class": "UserDisabledError"})
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )
    except auth.InvalidIdTokenError:
        logger.warning("auth token verification failed", extra={"error_class": "InvalidIdTokenError"})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as exc:
        logger.warning(
            "auth token verification failed",
            extra={"error_class": type(exc).__name__},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
