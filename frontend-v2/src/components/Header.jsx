import { Shield, Wifi, WifiOff } from 'lucide-react';

/**
 * Header — Top bar with Sentinel AI title, system status indicator,
 * and simulation toggle control.
 */
export default function Header({ isOnline, isSimulating, onToggleSim, isLiveCapture, onToggleLive }) {
  return (
    <header className="flex items-center justify-between px-6 py-4 border-b border-white/5">
      {/* ── Logo & Brand ── */}
      <div className="flex items-center gap-3">
        <div className="relative">
          <Shield
            size={32}
            className="text-cyber-blue drop-shadow-[0_0_8px_rgba(0,212,255,0.5)]"
          />
          {/* Subtle glow ring behind icon */}
          <div className="absolute inset-0 rounded-full bg-cyber-blue/10 blur-xl -z-10" />
        </div>
        <div>
          <h1 className="text-lg font-bold tracking-wider text-white leading-none">
            SENTINEL<span className="text-cyber-blue">AI</span>
          </h1>
          <p className="text-[10px] tracking-[0.3em] text-white/30 uppercase mt-0.5">
            Threat Operations Center
          </p>
        </div>
      </div>

      {/* ── Centre Status ── */}
      <div className="hidden md:flex items-center gap-2 text-xs text-white/40">
        <div className={isOnline ? 'dot-online' : 'dot-threat'} />
        <span>{isOnline ? 'SYSTEM NOMINAL' : 'BACKEND OFFLINE'}</span>
      </div>

      {/* ── Toggles ── */}
      <div className="flex items-center gap-6">
        {/* Live Capture Toggle */}
        <div className="flex items-center gap-3">
          <span className="text-xs text-cyber-blue font-semibold hidden sm:inline">
            {isLiveCapture ? 'LIVE CAPTURE ON' : 'LIVE IDLE'}
          </span>
          <button
            onClick={onToggleLive}
            className="focus:outline-none"
            aria-label="Toggle Live Captures"
          >
            <div className={`toggle-track border border-cyber-blue/50 bg-cyber-blue/10 ${isLiveCapture ? 'bg-cyber-blue shadow-[0_0_10px_rgba(0,212,255,0.8)]' : ''}`}>
              <span className={`toggle-thumb bg-white bg-opacity-80 transition-transform ${isLiveCapture ? 'translate-x-full' : ''}`} />
            </div>
          </button>
        </div>

        {/* Simulation Toggle */}
        <div className="flex items-center gap-3 pl-4 border-l border-white/10">
          <span className="text-xs text-white/40 hidden sm:inline">
            {isSimulating ? 'SIM ACTIVE' : 'SIM IDLE'}
          </span>
          <button
            onClick={onToggleSim}
            className="focus:outline-none"
            aria-label="Toggle Simulation"
          >
            <div className={`toggle-track ${isSimulating ? 'active' : ''}`}>
              <span className="toggle-thumb" />
            </div>
          </button>
          
          {isSimulating || isLiveCapture ? (
            <Wifi size={16} className={`${isSimulating && !isLiveCapture ? 'text-neon-green' : 'text-cyber-blue'} animate-pulse`} />
          ) : (
            <WifiOff size={16} className="text-white/20" />
          )}
        </div>
      </div>
    </header>
  );
}
