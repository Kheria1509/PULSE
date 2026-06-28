import { useState, useRef, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import Sidebar from '../components/Sidebar';
import SoapNoteModal from '../components/SoapNoteModal';
import { uploadWhisperAudio, endConsultation, getIntakeReport, getMedicationProfile, getFollowupQuestions, completeVisit } from '../api';
import { Mic, MicOff, Upload, FileText, Pill, Save, AlertTriangle, Activity, Clock, ChevronDown, ChevronUp, Paperclip, Square, CheckCircle } from 'lucide-react';

const API_BASE = 'http://localhost:8000';

export default function Consultation() {
  const { visitId } = useParams();
  const navigate = useNavigate();
  const token = localStorage.getItem('doctor_token');

  // Transcript
  const [transcript, setTranscript] = useState([]);
  const [currentSpeaker, setCurrentSpeaker] = useState('Doctor');
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessingAudio, setIsProcessingAudio] = useState(false);
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const fileInputRef = useRef(null);
  const docUploadRef = useRef(null);
  const transcriptEndRef = useRef(null);

  // Intake report (left sidebar)
  const [intake, setIntake] = useState(null);
  const [soapNote, setSoapNote] = useState(null);
  const [showSoapModal, setShowSoapModal] = useState(false);
  const [intakeLoading, setIntakeLoading] = useState(true);
  const [medProfile, setMedProfile] = useState([]);
  const [followupQs, setFollowupQs] = useState([]);
  const [showLenses, setShowLenses] = useState(false);
  const [showFlags, setShowFlags] = useState(true);

  // Rx pad
  const [prescriptions, setPrescriptions] = useState([]);
  const [rxForm, setRxForm] = useState({ drug_name: '', dosage: '', frequency: '', duration: '', instructions: '' });
  const [doctorNotes, setDoctorNotes] = useState('');
  const [uploadedDocs, setUploadedDocs] = useState([]);
  const [isEnding, setIsEnding] = useState(false);
  const [synthesisDone, setSynthesisDone] = useState(false);
  const [isCompleting, setIsCompleting] = useState(false);
  const [visitDone, setVisitDone] = useState(false);

  // Load intake report on mount
  useEffect(() => {
    async function loadIntake() {
      try {
        const resp = await fetch(`${API_BASE}/doctor/patient/unknown/intake/${visitId}`, {
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (resp.ok) {
          const data = await resp.json();
          setIntake(data.intake_summary);
          if (data.soap_note && Object.keys(data.soap_note).length > 0) {
            setSoapNote(data.soap_note);
          }

          // Load medication profile + followup questions
          const pid = data.intake_summary?.patient_id;
          if (pid) {
            const [medResp, qResp] = await Promise.all([
              fetch(`${API_BASE}/patient/${pid}/medication-profile`, { headers: { 'Authorization': `Bearer ${token}` } }),
              fetch(`${API_BASE}/doctor/patient/${pid}/followup-questions?visit_id=${visitId}`, { headers: { 'Authorization': `Bearer ${token}` } }),
            ]);
            if (medResp.ok) { const md = await medResp.json(); setMedProfile(md.medication_profile || []); }
            if (qResp.ok) { const qd = await qResp.json(); setFollowupQs(qd.questions || []); }
          }
        }
      } catch (e) { console.error('Failed to load intake:', e); }
      setIntakeLoading(false);
    }
    loadIntake();
  }, [visitId]);

  // Auto-scroll transcript
  useEffect(() => { transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [transcript]);

  // Live Whisper recording via MediaRecorder
  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream, { mimeType: 'audio/webm' });
      audioChunksRef.current = [];
      recorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunksRef.current.push(e.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        const file = new File([blob], 'recording.webm', { type: 'audio/webm' });
        setIsProcessingAudio(true);
        try {
          const result = await uploadWhisperAudio(visitId, file, currentSpeaker);
          const text = result.text || result.transcript || '';
          if (text) setTranscript(prev => [...prev, { speaker: currentSpeaker, text }]);
        } catch (e) { console.error('Whisper failed:', e); }
        setIsProcessingAudio(false);
      };
      recorder.start();
      mediaRecorderRef.current = recorder;
      setIsRecording(true);
    } catch (e) { alert('Microphone access denied. Please allow microphone access.'); }
  }, [visitId, currentSpeaker]);

  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  }, [isRecording]);

  // File upload fallback
  const handleAudioUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    setIsProcessingAudio(true);
    try {
      const result = await uploadWhisperAudio(visitId, file, currentSpeaker);
      const text = result.text || result.transcript || '';
      if (text) setTranscript(prev => [...prev, { speaker: currentSpeaker, text }]);
    } catch { alert('Failed to process audio.'); }
    setIsProcessingAudio(false);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  // Doctor document upload
  const handleDocUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('visit_id', visitId);
    fd.append('file', file);
    try {
      const resp = await fetch(`${API_BASE}/consultation/upload`, {
        method: 'POST', headers: { 'Authorization': `Bearer ${token}` }, body: fd
      });
      if (resp.ok) setUploadedDocs(prev => [...prev, file.name]);
    } catch { alert('Upload failed.'); }
    if (docUploadRef.current) docUploadRef.current.value = '';
  };

  const addPrescription = (e) => {
    e.preventDefault();
    if (!rxForm.drug_name) return;
    setPrescriptions([...prescriptions, { ...rxForm }]);
    setRxForm({ drug_name: '', dosage: '', frequency: '', duration: '', instructions: '' });
  };

  const handleEndConsultation = async () => {
    if (!window.confirm('End consultation and generate the clinical record? You can still mark it complete after reviewing.')) return;
    setIsEnding(true);
    try {
      const fullTranscript = transcript.map(t => `${t.speaker}: ${t.text}`).join('\n');
      await endConsultation({ visit_id: visitId, transcript: fullTranscript, doctor_notes: doctorNotes, prescriptions });
      setSynthesisDone(true);
    } catch { alert('Failed to end consultation.'); }
    setIsEnding(false);
  };

  const handleCompleteVisit = async () => {
    if (!window.confirm('Mark this visit as officially complete? The patient record will be updated.')) return;
    setIsCompleting(true);
    try {
      await completeVisit(visitId);
      setVisitDone(true);
      setTimeout(() => navigate('/patients'), 1800);
    } catch { alert('Failed to mark complete.'); }
    setIsCompleting(false);
  };

  const riskColor = (level) => {
    if (level === 'critical' || level === 'high') return '#f87171';
    if (level === 'moderate') return '#fbbf24';
    return '#4ade80';
  };

  return (
    <div className="app-container">
      <Sidebar />
      {showSoapModal && soapNote && (
        <SoapNoteModal
          soapNote={soapNote}
          patientId={intake?.patient_id}
          visitDate={new Date().toISOString()}
          riskLevel={intake?.overall_risk_level}
          onClose={() => setShowSoapModal(false)}
        />
      )}
      <main className="main-content" style={{ display: 'grid', gridTemplateColumns: '320px 1fr 310px', gap: '1rem', padding: '1.5rem', overflow: 'hidden' }}>

        {/* ── LEFT: Intake Report Sidebar ── */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflowY: 'auto', maxHeight: 'calc(100vh - 80px)', paddingRight: '4px' }}>
          <div style={{ padding: '12px 14px', background: '#0d1117', border: '1px solid #1e2535', borderRadius: '10px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <div style={{ fontSize: '10px', fontWeight: 700, color: '#7c3aed', textTransform: 'uppercase', letterSpacing: '0.07em' }}>Intake Report</div>
              {soapNote?.subjective && (
                <button
                  onClick={() => setShowSoapModal(true)}
                  style={{
                    padding: '4px 10px', borderRadius: '6px', border: 'none',
                    background: '#1d4ed8', color: '#fff', cursor: 'pointer',
                    fontSize: '10px', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px',
                  }}>
                  📄 View Report
                </button>
              )}
            </div>
            {intakeLoading ? (
              <div style={{ color: '#64748b', fontSize: '12px' }}>Loading...</div>
            ) : intake ? (
              <>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#f1f5f9', marginBottom: '4px' }}>
                  {intake.chief_complaint || 'Chief complaint not specified'}
                </div>
                <div style={{ display: 'inline-block', padding: '2px 8px', borderRadius: '20px', fontSize: '10px', fontWeight: 600, background: '#1f0a13', color: riskColor(intake.overall_risk_level), border: `1px solid ${riskColor(intake.overall_risk_level)}40` }}>
                  {(intake.overall_risk_level || 'unknown').toUpperCase()} RISK
                </div>

                {/* OPQRST quick view */}
                {intake.opqrst && (
                  <div style={{ marginTop: '10px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    {[['Onset', intake.opqrst.onset], ['Quality', intake.opqrst.quality], ['Severity', intake.opqrst.severity], ['Region', intake.opqrst.region], ['Timing', intake.opqrst.timing]].map(([k, v]) => v ? (
                      <div key={k} style={{ display: 'flex', gap: '6px', fontSize: '11px' }}>
                        <span style={{ color: '#475569', fontWeight: 600, width: '56px', flexShrink: 0 }}>{k}</span>
                        <span style={{ color: '#94a3b8' }}>{v}</span>
                      </div>
                    ) : null)}
                  </div>
                )}

                {/* Medications */}
                {intake.current_medications?.length > 0 && (
                  <div style={{ marginTop: '10px' }}>
                    <div style={{ fontSize: '10px', fontWeight: 700, color: '#5eead4', textTransform: 'uppercase', marginBottom: '4px' }}>Medications</div>
                    {intake.current_medications.map((m, i) => <div key={i} style={{ fontSize: '11px', color: '#94a3b8', padding: '2px 0' }}>• {m}</div>)}
                  </div>
                )}

                {/* Disagreement Flags */}
                {intake.disagreement_flags?.length > 0 && (
                  <div style={{ marginTop: '10px' }}>
                    <button onClick={() => setShowFlags(f => !f)} style={{ all: 'unset', cursor: 'pointer', fontSize: '10px', fontWeight: 700, color: '#fbbf24', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <AlertTriangle size={11} /> Disagreement Flags {showFlags ? <ChevronUp size={11}/> : <ChevronDown size={11}/>}
                    </button>
                    {showFlags && intake.disagreement_flags.map((f, i) => (
                      <div key={i} style={{ marginTop: '6px', padding: '8px', background: '#1c0f00', border: '1px solid #713f12', borderRadius: '6px', fontSize: '10px', color: '#fcd34d', lineHeight: 1.6 }}>{f}</div>
                    ))}
                  </div>
                )}

                {/* 3 Lens outputs toggle */}
                <button onClick={() => setShowLenses(l => !l)} style={{ all: 'unset', cursor: 'pointer', marginTop: '10px', fontSize: '10px', fontWeight: 700, color: '#60a5fa', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: '4px' }}>
                  <Activity size={11} /> Lens Outputs {showLenses ? <ChevronUp size={11}/> : <ChevronDown size={11}/>}
                </button>
                {showLenses && (
                  <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                    {[['Symptom Lens', intake.symptom_lens, '#5eead4', '#0a1e1c', '#134e4a'],
                      ['History Lens', intake.history_lens, '#93c5fd', '#0d1a2e', '#1e3a5f'],
                      ['Risk Lens', intake.risk_lens, '#fda4af', '#1f0a13', '#881337']
                    ].map(([label, lens, color, bg, border]) => lens && (
                      <div key={label} style={{ padding: '8px', background: bg, border: `1px solid ${border}`, borderRadius: '6px' }}>
                        <div style={{ fontSize: '10px', fontWeight: 700, color, marginBottom: '4px' }}>{label}</div>
                        <div style={{ fontSize: '10px', color: '#94a3b8', lineHeight: 1.6 }}>
                          {label === 'Symptom Lens' && `${lens.symptoms?.map(s => s.name).join(', ') || 'None'} (confidence: ${((lens.confidence || 0) * 100).toFixed(0)}%)`}
                          {label === 'History Lens' && (lens.prior_visits_summary || 'No prior visits')}
                          {label === 'Risk Lens' && `${(lens.risk_level || '').toUpperCase()}: ${(lens.reasoning || '').slice(0, 120)}`}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div style={{ color: '#64748b', fontSize: '12px' }}>No intake report found.</div>
            )}
          </div>

          {/* Adherence Sidebar */}
          {medProfile.length > 0 && (
            <div style={{ padding: '12px 14px', background: '#0a1e1c', border: '1px solid #134e4a', borderRadius: '10px' }}>
              <div style={{ fontSize: '10px', fontWeight: 700, color: '#5eead4', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: '8px' }}>
                💊 Adherence Sidebar
              </div>
              {medProfile.map((m, i) => (
                <div key={i} style={{ marginBottom: '8px', paddingBottom: '8px', borderBottom: '1px solid #0f2820' }}>
                  <div style={{ fontSize: '12px', fontWeight: 700, color: '#5eead4' }}>{m.drug_name_rxnorm || m.drug_name}</div>
                  <div style={{ fontSize: '10px', color: '#64748b' }}>{m.dosage} · {m.frequency} · by {m.prescribed_by}</div>
                  {m.interaction_flags?.map((f, j) => (
                    <div key={j} style={{ marginTop: '4px', padding: '3px 7px', background: '#1f0a13', border: '1px solid #881337', borderRadius: '4px', fontSize: '9px', color: '#fda4af' }}>
                      ⚠ {f.severity?.toUpperCase()}: {f.description?.slice(0, 80)}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}

          {/* Follow-up Questions */}
          {followupQs.length > 0 && (
            <div style={{ padding: '12px 14px', background: '#0d0d1f', border: '1px solid #312e81', borderRadius: '10px' }}>
              <div style={{ fontSize: '10px', fontWeight: 700, color: '#a5b4fc', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: '8px' }}>
                💡 Recommended Questions
              </div>
              {followupQs.map((q, i) => (
                <div key={i} style={{ fontSize: '11px', color: '#94a3b8', padding: '5px 0', borderBottom: '1px solid #1e2535', lineHeight: 1.5 }}>
                  {i + 1}. {q}
                </div>
              ))}
              <div style={{ fontSize: '9px', color: '#475569', marginTop: '6px' }}>Doctor-facing only · Never shown to patient</div>
            </div>
          )}
        </div>

        {/* ── MIDDLE: Live Transcript ── */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflow: 'hidden' }}>
          <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <h1 style={{ margin: 0, fontSize: '18px' }}>Active Consultation</h1>
              <p style={{ margin: '2px 0 0', color: '#64748b', fontSize: '12px' }}>Visit {visitId?.substring(0, 8)}...</p>
            </div>
            <button className="btn btn-primary" onClick={handleEndConsultation} disabled={isEnding}
              style={{ padding: '8px 16px', background: isEnding ? '#1e3a5f' : '#1d4ed8', fontSize: '13px' }}>
              <Save size={14} /> {isEnding ? 'Generating...' : 'End & Synthesize'}
            </button>
          </header>

          {/* Whisper Controls */}
          <div style={{ padding: '12px 16px', background: '#0a1e26', border: '1px solid #164e63', borderRadius: '10px', display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
            <div style={{ display: 'flex', gap: '6px' }}>
              {['Doctor', 'Patient'].map(s => (
                <button key={s} onClick={() => setCurrentSpeaker(s)}
                  style={{ padding: '4px 12px', borderRadius: '20px', border: '1px solid', cursor: 'pointer', fontSize: '11px', fontWeight: 600,
                    borderColor: currentSpeaker === s ? '#22d3ee' : '#1e2535',
                    background: currentSpeaker === s ? '#0e4b5a' : 'transparent',
                    color: currentSpeaker === s ? '#67e8f9' : '#64748b' }}>
                  {s}
                </button>
              ))}
            </div>
            <button onClick={isRecording ? stopRecording : startRecording}
              style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '6px 14px', borderRadius: '8px', border: 'none', cursor: 'pointer', fontWeight: 600, fontSize: '12px',
                background: isRecording ? '#881337' : '#134e4a', color: isRecording ? '#fda4af' : '#4ade80' }}>
              {isRecording ? <><Square size={13}/> Stop Recording</> : <><Mic size={13}/> Start Recording</>}
            </button>
            {isRecording && <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#f87171', animation: 'pulse 1s infinite' }} />}
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '6px 14px', borderRadius: '8px', border: '1px solid #1e2535', cursor: 'pointer', fontSize: '11px', color: '#64748b' }}>
              <Upload size={12} /> {isProcessingAudio ? 'Processing...' : 'Upload Audio'}
              <input type="file" accept="audio/*" ref={fileInputRef} onChange={handleAudioUpload} style={{ display: 'none' }} />
            </label>
          </div>

          {/* Transcript Panel */}
          <div className="glass-panel" style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: '300px', maxHeight: 'calc(100vh - 380px)', overflow: 'hidden' }}>
            <div style={{ padding: '10px 14px', borderBottom: '1px solid #1e2535', fontSize: '11px', fontWeight: 600, color: '#67e8f9', display: 'flex', alignItems: 'center', gap: '6px' }}>
              {isRecording && <div style={{ width: '7px', height: '7px', borderRadius: '50%', background: '#22d3ee', boxShadow: '0 0 6px #22d3ee' }} />}
              Live Transcript {isRecording ? '· streaming...' : ''}
            </div>
            <div style={{ flex: 1, overflowY: 'auto', padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {transcript.length === 0 && (
                <div style={{ color: '#475569', fontSize: '12px', textAlign: 'center', marginTop: '3rem' }}>
                  Start recording or upload audio to begin transcription
                </div>
              )}
              {transcript.map((t, i) => (
                <div key={i} style={{ padding: '8px 12px', borderRadius: '8px', borderLeft: `3px solid ${t.speaker === 'Doctor' ? '#67e8f9' : '#86efac'}`, background: t.speaker === 'Doctor' ? '#0a1e26' : '#0d1f16' }}>
                  <div style={{ fontSize: '9px', fontWeight: 700, textTransform: 'uppercase', color: t.speaker === 'Doctor' ? '#67e8f9' : '#86efac', marginBottom: '3px' }}>{t.speaker}</div>
                  <div style={{ fontSize: '12px', color: '#e2e8f0', lineHeight: 1.6 }}>{t.text}</div>
                </div>
              ))}
              <div ref={transcriptEndRef} />
            </div>
          </div>

          {/* Clinical Notes */}
          <div style={{ padding: '12px 14px', background: '#0d1117', border: '1px solid #1e2535', borderRadius: '10px' }}>
            <div style={{ fontSize: '11px', fontWeight: 600, color: '#94a3b8', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <FileText size={13} /> Clinical Notes
            </div>
            <textarea className="form-input" rows="3" placeholder="Examination findings, clinical impression, additional observations..."
              value={doctorNotes} onChange={e => setDoctorNotes(e.target.value)} style={{ resize: 'vertical', fontSize: '12px' }} />
          </div>
        </div>

        {/* ── RIGHT: Rx Pad ── */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', overflowY: 'auto', maxHeight: 'calc(100vh - 80px)', paddingRight: '4px' }}>
          <div style={{ padding: '14px 16px', background: '#0d1117', border: '1px solid #1e2535', borderRadius: '10px', flex: 1 }}>
            <div style={{ fontSize: '10px', fontWeight: 700, color: '#c4b5fd', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: '10px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Pill size={12} /> e-Prescription Pad
            </div>

            <form onSubmit={addPrescription} style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '12px' }}>
              <input className="form-input" style={{ fontSize: '12px' }} placeholder="Drug name (e.g. Ibuprofen)" value={rxForm.drug_name} onChange={e => setRxForm({ ...rxForm, drug_name: e.target.value })} required />
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px' }}>
                <input className="form-input" style={{ fontSize: '12px' }} placeholder="Dosage (400mg)" value={rxForm.dosage} onChange={e => setRxForm({ ...rxForm, dosage: e.target.value })} />
                <input className="form-input" style={{ fontSize: '12px' }} placeholder="Frequency" value={rxForm.frequency} onChange={e => setRxForm({ ...rxForm, frequency: e.target.value })} />
              </div>
              <input className="form-input" style={{ fontSize: '12px' }} placeholder="Duration (e.g. 7 days)" value={rxForm.duration} onChange={e => setRxForm({ ...rxForm, duration: e.target.value })} />
              <input className="form-input" style={{ fontSize: '12px' }} placeholder="Instructions" value={rxForm.instructions} onChange={e => setRxForm({ ...rxForm, instructions: e.target.value })} />
              <button type="submit" style={{ padding: '7px', background: '#160d2e', border: '1px solid #3b1f6e', borderRadius: '8px', color: '#c4b5fd', cursor: 'pointer', fontSize: '12px', fontWeight: 600 }}>
                + Add to Rx
              </button>
            </form>

            {prescriptions.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginBottom: '12px' }}>
                {prescriptions.map((rx, i) => (
                  <div key={i} style={{ padding: '8px 10px', background: '#0d1f16', border: '1px solid #134e4a', borderRadius: '8px' }}>
                    <div style={{ fontWeight: 700, fontSize: '12px', color: '#5eead4' }}>{rx.drug_name} <span style={{ fontWeight: 400, color: '#64748b' }}>{rx.dosage}</span></div>
                    <div style={{ fontSize: '10px', color: '#475569' }}>{rx.frequency} · {rx.duration}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Doctor Uploads */}
          <div style={{ padding: '12px 14px', background: '#0d1117', border: '1px solid #1e2535', borderRadius: '10px' }}>
            <div style={{ fontSize: '10px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '8px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Paperclip size={11} /> Doctor Uploads
            </div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '7px 12px', background: '#131720', border: '1px dashed #334155', borderRadius: '8px', cursor: 'pointer', fontSize: '11px', color: '#64748b', justifyContent: 'center' }}>
              + Upload Lab / Imaging
              <input type="file" ref={docUploadRef} onChange={handleDocUpload} style={{ display: 'none' }} />
            </label>
            {uploadedDocs.map((d, i) => (
              <div key={i} style={{ marginTop: '6px', fontSize: '11px', color: '#5eead4', padding: '4px 8px', background: '#0a1e1c', borderRadius: '6px' }}>✓ {d}</div>
            ))}
          </div>

          {/* Mark Visit Complete */}
          <div style={{ padding: '14px 16px', background: synthesisDone ? '#0a1e1c' : '#0d1117', border: `1px solid ${synthesisDone ? '#134e4a' : '#1e2535'}`, borderRadius: '10px' }}>
            <div style={{ fontSize: '10px', fontWeight: 700, color: '#5eead4', textTransform: 'uppercase', marginBottom: '8px' }}>Visit Completion</div>
            {!synthesisDone ? (
              <div style={{ fontSize: '11px', color: '#475569', lineHeight: 1.6 }}>Click "End & Synthesize" first to generate the clinical record, then mark the visit as complete.</div>
            ) : visitDone ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '10px 12px', background: '#0d1f16', border: '1px solid #134e4a', borderRadius: '8px' }}>
                <CheckCircle size={16} color="#4ade80" />
                <div>
                  <div style={{ fontSize: '12px', fontWeight: 700, color: '#4ade80' }}>Visit Marked Complete</div>
                  <div style={{ fontSize: '10px', color: '#64748b' }}>Redirecting to My Patients...</div>
                </div>
              </div>
            ) : (
              <>
                <div style={{ fontSize: '11px', color: '#64748b', marginBottom: '10px', lineHeight: 1.6 }}>Synthesis complete. Review the record above, then officially close this visit.</div>
                <button
                  onClick={handleCompleteVisit}
                  disabled={isCompleting}
                  style={{ width: '100%', padding: '10px', borderRadius: '8px', border: 'none', background: '#134e4a', color: '#4ade80', cursor: 'pointer', fontWeight: 700, fontSize: '13px', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}>
                  <CheckCircle size={15} /> {isCompleting ? 'Completing...' : '✅ Mark Visit Complete'}
                </button>
              </>
            )}
          </div>
        </div>

      </main>
      <style>{`@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.4} }`}</style>
    </div>
  );
}
