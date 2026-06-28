import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import Login from './pages/Login';
import Inbox from './pages/Inbox';
import Consultation from './pages/Consultation';
import Patients from './pages/Patients';

function App() {
  const isAuthenticated = !!localStorage.getItem('doctor_token');

  return (
    <Router>
      <div className="app-container">
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/inbox" element={isAuthenticated ? <Inbox /> : <Navigate to="/login" />} />
          <Route path="/consultation/:visitId" element={isAuthenticated ? <Consultation /> : <Navigate to="/login" />} />
          <Route path="/patients" element={isAuthenticated ? <Patients /> : <Navigate to="/login" />} />
          <Route path="/" element={<Navigate to={isAuthenticated ? "/inbox" : "/login"} />} />
        </Routes>
      </div>
    </Router>
  );
}

export default App;
