import { useId } from "react";

import { cn } from "./cn";

type MarkProps = { size?: number; className?: string; title: string };

function Gradient({ id }: { id: string }) {
  return (
    <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="18" y1="50" x2="82" y2="50">
      <stop offset="0" stopColor="#FF9A4D" />
      <stop offset="0.333" stopColor="#FF5C47" />
      <stop offset="0.667" stopColor="#8B5CF6" />
      <stop offset="1" stopColor="#38BDF8" />
    </linearGradient>
  );
}

export function AhanrobaMark({ size = 32, className, title }: MarkProps) {
  const id = useId();
  return (
    <svg
      width={(size * 57) / 77}
      height={size}
      viewBox="0 0 57 77"
      role="img"
      aria-label={title}
      className={className}
    >
      <g transform="translate(-21.5,-3.5)">
        <Gradient id={id} />
        <path d="M30 12 V18" fill="none" stroke="#FF9A4D" strokeWidth="13" strokeLinecap="round" />
        <path
          d="M30 32 V52 A20 20 0 0 0 70 52 V32"
          fill="none"
          stroke={`url(#${id})`}
          strokeWidth="13"
          strokeLinecap="round"
        />
        <path d="M70 12 V18" fill="none" stroke="#38BDF8" strokeWidth="13" strokeLinecap="round" />
      </g>
    </svg>
  );
}

export function ResanaMark({
  size = 32,
  className,
  title,
  animated = false,
}: MarkProps & { animated?: boolean }) {
  const id = useId();
  const pulse = animated ? "animate-[pulse_2.6s_ease-in-out_infinite]" : undefined;
  return (
    <svg
      width={(size * 60.5) / 80.5}
      height={size}
      viewBox="0 0 60.5 80.5"
      role="img"
      aria-label={title}
      className={className}
    >
      <g transform="translate(-18,-14)">
        <Gradient id={id} />
        <path
          className={pulse}
          d="M26.5 22.5 V86"
          fill="none"
          stroke="#FF9A4D"
          strokeWidth="13"
          strokeLinecap="round"
        />
        <path
          className={pulse}
          style={animated ? { animationDelay: "0.32s" } : undefined}
          d="M45 22.5 H55 A15 15 0 0 1 55 52.5 H45"
          fill="none"
          stroke={`url(#${id})`}
          strokeWidth="13"
          strokeLinecap="round"
        />
        <path
          className={pulse}
          style={animated ? { animationDelay: "0.64s" } : undefined}
          d="M53 68 L70 86"
          fill="none"
          stroke="#38BDF8"
          strokeWidth="13"
          strokeLinecap="round"
        />
      </g>
    </svg>
  );
}

export function ProductIcon({
  product = "ahanroba",
  size = 40,
  className,
}: {
  product?: "ahanroba" | "resana";
  size?: number;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "bg-ink-950 shadow-glow relative inline-flex items-center justify-center overflow-hidden rounded-[28%]",
        className,
      )}
      style={{ width: size, height: size }}
      aria-hidden
    >
      <span className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgb(139_92_246/0.35),transparent_60%)]" />
      {product === "ahanroba" ? (
        <AhanrobaMark size={size * 0.56} title="" />
      ) : (
        <ResanaMark size={size * 0.58} title="" />
      )}
    </span>
  );
}
