import base64
import hashlib
import hmac
import json
import re
import time
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Header, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.user import User
from app.services.otp_service import OtpService

router = APIRouter(prefix="/auth", tags=["Authentication & Personnel Management"])

AUTH_SECRET = "sern-jwt-dispatch-secret-2026-key"


def hash_password(password: str) -> str:
    """Hashes password with application salt."""
    return hashlib.sha256(f"sern-salt-2026-{password}".encode()).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies plain password matches stored hash."""
    return hmac.compare_digest(hash_password(plain_password), hashed_password)


def create_access_token(payload: dict, expires_in_seconds: int = 86400) -> str:
    """Creates a signed, URL-safe JWT access token using HMAC-SHA256."""
    header = {"alg": "HS256", "typ": "JWT"}
    body = {**payload, "exp": int(time.time()) + expires_in_seconds, "iat": int(time.time())}
    h_b64 = base64.urlsafe_b64encode(json.dumps(header).encode()).decode().rstrip("=")
    b_b64 = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    signing_input = f"{h_b64}.{b_b64}".encode()
    signature = hmac.new(AUTH_SECRET.encode(), signing_input, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return f"{h_b64}.{b_b64}.{sig_b64}"


def decode_access_token(token: str) -> Optional[dict]:
    """Validates signature and expiration of JWT access token."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            return None
        h_b64, b_b64, sig_b64 = parts
        signing_input = f"{h_b64}.{b_b64}".encode()
        expected_sig = hmac.new(AUTH_SECRET.encode(), signing_input, hashlib.sha256).digest()
        pad = len(sig_b64) % 4
        sig_bytes = base64.urlsafe_b64decode(sig_b64 + ("=" * (4 - pad) if pad else ""))
        if not hmac.compare_digest(sig_bytes, expected_sig):
            return None
        pad_b = len(b_b64) % 4
        body_json = base64.urlsafe_b64decode(b_b64 + ("=" * (4 - pad_b) if pad_b else "")).decode()
        body = json.loads(body_json)
        if body.get("exp", 0) < time.time():
            return None
        return body
    except Exception:
        return None


def get_current_user(authorization: Optional[str] = Header(None)) -> Optional[dict]:
    """
    Extracts and validates JWT Bearer token from request Authorization header.
    Returns decoded user payload, or None if no valid token provided.
    """
    if not authorization:
        return None
    parts = authorization.strip().split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return decode_access_token(parts[1])
    return None


def require_roles(*allowed_roles: str):
    """
    Role-based access control dependency.
    If Authorization header with valid JWT is provided, checks if user's role is in allowed_roles.
    Throws HTTP 403 Forbidden if user role is unauthorized (e.g. Public Citizen attempting dispatch/preemption).
    """
    def checker(authorization: Optional[str] = Header(None)):
        if not authorization:
            return None
        parts = authorization.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            user = decode_access_token(parts[1])
            if user:
                role = user.get("role")
                if role and role not in allowed_roles:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Access denied: Role '{role}' is not authorized to perform this operational action."
                    )
                return user
        return None
    return checker


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    username: Optional[str] = None
    role: Optional[str] = "Ambulance Staff"
    credential_id: Optional[str] = None


class VerifyEmailOtpRequest(BaseModel):
    email: Optional[str] = None
    identifier: Optional[str] = None
    otp: str


class ResendEmailOtpRequest(BaseModel):
    email: Optional[str] = None
    identifier: Optional[str] = None
    purpose: str = "SIGNUP"


class LoginRequest(BaseModel):
    email: Optional[str] = None
    identifier: Optional[str] = None
    password: str
    role: Optional[str] = None


class SendOtpRequest(BaseModel):
    phone: str
    email: str
    purpose: Optional[str] = "LOGIN"


class VerifyOtpRequest(BaseModel):
    identifier: str
    otp: str
    role: Optional[str] = "Administrator"
    name: Optional[str] = None


USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{3,30}$")


