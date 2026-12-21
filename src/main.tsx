import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './index.css';
import './auth.css';
import './workspace.css';
import './notifications.css';
import './intelligence.css';
createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
