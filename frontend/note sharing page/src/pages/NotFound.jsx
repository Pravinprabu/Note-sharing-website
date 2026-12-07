import React from 'react';
import { Link } from 'react-router-dom';
import { BookOpen, Home, Search } from 'lucide-react';
import './Pages.css';

const NotFound = () => {
  return (
    <div className="container py-12 page-fade-in flex justify-center">
      <div
        className="glass-card text-center"
        style={{
          maxWidth: '520px',
          width: '100%',
          padding: '3rem 2rem',
          backgroundColor: 'var(--bg-surface)',
          borderRadius: 'var(--radius-lg)',
          border: '1px solid var(--border-color)',
          boxShadow: 'var(--shadow-sm)'
        }}
      >
        <div
          style={{
            width: '64px',
            height: '64px',
            borderRadius: '50%',
            backgroundColor: 'var(--primary-light)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            margin: '0 auto 1.25rem'
          }}
        >
          <BookOpen size={30} color="var(--primary)" />
        </div>
        <p style={{ fontWeight: 700, fontSize: '0.9rem', color: '#B45309', marginBottom: '0.5rem' }}>
          404 • PAGE NOT FOUND
        </p>
        <h1 style={{ fontSize: '1.75rem', marginBottom: '0.75rem' }}>
          Oops! That page doesn&apos;t exist
        </h1>
        <p className="text-secondary mb-6" style={{ fontSize: '0.95rem' }}>
          The link you followed may be broken or moved. Let&apos;s get you back to your study notes.
        </p>
        <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center', flexWrap: 'wrap' }}>
          <Link to="/" className="btn btn-outline" style={{ gap: '0.4rem' }}>
            <Home size={16} /> Back to Home
          </Link>
          <Link to="/dashboard" className="btn btn-primary" style={{ gap: '0.4rem' }}>
            <Search size={16} /> Explore Notes
          </Link>
        </div>
      </div>
    </div>
  );
};

export default NotFound;
