import { useState } from 'react';
import Login from './components/Login';
import ChatWindow from './components/ChatWindow';

export default function App() {
  const [auth, setAuth] = useState(null); // { access_token, name, patient_id }

  if (!auth) return <Login onLogin={setAuth} />;
  return <ChatWindow auth={auth} />;
}
