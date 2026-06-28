import { useEffect, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { User, LogOut, Inbox as InboxIcon, Calendar, Users } from 'lucide-react';
import { getDoctorProfile } from '../api';

export default function Sidebar() {
  const [profile, setProfile] = useState(null);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    getDoctorProfile()
      .then(setProfile)
      .catch(() => {
        localStorage.removeItem('doctor_token');
        navigate('/login');
      });
  }, [navigate]);

  const handleLogout = () => {
    localStorage.removeItem('doctor_token');
    navigate('/login');
  };

  if (!profile) return null;

  return (
    <div style={{
      width: '280px',
      background: 'var(--bg-surface)',
      borderRight: '1px solid var(--border-color)',
      display: 'flex',
      flexDirection: 'column',
      height: '100%'
    }}>
      <div style={{ padding: '1.5rem', borderBottom: '1px solid var(--border-color)' }}>
        <h2 style={{ fontSize: '1.25rem', marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <User size={20} color="var(--accent-primary)" />
          {profile.name}
        </h2>
        <span className="badge badge-low">{profile.specialty}</span>
      </div>

      <nav style={{ padding: '1.5rem 1rem', flex: 1, display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
        <button 
          onClick={() => navigate('/inbox')}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
            padding: '0.875rem',
            borderRadius: 'var(--radius-md)',
            background: location.pathname === '/inbox' ? 'rgba(59, 130, 246, 0.1)' : 'transparent',
            color: location.pathname === '/inbox' ? 'var(--accent-primary)' : 'var(--text-secondary)',
            border: 'none',
            cursor: 'pointer',
            textAlign: 'left',
            fontWeight: 500,
            transition: 'all var(--transition-fast)'
          }}
        >
          <InboxIcon size={20} />
          Live Inbox
        </button>

        <button
          onClick={() => navigate('/patients')}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
            padding: '0.875rem',
            borderRadius: 'var(--radius-md)',
            background: location.pathname === '/patients' ? 'rgba(124, 58, 237, 0.1)' : 'transparent',
            color: location.pathname === '/patients' ? '#c4b5fd' : 'var(--text-secondary)',
            border: 'none',
            cursor: 'pointer',
            textAlign: 'left',
            fontWeight: 500,
            transition: 'all var(--transition-fast)'
          }}
        >
          <Users size={20} />
          My Patients
        </button>

        <button
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
            padding: '0.875rem',
            borderRadius: 'var(--radius-md)',
            background: 'transparent',
            color: 'var(--text-muted)',
            border: 'none',
            cursor: 'not-allowed',
            textAlign: 'left',
            fontWeight: 500
          }}
        >
          <Calendar size={20} />
          Appointments
        </button>
      </nav>

      <div style={{ padding: '1.5rem', borderTop: '1px solid var(--border-color)' }}>
        <button 
          onClick={handleLogout}
          className="btn"
          style={{ 
            width: '100%', 
            background: 'transparent', 
            color: 'var(--text-secondary)',
            border: '1px solid var(--border-color)'
          }}
        >
          <LogOut size={18} />
          Sign Out
        </button>
      </div>
    </div>
  );
}
