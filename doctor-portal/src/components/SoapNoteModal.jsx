import { X, AlertTriangle } from 'lucide-react';

const riskColor = (level) => {
  if (!level) return '#4ade80';
  const l = level.toLowerCase();
  if (l === 'critical' || l === 'high') return '#f87171';
  if (l === 'moderate') return '#fbbf24';
  return '#4ade80';
};

function SoapSection({ letter, title, content, color }) {
  const text = typeof content === 'object' ? JSON.stringify(content, null, 2) : (content || '—');
  return (
    <div style={{ marginBottom: '1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '8px', paddingBottom: '6px', borderBottom: '1px solid #1e2535' }}>
        <span style={{
          display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
          width: '28px', height: '28px', borderRadius: '50%',
          background: `${color}20`, border: `1px solid ${color}60`,
          fontSize: '13px', fontWeight: 800, color, flexShrink: 0,
        }}>{letter}</span>
        <span style={{ fontSize: '12px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.08em' }}>{title}</span>
      </div>
      <div style={{ fontSize: '13px', color: '#cbd5e1', lineHeight: 1.8, whiteSpace: 'pre-wrap', paddingLeft: '38px' }}>
        {text}
      </div>
    </div>
  );
}

export default function SoapNoteModal({ soapNote, patientId, visitDate, riskLevel, doctorName, onClose }) {
  if (!soapNote) return null;

  const formattedDate = visitDate
    ? new Date(visitDate).toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })
    : 'Date unknown';

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 1000,
      background: 'rgba(0,0,0,0.8)', backdropFilter: 'blur(4px)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      padding: '1.5rem',
    }} onClick={onClose}>
      <div
        onClick={e => e.stopPropagation()}
        style={{
          background: '#0d1117', border: '1px solid #1e2535', borderRadius: '16px',
          width: '100%', maxWidth: '760px', maxHeight: '90vh',
          display: 'flex', flexDirection: 'column', overflow: 'hidden',
          boxShadow: '0 25px 50px rgba(0,0,0,0.6)',
        }}
      >
        {/* Header */}
        <div style={{ padding: '1.25rem 1.5rem', borderBottom: '1px solid #1e2535', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexShrink: 0 }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '6px' }}>
              <span style={{ fontSize: '11px', fontWeight: 700, color: '#7c3aed', textTransform: 'uppercase', letterSpacing: '0.1em' }}>
                PULSE Clinical System
              </span>
              <span style={{ width: '4px', height: '4px', borderRadius: '50%', background: '#334155', display: 'inline-block' }} />
              <span style={{ fontSize: '11px', color: '#475569' }}>SOAP Note</span>
            </div>
            <h2 style={{ margin: 0, fontSize: '18px', fontWeight: 700, color: '#f1f5f9' }}>Clinical Summary Report</h2>
            <div style={{ fontSize: '12px', color: '#64748b', marginTop: '4px' }}>
              {patientId && <span style={{ marginRight: '12px' }}>Patient: <strong style={{ color: '#94a3b8' }}>{patientId}</strong></span>}
              {doctorName && <span style={{ marginRight: '12px' }}>Physician: <strong style={{ color: '#94a3b8' }}>{doctorName}</strong></span>}
              <span>Date: <strong style={{ color: '#94a3b8' }}>{formattedDate}</strong></span>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            {riskLevel && (
              <span style={{
                padding: '4px 12px', borderRadius: '20px', fontSize: '11px', fontWeight: 700,
                color: riskColor(riskLevel),
                background: `${riskColor(riskLevel)}15`,
                border: `1px solid ${riskColor(riskLevel)}40`,
              }}>
                {riskLevel.toUpperCase()} RISK
              </span>
            )}
            <button onClick={onClose} style={{ all: 'unset', cursor: 'pointer', color: '#475569', display: 'flex', padding: '4px' }}>
              <X size={18} />
            </button>
          </div>
        </div>

        {/* Scrollable Body */}
        <div style={{ flex: 1, overflowY: 'auto', padding: '1.5rem' }}>
          <SoapSection letter="S" title="Subjective — Patient History & Complaint" content={soapNote.subjective} color="#60a5fa" />
          <SoapSection letter="O" title="Objective — Clinical Observations" content={soapNote.objective} color="#4ade80" />
          <SoapSection letter="A" title="Assessment — Differential Diagnosis" content={soapNote.assessment} color="#fbbf24" />
          <SoapSection letter="P" title="Plan — Treatment & Referral" content={soapNote.plan} color="#f472b6" />

          {/* AI Disclaimer */}
          <div style={{
            marginTop: '1.5rem', padding: '14px 16px',
            background: '#1c0f00', border: '1px solid #92400e',
            borderRadius: '10px', display: 'flex', gap: '12px', alignItems: 'flex-start',
          }}>
            <AlertTriangle size={16} color="#fbbf24" style={{ flexShrink: 0, marginTop: '1px' }} />
            <div>
              <div style={{ fontSize: '11px', fontWeight: 700, color: '#fbbf24', marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                AI-Generated Clinical Decision Support — Not a Diagnosis
              </div>
              <div style={{ fontSize: '11px', color: '#d97706', lineHeight: 1.6 }}>
                This report was generated by the PULSE AI system and is intended solely as clinical decision support.
                All findings, assessments, and recommendations must be independently verified by the treating physician.
                This document does not constitute a medical diagnosis, prescription, or treatment plan and should not be
                used as a substitute for professional clinical judgment.
              </div>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div style={{ padding: '0.875rem 1.5rem', borderTop: '1px solid #1e2535', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexShrink: 0 }}>
          <span style={{ fontSize: '10px', color: '#334155' }}>
            Generated by PULSE v2 · Confidential — For treating physician only
          </span>
          <button onClick={onClose} style={{
            padding: '7px 20px', borderRadius: '8px', border: '1px solid #1e2535',
            background: '#131720', color: '#94a3b8', cursor: 'pointer', fontSize: '12px', fontWeight: 600,
          }}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
