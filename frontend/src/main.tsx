import React from 'react';
import { createRoot } from 'react-dom/client';
// Older page styles first; the brand system loads last and owns the tokens.
import './style.css';
import './design-system.css';
import './chat.css';
import './briefings.css';
import './styles/brand.css';
import App from './App';

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
