import { useState, useEffect } from 'react';

let toastFn: ((msg: string, type?: 'error' | 'success' | 'info') => void) | null = null;

export function registerToast(fn: typeof toastFn) {
  toastFn = fn;
}

export function showToast(msg: string, type: 'error' | 'success' | 'info' = 'error') {
  toastFn?.(msg, type);
}

interface ToastItem {
  id: number;
  msg: string;
  type: 'error' | 'success' | 'info';
}

const bgClass = { error: 'bg-red-500', success: 'bg-green-500', info: 'bg-blue-500' };

export function ToastContainer() {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  let counter = 0;

  useEffect(() => {
    registerToast((msg, type = 'error') => {
      const id = ++counter;
      setToasts((prev) => [...prev, { id, msg, type }]);
      setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 3500);
    });
  }, []);

  return (
    <div className="fixed bottom-4 right-4 flex flex-col gap-2 z-50">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`${bgClass[t.type]} text-white px-4 py-3 rounded-lg shadow-lg text-sm max-w-xs animate-fade-in`}
        >
          {t.msg}
        </div>
      ))}
    </div>
  );
}