def _validate_signup_payload(payload: RegisterRequest, db: Session) -> dict:
    """Validates signup fields, enforces unique username & email and >= 8 char password rule."""
    clean_username: Optional[str] = None
    if payload.username is not None and payload.username.strip():
        clean_username = payload.username.strip().lstrip("@").lower()
        if not USERNAME_PATTERN.match(clean_username):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username must be 3-30 characters and contain only letters, numbers, '.', '_', or '-'."
            )
        existing_username = (
            db.query(User)
            .filter(func.lower(User.username) == clean_username)
            .first()
        )
        if existing_username:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Username '@{clean_username}' is already taken. Please choose another username."
            )

    clean_email = (payload.email or "").strip().lower()
    if not clean_email or "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid email address is required."
        )

    clean_name = (payload.name or "").strip()
    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Full name is required (minimum 2 characters)."
        )

    if not payload.password or len(payload.password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters."
        )

    if len(payload.password) > 64:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must not exceed 64 characters."
        )

    existing = db.query(User).filter(User.email == clean_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account is already registered with this email. Please log in directly."
        )

    role = payload.role or "Ambulance Staff"
    clean_cred = (payload.credential_id or "").strip()
    if role == "Administrator":
        expected_passcode = "ADMIN-HQ-2026"
        if clean_cred and clean_cred != expected_passcode:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid HQ Security Passcode for Administrator registration."
            )

    return {
        "username": clean_username,
        "name": clean_name,
        "email": clean_email,
        "password_hash": hash_password(payload.password),
        "role": role,
        "credential_id": clean_cred,
    }


def _resolve_user_by_identifier(identifier_or_email: Optional[str], db: Session) -> Optional[User]:
    """Resolves a User by either email or unique username."""
    raw = (identifier_or_email or "").strip().lower()
    if not raw:
        return None
    if "@" in raw and "." in raw.split("@")[-1]:
        return db.query(User).filter(User.email == raw).first()
    return db.query(User).filter(func.lower(User.username) == raw.lstrip("@")).first()


def _authenticate_credentials(identifier_or_email: Optional[str], password: str, db: Session) -> User:
    """Resolves user by email or username, ensures account exists, and verifies password hash."""
    raw = (identifier_or_email or "").strip().lower()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email address is required."
        )

    if not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is required."
        )

    user = _resolve_user_by_identifier(raw, db)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found with this username or email. Please sign up first to create your personnel account."
        )

    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Please verify your credentials and try again."
        )

    return user


def _build_auth_response(user: User, message: str) -> dict:
    """Issues JWT token and returns standardized user session payload."""
    token = create_access_token({
        "sub": str(user.id),
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "name": user.name
    })
    return {
        "success": True,
        "message": message,
        "token": token,
        "user": {
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "credential_id": user.credential_id,
            "isEmailVerified": bool(user.is_email_verified),
            "isVerified": bool(user.is_email_verified),
        }
    }


@router.post("/register/initiate")
def initiate_register_with_otp(payload: RegisterRequest, db: Session = Depends(get_db)):
    """
    Step 1 of 2-Step Signup:
    Validates unique username, lowercased email, min-8-char password, uniqueness, and role credential
    BEFORE sending a 6-digit Email OTP (5-minute expiry). User is NOT created until OTP is verified.
    """
    pending_user = _validate_signup_payload(payload, db)
    try:
        return OtpService.generate_email_otp(
            email_addr=pending_user["email"],
            purpose="SIGNUP",
            pending_data=pending_user,
            enforce_cooldown=False,
        )
    except RuntimeError as smtp_exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(smtp_exc)
        )


