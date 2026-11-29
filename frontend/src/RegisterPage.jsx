import { useState } from "react";
import {
  Activity,
  User,
  Mail,
  LockKeyhole,
  ArrowLeft,
  ShieldAlert,
  Ambulance,
  Building2,
  KeyRound,
  CheckCircle2,
  Eye,
  EyeOff
} from "lucide-react";
import { authService } from "./services/auth";
import EmailOtpStep from "./components/EmailOtpStep";

function RegisterPage({ onRegister, onBack }) {
  const [step, setStep] = useState(1); // 1 = Account Details, 2 = 6-Digit Email OTP
  const [otpMeta, setOtpMeta] = useState(null);

  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [role, setRole] = useState("Ambulance Staff");
  const [credentialId, setCredentialId] = useState("");

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const handleInitiateSignup = async (e) => {
    e.preventDefault();
    setError("");
    setSuccessMsg("");

    const userCheck = authService.validateUsername(username);
    if (!userCheck.valid) {
      setError(userCheck.error);
      return;
    }

    if (!name.trim() || name.trim().length < 2) {
      setError("Full name is required (minimum 2 characters).");
      return;
    }

    const emailCheck = authService.validateEmail(email);
    if (!emailCheck.valid) {
      setError(emailCheck.error);
      return;
    }

    const passCheck = authService.validatePassword(password);
    if (!passCheck.valid) {
      setError(passCheck.error);
      return;
    }

    if (password !== confirmPassword) {
      setError("Passwords do not match!");
      return;
    }

    if (role === "Ambulance Staff" && !credentialId.trim()) {
      setError("Ambulance staff must provide an Ambulance Plate No. or Paramedic Badge ID.");
      return;
    }
    if (role === "Hospital Staff" && !credentialId.trim()) {
      setError("Hospital staff must provide a Trauma Facility License Code.");
      return;
    }
    if (role === "Administrator" && !credentialId.trim()) {
      setError("System Administrator registration requires an HQ Security Passcode.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await authService.initiateRegister({
        username: userCheck.sanitized,
        name: name.trim(),
        email: emailCheck.sanitized,
        role,
        password,
        credentialId: credentialId.trim()
      });

      setOtpMeta({
        email: res.email || emailCheck.sanitized,
        deliveryMode: res.delivery_mode || "DEV_SIMULATED",
        expiresIn: res.expires_in_seconds || 300,
        cooldown: res.resend_cooldown_seconds || 60,
        otpPreview: res.otp_preview || null,
      });
      setStep(2);
    } catch (err) {
      setError(err.message || "Failed to initiate signup.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleVerifySignupOtp = async (enteredOtp) => {
    const newUser = await authService.verifyRegisterOtp({
      email: otpMeta.email,
      otp: enteredOtp,
    });
    setSuccessMsg("Email verified & account created! Redirecting to command console...");
    setTimeout(() => {
      if (onRegister) {
        onRegister(newUser);
      }
    }, 500);
  };

  return (
    <div className="login-page">
      <div className="login-card register-card">
        <button className="back-btn" onClick={onBack}>
          <ArrowLeft size={18} /> Back to Sign In
        </button>

        <div className="login-logo">
          <Activity size={35} />
          <h2>SERN</h2>
          <p>Smart Emergency Response Network</p>
        </div>

        <h2>{step === 1 ? "Create Personnel Account" : "Verify Your Email"}</h2>
        <p className="login-subtitle">
          {step === 1
            ? "Step 1 of 2 — Enter your account details. We will verify your email before activating access."
            : "Step 2 of 2 — Complete email verification to finish creating your verified account."}
        </p>

        {error && (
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

        {successMsg && (
          <div style={{
            background: "rgba(16, 185, 129, 0.15)",
            border: "1px solid #10b981",
            color: "#6ee7b7",
            padding: "10px 12px",
            borderRadius: "8px",
            fontSize: "12px",
            marginBottom: "16px",
            display: "flex",
            alignItems: "center",
            gap: "8px"
          }}>
            <CheckCircle2 size={16} />
            <span>{successMsg}</span>
          </div>
        )}

        {step === 1 ? (
          <form onSubmit={handleInitiateSignup}>
            <label>Username (Unique)</label>
            <div className="login-input">
              <User size={18} />
              <input
                type="text"
                placeholder="e.g. alex_morgan (letters, numbers, . _ -)"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                minLength={3}
                maxLength={30}
                autoFocus
              />
            </div>

            <label>Full Legal Name</label>
            <div className="login-input">
              <User size={18} />
              <input
                type="text"
                placeholder="e.g. Alex Morgan or Dr. Rajesh Kumar"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <label>Official Email Address</label>
            <div className="login-input">
              <Mail size={18} />
              <input
                type="email"
                placeholder="name@domain.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <label>Network Role</label>
            <select
              value={role}
              onChange={(e) => {
                setRole(e.target.value);
                setCredentialId("");
              }}
            >
              <option value="Ambulance Staff">🚑 Ambulance Paramedic / Fleet Staff</option>
              <option value="Hospital Staff">🏥 Hospital Trauma Unit Desk</option>
              <option value="Administrator">👑 Administrator (HQ Dispatch Command)</option>
              <option value="Public Citizen">👥 Citizen / Public Observer</option>
            </select>

            {role === "Ambulance Staff" && (
              <>
                <label>Ambulance Plate No. / Paramedic Badge ID</label>
                <div className="login-input">
                  <Ambulance size={18} />
                  <input
                    type="text"
                    placeholder="e.g. KA-01-EM-1080 or BLR-AMB-402"
                    value={credentialId}
                    onChange={(e) => setCredentialId(e.target.value)}
                    required
                  />
                </div>
              </>
            )}

            {role === "Hospital Staff" && (
              <>
                <label>Hospital Facility License / Trauma ID</label>
                <div className="login-input">
                  <Building2 size={18} />
                  <input
                    type="text"
                    placeholder="e.g. HOSP-VICTORIA-ICU"
                    value={credentialId}
                    onChange={(e) => setCredentialId(e.target.value)}
                    required
                  />
                </div>
              </>
            )}

            {role === "Administrator" && (
              <>
                <label>HQ Dispatcher Security Passcode</label>
                <div className="login-input">
                  <KeyRound size={18} />
                  <input
                    type="text"
                    placeholder="e.g. ADMIN-HQ-2026"
                    value={credentialId}
                    onChange={(e) => setCredentialId(e.target.value)}
                    required
                  />
                </div>
              </>
            )}

            <label>Create Password (Min 8 Characters)</label>
            <div className="login-input">
              <LockKeyhole size={18} />
              <input
                type={showPassword ? "text" : "password"}
                placeholder="Minimum 8 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                maxLength={64}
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

            <label>Confirm Password</label>
            <div className="login-input">
              <LockKeyhole size={18} />
              <input
                type={showConfirmPassword ? "text" : "password"}
                placeholder="Repeat your password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                minLength={8}
                maxLength={64}
              />
              <button
                type="button"
                onClick={() => setShowConfirmPassword((prev) => !prev)}
                aria-label={showConfirmPassword ? "Hide confirm password" : "Show confirm password"}
                style={{ background: "transparent", border: "none", color: "#94a3b8", cursor: "pointer", padding: "4px" }}
              >
                {showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>

            <button type="submit" className="login-submit" disabled={isSubmitting}>
              {isSubmitting ? "Checking Details & Sending OTP..." : "Continue / Send Email OTP →"}
            </button>
          </form>
        ) : (
          <EmailOtpStep
            email={otpMeta?.email || email}
            deliveryMode={otpMeta?.deliveryMode || "DEV_SIMULATED"}
            initialExpiresIn={otpMeta?.expiresIn || 300}
            initialCooldown={otpMeta?.cooldown || 60}
            otpPreview={otpMeta?.otpPreview}
            submitLabel="Verify Email & Create Account →"
            onVerify={handleVerifySignupOtp}
            onResend={() => authService.resendEmailOtp({ email: otpMeta?.email || email, purpose: "SIGNUP" })}
            onBackToStep1={() => {
              setStep(1);
              setError("");
            }}
          />
        )}

        <div className="login-footer">
          <p>
            Already have an account?{" "}
            <button
              type="button"
              className="register-link"
              onClick={onBack}
              style={{ background: "none", border: "none", color: "#38bdf8", cursor: "pointer", fontWeight: "bold" }}
            >
              Sign In here
            </button>
          </p>
        </div>
      </div>
    </div>
  );
}

export default RegisterPage;
