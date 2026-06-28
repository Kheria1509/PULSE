const API_BASE_URL = 'http://localhost:8000';

const authHeader = () => ({
  'Authorization': `Bearer ${localStorage.getItem('doctor_token')}`
});

export const loginDoctor = async (username, password) => {
  const response = await fetch(`${API_BASE_URL}/auth/doctor/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password })
  });
  if (!response.ok) throw new Error('Login failed');
  return response.json();
};

export const getDoctorProfile = async () => {
  const response = await fetch(`${API_BASE_URL}/doctor/profile`, { headers: authHeader() });
  if (!response.ok) throw new Error('Failed to fetch profile');
  return response.json();
};

export const acceptPatient = async (visitId) => {
  const response = await fetch(`${API_BASE_URL}/doctor/inbox/accept`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeader() },
    body: JSON.stringify({ visit_id: visitId })
  });
  if (!response.ok) throw new Error('Failed to accept patient');
  return response.json();
};

export const endConsultation = async (payload) => {
  const response = await fetch(`${API_BASE_URL}/consultation/end`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeader() },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error('Failed to end consultation');
  return response.json();
};

// Bug 4 Fix: send visit_id (not session_id)
export const uploadWhisperAudio = async (visitId, audioFile, speaker) => {
  const formData = new FormData();
  formData.append('visit_id', visitId);
  formData.append('audio_file', audioFile);
  formData.append('speaker', speaker || 'Doctor');
  const response = await fetch(`${API_BASE_URL}/consultation/whisper-upload`, {
    method: 'POST',
    headers: authHeader(),
    body: formData
  });
  if (!response.ok) throw new Error('Audio upload failed');
  return response.json();
};

export const getMyPatients = async () => {
  const response = await fetch(`${API_BASE_URL}/doctor/patients`, { headers: authHeader() });
  if (!response.ok) throw new Error('Failed to fetch patients');
  return response.json();
};

export const getPatientTimeline = async (patientId) => {
  const response = await fetch(`${API_BASE_URL}/doctor/patient/${patientId}/visits`, { headers: authHeader() });
  if (!response.ok) throw new Error('Failed to fetch timeline');
  return response.json();
};

export const getIntakeReport = async (patientId, visitId) => {
  const response = await fetch(`${API_BASE_URL}/doctor/patient/${patientId}/intake/${visitId}`, { headers: authHeader() });
  if (!response.ok) throw new Error('Failed to fetch intake report');
  return response.json();
};

export const getMedicationProfile = async (patientId) => {
  const response = await fetch(`${API_BASE_URL}/patient/${patientId}/medication-profile`, { headers: authHeader() });
  if (!response.ok) throw new Error('Failed to fetch medication profile');
  return response.json();
};

export const getFollowupQuestions = async (patientId, visitId) => {
  const response = await fetch(`${API_BASE_URL}/doctor/patient/${patientId}/followup-questions?visit_id=${visitId}`, { headers: authHeader() });
  if (!response.ok) return { questions: [] };
  return response.json();
};

export const getPendingDispatches = async () => {
  const response = await fetch(`${API_BASE_URL}/doctor/inbox/pending`, { headers: authHeader() });
  if (!response.ok) return [];
  return response.json();
};

export const scheduleAppointment = async (visitId, appointmentTime, appointmentLocation) => {
  const response = await fetch(`${API_BASE_URL}/doctor/inbox/schedule`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeader() },
    body: JSON.stringify({ visit_id: visitId, appointment_time: appointmentTime, appointment_location: appointmentLocation })
  });
  if (!response.ok) throw new Error('Failed to schedule appointment');
  return response.json();
};

export const completeVisit = async (visitId) => {
  const response = await fetch(`${API_BASE_URL}/doctor/visit/${visitId}/complete`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeader() },
  });
  if (!response.ok) throw new Error('Failed to mark visit complete');
  return response.json();
};

export const addPostVisitNotes = async (visitId, notes) => {
  const response = await fetch(`${API_BASE_URL}/doctor/visit/${visitId}/add-notes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeader() },
    body: JSON.stringify({ notes })
  });
  if (!response.ok) throw new Error('Failed to save notes');
  return response.json();
};

