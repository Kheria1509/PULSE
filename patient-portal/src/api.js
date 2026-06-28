/* API calls to PULSE backend */

const BASE = 'http://127.0.0.1:8000';

function getHeaders(token) {
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export async function requestOtp(identifier) {
  const res = await fetch(`${BASE}/auth/patient/request-otp`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ identifier }),
  });
  if (!res.ok) throw new Error((await res.json()).detail || 'Failed to request OTP');
  return res.json();
}

export async function loginPatient(identifier, otp) {
  const res = await fetch(`${BASE}/auth/patient/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ identifier, otp }),
  });
  if (!res.ok) throw new Error((await res.json()).detail || 'Login failed');
  return res.json();
}

export async function startSession(patient_id, token) {
  const res = await fetch(`${BASE}/intake/start?patient_id=${patient_id}`, {
    method: 'POST',
    headers: getHeaders(token),
  });
  if (!res.ok) throw new Error('Could not start session');
  return res.json();
}

export async function sendChat(patient_id, session_id, message, token) {
  const res = await fetch(`${BASE}/intake/chat`, {
    method: 'POST',
    headers: getHeaders(token),
    body: JSON.stringify({ patient_id, session_id, message }),
  });
  if (!res.ok) throw new Error('Chat request failed');
  return res.json();
}

export async function uploadDocument(session_id, patient_id, file, token) {
  const form = new FormData();
  form.append('session_id', session_id);
  form.append('patient_id', patient_id);
  form.append('file', file);
  const res = await fetch(`${BASE}/intake/upload`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
  if (!res.ok) throw new Error('Upload failed');
  return res.json();
}

export async function triggerSynthesis(session_id, token) {
  const res = await fetch(`${BASE}/intake/synthesise?session_id=${session_id}`, {
    method: 'POST',
    headers: getHeaders(token),
  });
  if (!res.ok) throw new Error('Synthesis failed');
  return res.json();
}
