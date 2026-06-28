import { useEffect, useState, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import Sidebar from '../components/Sidebar';
import { getDoctorProfile, acceptPatient, getPendingDispatches, scheduleAppointment } from '../api';
import { Activity, Clock, CheckCircle, AlertTriangle, MapPin, Calendar, X } from 'lucide-react';

const riskColor = (level) => {
  if (!level) return '#4ade80';
  const l = level.toLowerCase();
  if (l === 'critical' || l === 'high') return '#f87171';
  if (l === 'moderate') return '#fbbf24';
  return '#4ade80';
};

function ScheduleModal({ visitId, doctorHospital, onConfirm, onCancel }) {
  const [time, setTime] = useState('');
  const [location, setLocation] = useState(doctorHospital || '');
  const [loading, setLoading] = useState(false);

  // Compute min datetime in local time (YYYY-MM-DDTHH:mm format required by browser)
  const minDateTime = new Date(new Date().getTime() - new Date().getTimezoneOffset() * 60000)
    .toISOString().slice(0, 16);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!time) return alert('Please select an appointment date and time.');
    setLoading(true);
    await onConfirm(visitId, time, location);
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 1000,
      background: 'rgba(0,0,0,0.75)', backdropFilter: 'blur(4px)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
    }}>
      <div style={{
        background: '#0d1117', border: '1px solid #1e2535', borderRadius: '16px',
        width: '100%', maxWidth: '440px', padding: '2rem',
        boxShadow: '0 25px 50px rgba(0,0,0,0.6)',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
          <div>
            <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 700, color: '#f1f5f9' }}>Schedule Appointment</h3>
            <p style={{ margin: '4px 0 0', fontSize: '12px', color: '#64748b' }}>Set the time and location for the patient's visit</p>
          </div>
          <button onClick={onCancel} style={{ all: 'unset', cursor: 'pointer', color: '#475569' }}>
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', fontWeight: 600, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '6px' }}>
              <Calendar size={12} /> Appointment Date & Time
            </label>
            <input
              type="datetime-local"
              className="form-input"
              value={time}
              min={minDateTime}
              onChange={e => setTime(e.target.value)}
              style={{ fontSize: '13px', colorScheme: 'dark' }}
            />
          </div>

          <div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', fontWeight: 600, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '6px' }}>
              <MapPin size={12} /> Location / Room Number
            </label>
            <input
              type="text"
              className="form-input"
              placeholder="e.g. Room 204, Block B — City General Hospital"
              value={location}
              onChange={e => setLocation(e.target.value)}
              style={{ fontSize: '13px' }}
            />
          </div>

          <div style={{ display: 'flex', gap: '8px', marginTop: '0.5rem' }}>
            <button type="button" onClick={onCancel}
              style={{ flex: 1, padding: '10px', borderRadius: '8px', border: '1px solid #1e2535', background: 'transparent', color: '#64748b', cursor: 'pointer', fontSize: '13px' }}>
              Skip for Now
            </button>
            <button type="submit" disabled={loading}
              style={{ flex: 2, padding: '10px', borderRadius: '8px', border: 'none', background: '#1d4ed8', color: '#fff', cursor: 'pointer', fontSize: '13px', fontWeight: 600 }}>
              {loading ? 'Sending...' : '✉️ Confirm & Notify Patient'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function PatientCard({ req, onAccept }) {
  const risk = req.overall_risk_level || 'low';
  const isReturn = req.visit_type === 'returning_same' || req.visit_type === 'returning_new';
  const isEmergency = risk === 'critical' || req.visit_type === 'emergency';

  return (
    <div style={{
      background: isEmergency ? '#140608' : '#0d1117',
      border: `1px solid ${isEmergency ? '#dc2626' : riskColor(risk) + '30'}`,
      borderRadius: '12px', padding: '1rem 1.25rem', marginBottom: '0.75rem',
      borderLeft: `4px solid ${riskColor(risk)}`,
      boxShadow: isEmergency ? '0 0 20px rgba(220,38,38,0.25), 0 0 40px rgba(220,38,38,0.10)' : 'none',
      animation: isEmergency ? 'emergencyPulse 1.8s ease-in-out infinite' : 'none',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '10px' }}>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>

          {/* Emergency banner — shown only for critical cases */}
          {isEmergency && (
            <span style={{
              fontSize: '11px', fontWeight: 800, padding: '3px 10px', borderRadius: '20px',
              color: '#fff', background: '#dc2626', border: '1px solid #ef4444',
              letterSpacing: '0.05em', display: 'flex', alignItems: 'center', gap: '4px',
            }}>
              🚨 EMERGENCY
            </span>
          )}

          <span style={{ fontSize: '10px', fontWeight: 700, padding: '2px 8px', borderRadius: '20px', color: riskColor(risk), background: `${riskColor(risk)}15`, border: `1px solid ${riskColor(risk)}40` }}>
            {risk.toUpperCase()} RISK
          </span>
          {!isEmergency && (
            <span style={{ fontSize: '10px', color: '#64748b' }}>
              {isReturn ? '🔄 Return Visit' : '🆕 New Patient'}
            </span>
          )}
          {req.recommended_specialty && (
            <span style={{ fontSize: '10px', color: '#7c3aed', background: '#160d2e', padding: '2px 8px', borderRadius: '20px', border: '1px solid #3b1f6e' }}>
              {req.recommended_specialty}
            </span>
          )}
        </div>
        <span style={{ fontSize: '10px', color: '#334155' }}>
          {req.created_at ? new Date(req.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}
        </span>
      </div>

      {/* Chief Complaint */}
      <div style={{ fontSize: '14px', fontWeight: 700, color: isEmergency ? '#fca5a5' : '#f1f5f9', marginBottom: '6px' }}>
        {req.chief_complaint || 'No chief complaint specified'}
      </div>

      {/* Summary Line */}
      <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '8px', lineHeight: 1.6 }}>
        {[
          req.onset && `Onset: ${req.onset}`,
          req.region && `Region: ${req.region}`,
          req.severity && `Severity: ${req.severity}`,
        ].filter(Boolean).join(' · ')}
      </div>

      {/* Medication / disagreement flags */}
      {(req.disagreement_flags?.length > 0 || req.medications?.length > 0) && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginBottom: '10px' }}>
          {req.medications?.slice(0, 2).map((m, i) => (
            <span key={i} style={{ fontSize: '10px', color: '#5eead4', background: '#0a1e1c', padding: '2px 7px', borderRadius: '20px', border: '1px solid #134e4a' }}>
              💊 {m}
            </span>
          ))}
          {req.disagreement_flags?.length > 0 && (
            <span style={{ fontSize: '10px', color: '#fbbf24', background: '#1c0f00', padding: '2px 7px', borderRadius: '20px', border: '1px solid #713f12', display: 'flex', alignItems: 'center', gap: '3px' }}>
              <AlertTriangle size={9} /> {req.disagreement_flags.length} flag{req.disagreement_flags.length > 1 ? 's' : ''}
            </span>
          )}
        </div>
      )}

      {/* Actions */}
      <div style={{ display: 'flex', gap: '8px' }}>
        <button
          onClick={() => onAccept(req.visit_id)}
          style={{
            flex: 1, padding: isEmergency ? '10px' : '8px', borderRadius: '8px', border: 'none',
            background: isEmergency ? '#7f1d1d' : '#134e4a',
            color: isEmergency ? '#fca5a5' : '#4ade80',
            cursor: 'pointer', fontWeight: 700, fontSize: isEmergency ? '13px' : '12px',
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px',
          }}>
          <CheckCircle size={13} /> {isEmergency ? '🚨 Respond to Emergency' : 'Accept Patient'}
        </button>
      </div>
    </div>
  );
}

