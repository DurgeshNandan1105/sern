import { useState } from "react";
import {
  Activity,
  LockKeyhole,
  Mail,
  ArrowLeft,
  ShieldAlert,
  UserPlus,
  LogIn,
  Eye,
  EyeOff
} from "lucide-react";
import { authService } from "./services/auth";
import EmailOtpStep from "./components/EmailOtpStep";

function LoginPage({ onLogin, onBack, onRegister, onForgotPassword }) {
  const [step, setStep] = useState(1); // 1 = Email & Password, 2 = 6-Digit Email OTP (Strict 2FA)
  const [otpMeta, setOtpMeta] = useState(null);

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [error, setError] = useState("");
  const [isNotRegistered, setIsNotRegistered] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleInitiateLogin = async (e) => {
    e.preventDefault();
    setError("");
    setIsNotRegistered(false);

    if (!identifier.trim()) {
      setError("Please enter your username or email address.");
      return;
    }

    if (!password) {
      setError("Please enter your password.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await authService.initiateLogin({
        identifier: identifier.trim(),
        password
      });

      setOtpMeta({
        email: res.email || identifier.trim().toLowerCase(),
        deliveryMode: res.delivery_mode || "DEV_SIMULATED",
        expiresIn: res.expires_in_seconds || 300,
        cooldown: res.resend_cooldown_seconds || 60,
        otpPreview: res.otp_preview || null,
      });
      setStep(2);
    } catch (err) {
      const msg = err.message || "Failed to authenticate credentials.";
      setError(msg);
      if (
        msg.toLowerCase().includes("no account found") ||
        msg.toLowerCase().includes("sign up first") ||
        msg.toLowerCase().includes("not registered")
      ) {
        setIsNotRegistered(true);
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleVerifyLoginOtp = async (enteredOtp) => {
    const user = await authService.verifyLoginOtp({
      email: otpMeta.email,
      otp: enteredOtp,
    });
    if (onLogin) {
      onLogin(user);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <button className="back-btn" onClick={onBack}>
          <ArrowLeft size={18} /> Back to Home
        </button>

        <div className="login-logo">
          <Activity size={35} />
          <h2>SERN</h2>
          <p>Smart Emergency Response Network</p>
        </div>

        <h2>{step === 1 ? "Personnel Sign In" : "Two-Factor Verification"}</h2>
        <p className="login-subtitle">
          {step === 1
            ? "Step 1 of 2 — Verify your password to receive a 6-digit Email OTP."
            : "Step 2 of 2 — Enter the 6-digit OTP sent to your verified email."}
        </p>

        {/* Prominent Banner if user has not signed up yet */}
        {step === 1 && isNotRegistered && (
          <div style={{
            background: "rgba(245, 158, 11, 0.15)",
            border: "1px solid #f59e0b",
            color: "#fde68a",
            padding: "14px",
            borderRadius: "10px",
            marginBottom: "18px",
            fontSize: "13px"
          }}>
            <strong style={{ display: "block", color: "#fbbf24", marginBottom: "6px" }}>
              ⚠️ Account Not Found — Sign Up Required
            </strong>
            <p style={{ margin: "0 0 10px 0", lineHeight: "1.4" }}>
              No personnel account exists for <strong>{identifier}</strong>. In SERN, all new users must complete registration first before being granted system access.
            </p>
            <button
              type="button"
              onClick={onRegister}
              style={{
                background: "#f59e0b",
                color: "#0f172a",
                border: "none",
                borderRadius: "6px",
                padding: "8px 14px",
                fontWeight: "bold",
                fontSize: "12px",
                cursor: "pointer",
                display: "inline-flex",
                alignItems: "center",
                gap: "6px"
              }}
            >
              <UserPlus size={15} /> Sign Up & Register Account Now →
            </button>
          </div>
        )}

        {step === 1 && error && !isNotRegistered && (
          <div style={{
            background: "rgba(239, 68, 68, 0.15)",
            border: "1px solid #ef4444",
            color: "#fca5a5",
            padding: "10px 12px",
            borderRadius: "8px",
            fontSize: "12px",
            marginBottom: "16px",
            display: "flex",
            alignItems: "center",
            gap: "8px"
          }}>
            <ShieldAlert size={16} />
            <span>{error}</span>
          </div>
        )}

        {step === 1 ? (
          <form onSubmit={handleInitiateLogin}>
            <label>Username or Email Address</label>
            <div className="login-input">
              <Mail size={18} />
              <input
                type="text"
                placeholder="e.g. alex_morgan or name@domain.com"
                value={identifier}
                onChange={(e) => {
                  setIdentifier(e.target.value);
                  setIsNotRegistered(false);
                }}
                required
                autoFocus
              />
            </div>

            <label>Password</label>
            <div className="login-input">
              <LockKeyhole size={18} />
              <input
                type={showPassword ? "text" : "password"}
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                style={{ background: "transparent", border: "none", color: "#94a3b8", cursor: "pointer", padding: "4px" }}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: "14px" }}>
              {onForgotPassword && (
                <button
                  type="button"
                  onClick={onForgotPassword}
                  style={{
                    background: "transparent",
                    border: "none",
                    color: "#38bdf8",
                    fontSize: "12px",
                    cursor: "pointer"
                  }}
                >
                  Forgot Password?
                </button>
              )}
            </div>

            <button type="submit" className="login-submit" disabled={isSubmitting}>
              {isSubmitting ? (
                "Verifying & Sending OTP..."
              ) : (
                <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                  <LogIn size={16} /> Verify Password & Send OTP →
                </span>
              )}
            </button>
          </form>
        ) : (
          <EmailOtpStep
            email={otpMeta?.email || identifier}
            deliveryMode={otpMeta?.deliveryMode || "DEV_SIMULATED"}
            initialExpiresIn={otpMeta?.expiresIn || 300}
            initialCooldown={otpMeta?.cooldown || 60}
            otpPreview={otpMeta?.otpPreview}
            submitLabel="Verify OTP & Sign In →"
            onVerify={handleVerifyLoginOtp}
            onResend={() => authService.resendEmailOtp({ email: otpMeta?.email || identifier, purpose: "LOGIN" })}
            onBackToStep1={() => {
              setStep(1);
              setError("");
            }}
          />
        )}

        <div className="login-footer" style={{ marginTop: "20px", textAlign: "center" }}>
          <p style={{ color: "#94a3b8", fontSize: "13px" }}>
            New to SERN?{" "}
            <button
              type="button"
              className="register-link"
              onClick={onRegister}
              style={{
                background: "none",
                border: "none",
                color: "#38bdf8",
                cursor: "pointer",
                fontWeight: "bold",
                fontSize: "13px"
              }}
            >
              Sign Up & Create Account →
            </button>
          </p>
          <p style={{ fontSize: "11px", color: "#64748b", marginTop: "8px" }}>
            🔒 Protected by Two-Factor Email OTP verification on signup and login.
          </p>
        </div>
      </div>
    </div>
  );
}

export default LoginPage;
