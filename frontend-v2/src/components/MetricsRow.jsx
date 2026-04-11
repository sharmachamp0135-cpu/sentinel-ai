import { useEffect, useRef, useState } from 'react';
import { Activity, ShieldAlert, Cpu } from 'lucide-react';

/**
 * AnimatedCounter — Smoothly counts up to a target value.
 */
function AnimatedCounter({ value, duration = 600 }) {
  const [display, setDisplay] = useState(0);
  const prev = useRef(0);
  const raf = useRef(null);

  useEffect(() => {
    const start = prev.current;
    const diff = value - start;
    if (diff === 0) return;

    const startTime = performance.now();

    const step = (now) => {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      // Ease-out cubic
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = Math.round(start + diff * eased);
      setDisplay(current);

      if (progress < 1) {
        raf.current = requestAnimationFrame(step);
      } else {
        prev.current = value;
      }
    };

    raf.current = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf.current);
  }, [value, duration]);

  return <span className="counter-value">{display.toLocaleString()}</span>;
}

/**
 * MetricCard — Single glassmorphism metric card.
 */
function MetricCard({ icon, label, value, accentColor, glowColor, subtitle }) {
  const colorMap = {
    green: {
      text: 'text-neon-green',
      glow: 'shadow-[0_0_30px_rgba(0,255,136,0.1)]',
      border: 'hover:border-neon-green/20',
      iconBg: 'bg-neon-green/10',
    },
    red: {
      text: 'text-crimson',
      glow: 'shadow-[0_0_30px_rgba(255,45,85,0.1)]',
      border: 'hover:border-crimson/20',
      iconBg: 'bg-crimson/10',
    },
    blue: {
      text: 'text-cyber-blue',
      glow: 'shadow-[0_0_30px_rgba(0,212,255,0.1)]',
      border: 'hover:border-cyber-blue/20',
      iconBg: 'bg-cyber-blue/10',
    },
  };

  const c = colorMap[accentColor] || colorMap.blue;
  const Icon = icon;

  return (
    <div
      className={`glass-card p-5 flex flex-col gap-3 ${c.glow} ${c.border} transition-all duration-300`}
    >
      <div className="flex items-center justify-between">
        <div className={`p-2 rounded-xl ${c.iconBg}`}>
          <Icon size={20} className={c.text} />
        </div>
        <span className="text-[10px] tracking-widest text-white/25 uppercase">
          {label}
        </span>
      </div>
      <div className={`text-3xl font-bold ${c.text} tracking-tight`}>
        <AnimatedCounter value={value} />
      </div>
      {subtitle && (
        <p className="text-[11px] text-white/30 mt-auto">{subtitle}</p>
      )}
    </div>
  );
}

/**
 * MetricsRow — Three KPI cards: Total Packets, Threats Blocked, System Confidence.
 */
export default function MetricsRow({ totalPackets, threatsBlocked, confidence }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <MetricCard
        icon={Activity}
        label="Total Packets"
        value={totalPackets}
        accentColor="blue"
        subtitle="Flows analysed this session"
      />
      <MetricCard
        icon={ShieldAlert}
        label="Threats Blocked"
        value={threatsBlocked}
        accentColor="red"
        subtitle="Malicious flows detected"
      />
      <MetricCard
        icon={Cpu}
        label="Confidence"
        value={Math.round(confidence * 100)}
        accentColor="green"
        subtitle="Avg. model confidence %"
      />
    </div>
  );
}