export default function Inbox() {
  const [profile, setProfile] = useState(null);
  const [requests, setRequests] = useState([]);
  const [wsStatus, setWsStatus] = useState('connecting');
  const [scheduling, setScheduling] = useState(null); // { visitId } when modal is open
  const wsRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    getDoctorProfile().then(p => {
      setProfile(p);
      // 1. Load any missed dispatches from DB first
      getPendingDispatches().then(pending => {
        if (pending?.length > 0) setRequests(pending);
      });
      // 2. Then open WebSocket for live ones
      connectWebSocket(p.id);
    });
    return () => { if (wsRef.current) wsRef.current.close(); };
  }, []);

  const connectWebSocket = (doctorId) => {
    const ws = new WebSocket(`ws://localhost:8000/ws/doctor/${doctorId}`);
    ws.onopen = () => setWsStatus('connected');
    ws.onclose = () => setWsStatus('disconnected');
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.type === 'new_patient_request') {
        // Avoid duplicates if already loaded from pending endpoint
        setRequests(prev => {
          const exists = prev.some(r => r.visit_id === data.visit_id);
          return exists ? prev : [data, ...prev];
        });
      } else if (data.type === 'patient_request_expired') {
        setRequests(prev => prev.filter(r => r.visit_id !== data.visit_id));
      } else if (data.type === 'RETURN_VISIT_DISPATCH') {
        const payload = data.payload || data;
        setRequests(prev => {
          const exists = prev.some(r => r.visit_id === payload.visit_id);
          return exists ? prev : [{ ...payload, isReturn: true }, ...prev];
        });
      }
    };
    wsRef.current = ws;
  };

  const handleAccept = async (visitId) => {
    try {
      await acceptPatient(visitId);
      // Remove from local list immediately
      setRequests(prev => prev.filter(r => r.visit_id !== visitId));
      // Open scheduling modal
      setScheduling({ visitId });
    } catch {
      alert('Failed to accept — patient may have already been taken by another doctor.');
      setRequests(prev => prev.filter(r => r.visit_id !== visitId));
    }
  };

  const handleScheduleConfirm = async (visitId, time, location) => {
    try {
      await scheduleAppointment(visitId, time, location);
    } catch (e) {
      console.warn('Schedule failed (non-critical):', e);
    }
    setScheduling(null);
    navigate(`/consultation/${visitId}`);
  };

  const handleScheduleSkip = () => {
    const visitId = scheduling?.visitId;
    setScheduling(null);
    if (visitId) navigate(`/consultation/${visitId}`);
  };

  return (
    <div className="app-container">
      <Sidebar />
      {scheduling && (
        <ScheduleModal
          visitId={scheduling.visitId}
          doctorHospital={profile?.hospital || ''}
          onConfirm={handleScheduleConfirm}
          onCancel={handleScheduleSkip}
        />
      )}
      <main className="main-content" style={{ padding: '1.5rem', maxWidth: '720px' }}>
        <header style={{ marginBottom: '1.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <h1 style={{ margin: 0, fontSize: '22px', fontWeight: 700 }}>Live Inbox</h1>
            <span style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: wsStatus === 'connected' ? '#4ade80' : '#f87171' }}>
              <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: wsStatus === 'connected' ? '#4ade80' : '#f87171', boxShadow: wsStatus === 'connected' ? '0 0 6px #4ade80' : 'none' }} />
              {wsStatus === 'connected' ? 'Listening for dispatches' : 'Disconnected'}
            </span>
          </div>
          <p style={{ margin: '4px 0 0', color: '#64748b', fontSize: '13px' }}>Real-time patient dispatches for your specialty</p>
        </header>

        {requests.length === 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '50vh', color: '#475569', textAlign: 'center' }}>
            <Activity size={40} style={{ marginBottom: '1rem', opacity: 0.3 }} />
            <div style={{ fontSize: '15px', fontWeight: 600, marginBottom: '6px' }}>No pending requests</div>
            <div style={{ fontSize: '13px', opacity: 0.7 }}>We'll notify you when a patient matching your specialty arrives.</div>
          </div>
        ) : (
          <div>
            <div style={{ fontSize: '11px', color: '#475569', marginBottom: '1rem' }}>
              {requests.length} pending request{requests.length !== 1 ? 's' : ''}
            </div>
            {requests.map(req => (
              <PatientCard key={req.visit_id} req={req} onAccept={handleAccept} />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
