import React from 'react';
import { AlertTriangle } from 'lucide-react';

const RegulationNotice = () => {
  return (
    <div
      role="note"
      aria-label="Regulation Notice"
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: '0.65rem',
        padding: '0.85rem 1.1rem',
        marginBottom: '1.25rem',
        borderRadius: 'var(--radius-md)',
        backgroundColor: '#FFFBEB',
        border: '1px solid #F59E0B',
        color: '#92400E',
        fontSize: '0.9rem',
        fontWeight: 600,
        boxShadow: 'var(--shadow-sm)'
      }}
    >
      <AlertTriangle size={18} color="#D97706" style={{ flexShrink: 0 }} />
      <span>Users please check regulations before downloading</span>
    </div>
  );
};

export default RegulationNotice;
