import uuid
from unittest.mock import patch, MagicMock
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.config import settings

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_email_provider_settings(monkeypatch):
    """Ensure local .env email credentials do not trigger real network calls in unit tests."""
    for attr in ("SMTP_USER", "SMTP_PASSWORD", "GMAIL_WEBHOOK_URL", "BREVO_API_KEY", "RESEND_API_KEY"):
        monkeypatch.setattr(settings, attr, "")


def test_send_and_verify_otp_flow():
    # 1. Send OTP
    send_resp = client.post("/api/auth/send-otp", json={
        "phone": "9876543210",
        "email": "test@domain.com",
        "purpose": "TEST_LOGIN"
    })
    assert send_resp.status_code == 200
    data = send_resp.json()
    assert data["success"] is True
    assert "otp" in data
    assert len(data["otp"]) == 6
    otp_code = data["otp"]

    # 2. Verify with wrong OTP fails
    bad_verify = client.post("/api/auth/verify-otp", json={
        "identifier": "9876543210",
        "otp": "000000"
    })
    assert bad_verify.status_code == 400

    # 3. Verify with correct OTP succeeds
    good_verify = client.post("/api/auth/verify-otp", json={
        "identifier": "9876543210",
        "otp": otp_code
    })
    assert good_verify.status_code == 200
    assert good_verify.json()["verified"] is True