@router.post("/register/verify", status_code=status.HTTP_201_CREATED)
def verify_register_otp(payload: VerifyEmailOtpRequest, db: Session = Depends(get_db)):
    """
    Step 2 of 2-Step Signup:
    Verifies the 6-digit Email OTP, creates the User with is_email_verified=True,
    and returns an authenticated JWT session.
    """
    clean_email = (payload.email or payload.identifier or "").strip().lower()
    verification = OtpService.verify_email_otp(clean_email, payload.otp, purpose="SIGNUP")
    if not verification.get("verified"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=verification.get("error", "Invalid or expired OTP.")
        )

    pending = verification.get("pending_data")
    if not pending:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pending registration session expired. Please submit your details again."
        )

    if db.query(User).filter(User.email == clean_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account is already registered with this email. Please sign in directly."
        )

    if pending.get("username") and db.query(User).filter(func.lower(User.username) == pending["username"]).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '@{pending['username']}' was just claimed. Please choose another username."
        )

    new_user = User(
        username=pending.get("username"),
        name=pending["name"],
        email=pending["email"],
        password_hash=pending["password_hash"],
        role=pending["role"],
        credential_id=pending["credential_id"],
        is_email_verified=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return _build_auth_response(new_user, "Email verified and account created successfully.")


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_user(payload: RegisterRequest, db: Session = Depends(get_db)):
    """
    Direct registration endpoint (enforces unique username, email, and min-8-char password).
    """
    pending_user = _validate_signup_payload(payload, db)
    new_user = User(
        username=pending_user.get("username"),
        name=pending_user["name"],
        email=pending_user["email"],
        password_hash=pending_user["password_hash"],
        role=pending_user["role"],
        credential_id=pending_user["credential_id"],
        is_email_verified=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return _build_auth_response(new_user, "Account created successfully. You are now logged in.")


@router.post("/login/initiate")
def initiate_login_with_otp(payload: LoginRequest, db: Session = Depends(get_db)):
    """
    Step 1 of Strict 2FA Login:
    Verifies username or email + password, then dispatches a 6-digit Email OTP to verified email.
    """
    user = _authenticate_credentials(payload.identifier or payload.email, payload.password, db)
    try:
        return OtpService.generate_email_otp(
            email_addr=user.email,
            purpose="LOGIN",
            pending_data={"user_id": user.id},
            enforce_cooldown=False,
        )
    except RuntimeError as smtp_exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(smtp_exc)
        )


@router.post("/login/verify")
def verify_login_otp(payload: VerifyEmailOtpRequest, db: Session = Depends(get_db)):
    """
    Step 2 of Strict 2FA Login:
    Verifies the 6-digit Email OTP, confirms is_email_verified=True, and logs user in via JWT.
    """
    target_email = (payload.email or "").strip().lower()
    if not target_email and payload.identifier:
        resolved = _resolve_user_by_identifier(payload.identifier, db)
        target_email = resolved.email if resolved else ""

    verification = OtpService.verify_email_otp(target_email, payload.otp, purpose="LOGIN")
    if not verification.get("verified"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=verification.get("error", "Invalid or expired OTP.")
        )

    user = db.query(User).filter(User.email == target_email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found. Please sign up first."
        )

    if not user.is_email_verified:
        user.is_email_verified = True
        db.commit()
        db.refresh(user)

    return _build_auth_response(user, "Two-factor Email OTP verified. Login successful.")


@router.post("/login")
def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    """
    Password authentication endpoint supporting email or unique username.
    """
    user = _authenticate_credentials(payload.identifier or payload.email, payload.password, db)
    return _build_auth_response(user, "Login successful.")


@router.post("/otp/resend")
def resend_email_otp(payload: ResendEmailOtpRequest, db: Session = Depends(get_db)):
    """
    Resends a 6-digit Email OTP for an active SIGNUP or LOGIN session (60s cooldown enforced).
    """
    target_email = (payload.email or "").strip().lower()
    if not target_email and payload.identifier:
        resolved = _resolve_user_by_identifier(payload.identifier, db)
        target_email = resolved.email if resolved else ""

    try:
        res = OtpService.resend_email_otp(target_email, purpose=payload.purpose)
    except RuntimeError as smtp_exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(smtp_exc)
        )

    if not res.get("success"):
        if res.get("cooldown_remaining"):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=res["error"]
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=res.get("error", "Unable to resend OTP.")
        )
    return res


@router.post("/send-otp")
def send_two_factor_otp(payload: SendOtpRequest):
    """Legacy backward-compatible OTP endpoint."""
    cleaned_phone = payload.phone.replace(" ", "").replace("-", "") if payload.phone else "9876543210"
    return OtpService.generate_and_dispatch_otp(
        phone=cleaned_phone,
        email_addr=payload.email,
        purpose=payload.purpose or "LOGIN"
    )


@router.post("/verify-otp")
def verify_two_factor_otp(payload: VerifyOtpRequest):
    """Legacy backward-compatible OTP verification endpoint."""
    verification = OtpService.verify_otp(
        identifier=payload.identifier,
        entered_otp=payload.otp
    )
    if not verification.get("verified"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=verification.get("error", "Invalid or expired OTP.")
        )
    role = payload.role or "Administrator"
    token = create_access_token({
        "sub": payload.identifier,
        "identifier": payload.identifier,
        "role": role,
        "name": payload.name or ("System Admin" if role == "Administrator" else "Verified Personnel")
    })
    verification["token"] = token
    verification["user"] = {
        "identifier": payload.identifier,
        "role": role,
        "name": payload.name or ("System Admin" if role == "Administrator" else "Verified Personnel"),
        "isVerified": True
    }
    return verification
