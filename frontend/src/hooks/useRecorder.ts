import { useState, useRef, useCallback } from 'react';

interface RecorderState {
  isRecording: boolean;
  startRecording: () => Promise<void>;
  stopRecording: () => Promise<Blob | null>;
  audioLevel: number;
}

function getBestMimeType(): string {
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4',
    'audio/ogg;codecs=opus',
  ];
  for (const mime of candidates) {
    if (MediaRecorder.isTypeSupported(mime)) return mime;
  }
  return '';
}

function writeString(view: DataView, offset: number, str: string) {
  for (let i = 0; i < str.length; i++) {
    view.setUint8(offset + i, str.charCodeAt(i));
  }
}

function audioBufferToWav(buffer: AudioBuffer): ArrayBuffer {
  const sampleRate = buffer.sampleRate;
  const numChannels = 1;
  const bitDepth = 16;
  const samples = buffer.getChannelData(0);
  const dataLen = samples.length * 2;
  const dv = new DataView(new ArrayBuffer(44 + dataLen));

  writeString(dv, 0, 'RIFF');
  dv.setUint32(4, 36 + dataLen, true);
  writeString(dv, 8, 'WAVE');
  writeString(dv, 12, 'fmt ');
  dv.setUint32(16, 16, true);
  dv.setUint16(20, 1, true);                       // PCM
  dv.setUint16(22, numChannels, true);
  dv.setUint32(24, sampleRate, true);
  dv.setUint32(28, sampleRate * numChannels * 2, true);
  dv.setUint16(32, numChannels * 2, true);
  dv.setUint16(34, bitDepth, true);
  writeString(dv, 36, 'data');
  dv.setUint32(40, dataLen, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    dv.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    offset += 2;
  }
  return dv.buffer;
}

async function convertToWav(blob: Blob): Promise<Blob> {
  try {
    const arrayBuffer = await blob.arrayBuffer();
    const ctx = new AudioContext({ sampleRate: 16000 });
    const audioBuffer = await ctx.decodeAudioData(arrayBuffer);
    await ctx.close();
    const wavBuffer = audioBufferToWav(audioBuffer);
    return new Blob([wavBuffer], { type: 'audio/wav' });
  } catch {
    // If conversion fails, return original blob and hope backend handles it
    return blob;
  }
}

export function useRecorder(): RecorderState {
  const [isRecording, setIsRecording] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const animFrameRef = useRef<number>(0);
  const resolveRef = useRef<((blob: Blob | null) => void) | null>(null);
  const mimeTypeRef = useRef<string>('');

  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      analyserRef.current = analyser;

      const trackLevel = () => {
        const data = new Uint8Array(analyser.frequencyBinCount);
        analyser.getByteFrequencyData(data);
        const avg = data.reduce((a, b) => a + b, 0) / data.length;
        setAudioLevel(avg / 128);
        animFrameRef.current = requestAnimationFrame(trackLevel);
      };
      trackLevel();

      chunksRef.current = [];
      const mimeType = getBestMimeType();
      mimeTypeRef.current = mimeType;

      const mr = new MediaRecorder(stream, mimeType ? { mimeType } : {});
      mr.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      mr.onstop = async () => {
        const rawBlob = new Blob(chunksRef.current, {
          type: mimeTypeRef.current || 'audio/webm',
        });
        stream.getTracks().forEach((t) => t.stop());
        cancelAnimationFrame(animFrameRef.current);
        setAudioLevel(0);

        if (rawBlob.size < 1000) {
          resolveRef.current?.(null);
          resolveRef.current = null;
          return;
        }

        // Convert any format (WebM, MP4, OGG) to real WAV PCM
        const wavBlob = await convertToWav(rawBlob);
        resolveRef.current?.(wavBlob);
        resolveRef.current = null;
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setIsRecording(true);
    } catch {
      setIsRecording(false);
    }
  }, []);

  const stopRecording = useCallback((): Promise<Blob | null> => {
    return new Promise((resolve) => {
      const mr = mediaRecorderRef.current;
      if (!mr || mr.state === 'inactive') {
        resolve(null);
        return;
      }
      resolveRef.current = resolve;
      mr.stop();
      setIsRecording(false);
    });
  }, []);

  return { isRecording, startRecording, stopRecording, audioLevel };
}
