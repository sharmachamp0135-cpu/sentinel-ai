import { useState } from 'react';
import { ScrollText, AlertTriangle, CheckCircle, ShieldBan, Loader2 } from 'lucide-react';

/**
 * LiveFeed — Scrollable log table with IP blocking capability.
 * Threat rows have a "BLOCK" button that calls POST /api/v1/block.
 */
export default function LiveFeed({ logs, onBlockIP, blockedIPs = [] }) {
  const [blockingIP, setBlockingIP] = useState(null);

  const handleBlock = async (ip) => {
    setBlockingIP(ip);
    try {
      await onBlockIP(ip);
    } finally {
      setBlockingIP(null);
    }
  };

  return (
    <div className="glass-card p-5 flex flex-col" style={{ maxHeight: '440px' }}>
      {/* ── Header ── */}
      <div className="flex items-center gap-2 mb-4 shrink-0">
        <ScrollText size={18} className="text-cyber-blue" />
        <h2 className="text-sm font-semibold text-white/70 tracking-wide uppercase">
          Live Feed
        </h2>
        <span className="ml-auto text-[10px] text-white/25 tabular-nums">
          {logs.length} entries
        </span>
      </div>

      {/* ── Table Header ── */}
      <div className="grid grid-cols-[72px_1fr_1fr_70px_85px_52px_56px] gap-1.5 text-[9px] text-white/25 uppercase tracking-wider pb-2 border-b border-white/5 shrink-0 pr-2">
        <span>Time</span>
        <span>Source IP</span>
        <span>Dest IP</span>
        <span>Proto</span>
        <span>Class</span>
        <span className="text-right">Score</span>
        <span className="text-center">Action</span>
      </div>

      {/* ── Scrollable Entries ── */}
      <div className="overflow-y-auto flex-1 mt-1">
        {logs.length === 0 ? (
          <div className="flex items-center justify-center h-32 text-white/15 text-xs">
            No flows captured yet. Start the simulation.
          </div>
        ) : (
          logs.map((log, i) => {
            const isThreat = log.analysis?.is_threat;
            const rowClass = isThreat ? 'threat-row' : 'safe-row';
            const isNew = i === 0;
            const srcIP = log.src_ip || '—';
            const isBlocked = blockedIPs.includes(srcIP);
            const isBlocking = blockingIP === srcIP;

            return (
              <div
                key={log.flow_id + '-' + i}
                className={`grid grid-cols-[72px_1fr_1fr_70px_85px_52px_56px] gap-1.5 items-center py-2 px-1
                  text-xs border-b border-white/[0.03] ${rowClass} ${isNew ? 'log-entry-new' : ''}
                  hover:bg-white/[0.03] transition-colors duration-150`}
              >
                {/* Timestamp */}
                <span className="text-white/30 tabular-nums text-[10px]">
                  {formatTime(log.timestamp)}
                </span>

                {/* Source IP */}
                <span className={`truncate font-medium text-[11px] ${isBlocked ? 'line-through text-white/20' : 'text-white/60'}`}>
                  {srcIP}
                  {log.analysis?.origin_flag && (
                    <span className="ml-1 text-[10px]">{log.analysis.origin_flag}</span>
                  )}
                </span>

                {/* Dest IP */}
                <span className="text-white/40 truncate text-[11px]">
                  {log.dest_ip || '—'}
                </span>

                {/* Protocol */}
                <span className="text-cyber-blue/60 text-[10px] font-semibold uppercase">
                  {log.protocol || '—'}
                </span>

                {/* Classification */}
                <span className="flex items-center gap-1">
                  {isThreat ? (
                    <AlertTriangle size={11} className="text-crimson shrink-0" />
                  ) : (
                    <CheckCircle size={11} className="text-neon-green/60 shrink-0" />
                  )}
                  <span
                    className={`truncate text-[10px] font-semibold ${
                      isThreat ? 'text-crimson' : 'text-neon-green/70'
                    }`}
                  >
                    {log.analysis?.prediction_class || '—'}
                  </span>
                </span>

                {/* Confidence Score */}
                <span
                  className={`text-right tabular-nums text-[10px] font-bold ${
                    isThreat ? 'text-crimson' : 'text-neon-green/60'
                  }`}
                >
                  {log.analysis?.confidence_score
                    ? (log.analysis.confidence_score * 100).toFixed(1) + '%'
                    : '—'}
                </span>

                {/* Block Action */}
                <div className="flex justify-center">
                  {isThreat && !isBlocked ? (
                    <button
                      onClick={() => handleBlock(srcIP)}
                      disabled={isBlocking}
                      className="flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-bold uppercase
                        bg-crimson/15 text-crimson border border-crimson/30
                        hover:bg-crimson/30 hover:border-crimson/50
                        disabled:opacity-40 disabled:cursor-wait
                        transition-all duration-200 cursor-pointer"
                      title={`Block ${srcIP}`}
                    >
                      {isBlocking ? (
                        <Loader2 size={10} className="animate-spin" />
                      ) : (
                        <ShieldBan size={10} />
                      )}
                      <span>{isBlocking ? '...' : 'BAN'}</span>
                    </button>
                  ) : isBlocked ? (
                    <span className="text-[9px] text-crimson/50 font-semibold tracking-wider">
                      BLOCKED
                    </span>
                  ) : (
                    <span className="text-[9px] text-white/10">—</span>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

/** Format ISO timestamp → HH:MM:SS */
function formatTime(ts) {
  if (!ts) return '—';
  try {
    const d = new Date(ts);
    return d.toLocaleTimeString('en-GB', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  } catch {
    return ts.slice(11, 19);
  }
}
