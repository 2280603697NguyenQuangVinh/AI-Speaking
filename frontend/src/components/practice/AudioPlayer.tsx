interface AudioPlayerProps {
  url: string | null;
  label: string;
}

export function AudioPlayer({ url, label }: AudioPlayerProps) {
  if (!url) return null;
  return (
    <div>
      <p className="text-xs text-gray-500 mb-1">{label}</p>
      <audio
        controls
        preload="none"
        className="w-full"
        onError={(e) => {
          const el = e.currentTarget;
          el.style.display = 'none';
          const msg = document.createElement('p');
          msg.textContent = '⚠️ Không tải được audio';
          msg.className = 'text-xs text-red-400';
          el.parentNode?.appendChild(msg);
        }}
      >
        <source src={url} type="audio/wav" />
        <source src={url} type="audio/webm" />
        <source src={url} type="audio/mpeg" />
      </audio>
    </div>
  );
}