def test_dashboard_reset_to_zero():
    # 1. Create a sample accident
    sample_sensor = {
        "gsensor": [[10.0, 20.0, 30.0], [15.0, 25.0, 35.0]],
        "gyro": [[1.0, 2.0, 3.0], [1.5, 2.5, 3.5]],
        "gps_speed": [50.0, 10.0],
        "vehiclesize": "car",
        "gyro_is_hd": True
    }
    create_resp = client.post("/api/accidents", json={
        "latitude": 12.9716,
        "longitude": 77.5946,
        "vehicle_size": "car",
        "gyro_is_hd": True,
        "sensor_data": sample_sensor
    })
    assert create_resp.status_code == 201

    # Verify accidents list is not empty
    accidents_list = client.get("/api/accidents").json()
    assert len(accidents_list) > 0

    # 2. Call reset endpoint
    reset_resp = client.post("/api/accidents/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["incidents_count"] == 0

    # 3. Verify accidents and emergencies are now 0
    clean_accidents = client.get("/api/accidents").json()
    assert len(clean_accidents) == 0

    clean_emergencies = client.get("/api/emergencies").json()
    assert len(clean_emergencies) == 0


def test_auth_token_issuance():
    # 1. Send OTP
    send_resp = client.post("/api/auth/send-otp", json={
        "phone": "9812345678",
        "email": "paramedic@sern.com",
        "purpose": "TEST_TOKEN"
    })
    otp_code = send_resp.json()["otp"]

    # 2. Verify OTP and receive JWT access token
    verify_resp = client.post("/api/auth/verify-otp", json={
        "identifier": "9812345678",
        "otp": otp_code,
        "role": "Ambulance Staff",
        "name": "Rajesh Kumar"
    })
    assert verify_resp.status_code == 200
    res_data = verify_resp.json()
    assert "token" in res_data
    assert len(res_data["token"].split(".")) == 3  # standard JWT
    assert res_data["user"]["role"] == "Ambulance Staff"


def test_ws_http_probe():
    # Verify GET /api/ws returns 200 OK without 400 Bad Request
    resp = client.get("/api/ws")
    assert resp.status_code == 200
    assert resp.json()["status"] == "online"


def test_dispatched_to_at_scene_transition():
    from unittest.mock import patch
    from app.services.ml_service import MLService
    from tests.conftest import MockPredictor

    # 1. Reset
    client.post("/api/accidents/reset")

    # 2. Create positive accident with mocked positive ML prediction
    mock_svc = MLService(predictor_instance=MockPredictor(detected=True, probability=0.89))
    with patch("app.routes.accidents.ml_service", mock_svc):
        acc_res = client.post("/api/accidents", json={
            "latitude": 12.9716,
            "longitude": 77.5946,
            "vehicle_size": "car",
            "gyro_is_hd": True,
            "sensor_data": {
                "gsensor": [[50.0, 60.0, 70.0]],
                "gyro": [[10.0, 20.0, 30.0]],
                "gps_speed": [90.0, 0.0],
                "vehiclesize": "car",
                "gyro_is_hd": True
            }
        }).json()

        val_res = client.post(f"/api/accidents/{acc_res['id']}/validate", json={
            "confirmed": True,
            "validation_notes": "Test crash",
            "auto_dispatch": True
        }).json()

    em_id = val_res["emergency"]["id"]
    assert val_res["emergency"]["status"] == "DISPATCHED"

    # 3. Transition directly from DISPATCHED to AT_SCENE (simulating GPS arrival)
    transition_res = client.patch(f"/api/emergencies/{em_id}/status", json={
        "status": "AT_SCENE"
    })
    assert transition_res.status_code == 200
    assert transition_res.json()["status"] == "AT_SCENE"


def test_user_register_and_login_flow():
    test_email = f"paramedic_{uuid.uuid4().hex[:8]}@sern.gov.in"
    test_password = "SecurePassword123!"

    # 1. Unregistered user attempting to login MUST be rejected and told to sign up
    unregistered_login = client.post("/api/auth/login", json={
        "email": test_email,
        "password": test_password
    })
    assert unregistered_login.status_code == 404
    assert "sign up first" in unregistered_login.json()["detail"].lower()

    # 2. Register user with email and password
    reg_resp = client.post("/api/auth/register", json={
        "name": "Dr. Ramesh Nair",
        "email": test_email,
        "password": test_password,
        "role": "Ambulance Staff",
        "credential_id": "KA-01-AMB-999"
    })
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["success"] is True
    assert "token" in reg_data
    assert reg_data["user"]["email"] == test_email

    # 3. Duplicate registration is rejected with 409
    dup_resp = client.post("/api/auth/register", json={
        "name": "Dr. Ramesh Nair",
        "email": test_email,
        "password": test_password,
        "role": "Ambulance Staff"
    })
    assert dup_resp.status_code == 409

    # 4. Login with incorrect password is rejected with 401
    bad_pass_login = client.post("/api/auth/login", json={
        "email": test_email,
        "password": "WrongPassword!"
    })
    assert bad_pass_login.status_code == 401

    # 5. Login with correct email and password succeeds
    good_login = client.post("/api/auth/login", json={
        "email": test_email,
        "password": test_password
    })
    assert good_login.status_code == 200
    login_data = good_login.json()
    assert login_data["success"] is True
    assert "token" in login_data
    assert login_data["user"]["email"] == test_email


def test_role_based_authorization_citizen_forbidden():
    from app.routes.auth import create_access_token
    # Generate token for a Citizen Observer
    citizen_token = create_access_token({"sub": 999, "email": "citizen@test.com", "role": "Public Citizen"})
    headers = {"Authorization": f"Bearer {citizen_token}"}

    # Citizen trying to trigger traffic preemption must receive 403 Forbidden
    preempt_resp = client.post("/api/traffic/preempt", json={"intersection_id": "INT-01", "action": "TOGGLE"}, headers=headers)
    assert preempt_resp.status_code == 403
    assert "Access denied" in preempt_resp.json()["detail"]

    # Citizen trying to dispatch an ambulance must receive 403 Forbidden
    dispatch_resp = client.post("/api/emergencies/1/dispatch", headers=headers)
    assert dispatch_resp.status_code == 403
    assert "Access denied" in dispatch_resp.json()["detail"]


def test_two_step_signup_and_strict_2fa_login_email_otp():
    test_email = f"TwoStep_{uuid.uuid4().hex[:8]}@SERN.gov.in"
    lower_email = test_email.lower()
    valid_password = "MyPass12"  # exact 8 chars (min 8 rule)

    # 1. Password shorter than 8 characters is rejected before sending any OTP
    short_pw = client.post("/api/auth/register/initiate", json={
        "name": "Aarav Sharma",
        "email": test_email,
        "password": "short7",
        "role": "Public Citizen"
    })
    assert short_pw.status_code == 400
    assert "8 characters" in short_pw.json()["detail"].lower()

    # 2. Step 1 Signup: initiate sends 6-digit OTP; user is NOT yet persisted in DB
    init_reg = client.post("/api/auth/register/initiate", json={
        "name": "Aarav Sharma",
        "email": test_email,
        "password": valid_password,
        "role": "Public Citizen"
    })
    assert init_reg.status_code == 200
    reg_init_data = init_reg.json()
    assert reg_init_data["success"] is True
    assert reg_init_data["email"] == lower_email
    assert reg_init_data["expires_in_seconds"] == 300
    assert reg_init_data["resend_cooldown_seconds"] == 60
    signup_otp = reg_init_data["otp_preview"]
    assert len(signup_otp) == 6

    # Login before verifying signup OTP must return 404 (account not saved yet!)
    premature_login = client.post("/api/auth/login/initiate", json={
        "email": lower_email,
        "password": valid_password
    })
    assert premature_login.status_code == 404

    # 3. Immediate resend within 60s cooldown returns 429 Too Many Requests
    early_resend = client.post("/api/auth/otp/resend", json={
        "email": lower_email,
        "purpose": "SIGNUP"
    })
    assert early_resend.status_code == 429

    # 4. Wrong OTP rejected
    bad_verify = client.post("/api/auth/register/verify", json={
        "email": lower_email,
        "otp": "000000"
    })
    assert bad_verify.status_code == 400

    # 5. Step 2 Signup: valid OTP persists verified user & returns JWT
    good_verify = client.post("/api/auth/register/verify", json={
        "email": lower_email,
        "otp": signup_otp
    })
    assert good_verify.status_code == 201
    verify_data = good_verify.json()
    assert verify_data["success"] is True
    assert len(verify_data["token"].split(".")) == 3
    assert verify_data["user"]["email"] == lower_email
    assert verify_data["user"]["isEmailVerified"] is True

    # 6. Duplicate initiate for already-verified email returns 409 Conflict
    dup_init = client.post("/api/auth/register/initiate", json={
        "name": "Aarav Sharma",
        "email": test_email,
        "password": valid_password,
        "role": "Public Citizen"
    })
    assert dup_init.status_code == 409

    # 7. Step 1 Login (Strict 2FA): wrong password returns 401
    bad_login = client.post("/api/auth/login/initiate", json={
        "email": test_email,
        "password": "WrongPassword!"
    })
    assert bad_login.status_code == 401

    # 8. Step 1 Login: valid password sends Login Email OTP
    init_login = client.post("/api/auth/login/initiate", json={
        "email": test_email,
        "password": valid_password
    })
    assert init_login.status_code == 200
    login_otp = init_login.json()["otp_preview"]
    assert len(login_otp) == 6

    # 9. Step 2 Login: verify Login Email OTP returns JWT & user
    verify_login = client.post("/api/auth/login/verify", json={
        "email": lower_email,
        "otp": login_otp
    })
    assert verify_login.status_code == 200
    login_res = verify_login.json()
    assert login_res["success"] is True
    assert len(login_res["token"].split(".")) == 3
    assert login_res["user"]["isEmailVerified"] is True


def test_unique_username_login_by_username_and_smtp_live_dispatch():
    from unittest.mock import patch, MagicMock
    from app.config import settings

    uniq = uuid.uuid4().hex[:6]
    username = f"Medic_{uniq}"
    email1 = f"medic1_{uniq}@sern.gov.in"
    email2 = f"medic2_{uniq}@sern.gov.in"
    pw = "StrongPass8"

    # 1. Signup with unique username
    init_res = client.post("/api/auth/register/initiate", json={
        "username": username,
        "name": "Medic One",
        "email": email1,
        "password": pw,
        "role": "Public Citizen"
    })
    assert init_res.status_code == 200
    otp1 = init_res.json()["otp_preview"]
    ver_res = client.post("/api/auth/register/verify", json={"email": email1, "otp": otp1})
    assert ver_res.status_code == 201
    assert ver_res.json()["user"]["username"] == username.lower()

    # 2. Different email with same username (case-insensitive) must be rejected with 409
    dup_user_res = client.post("/api/auth/register/initiate", json={
        "username": username.upper(),
        "name": "Medic Two",
        "email": email2,
        "password": pw,
        "role": "Public Citizen"
    })
    assert dup_user_res.status_code == 409
    assert "already taken" in dup_user_res.json()["detail"].lower()

    # 3. Login using USERNAME (not email) with mocked real Gmail SMTP App Password (including spaces)
    mock_smtp_inst = MagicMock()
    mock_smtp_cls = MagicMock()
    mock_smtp_cls.return_value.__enter__.return_value = mock_smtp_inst

    with patch.object(settings, "SMTP_USER", "sender@gmail.com"), \
         patch.object(settings, "SMTP_PASSWORD", "abcd efgh ijkl mnop"), \
         patch.object(settings, "SMTP_PORT", 587), \
         patch("app.services.otp_service.smtplib.SMTP", mock_smtp_cls):
        login_init = client.post("/api/auth/login/initiate", json={
            "identifier": username,
            "password": pw
        })
        assert login_init.status_code == 200
        body = login_init.json()
        assert body["delivery_mode"] == "SMTP_LIVE"
        assert body["email"] == email1
        assert "otp_preview" not in body  # Never expose OTP over API in live SMTP mode
        mock_smtp_inst.starttls.assert_called_once()
        mock_smtp_inst.login.assert_called_once_with("sender@gmail.com", "abcdefghijklmnop")
        mock_smtp_inst.sendmail.assert_called_once()


def test_https_email_providers_brevo_and_gmail_webhook():
    """HTTPS port-443 email providers (Brevo & Gmail Webhook) work without SMTP ports."""
    uniq = uuid.uuid4().hex[:6]
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.read.return_value = b'{"ok": true}'
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value = mock_resp

    with patch.object(settings, "GMAIL_WEBHOOK_URL", "https://script.google.com/macros/s/demo/exec"), \
         patch.object(settings, "BREVO_API_KEY", ""), \
         patch.object(settings, "RESEND_API_KEY", ""), \
         patch("app.services.otp_service.urllib.request.urlopen", return_value=mock_ctx) as mock_urlopen:
        res = client.post("/api/auth/register/initiate", json={
            "username": f"webhook_user_{uniq}",
            "name": "Webhook User",
            "email": f"webhook_{uniq}@gmail.com",
            "password": "Password@123",
            "role": "Public Citizen"
        })
        assert res.status_code == 200
        body = res.json()
        assert body["delivery_mode"] == "SMTP_LIVE"
        assert "otp_preview" not in body
        req_obj = mock_urlopen.call_args[0][0]
        assert req_obj.full_url == "https://script.google.com/macros/s/demo/exec"

    with patch.object(settings, "GMAIL_WEBHOOK_URL", ""), \
         patch.object(settings, "BREVO_API_KEY", "xkeysib-test-key"), \
         patch.object(settings, "SMTP_FROM_EMAIL", "sender@gmail.com"), \
         patch("app.services.otp_service.urllib.request.urlopen", return_value=mock_ctx) as mock_urlopen:
        res2 = client.post("/api/auth/register/initiate", json={
            "username": f"brevo_user_{uniq}",
            "name": "Brevo User",
            "email": f"brevo_{uniq}@gmail.com",
            "password": "Password@123",
            "role": "Public Citizen"
        })
        assert res2.status_code == 200
        body2 = res2.json()
        assert body2["delivery_mode"] == "SMTP_LIVE"
        assert "otp_preview" not in body2
        req_obj2 = mock_urlopen.call_args[0][0]
        assert req_obj2.full_url == "https://api.brevo.com/v3/smtp/email"
        assert req_obj2.get_header("Api-key") == "xkeysib-test-key"
        assert req_obj2.get_header("User-agent") == "SERN-Emergency-Backend/1.0"


def test_brevo_http_403_surfaces_json_reason():
    """HTTP error responses from Brevo include the parsed JSON message for diagnostics."""
    import io
    import urllib.error

    uniq = uuid.uuid4().hex[:6]
    err_body = io.BytesIO(b'{"message": "unrecognised IP address", "code": "unauthorized"}')
    http_err = urllib.error.HTTPError(
        "https://api.brevo.com/v3/smtp/email", 403, "Forbidden", {}, err_body
    )

    with patch.object(settings, "GMAIL_WEBHOOK_URL", ""), \
         patch.object(settings, "BREVO_API_KEY", "xkeysib-test-key"), \
         patch.object(settings, "SMTP_FROM_EMAIL", "sender@gmail.com"), \
         patch("app.services.otp_service.urllib.request.urlopen", side_effect=http_err):
        res = client.post("/api/auth/register/initiate", json={
            "username": f"brevo_403_{uniq}",
            "name": "Brevo 403",
            "email": f"brevo_403_{uniq}@gmail.com",
            "password": "Password@123",
            "role": "Public Citizen"
        })
        assert res.status_code == 502
        detail = res.json()["detail"]
        assert "HTTP 403" in detail
        assert "unrecognised IP address" in detail


def test_smtp_errno_101_render_block_returns_actionable_502():
    """When SMTP raises Errno 101 (Render Free Tier blocked port), surface HTTPS workaround hint."""
    uniq = uuid.uuid4().hex[:6]
    with patch.object(settings, "GMAIL_WEBHOOK_URL", ""), \
         patch.object(settings, "BREVO_API_KEY", ""), \
         patch.object(settings, "RESEND_API_KEY", ""), \
         patch.object(settings, "SMTP_USER", "sender@gmail.com"), \
         patch.object(settings, "SMTP_PASSWORD", "abcd efgh ijkl mnop"), \
         patch.object(settings, "SMTP_PORT", 587), \
         patch("app.services.otp_service.smtplib.SMTP", side_effect=OSError(101, "Network is unreachable")):
        res = client.post("/api/auth/register/initiate", json={
            "username": f"blocked_smtp_{uniq}",
            "name": "Blocked SMTP",
            "email": f"blocked_smtp_{uniq}@gmail.com",
            "password": "Password@123",
            "role": "Public Citizen"
        })
        assert res.status_code == 502
        detail = res.json()["detail"]
        assert "465/587" in detail
        assert "BREVO_API_KEY" in detail
