import { ReactNode } from 'react';

interface BigButtonProps {
  variant: 'in' | 'out' | 'disabled';
  verb: string;       // pl. "CSEKKOLD"
  label: string;      // pl. "BE"
  hint?: ReactNode;   // pl. "NFC vagy QR olvasással"
  onClick: () => void;
}

export function BigButton({ variant, verb, label, hint, onClick }: BigButtonProps) {
  return (
    <button
      className={`big-button ${variant === 'out' ? 'out' : ''} ${variant === 'disabled' ? 'disabled' : ''}`}
      disabled={variant === 'disabled'}
      onClick={onClick}
    >
      <span className="verb">{verb}</span>
      <span className="label">{label}</span>
      {hint && <span className="hint">{hint}</span>}
    </button>
  );
}
