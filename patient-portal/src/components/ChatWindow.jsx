import { useState, useEffect, useRef } from 'react';
import { startSession, sendChat, triggerSynthesis } from '../api';
import UploadZone from './UploadZone';
import SynthesisResult from './SynthesisResult';
import './ChatWindow.css';

const API_BASE = 'http://localhost:8000';

export default function ChatWindow({ auth }) {
  const [sessionId, setSessionId]     = useState(null);
  const [messages, setMessages]       = useState([]);
  const [input, setInput]             = useState('');
  const [loading, setLoading]         = useState(false);
  const [intakeComplete, setIntake]   = useState(false);
  const [redFlag, setRedFlag]         = useState(null);
  const [coverage, setCoverage]       = useState(0);
  const [showUpload, setShowUpload]   = useState(false);
  const [synthesis, setSynthesis]     = useState(null);
  const [synthesising, setSynthesising] = useState(false);
  const [returnVisit, setReturnVisit] = useState(null); // {prior_doctor, prior_chief_complaint}
  const [returnChoice, setReturnChoice] = useState(null); // 'same' | 'new' | null
  const bottomRef = useRef(null);

  // Check for prior visits and show return screen if applicable
  useEffect(() => {
    async function init() {
      try {
        // Check if patient has prior completed visits
        const resp = await fetch(
          `${API_BASE}/patient/${auth.patient_id}/prior-visit`,
          { headers: { 'Authorization': `Bearer ${auth.access_token}` } }
        );
        if (resp.ok) {
          const data = await resp.json();
          if (data.has_prior_visit) {
            setReturnVisit(data);
            return; // don't start session yet — show choice screen first
          }
        }
      } catch (_) { /* no prior visit or endpoint missing — proceed normally */ }

      // No prior visit — start fresh
      await startFreshSession();
    }
    init();
  }, []);

  async function startFreshSession() {
    try {
      const data = await startSession(auth.patient_id, auth.access_token);
      setSessionId(data.session_id);
      setMessages([{
        id: 'greet', role: 'agent',
        content: `Hello ${auth.name}! I'm PULSE, your pre-appointment assistant. How can I help you today?`,
        ts: new Date(),
      }]);
    } catch (e) {
      setMessages([{ id: 'err', role: 'system', content: 'Could not connect to server.', ts: new Date() }]);
    }
  }

  async function handleReturnChoice(choice) {
    setReturnChoice(choice);
    setReturnVisit(null);
    try {
      const resp = await fetch(`${API_BASE}/intake/return-visit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ patient_id: auth.patient_id, choice, access_token: auth.access_token })
      });
      const data = await resp.json();
      if (choice === 'same') {
        setSessionId(data.session_id);
        setIntake(true);
        setMessages([{
          id: 'return', role: 'agent',
          content: `Welcome back! We've notified Dr. ${data.prior_doctor || 'your previous doctor'} that you're here for a follow-up on: "${data.prior_chief_complaint}". Please wait a moment while they prepare.`,
          ts: new Date(),
        }]);
      } else {
        setSessionId(data.session_id);
        setMessages([{
          id: 'greet', role: 'agent',
          content: `Welcome back, ${auth.name}! I'm PULSE. Let's go through a quick intake for your new concern. How can I help you today?`,
          ts: new Date(),
        }]);
      }
    } catch (e) {
      await startFreshSession();
    }
  }

  // Auto-scroll
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  // Auto-trigger synthesis when intake complete
  useEffect(() => {
    if (intakeComplete && sessionId && !synthesis && !synthesising) {
      runSynthesis();
    }
  }, [intakeComplete]);

  async function runSynthesis() {
    setSynthesising(true);
    try {
      const result = await triggerSynthesis(sessionId, auth.access_token);
      setSynthesis(result);
    } catch (e) {
      console.error('Synthesis failed:', e);
    } finally {
      setSynthesising(false);
    }
  }

  async function handleSend(e) {
    e.preventDefault();
    const msg = input.trim();
    if (!msg || loading || !sessionId) return;

    const userMsg = { id: crypto.randomUUID(), role: 'patient', content: msg, ts: new Date() };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const data = await sendChat(auth.patient_id, sessionId, msg, auth.access_token);

      if (data.halt && data.red_flag) {
        setRedFlag(data.red_flag);
        setMessages(prev => [...prev, {
          id: crypto.randomUUID(), role: 'emergency',
          content: data.reply, ts: new Date(),
        }]);
      } else {
        setMessages(prev => [...prev, {
          id: crypto.randomUUID(), role: 'agent',
          content: data.reply, ts: new Date(),
        }]);
        if (data.opqrst_coverage != null) setCoverage(data.opqrst_coverage);
        if (data.intake_complete) setIntake(true);
      }
    } catch (err) {
      setMessages(prev => [...prev, {
        id: crypto.randomUUID(), role: 'system',
        content: 'Network error. Please try again.', ts: new Date(),
      }]);
    } finally {
      setLoading(false);
    }
  }

  const pct = Math.round(coverage * 100);

  // ── Return Visit Choice Screen ─────────────────────────────────────────────
  if (returnVisit) {
    return (
      <div className="chat-page" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div style={{
          background: '#0d1117', border: '1px solid #1e2535', borderRadius: '16px',
          padding: '40px', maxWidth: '480px', width: '100%', textAlign: 'center'
        }}>
          <div style={{ color: '#7c3aed', fontSize: '11px', fontWeight: 700, letterSpacing: '0.07em', textTransform: 'uppercase', marginBottom: '12px' }}>
            Welcome Back
          </div>
          <h2 style={{ color: '#f1f5f9', fontSize: '20px', fontWeight: 700, marginBottom: '8px' }}>
            Is this a follow-up or a new concern?
          </h2>
          <p style={{ color: '#64748b', fontSize: '13px', marginBottom: '28px' }}>
            Your last visit was about: <span style={{ color: '#c4b5fd', fontWeight: 600 }}>"{returnVisit.prior_chief_complaint}"</span>
          </p>
          <div style={{ display: 'flex', gap: '12px', justifyContent: 'center' }}>
            <button
              onClick={() => handleReturnChoice('same')}
              style={{
                flex: 1, padding: '16px', border: '2px solid #134e4a', borderRadius: '10px',
                background: '#0a1e1c', cursor: 'pointer', textAlign: 'left'
              }}
            >
              <div style={{ color: '#4ade80', fontWeight: 700, fontSize: '13px', marginBottom: '6px' }}>✓ Same condition</div>
              <div style={{ color: '#64748b', fontSize: '11px' }}>Return to Dr. {returnVisit.prior_doctor || 'your previous doctor'}</div>
              <div style={{ color: '#475569', fontSize: '10px', marginTop: '4px' }}>No new questions needed</div>
            </button>
            <button
              onClick={() => handleReturnChoice('new')}
              style={{
                flex: 1, padding: '16px', border: '2px solid #3b1f6e', borderRadius: '10px',
                background: '#160d2e', cursor: 'pointer', textAlign: 'left'
              }}
            >
              <div style={{ color: '#c4b5fd', fontWeight: 700, fontSize: '13px', marginBottom: '6px' }}>+ New concern</div>
              <div style={{ color: '#64748b', fontSize: '11px' }}>Start a fresh intake</div>
              <div style={{ color: '#475569', fontSize: '10px', marginTop: '4px' }}>Prior history still loaded</div>
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="chat-page">
      {/* Sidebar */}
      <aside className="chat-sidebar">
        <div className="sidebar-logo">
          <div className="sidebar-logo-icon">
            <svg width="20" height="20" viewBox="0 0 28 28" fill="none">
              <path d="M14 3L25 8.5V19.5L14 25L3 19.5V8.5L14 3Z"
                stroke="#3b82f6" strokeWidth="1.5" fill="none"/>
              <path d="M14 8v12M8 14h12" stroke="#3b82f6" strokeWidth="2" strokeLinecap="round"/>
            </svg>
          </div>
          <span className="sidebar-logo-text">PULSE</span>
        </div>

        <div className="sidebar-patient">
          <div className="sidebar-label">Patient</div>
          <div className="sidebar-name">{auth.name}</div>
          <div className="sidebar-id">{auth.patient_id}</div>
        </div>

        <div className="sidebar-section">
          <div className="sidebar-label">Intake Progress</div>
          <div className="sidebar-progress">
            <div className="progress-bar" style={{ marginBottom: 6 }}>
              <div className="progress-fill" style={{ width: `${pct}%` }} />
            </div>
            <div className="sidebar-pct">
              {intakeComplete ? (
                <span style={{ color: 'var(--green)' }}>Complete</span>
              ) : `${pct}% covered`}
            </div>
          </div>

          <div className="opqrst-list">
            {['Onset','Provocation','Quality','Region','Severity','Timing','Medications','History'].map((f,i) => (
              <div key={f} className={`opqrst-item ${pct >= (i+1)*12.5 ? 'covered' : ''}`}>
                <span className="opqrst-dot" />
                <span>{f}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="sidebar-section">
          <div className="sidebar-label">Documents</div>
          <button
            className={`btn btn-ghost sidebar-upload-btn ${showUpload ? 'active' : ''}`}
            onClick={() => setShowUpload(v => !v)}
            id="toggle-upload-btn"
          >
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
              <path d="M7 9V3M7 3L4 6M7 3l3 3" stroke="currentColor"
                strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"/>
              <path d="M2 10h10" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round"/>
            </svg>
            Upload files
          </button>
        </div>

        {showUpload && sessionId && (
          <div className="sidebar-upload-zone">
            <UploadZone
              sessionId={sessionId}
              patientId={auth.patient_id}
              token={auth.access_token}
              onUploaded={(name) => {
                setMessages(prev => [...prev, {
                  id: crypto.randomUUID(), role: 'system',
                  content: `Document uploaded: ${name} — being processed in background.`,
                  ts: new Date(),
                }]);
              }}
            />
          </div>
        )}

        <div className="sidebar-safe">
          <div className="dot-pulse" />
          <span>Safety check active</span>
        </div>
      </aside>

      {/* Main chat area */}
      <main className="chat-main">
        {/* Header bar */}
        <div className="chat-header">
          <div>
            <div className="chat-header-title">Pre-Appointment Intake</div>
            <div className="chat-header-sub">
              {intakeComplete
                ? 'Intake complete — generating your summary'
                : 'Describe your symptoms naturally — I\'ll guide you'}
            </div>
          </div>
          {sessionId && (
            <div className="chat-session-id">Session: {sessionId.slice(0,8)}…</div>
          )}
        </div>

        {/* Messages */}
        <div className="chat-messages">
          {messages.map(msg => (
            <Message key={msg.id} msg={msg} />
          ))}

          {loading && (
            <div className="msg msg-agent fade-in">
              <div className="msg-avatar msg-avatar--agent">P</div>
              <div className="msg-bubble msg-bubble--agent">
                <div className="typing-indicator">
                  <span className="typing-dot"/><span className="typing-dot"/><span className="typing-dot"/>
                </div>
              </div>
            </div>
          )}

          {intakeComplete && !synthesis && (
            <div className="synthesising-notice fade-in">
              <div className="flex items-center gap-3">
                <div className="dot-pulse" />
                <span>Running parallel analysis — Symptom Lens, History Lens, Risk Lens…</span>
              </div>
            </div>
          )}

          {synthesis && (
            <div className="synthesis-success fade-in" style={{ textAlign: 'center', marginTop: '20px', padding: '20px', background: 'var(--bg-secondary)', borderRadius: '12px' }}>
              <div style={{ fontSize: '24px', marginBottom: '10px' }}>✅</div>
              <h3 style={{ margin: '0 0 10px 0' }}>Intake Complete</h3>
              <p style={{ margin: 0, color: 'var(--text-secondary)' }}>Your clinical report has been securely submitted to the doctor. Please proceed to the waiting room.</p>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Input bar */}
        {!intakeComplete && !redFlag && (
          <form className="chat-input-bar" onSubmit={handleSend}>
            <button
              type="button"
              className="btn btn-ghost"
              style={{ padding: '0 12px', fontSize: '20px', border: 'none', color: 'var(--text-secondary)' }}
              onClick={() => setShowUpload(v => !v)}
              title="Upload document"
              disabled={loading || !sessionId}
            >
              +
            </button>
            <input
              id="chat-message-input"
              className="input chat-input"
              placeholder="Describe your symptoms…"
              value={input}
              onChange={e => setInput(e.target.value)}
              disabled={loading || !sessionId}
              autoComplete="off"
            />
            <button
              id="chat-send-btn"
              type="submit"
              className="btn btn-primary chat-send-btn"
              disabled={loading || !input.trim() || !sessionId}
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                <path d="M14 8L2 2l3 6-3 6 12-6z" fill="currentColor"/>
              </svg>
              Send
            </button>
          </form>
        )}

        {redFlag && (
          <div className="chat-halted-bar">
            <span>Session paused — Emergency instructions shown above.</span>
          </div>
        )}
      </main>
    </div>
  );
}

function Message({ msg }) {
  const isAgent   = msg.role === 'agent';
  const isPatient = msg.role === 'patient';
  const isSystem  = msg.role === 'system';
  const isEmergency = msg.role === 'emergency';

  if (isEmergency) {
    return (
      <div className="red-flag-alert fade-in" style={{ margin: '12px 0', background: '#0f2820', border: '1px solid #134e4a' }}>
        <h3 style={{ color: '#4ade80', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
            <circle cx="9" cy="9" r="8" stroke="#4ade80" strokeWidth="1.5"/>
            <path d="M9 5v5M9 12.5v.5" stroke="#4ade80" strokeWidth="1.5" strokeLinecap="round"/>
          </svg>
          On-Call Specialist Alerted
        </h3>
        <p style={{ color: '#86efac', marginTop: '8px' }}>{msg.content}</p>
      </div>
    );
  }

  if (isSystem) {
    return (
      <div className="msg-system fade-in">
        {msg.content}
      </div>
    );
  }

  return (
    <div className={`msg ${isPatient ? 'msg-patient' : 'msg-agent'} fade-in`}>
      {isAgent && (
        <div className="msg-avatar msg-avatar--agent">P</div>
      )}
      <div className={`msg-bubble ${isPatient ? 'msg-bubble--patient' : 'msg-bubble--agent'}`}>
        {msg.content}
      </div>
      {isPatient && (
        <div className="msg-avatar msg-avatar--patient">
          {msg.content[0]?.toUpperCase() || 'U'}
        </div>
      )}
    </div>
  );
}
