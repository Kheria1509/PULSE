import './SynthesisResult.css';

export default function SynthesisResult({ data }) {
  if (!data) return null;

  const soap = data.soap_note;
  const risk = data.overall_risk_level;
  const riskClass = { low: 'green', moderate: 'amber', high: 'rose', critical: 'rose' }[risk] || 'slate';

  return (
    <div className="synthesis-wrap fade-in">
      {/* Header */}
      <div className="synthesis-header">
        <div className="synthesis-title">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
            <rect x="2" y="2" width="14" height="14" rx="3"
              fill="none" stroke="#f59e0b" strokeWidth="1.4"/>
            <path d="M5 9h8M5 6h8M5 12h5" stroke="#f59e0b"
              strokeWidth="1.3" strokeLinecap="round"/>
          </svg>
          Intake Summary Generated
        </div>
        <div className="synthesis-meta">
          <span className={`badge badge-${riskClass}`}>
            {risk?.toUpperCase()} RISK
          </span>
          {data.recommended_specialty && (
            <span className="badge badge-blue">{data.recommended_specialty}</span>
          )}
        </div>
      </div>

      {/* Disagreement flags */}
      {data.disagreement_flags?.length > 0 && (
        <div className="synthesis-flags">
          {data.disagreement_flags.map((f, i) => (
            <div key={i} className="synthesis-flag">
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                <path d="M7 2L13 12H1L7 2z" fill="#78350f" stroke="#f59e0b" strokeWidth="1"/>
                <path d="M7 6v3M7 10v.5" stroke="#fcd34d" strokeWidth="1.3" strokeLinecap="round"/>
              </svg>
              {f}
            </div>
          ))}
        </div>
      )}

      {/* SOAP Note */}
      {soap && (
        <div className="synthesis-soap">
          <div className="soap-grid">
            <SoapSection label="S — Subjective" text={soap.subjective} color="blue"/>
            <SoapSection label="O — Objective"  text={soap.objective}  color="teal"/>
            <SoapSection label="A — Assessment" text={soap.assessment} color="amber"/>
            <SoapSection label="P — Plan"        text={soap.plan}       color="violet"/>
          </div>
        </div>
      )}

      {/* Lens comparison */}
      <div className="lens-row">
        {data.symptom_lens && (
          <LensCard
            color="teal" icon="🔬" label="Symptom Lens"
            content={`${data.symptom_lens.symptoms?.length || 0} symptoms identified. ICD-10: ${data.symptom_lens.icd10_candidates?.slice(0,2).join(', ') || '—'}`}
            confidence={data.symptom_lens.confidence}
          />
        )}
        {data.history_lens && (
          <LensCard
            color="blue" icon="📋" label="History Lens"
            content={`Conditions: ${data.history_lens.prior_conditions?.slice(0,2).join(', ') || 'None'}. Medications: ${data.history_lens.active_medications?.slice(0,2).join(', ') || 'None'}`}
            confidence={0.9}
          />
        )}
        {data.risk_lens && (
          <LensCard
            color={data.risk_lens.risk_level === 'low' ? 'green' : 'rose'}
            icon="⚠️" label="Risk Lens"
            content={`Risk: ${data.risk_lens.risk_level}. ${data.risk_lens.flags?.length || 0} flags. ${data.risk_lens.reasoning?.slice(0,80) || ''}`}
            confidence={0.85}
          />
        )}
      </div>

      <div className="synthesis-footer">
        Your intake summary has been sent to the doctor's queue.
        A clinician will review this before your appointment.
      </div>
    </div>
  );
}

function SoapSection({ label, text, color }) {
  return (
    <div className={`soap-section soap-section--${color}`}>
      <div className="soap-label">{label}</div>
      <div className="soap-text">{text}</div>
    </div>
  );
}

function LensCard({ color, icon, label, content, confidence }) {
  return (
    <div className={`lens-card lens-card--${color}`}>
      <div className="lens-card-header">
        <span>{icon}</span>
        <span className="lens-card-label">{label}</span>
        <span className="lens-card-conf">{Math.round(confidence * 100)}%</span>
      </div>
      <div className="lens-card-body">{content}</div>
    </div>
  );
}
