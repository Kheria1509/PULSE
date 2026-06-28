import { useState } from 'react';
import { registerPatient } from '../api';

export default function Dashboard({ auth, onLogout }) {
  const [formData, setFormData] = useState({
    name: '',
    phone: '',
    email: '',
    date_of_birth: ''
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setSuccessMsg('');
    
    try {
      const res = await registerPatient(auth.access_token, formData);
      setSuccessMsg(`Success! Generated Patient ID: ${res.patient_id}`);
      setFormData({ name: '', phone: '', email: '', date_of_birth: '' });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="dashboard-container fade-in">
      <div className="header">
        <div>
          <h1 style={{ fontSize: '24px', fontWeight: 'bold' }}>Admin Dashboard</h1>
          <p style={{ color: 'var(--text-secondary)' }}>Welcome, {auth.name}</p>
        </div>
        <button className="btn btn-ghost" onClick={onLogout}>Logout</button>
      </div>

      <div style={{ display: 'flex', justifyContent: 'center' }}>
        <div className="card">
          <h2 style={{ marginBottom: '24px', fontSize: '18px' }}>Register New Patient</h2>
          
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div>
              <label style={{ display: 'block', marginBottom: '8px', color: 'var(--text-secondary)' }}>Full Name</label>
              <input
                name="name"
                className="input"
                value={formData.name}
                onChange={handleChange}
                required
                placeholder="e.g. John Doe"
              />
            </div>
            
            <div>
              <label style={{ display: 'block', marginBottom: '8px', color: 'var(--text-secondary)' }}>Phone Number</label>
              <input
                name="phone"
                className="input"
                value={formData.phone}
                onChange={handleChange}
                required
                placeholder="e.g. 9876543210"
              />
            </div>
            
            <div>
              <label style={{ display: 'block', marginBottom: '8px', color: 'var(--text-secondary)' }}>Email Address</label>
              <input
                name="email"
                type="email"
                className="input"
                value={formData.email}
                onChange={handleChange}
                required
                placeholder="e.g. john@example.com"
              />
            </div>
            
            <div>
              <label style={{ display: 'block', marginBottom: '8px', color: 'var(--text-secondary)' }}>Date of Birth (Optional)</label>
              <input
                name="date_of_birth"
                type="date"
                className="input"
                value={formData.date_of_birth}
                onChange={handleChange}
              />
            </div>

            {error && <p style={{ color: 'var(--rose)', marginTop: '8px' }}>{error}</p>}
            {successMsg && <p style={{ color: 'var(--green)', marginTop: '8px', fontWeight: 'bold' }}>{successMsg}</p>}

            <button type="submit" className="btn btn-primary w-full" disabled={loading} style={{ marginTop: '12px' }}>
              {loading ? 'Registering...' : 'Register Patient'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
