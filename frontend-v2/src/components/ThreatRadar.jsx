import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { Radar } from 'lucide-react';

/**
 * CustomTooltip — Styled tooltip matching the Cyber-Noir theme.
 */
function CustomTooltip({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null;

  return (
    <div className="glass-card px-3 py-2 text-xs border border-white/10">
      <p className="text-white/50 mb-1">{label}</p>
      {payload.map((entry, i) => (
        <p key={i} style={{ color: entry.color }} className="font-semibold">
          {entry.name}: {entry.value}
        </p>
      ))}
    </div>
  );
}

/**
 * ThreatRadar — Area chart showing threat frequency over time.
 * Displays two stacked series: safe vs threat counts per time bucket.
 */
export default function ThreatRadar({ timeSeriesData }) {
  return (
    <div className="glass-card p-5">
      {/* ── Header ── */}
      <div className="flex items-center gap-2 mb-4">
        <Radar size={18} className="text-cyber-blue" />
        <h2 className="text-sm font-semibold text-white/70 tracking-wide uppercase">
          Threat Frequency Radar
        </h2>
        <div className="ml-auto flex items-center gap-3 text-[10px]">
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-neon-green inline-block" />
            <span className="text-white/30">Safe</span>
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-crimson inline-block" />
            <span className="text-white/30">Threat</span>
          </span>
        </div>
      </div>

      {/* ── Chart ── */}
      <div className="h-56">
        {timeSeriesData.length === 0 ? (
          <div className="flex items-center justify-center h-full text-white/15 text-sm">
            Awaiting simulation data…
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={timeSeriesData}
              margin={{ top: 4, right: 4, left: -20, bottom: 0 }}
            >
              <defs>
                <linearGradient id="gradThreat" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#ff2d55" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#ff2d55" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="gradSafe" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#00ff88" stopOpacity={0.25} />
                  <stop offset="100%" stopColor="#00ff88" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
              <XAxis
                dataKey="time"
                tick={{ fill: 'rgba(255,255,255,0.25)', fontSize: 10 }}
                axisLine={{ stroke: 'rgba(255,255,255,0.06)' }}
                tickLine={false}
              />
              <YAxis
                allowDecimals={false}
                tick={{ fill: 'rgba(255,255,255,0.25)', fontSize: 10 }}
                axisLine={{ stroke: 'rgba(255,255,255,0.06)' }}
                tickLine={false}
              />
              <Tooltip content={<CustomTooltip />} />
              <Area
                type="monotone"
                dataKey="threats"
                name="Threats"
                stroke="#ff2d55"
                strokeWidth={2}
                fill="url(#gradThreat)"
                dot={false}
                activeDot={{ r: 4, fill: '#ff2d55', stroke: '#0a0f16', strokeWidth: 2 }}
              />
              <Area
                type="monotone"
                dataKey="safe"
                name="Safe"
                stroke="#00ff88"
                strokeWidth={2}
                fill="url(#gradSafe)"
                dot={false}
                activeDot={{ r: 4, fill: '#00ff88', stroke: '#0a0f16', strokeWidth: 2 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
