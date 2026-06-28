import { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import Sidebar from '../components/Sidebar';
import SoapNoteModal from '../components/SoapNoteModal';
import { getMyPatients, getPatientTimeline, addPostVisitNotes } from '../api';
import { Users, FileText, Mic, Paperclip, ChevronRight, ChevronDown, Clock, Save, Upload, Activity } from 'lucide-react';

const API_BASE = 'http://localhost:8000';
const token = () => localStorage.getItem('doctor_token');

function ScoreBadge({ score }) {
  if (score === null || score === undefined) return <span style={{ color: '#475569', fontSize: '11px' }}>—</span>;
  const color = score >= 70 ? '#4ade80' : score >= 40 ? '#fbbf24' : '#f87171';
  const bg = score >= 70 ? '#0d1f16' : score >= 40 ? '#1c0f00' : '#1f0a13';
  const border = score >= 70 ? '#134e4a' : score >= 40 ? '#713f12' : '#881337';
  return (
    <span style={{ padding: '2px 8px', borderRadius: '20px', fontSize: '11px', fontWeight: 700, color, background: bg, border: `1px solid ${border}` }}>
      {score}
    </span>
  );
}

function RiskBadge({ level }) {
  const color = level === 'critical' || level === 'high' ? '#f87171' : level === 'moderate' ? '#fbbf24' : '#4ade80';
  return <span style={{ fontSize: '10px', fontWeight: 600, color }}>{(level || 'low').toUpperCase()}</span>;
}

// ── Visit Report Modal ────────────────────────────────────────────────────────
function VisitReportModal({ visit, onClose }) {
  const [showTranscript, setShowTranscript] = useState(false);
  const mr = visit.master_record || {};
  const hasMR = Object.keys(mr).length > 0 && !mr.error;

  const fmtDate = (d) => {
    if (!d) return '—';
    try { return new Date(d).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }); }
    catch { return d; }
  };

  const Section = ({ label, color = '#94a3b8', children }) => (
    <div>
      <div style={{ fontSize: '10px', fontWeight: 700, color, textTransform: 'uppercase', marginBottom: '8px', letterSpacing: '0.05em' }}>{label}</div>
      {children}
    </div>
  );

  const TextBlock = ({ text, color = '#cbd5e1' }) => (
    <div style={{ fontSize: '13px', color, lineHeight: 1.8, padding: '12px 14px', background: '#0d1117', border: '1px solid #1e2535', borderRadius: '10px', whiteSpace: 'pre-wrap' }}>
      {text || <span style={{ color: '#334155', fontStyle: 'italic' }}>Not recorded</span>}
    </div>
  );

  const lines = (visit.consultation_transcript || '').split('\n').filter(l => l.trim());
  const hasLabels = lines.some(l => /^(Doctor|Patient):/i.test(l));

  return (
    <div onClick={onClose} style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.8)', zIndex: 9999,
      display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '20px',
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        background: '#0d1117', border: '1px solid #1e2535', borderRadius: '16px',
        width: '100%', maxWidth: '760px', maxHeight: '90vh', display: 'flex', flexDirection: 'column',
        boxShadow: '0 30px 100px rgba(0,0,0,0.7)',
      }}>

        {/* Header */}
        <div style={{ padding: '20px 28px', borderBottom: '1px solid #1e2535', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexShrink: 0 }}>
          <div>
            <div style={{ fontSize: '17px', fontWeight: 700, color: '#f1f5f9', marginBottom: '5px' }}>📋 Visit Report</div>
            <div style={{ fontSize: '12px', color: '#475569' }}>
              {visit.chief_complaint || 'Clinical Visit'} &nbsp;·&nbsp; {fmtDate(visit.completed_at || visit.date)}
              {hasMR && <span style={{ marginLeft: '10px', fontSize: '10px', padding: '2px 8px', background: '#0a1e14', border: '1px solid #134e4a', borderRadius: '20px', color: '#4ade80' }}>✦ AI Synthesized</span>}
            </div>
          </div>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: '#475569', cursor: 'pointer', fontSize: '22px', lineHeight: 1 }}>✕</button>
        </div>

        {/* Body */}
        <div style={{ overflowY: 'auto', padding: '24px 28px', display: 'flex', flexDirection: 'column', gap: '22px' }}>

          {hasMR ? (
            <>
              {mr.consultation_summary && (
                <Section label="🧠 Consultation Summary" color="#a5b4fc">
                  <TextBlock text={mr.consultation_summary} color="#c4b5fd" />
                </Section>
              )}

              {mr.diagnosis && (
                <Section label="🔬 Diagnosis" color="#f87171">
                  <div style={{ fontSize: '15px', fontWeight: 700, color: '#fca5a5', padding: '12px 16px', background: '#1f0a0a', border: '1px solid #7f1d1d', borderRadius: '10px' }}>
                    {mr.diagnosis}
                  </div>
                  {mr.differential_diagnoses?.length > 0 && (
                    <div style={{ marginTop: '8px', display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                      {mr.differential_diagnoses.map((d, i) => (
                        <span key={i} style={{ fontSize: '11px', padding: '3px 10px', background: '#1f0d0d', border: '1px solid #7f1d1d', borderRadius: '20px', color: '#fca5a5' }}>⚬ {d}</span>
                      ))}
                    </div>
                  )}
                </Section>
              )}

              {mr.doctor_findings && (
                <Section label="🩺 Doctor's Findings" color="#67e8f9">
                  <TextBlock text={mr.doctor_findings} color="#a5f3fc" />
                </Section>
              )}

              <Section label="💊 Medications Prescribed" color="#5eead4">
                {visit.prescriptions?.length > 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                    {visit.prescriptions.map((rx, i) => (
                      <div key={i} style={{ padding: '12px 16px', background: '#0a1e14', border: '1px solid #134e4a', borderRadius: '10px' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                          <div>
                            <span style={{ fontSize: '14px', fontWeight: 700, color: '#5eead4' }}>{rx.drug}</span>
                            <span style={{ fontSize: '12px', color: '#94a3b8', marginLeft: '10px' }}>{rx.dosage}</span>
                          </div>
                          <div style={{ display: 'flex', gap: '6px', fontSize: '11px' }}>
                            <span style={{ padding: '3px 10px', background: '#0d1f16', borderRadius: '20px', color: '#86efac', border: '1px solid #166534' }}>{rx.frequency}</span>
                            <span style={{ padding: '3px 10px', background: '#0d1a2e', borderRadius: '20px', color: '#93c5fd', border: '1px solid #1e3a5f' }}>{rx.duration}</span>
                          </div>
                        </div>
                        {rx.instructions && (
                          <div style={{ marginTop: '8px', fontSize: '11px', color: '#64748b', borderTop: '1px solid #134e4a', paddingTop: '8px' }}>ℹ️ {rx.instructions}</div>
                        )}
                      </div>
                    ))}
                  </div>
                ) : <div style={{ fontSize: '12px', color: '#334155', fontStyle: 'italic' }}>No prescriptions issued</div>}
              </Section>

              {mr.plan && (
                <Section label="📋 Clinical Plan" color="#60a5fa">
                  <TextBlock text={mr.plan} color="#93c5fd" />
                </Section>
              )}

              {mr.flag_resolutions && mr.flag_resolutions !== 'No disagreements to resolve' && (
                <Section label="⚠ Flag Resolutions" color="#fbbf24">
                  <TextBlock text={mr.flag_resolutions} color="#fcd34d" />
                </Section>
              )}

              {mr.follow_up_date && (
                <Section label="📅 Recommended Follow-up" color="#a78bfa">
                  <div style={{ fontSize: '14px', fontWeight: 600, color: '#c4b5fd', padding: '10px 14px', background: '#13082a', border: '1px solid #3b1f7a', borderRadius: '10px' }}>
                    {mr.follow_up_date}
                  </div>
                </Section>
              )}

              {(mr.doctor_notes || visit.doctor_post_notes) && (
                <Section label="📝 Doctor's Additional Notes" color="#94a3b8">
                  <TextBlock text={mr.doctor_notes || visit.doctor_post_notes} />
                </Section>
              )}
            </>
          ) : (
            <>
              <div style={{ padding: '12px 16px', background: '#1c1800', border: '1px solid #713f12', borderRadius: '8px', fontSize: '12px', color: '#fbbf24' }}>
                ⚠ AI synthesis not available for this visit. Showing raw consultation data.
              </div>
              <Section label="💊 Medications Prescribed" color="#5eead4">
                {visit.prescriptions?.length > 0 ? visit.prescriptions.map((rx, i) => (
                  <div key={i} style={{ padding: '10px 14px', background: '#0a1e14', border: '1px solid #134e4a', borderRadius: '10px', marginBottom: '6px' }}>
                    <strong style={{ color: '#5eead4' }}>{rx.drug}</strong>
                    <span style={{ color: '#94a3b8', marginLeft: '8px' }}>{rx.dosage} — {rx.frequency} · {rx.duration}</span>
                  </div>
                )) : <div style={{ fontSize: '12px', color: '#334155', fontStyle: 'italic' }}>No prescriptions</div>}
              </Section>
              {visit.doctor_post_notes && (
                <Section label="📝 Doctor's Notes" color="#94a3b8">
                  <TextBlock text={visit.doctor_post_notes} />
                </Section>
              )}
            </>
          )}

          {visit.disagreement_flags?.length > 0 && (
            <Section label="⚠ Clinical Flags" color="#fbbf24">
              {visit.disagreement_flags.map((f, i) => (
                <div key={i} style={{ fontSize: '12px', color: '#fcd34d', padding: '8px 12px', background: '#1c0f00', border: '1px solid #713f12', borderRadius: '8px', marginBottom: '6px' }}>{f}</div>
              ))}
            </Section>
          )}

          {/* Raw Transcript — collapsed by default */}
          {visit.consultation_transcript && (
            <div>
              <button onClick={() => setShowTranscript(t => !t)} style={{
                width: '100%', padding: '10px 14px', background: '#0d1117', border: '1px dashed #1e2535',
                borderRadius: '10px', color: '#475569', cursor: 'pointer', fontSize: '11px', fontWeight: 600,
                textAlign: 'left', display: 'flex', justifyContent: 'space-between',
              }}>
                <span>🎙 Raw Consultation Transcript</span>
                <span>{showTranscript ? '▲ Hide' : '▼ Show'}</span>
              </button>
              {showTranscript && (
                <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '5px', maxHeight: '260px', overflowY: 'auto', padding: '12px', background: '#0a1e26', border: '1px solid #164e63', borderRadius: '10px' }}>
                  {!hasLabels && (
                    <div style={{ marginBottom: '8px', padding: '5px 10px', background: '#1c1800', border: '1px solid #713f12', borderRadius: '6px', fontSize: '10px', color: '#fbbf24' }}>
                      ⚠ Single-track — speaker labels not available
                    </div>
                  )}
                  {hasLabels ? lines.map((line, i) => {
                    const isDoc = /^Doctor:/i.test(line);
                    const color = isDoc ? '#67e8f9' : '#86efac';
                    return (
                      <div key={i} style={{ padding: '5px 10px', borderLeft: `2px solid ${color}`, borderRadius: '4px', background: isDoc ? '#061218' : '#06120d' }}>
                        <span style={{ fontSize: '9px', fontWeight: 700, color, display: 'block', marginBottom: '2px' }}>{isDoc ? 'DOCTOR' : 'PATIENT'}</span>
                        <span style={{ fontSize: '11px', color: '#cbd5e1' }}>{line.replace(/^(Doctor|Patient):\s*/i, '')}</span>
                      </div>
                    );
                  }) : (
                    <div style={{ fontSize: '11px', color: '#cbd5e1', lineHeight: 1.8, whiteSpace: 'pre-wrap' }}>{visit.consultation_transcript}</div>
                  )}
                </div>
              )}
            </div>
          )}

        </div>

        {/* Footer */}
        <div style={{ padding: '14px 28px', borderTop: '1px solid #1e2535', display: 'flex', justifyContent: 'flex-end', flexShrink: 0 }}>
          <button onClick={onClose} style={{ padding: '8px 22px', borderRadius: '8px', border: '1px solid #334155', background: '#131720', color: '#94a3b8', cursor: 'pointer', fontSize: '12px', fontWeight: 600 }}>Close</button>
        </div>
      </div>
    </div>
  );
}

