import { useState, useEffect } from "react";
import { KeyRound, RefreshCw, ShieldAlert, CheckCircle2, ArrowLeft, Clock } from "lucide-react";

/**
 * Shared Step-2 Email OTP verification form used by both 2-step Signup and Strict 2FA Login.
 * Enforces 6-digit numeric input, 5-minute expiry countdown, and 60-second resend cooldown.
 */
function EmailOtpStep({
  email,
  deliveryMode = "DEV_SIMULATED",
  initialExpiresIn = 300,
  initialCooldown = 60,
  otpPreview = null,
  submitLabel = "Verify OTP & Continue →",
  onVerify,
  onResend,
  onBackToStep1,
}) {
  const [otp, setOtp] = useState("");
  const [expirySec, setExpirySec] = useState(initialExpiresIn);
  const [cooldownSec, setCooldownSec] = useState(initialCooldown);
  const [previewCode, setPreviewCode] = useState(otpPreview);
  const [mode, setMode] = useState(deliveryMode);
  const [isVerifying, setIsVerifying] = useState(false);
  const [isResending, setIsResending] = useState(false);
  const [error, setError] = useState("");
  const [infoMsg, setInfoMsg] = useState("");

  useEffect(() => {
    const timer = setInterval(() => {
      setExpirySec((prev) => (prev > 0 ? prev - 1 : 0));
      setCooldownSec((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const formatTimer = (secs) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${m}:${s.toString().padStart(2, "0")}`;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setInfoMsg("");

    const cleanOtp = otp.replace(/\D/g, "");
    if (cleanOtp.length !== 6) {
      setError("Please enter the exact 6-digit verification code.");
      return;
    }
    if (expirySec <= 0) {
      setError("This OTP has expired. Click Resend OTP to receive a fresh code.");
      return;
    }

    setIsVerifying(true);
    try {
      await onVerify(cleanOtp);
    } catch (err) {
      setError(err.message || "Invalid or expired OTP.");
    } finally {
      setIsVerifying(false);
    }
  };

  const handleResendClick = async () => {
    if (cooldownSec > 0 || isResending) return;
    setError("");
    setInfoMsg("");
    setIsResending(true);
    try {
      const res = await onResend();
      setExpirySec(res?.expires_in_seconds || 300);
      setCooldownSec(res?.resend_cooldown_seconds || 60);
      setMode(res?.delivery_mode || mode);
      setPreviewCode(res?.otp_preview || null);
      setOtp("");
      setInfoMsg("A fresh 6-digit OTP has been sent to your email.");
    } catch (err) {
      setError(err.message || "Could not resend OTP right now.");
    } finally {
      setIsResending(false);
    }
  };

  return (
    <div>
      <div
        style={{
          background: "rgba(56, 189, 248, 0.1)",
          border: "1px solid rgba(56, 189, 248, 0.35)",
          borderRadius: "10px",
          padding: "12px 14px",
          marginBottom: "16px",
          fontSize: "13px",
          color: "#e2e8f0",
        }}
      >
        <div style={{ fontWeight: "600", color: "#38bdf8", marginBottom: "4px" }}>
          {mode === "SMTP_LIVE"
            ? "Step 2 of 2 — Real Email OTP Dispatched to Inbox"
            : "Step 2 of 2 — Email Verification Code Generated"}
        </div>
        <div style={{ fontSize: "12px", color: "#cbd5e1" }}>
          {mode === "SMTP_LIVE"
            ? <>Check your inbox for <strong>{email}</strong> and enter the 6-digit OTP below.</>
            : <>Enter the 6-digit OTP for <strong>{email}</strong>.</>}
        </div>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "6px",
            marginTop: "8px",
            fontSize: "11px",
            color: expirySec > 30 ? "#34d399" : "#f87171",
            fontWeight: "600",
          }}
        >
          <Clock size={13} />
          {expirySec > 0 ? `Expires in ${formatTimer(expirySec)}` : "OTP Expired — Please resend"}
        </div>
      </div>

      {previewCode && (
        <div
          style={{
            background: "rgba(245, 158, 11, 0.14)",
            border: "1px dashed #f59e0b",
            borderRadius: "8px",
            padding: "10px 12px",
            marginBottom: "14px",
            fontSize: "12px",
            color: "#fde68a",
          }}
        >
          SMTP Dev Mode (no mail server configured): Your test OTP is{" "}
          <strong style={{ letterSpacing: "2px", color: "#fbbf24", fontSize: "14px" }}>
            {previewCode}
          </strong>
        </div>
      )}

      {error && (
        <div
          style={{
            background: "rgba(239, 68, 68, 0.15)",
            border: "1px solid #ef4444",
            color: "#fca5a5",
            padding: "10px 12px",
            borderRadius: "8px",
            fontSize: "12px",
            marginBottom: "14px",
            display: "flex",
            alignItems: "center",
            gap: "8px",
          }}
        >
          <ShieldAlert size={16} />
          <span>{error}</span>
        </div>
      )}

      {infoMsg && (
        <div
          style={{
            background: "rgba(16, 185, 129, 0.15)",
            border: "1px solid #10b981",
            color: "#6ee7b7",
            padding: "10px 12px",
            borderRadius: "8px",
            fontSize: "12px",
            marginBottom: "14px",
            display: "flex",
            alignItems: "center",
            gap: "8px",
          }}
        >
          <CheckCircle2 size={16} />
          <span>{infoMsg}</span>
        </div>
      )}

      <form onSubmit={handleSubmit}>
        <label>6-Digit Email OTP</label>
        <div className="login-input">
          <KeyRound size={18} />
          <input
            type="text"
            inputMode="numeric"
            maxLength={6}
            placeholder="Enter 6-digit OTP"
            value={otp}
            onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
            style={{ letterSpacing: "6px", fontWeight: "700", fontSize: "16px" }}
            autoFocus
            required
          />
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginTop: "12px",
            fontSize: "12px",
          }}
        >
          <button
            type="button"
            onClick={onBackToStep1}
            style={{
              background: "transparent",
              border: "none",
              color: "#94a3b8",
              cursor: "pointer",
              display: "inline-flex",
              alignItems: "center",
              gap: "4px",
              padding: 0,
            }}
          >
            <ArrowLeft size={13} /> Edit details
          </button>

          <button
            type="button"
            onClick={handleResendClick}
            disabled={cooldownSec > 0 || isResending}
            style={{
              background: "transparent",
              border: "none",
              color: cooldownSec > 0 ? "#64748b" : "#38bdf8",
              cursor: cooldownSec > 0 ? "not-allowed" : "pointer",
              display: "inline-flex",
              alignItems: "center",
              gap: "5px",
              fontWeight: "600",
              padding: 0,
            }}
          >
            <RefreshCw size={13} />
            {isResending
              ? "Sending..."
              : cooldownSec > 0
              ? `Resend OTP in ${cooldownSec}s`
              : "Resend OTP"}
          </button>
        </div>

        <button type="submit" className="login-submit" disabled={isVerifying || expirySec <= 0}>
          {isVerifying ? "Verifying OTP..." : submitLabel}
        </button>
      </form>
    </div>
  );
}

export default EmailOtpStep;
