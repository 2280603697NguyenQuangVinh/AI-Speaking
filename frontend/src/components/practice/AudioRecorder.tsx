import { useEffect, useRef } from 'react';
import { useRecorder } from '../../hooks/useRecorder';
import { Button } from '../ui/Button';
import { showToast } from '../ui/Toast';

interface AudioRecorderProps {
  onRecorded: (blob: Blob) => void;
  disabled?: boolean;
}

export function AudioRecorder({ onRecorded, disabled }: AudioRecorderProps) {
  const { isRecording, startRecording, stopRecording, audioLevel } = useRecorder();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animRef = useRef<number>(0);
  const levelRef = useRef(0);
  levelRef.current = audioLevel;

  useEffect(() => {
    if (!isRecording) {
      cancelAnimationFrame(animRef.current);
      return;
    }
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d')!;
    const draw = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      const bars = 20;
      const barW = canvas.width / bars - 2;
      for (let i = 0; i < bars; i++) {
        const h = Math.random() * levelRef.current * canvas.height * 1.5 + 2;
        ctx.fillStyle = '#3B82F6';
        ctx.fillRect(i * (barW + 2), (canvas.height - h) / 2, barW, h);
      }
      animRef.current = requestAnimationFrame(draw);
    };
    draw();
    return () => cancelAnimationFrame(animRef.current);
  }, [isRecording]);

  const handleToggle = async () => {
    if (isRecording) {
      const blob = await stopRecording();
      if (!blob) {
        showToast('Ghi âm quá ngắn hoặc không có âm thanh. Hãy thử lại.', 'error');
        return;
      }
      onRecorded(blob);
    } else {
      await startRecording();
    }
  };

  return (
    <div className="flex flex-col items-center gap-3">
      <canvas
        ref={canvasRef}
        width={200}
        height={48}
        className={`rounded-lg bg-blue-50 transition-opacity ${isRecording ? 'opacity-100' : 'opacity-40'}`}
      />
      <Button
        onClick={handleToggle}
        disabled={disabled}
        variant={isRecording ? 'danger' : 'primary'}
        size="lg"
        className="min-w-36"
      >
        {isRecording ? '■ Dừng' : '🎤 Bắt đầu ghi'}
      </Button>
      {isRecording && (
        <span className="text-xs text-red-500 animate-pulse">● Đang ghi âm...</span>
      )}
    </div>
  );
}
