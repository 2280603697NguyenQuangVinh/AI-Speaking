import { useEffect, useState } from 'react';

interface TimerCountdownProps {
  seconds: number;
  onExpire: () => void;
}

export function TimerCountdown({ seconds, onExpire }: TimerCountdownProps) {
  const [remaining, setRemaining] = useState(seconds);

  useEffect(() => {
    if (remaining <= 0) {
      onExpire();
      return;
    }
    const t = setTimeout(() => setRemaining((r) => r - 1), 1000);
    return () => clearTimeout(t);
  }, [remaining, onExpire]);

  if (remaining <= 0) return null;

  return (
    <div className="conversation-timer">
      <span className="conversation-timer-icon" aria-hidden="true" />
      <span>Chào khách trong</span>
      <strong>{remaining}s</strong>
    </div>
  );
}