function VisitCard({ visit }) {
  const navigate = useNavigate();
  const [expanded, setExpanded] = useState(false);
  const [soapModal, setSoapModal] = useState(false);
  const [visitReportModal, setVisitReportModal] = useState(false);
  const [notes, setNotes] = useState(visit.doctor_post_notes || '');
  const [notesLoading, setNotesLoading] = useState(false);
  const [notesSaved, setNotesSaved] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadedFiles, setUploadedFiles] = useState([]);

  const fmtDate = (d) => {
    if (!d) return '—';
    try { return new Date(d).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }); }
    catch { return d; }
  };

  const isActive = !visit.visit_completed;

  const handleSaveNotes = async () => {
    setNotesLoading(true);
    try {
      await addPostVisitNotes(visit.visit_id, notes);
      setNotesSaved(true);
      setTimeout(() => setNotesSaved(false), 2000);
    } catch { alert('Failed to save notes.'); }
    setNotesLoading(false);
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    setUploading(true);
    const fd = new FormData();
    fd.append('visit_id', visit.visit_id);
    fd.append('file', file);
    try {
      const resp = await fetch(`${API_BASE}/consultation/upload`, {
        method: 'POST', headers: { 'Authorization': `Bearer ${token()}` }, body: fd,
      });
      if (resp.ok) setUploadedFiles(prev => [...prev, file.name]);
      else alert('Upload failed.');
    } catch { alert('Upload failed.'); }
    setUploading(false);
    e.target.value = '';
  };

  // ── ACTIVE VISIT CARD ────────────────────────────────────────────────────
  if (isActive) {
    return (
      <div style={{
        border: '1px solid #164e63', borderRadius: '10px', background: '#060f14',
        marginBottom: '10px', overflow: 'hidden',
        boxShadow: '0 0 0 1px #0e4b5a40',
      }}>
        <div style={{ padding: '14px 16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '5px' }}>
              <span style={{ fontSize: '9px', padding: '2px 8px', borderRadius: '20px', background: '#0e4b5a', color: '#67e8f9', border: '1px solid #164e63', fontWeight: 700 }}>⚡ ACTIVE SESSION</span>
              <RiskBadge level={visit.risk_level} />
              <span style={{ fontSize: '10px', color: '#475569' }}>{visit.date?.slice(0, 10)}</span>
            </div>
            <div style={{ fontSize: '13px', fontWeight: 600, color: '#e2e8f0' }}>
              {visit.chief_complaint || 'No chief complaint'}
            </div>
            <div style={{ fontSize: '11px', color: '#475569', marginTop: '3px' }}>
              Consultation in progress — click to resume or complete the session
            </div>
          </div>
          <button
            onClick={() => navigate(`/consultation/${visit.visit_id}`)}
            style={{
              marginLeft: '12px', flexShrink: 0,
              padding: '10px 18px', borderRadius: '10px', border: 'none',
              background: 'linear-gradient(135deg, #0e4b5a, #1d4ed8)',
              color: '#fff', cursor: 'pointer', fontWeight: 700, fontSize: '13px',
              display: 'flex', alignItems: 'center', gap: '8px',
              boxShadow: '0 4px 14px rgba(29,78,216,0.3)',
            }}>
            ↗ Resume Consultation
          </button>
        </div>
      </div>
    );
  }

  // ── COMPLETED VISIT CARD — Full Clinical Record Overview ─────────────────
  return (
    <div style={{ border: '1px solid #1e2535', borderRadius: '10px', background: '#0d1117', overflow: 'hidden', marginBottom: '10px' }}>
      {soapModal && visit.soap_note && (
        <SoapNoteModal
          soapNote={visit.soap_note}
          patientId={visit.patient_id}
          visitDate={visit.date}
          riskLevel={visit.risk_level}
          doctorName={visit.doctor_name}
          onClose={() => setSoapModal(false)}
        />
      )}
      {visitReportModal && (
        <VisitReportModal visit={visit} onClose={() => setVisitReportModal(false)} />
      )}

      {/* Card Header */}
      <div onClick={() => setExpanded(e => !e)} style={{ padding: '12px 16px', cursor: 'pointer', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: '13px', fontWeight: 600, color: '#e2e8f0', marginBottom: '4px' }}>{visit.chief_complaint || 'No chief complaint'}</div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '10px', color: '#475569' }}>{visit.date?.slice(0, 10)}</span>
            <RiskBadge level={visit.risk_level} />
            <span style={{ fontSize: '10px', color: '#475569' }}>{visit.visit_type === 'return_same' ? '🔄 Return' : '🆕 New'}</span>
            <span style={{ fontSize: '9px', padding: '1px 7px', borderRadius: '20px', background: '#0d1f16', color: '#4ade80', border: '1px solid #134e4a', fontWeight: 700 }}>✓ COMPLETED</span>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <ScoreBadge score={visit.continuity_score} />
          {expanded ? <ChevronDown size={14} color="#475569" /> : <ChevronRight size={14} color="#475569" />}
        </div>
      </div>

      {/* Expanded Record Overview */}
      {expanded && (
        <div style={{ borderTop: '1px solid #1e2535', padding: '16px', display: 'flex', flexDirection: 'column', gap: '16px' }}>


          {/* ── TWO REPORT ROWS ────────────────────────────────────────── */}

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>

            {/* Row 1: Visit Report */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '12px 16px', background: '#0d1117', border: '1px solid #1e2535', borderRadius: '10px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '16px' }}>📋</span>
                <div>
                  <div style={{ fontSize: '12px', fontWeight: 600, color: '#e2e8f0' }}>Visit Report</div>
                  <div style={{ fontSize: '10px', color: '#475569' }}>at {fmtDate(visit.completed_at || visit.date)}</div>
                </div>
              </div>
              <button
                onClick={(e) => { e.stopPropagation(); setVisitReportModal(true); }}
                style={{ padding: '6px 16px', borderRadius: '8px', border: '1px solid #334155', background: '#1a2035', color: '#94a3b8', cursor: 'pointer', fontSize: '11px', fontWeight: 600 }}>
                View
              </button>
            </div>

            {/* Row 2: SOAP Report */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '12px 16px', background: '#080e1a', border: `1px solid ${visit.soap_note?.subjective ? '#1d4ed8' : '#1e2535'}`, borderRadius: '10px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '16px' }}>📄</span>
                <div>
                  <div style={{ fontSize: '12px', fontWeight: 600, color: visit.soap_note?.subjective ? '#93c5fd' : '#334155' }}>SOAP by Clinical Documentation</div>
                  <div style={{ fontSize: '10px', color: '#475569' }}>at {fmtDate(visit.completed_at || visit.date)}</div>
                </div>
              </div>
              {visit.soap_note?.subjective ? (
                <button
                  onClick={(e) => { e.stopPropagation(); setSoapModal(true); }}
                  style={{ padding: '6px 16px', borderRadius: '8px', border: 'none', background: '#1d4ed8', color: '#fff', cursor: 'pointer', fontSize: '11px', fontWeight: 600 }}>
                  View
                </button>
              ) : (
                <span style={{ fontSize: '10px', color: '#334155', fontStyle: 'italic' }}>Not available</span>
              )}
            </div>

          </div>

          {/* Add / Update Doctor Notes */}
          <div>
            <div style={{ fontSize: '11px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '8px' }}>📝 Add / Update Notes</div>
            <textarea
              className="form-input"
              rows="3"
              placeholder="Add post-visit notes, observations, or follow-up instructions..."
              value={notes}
              onChange={e => setNotes(e.target.value)}
              style={{ fontSize: '12px', resize: 'vertical', width: '100%', boxSizing: 'border-box' }}
            />
            <button onClick={handleSaveNotes} disabled={notesLoading} style={{
              marginTop: '6px', padding: '7px 16px', borderRadius: '8px', border: '1px solid #1e2535',
              background: notesSaved ? '#0a1e1c' : '#131720', color: notesSaved ? '#4ade80' : '#94a3b8',
              cursor: 'pointer', fontSize: '11px', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '6px',
            }}>
              <Save size={11} /> {notesSaved ? '✓ Saved' : notesLoading ? 'Saving...' : 'Save Notes'}
            </button>
          </div>

          {/* File Upload */}
          <div>
            <div style={{ fontSize: '11px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '8px', display: 'flex', alignItems: 'center', gap: '5px' }}>
              <Paperclip size={11} /> Upload Lab / Imaging
            </div>
            <label style={{
              display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px',
              padding: '9px 12px', background: '#131720', border: '1px dashed #334155', borderRadius: '8px',
              cursor: 'pointer', fontSize: '11px', color: '#64748b',
            }}>
              <Upload size={12} /> {uploading ? 'Uploading...' : 'Attach File'}
              <input type="file" onChange={handleFileUpload} style={{ display: 'none' }} />
            </label>
            {uploadedFiles.map((f, i) => (
              <div key={i} style={{ marginTop: '5px', fontSize: '11px', color: '#5eead4', padding: '4px 8px', background: '#0a1e1c', borderRadius: '6px' }}>✓ {f}</div>
            ))}
          </div>


        </div>
      )}
    </div>
  );
}


export default function Patients() {
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedPatient, setSelectedPatient] = useState(null);
  const [timeline, setTimeline] = useState(null);
  const [timelineLoading, setTimelineLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [searchParams, setSearchParams] = useSearchParams();

  useEffect(() => {
    getMyPatients().then(data => {
      const list = data || [];
      setPatients(list);
      setLoading(false);
      // Restore selected patient from URL params
      const savedId = searchParams.get('patient');
      if (savedId) {
        const found = list.find(p => p.patient_id === savedId);
        if (found) selectPatient(found);
      }
    }).catch(() => setLoading(false));
  }, []);

  const selectPatient = async (p) => {
    setSelectedPatient(p);
    setSearchParams({ patient: p.patient_id }); // persist in URL
    setTimelineLoading(true);
    try {
      const data = await getPatientTimeline(p.patient_id);
      setTimeline(data);
    } catch { setTimeline(null); }
    setTimelineLoading(false);
  };

  const filtered = patients.filter(p => (p.name || p.patient_id).toLowerCase().includes(search.toLowerCase()));

  return (
    <div className="app-container">
      <Sidebar />
      <main className="main-content" style={{ display: 'grid', gridTemplateColumns: '300px 1fr', gap: '1.5rem', padding: '1.5rem', overflow: 'hidden' }}>

        {/* Left: Patient List */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflow: 'hidden' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Users size={18} color="#c4b5fd" />
            <h2 style={{ margin: 0, fontSize: '16px', fontWeight: 700, color: '#f1f5f9' }}>My Patients</h2>
            <span style={{ marginLeft: 'auto', padding: '2px 8px', background: '#160d2e', borderRadius: '20px', fontSize: '11px', color: '#c4b5fd', border: '1px solid #3b1f6e' }}>
              {patients.length}
            </span>
          </div>

          <input className="form-input" placeholder="Search patients..." value={search} onChange={e => setSearch(e.target.value)}
            style={{ fontSize: '12px', padding: '8px 12px' }} />

          <div style={{ overflowY: 'auto', flex: 1, display: 'flex', flexDirection: 'column', gap: '6px' }}>
            {loading ? (
              <div style={{ color: '#475569', fontSize: '12px', textAlign: 'center', marginTop: '2rem' }}>Loading patients...</div>
            ) : filtered.length === 0 ? (
              <div style={{ color: '#475569', fontSize: '12px', textAlign: 'center', marginTop: '2rem' }}>No patients found.</div>
            ) : filtered.map(p => (
              <div key={p.patient_id} onClick={() => selectPatient(p)}
                style={{
                  padding: '12px 14px',
                  background: selectedPatient?.patient_id === p.patient_id ? '#160d2e' : '#0d1117',
                  border: `1px solid ${selectedPatient?.patient_id === p.patient_id ? '#7c3aed' : '#1e2535'}`,
                  borderRadius: '8px', cursor: 'pointer', transition: 'all 0.15s',
                }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: '13px', color: '#e2e8f0', display: 'flex', alignItems: 'center', gap: '6px' }}>
                      {p.name || p.patient_id}
                      {p.has_active_visit && (
                        <span style={{ fontSize: '9px', padding: '1px 6px', borderRadius: '20px', background: '#0e4b5a', color: '#67e8f9', border: '1px solid #164e63', fontWeight: 700 }}>ACTIVE</span>
                      )}
                    </div>
                    <div style={{ fontSize: '10px', color: '#475569', marginTop: '2px' }}>
                      {p.visit_count} completed visit{p.visit_count !== 1 ? 's' : ''} · <RiskBadge level={p.risk_level} />
                    </div>
                    {p.last_complaint && (
                      <div style={{ fontSize: '10px', color: '#64748b', marginTop: '3px', fontStyle: 'italic', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        "{p.last_complaint?.slice(0, 38)}..."
                      </div>
                    )}
                  </div>
                  <ScoreBadge score={p.continuity_score} />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right: Patient Timeline */}
        <div style={{ overflowY: 'auto', maxHeight: 'calc(100vh - 80px)' }}>
          {!selectedPatient ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '60%', color: '#475569' }}>
              <Users size={40} style={{ marginBottom: '12px', opacity: 0.3 }} />
              <p style={{ fontSize: '14px' }}>Select a patient to view their clinical timeline</p>
            </div>
          ) : (
            <>
              <div style={{ marginBottom: '1.5rem' }}>
                <h2 style={{ margin: 0, fontSize: '20px', fontWeight: 700, color: '#f1f5f9' }}>{selectedPatient.name}</h2>
                <div style={{ fontSize: '12px', color: '#64748b', marginTop: '3px' }}>
                  {selectedPatient.patient_id} · {selectedPatient.visit_count} completed visits · Continuity <ScoreBadge score={selectedPatient.continuity_score} />
                </div>
              </div>

              {timelineLoading ? (
                <div style={{ color: '#475569', fontSize: '12px' }}>Loading timeline...</div>
              ) : !timeline ? (
                <div style={{ color: '#475569', fontSize: '12px' }}>No timeline data available.</div>
              ) : (
                <div>
                  <div style={{ fontSize: '11px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <Clock size={11} /> Visit History · {timeline.visits?.length || 0} visit{timeline.visits?.length !== 1 ? 's' : ''} · Latest first
                  </div>
                  {timeline.visits?.length === 0 ? (
                    <div style={{ color: '#475569', fontSize: '12px' }}>No completed visits yet.</div>
                  ) : (
                    <>
                      {[...(timeline.visits || [])]
                        .sort((a, b) => new Date(b.date) - new Date(a.date))
                        .map(v => <VisitCard key={v.visit_id} visit={v} />)
                      }
                    </>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}
