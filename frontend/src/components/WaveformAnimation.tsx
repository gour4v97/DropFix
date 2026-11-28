/** Pulsing rings around mic button when listening */
export default function WaveformAnimation() {
  return (
    <>
      <span className="absolute inset-0 animate-ping rounded-full bg-rose-400 opacity-30" />
      <span className="absolute -inset-2 animate-pulse rounded-full border-2 border-rose-300 opacity-40" />
    </>
  );
}
