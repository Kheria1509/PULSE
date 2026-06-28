import { useState } from 'react';
import AdminLogin from './components/AdminLogin';
import Dashboard from './components/Dashboard';

export default function App() {
  const [auth, setAuth] = useState(null); // { access_token, name, role }

  if (!auth) return <AdminLogin onLogin={setAuth} />;
  return <Dashboard auth={auth} onLogout={() => setAuth(null)} />;
}
