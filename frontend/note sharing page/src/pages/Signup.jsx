import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BookOpen, Eye, EyeOff } from 'lucide-react';
import { API_BASE } from '../utils/api';
import './Auth.css';

const RMKEC_EMAIL_REGEX = /^[a-z0-9._%+-]+@rmkec\.ac\.in$/i;

const Signup = () => {
  const [fullname, setFullname] = useState('');
  const [department, setDepartment] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [message, setMessage] = useState('');
  const navigate = useNavigate();

  const handleSignup = async (e) => {
    e.preventDefault();
    setMessage('');

    const normalizedEmail = email.trim().toLowerCase();
    if (!RMKEC_EMAIL_REGEX.test(normalizedEmail)) {
      setMessage('Please register using a valid college email (@rmkec.ac.in)');
      return;
    }

    if (password.length < 6) {
      setMessage('Password must be at least 6 characters long.');
      return;
    }

    try {
      const response = await fetch(`${API_BASE}/auth/signup`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: fullname.trim(),
          email: normalizedEmail,
          password,
          department
        })
      });
      const data = await response.json();
      if (response.ok) {
        setMessage('Account created successfully! Redirecting to login...');
        setTimeout(() => navigate('/login'), 2000);
      } else {
        setMessage(data.message || 'Signup failed.');
      }
    } catch {
      setMessage('Error connecting to server.');
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card glass-card text-center">
        <Link to="/" className="auth-logo" aria-label="Back to RMKEC Note Share Home" title="Back to Home">
          <BookOpen size={32} color="var(--primary)" />
        </Link>
        <h2 className="mb-2">Create an Account</h2>
        <p className="text-secondary mb-4">Join the club and start sharing knowledge today.</p>

        {message && (
          <p style={{ color: message.includes('success') ? 'green' : 'red', marginBottom: '10px' }}>
            {message}
          </p>
        )}

        <form className="auth-form" onSubmit={handleSignup}>
          <div className="input-group">
            <label htmlFor="fullname">Full Name</label>
            <input
              type="text"
              id="fullname"
              className="input"
              placeholder="e.g. Rahul Sharma"
              required
              value={fullname}
              onChange={e => setFullname(e.target.value)}
            />
          </div>

          <div className="input-group">
            <label htmlFor="department">Department</label>
            <select
              id="department"
              className="input"
              required
              value={department}
              onChange={e => setDepartment(e.target.value)}
            >
              <option value="" disabled>Select your department</option>
              <option value="Information Technology">Information Technology</option>
              <option value="Computer Science and Business Systems">Computer Science and Business Systems</option>
              <option value="Computer Science and Design">Computer Science and Design</option>
              <option value="Electronics and Communication">Electronics and Communication</option>
              <option value="Electronics and Electrical">Electronics and Electrical</option>
              <option value="Mechanical">Mechanical</option>
              <option value="Civil">Civil</option>
              <option value="Science and Humanities">Science and Humanities</option>
              <option value="ECE(ACT)">ECE(ACT)</option>
              <option value="ECE(VLSI)">ECE(VLSI)</option>
            </select>
          </div>

          <div className="input-group">
            <label htmlFor="email">College Email</label>
            <input
              type="email"
              id="email"
              className="input"
              placeholder="e.g. 241025.it@rmkec.ac.in"
              required
              value={email}
              onChange={e => setEmail(e.target.value)}
            />
            <span style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '0.35rem' }}>
              e.g. <strong>241025.it@rmkec.ac.in</strong> or <strong>24it1025@rmkec.ac.in</strong>
            </span>
          </div>
          <div className="input-group">
            <label htmlFor="password">Password</label>
            <div className="password-input-wrapper">
              <input
                type={showPassword ? 'text' : 'password'}
                id="password"
                className="input"
                placeholder="At least 6 characters"
                minLength={6}
                required
                value={password}
                onChange={e => setPassword(e.target.value)}
              />
              <button
                type="button"
                className="password-toggle-btn"
                onClick={() => setShowPassword(prev => !prev)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <button type="submit" className="btn btn-primary w-full btn-lg mt-4">Sign Up</button>
        </form>

        <p className="auth-footer">
          Already have an account? <Link to="/login" className="auth-link">Log in</Link>
        </p>
      </div>
    </div>
  );
};

export default Signup;
