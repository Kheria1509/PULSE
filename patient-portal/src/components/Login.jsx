import { useState } from 'react';
import { loginPatient, requestOtp } from '../api';
import './Login.css';

export default function Login({ onLogin }) {
  const [identifier, setIdentifier] = useState('');
  const [otp, setOtp]             = useState('');
  const [loading, setLoading]     = useState(false);
  const [error, setError]         = useState('');
  const [step, setStep]           = useState('id'); // 'id' | 'otp'

  async function handleSubmit(e) {
    e.preventDefault();
    setLoading(true); setError('');
    try {
      if (step === 'id') {
        await requestOtp(identifier.trim());
        setStep('otp');
      } else {
        const data = await loginPatient(identifier.trim(), otp.trim());
        onLogin(data);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-page">
      {/* Background gradient blobs */}
      <div className="login-blob login-blob-1" />
      <div className="login-blob login-blob-2" />

      <div className="login-card fade-in">
        {/* Logo */}
        <div className="login-logo">
          <div className="login-logo-icon">
            <svg width="28" height="28" viewBox="0 0 28 28" fill="none">
              <path d="M14 3L25 8.5V19.5L14 25L3 19.5V8.5L14 3Z"
                stroke="#3b82f6" strokeWidth="1.5" fill="none"/>
              <path d="M14 8v12M8 14h12" stroke="#3b82f6" strokeWidth="2"
                strokeLinecap="round"/>
            </svg>
          </div>
          <div>
            <div className="login-logo-name">PULSE</div>
            <div className="login-logo-sub">Patient Intake System</div>
          </div>
        </div>

        <div className="login-divider" />

        {/* Step indicator */}
        <div className="login-steps">
          <div className={`login-step ${step === 'id'  ? 'active' : 'done'}`}>
            <span className="step-num">{step === 'otp' ? '✓' : '1'}</span>
            <span>Identifier</span>
          </div>
          <div className="step-line" />
          <div className={`login-step ${step === 'otp' ? 'active' : ''}`}>
            <span className="step-num">2</span>
            <span>Verification</span>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          {step === 'id' ? (
            <div className="login-field fade-in">
              <label className="login-label">Patient ID or Full Name</label>
              <input
                id="patient-id-input"
                className="input login-input"
                placeholder="e.g. PAT-001 or Raj Mehta"
                value={identifier}
                onChange={e => setIdentifier(e.target.value)}
                autoFocus
                required
              />
              <p className="login-hint">
                Enter your registered Patient ID or Full Name
              </p>
            </div>
          ) : (
            <div className="login-field fade-in">
              <label className="login-label">One-Time Password</label>
              <input
                id="otp-input"
                className="input login-input login-otp"
                placeholder="Enter OTP"
                value={otp}
                onChange={e => setOtp(e.target.value)}
                autoFocus
                required
                maxLength={6}
              />
              <p className="login-hint">
                OTP sent to your registered phone number
                <span className="hint-dev">&nbsp;(Dev: use 123456)</span>
              </p>
            </div>
          )}

          {error && (
            <div className="login-error fade-in">{error}</div>
          )}

          <button
            id="login-submit-btn"
            type="submit"
            className="btn btn-primary w-full"
            disabled={loading || (step === 'id' ? !identifier.trim() : !otp.trim())}
          >
            {loading ? (
              <span className="flex items-center gap-2">
                <span className="typing-dot"/><span className="typing-dot"/><span className="typing-dot"/>
              </span>
            ) : step === 'id' ? 'Continue' : 'Verify & Start'}
          </button>

          {step === 'otp' && (
            <button
              type="button"
              className="btn btn-ghost w-full"
              style={{ marginTop: 8 }}
              onClick={() => { setStep('id'); setError(''); }}
            >
              Back
            </button>
          )}
        </form>

        <div className="login-consent">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
            <path d="M7 1.5a5.5 5.5 0 100 11 5.5 5.5 0 000-11zM7 6v4M7 4.5v.5"
              stroke="#4a5a74" strokeWidth="1.3" strokeLinecap="round"/>
          </svg>
          <span>
            This is a pre-triage assistant, not a diagnostic service.
            A clinician will review all information before any medical decision.
          </span>
        </div>
      </div>
    </div>
  );
}
