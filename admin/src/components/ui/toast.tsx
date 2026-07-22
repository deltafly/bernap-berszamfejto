'use client';

import { createContext, useCallback, useContext, useState, type ReactNode } from 'react';
import { CheckCircle2, XCircle, AlertCircle, Info, X } from 'lucide-react';

export type ToastTone = 'success' | 'error' | 'warning' | 'info';

interface Toast {
  id: string;
  tone: ToastTone;
  message: string;
  description?: string;
}

interface ToastContextType {
  toast: (tone: ToastTone, message: string, description?: string) => void;
  success: (message: string, description?: string) => void;
  error: (message: string, description?: string) => void;
  warning: (message: string, description?: string) => void;
  info: (message: string, description?: string) => void;
}

const ToastContext = createContext<ToastContextType | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const remove = useCallback((id: string) => {
    setToasts((ts) => ts.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback((tone: ToastTone, message: string, description?: string) => {
    setToasts((ts) => {
      if (ts.some((t) => t.tone === tone && t.message === message)) return ts;
      const id = Math.random().toString(36).slice(2);
      setTimeout(() => remove(id), 5000);
      return [...ts, { id, tone, message, description }];
    });
  }, [remove]);

  const ctx: ToastContextType = {
    toast,
    success: (m, d) => toast('success', m, d),
    error: (m, d) => toast('error', m, d),
    warning: (m, d) => toast('warning', m, d),
    info: (m, d) => toast('info', m, d),
  };

  return (
    <ToastContext.Provider value={ctx}>
      {children}
      <div className="fixed top-4 right-4 z-[60] flex flex-col gap-2 w-80 pointer-events-none">
        {toasts.map((t) => (
          <ToastItem key={t.id} toast={t} onClose={() => remove(t.id)} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

function ToastItem({ toast, onClose }: { toast: Toast; onClose: () => void }) {
  const config = {
    success: { Icon: CheckCircle2, color: 'text-success', border: 'border-success/30' },
    error: { Icon: XCircle, color: 'text-danger', border: 'border-danger/30' },
    warning: { Icon: AlertCircle, color: 'text-warning', border: 'border-warning/30' },
    info: { Icon: Info, color: 'text-accent', border: 'border-accent/30' },
  }[toast.tone];

  const { Icon } = config;

  return (
    <div
      className={`bg-bg-card border ${config.border} rounded-lg shadow-lg p-3 pointer-events-auto flex items-start gap-2.5 animate-in slide-in-from-right`}
    >
      <Icon size={18} className={`${config.color} shrink-0 mt-0.5`} />
      <div className="flex-1 min-w-0">
        <div className="text-sm font-medium text-text-primary">{toast.message}</div>
        {toast.description && (
          <div className="text-xs text-text-secondary mt-0.5">{toast.description}</div>
        )}
      </div>
      <button
        onClick={onClose}
        className="text-text-tertiary hover:text-text-primary p-0.5 rounded hover:bg-bg-hover"
      >
        <X size={14} />
      </button>
    </div>
  );
}

export function useToast(): ToastContextType {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used within ToastProvider');
  return ctx;
}
