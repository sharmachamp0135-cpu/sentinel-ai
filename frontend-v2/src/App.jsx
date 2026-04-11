import { useState, useEffect, useRef, useCallback } from 'react';
import Header from './components/Header';
import MetricsRow from './components/MetricsRow';
import ThreatRadar from './components/ThreatRadar';
import LiveFeed from './components/LiveFeed';
import NetworkBackground from './components/NetworkBackground';
import NetworkTopology from './components/NetworkTopology';
import { generatePacket, sendPacket } from './lib/simulator';

/** Maximum log entries to keep in state */
const MAX_LOGS = 200;

/** Maximum data points on the time-series chart */
const MAX_CHART_POINTS = 30;

/** Simulation interval in ms */
const SIM_INTERVAL = 1500;

export default function App() {
  // ── State ──
  const [isSimulating, setIsSimulating] = useState(false);
  const [isLiveCapture, setIsLiveCapture] = useState(false);
  const [isBackendOnline, setIsBackendOnline] = useState(false);
  const [logs, setLogs] = useState([]);
  const [totalPackets, setTotalPackets] = useState(0);
  const [threatsBlocked, setThreatsBlocked] = useState(0);
  const [confidenceSum, setConfidenceSum] = useState(0);
  const [timeSeries, setTimeSeries] = useState([]);
  const [lastLog, setLastLog] = useState(null);
  const [recentThreat, setRecentThreat] = useState(false);
  const [blockedIPs, setBlockedIPs] = useState([]);

  // Refs for interval and chart bucketing
  const intervalRef = useRef(null);
  const bucketRef = useRef({ safe: 0, threats: 0 });
  const chartIntervalRef = useRef(null);
  const threatTimeoutRef = useRef(null);
  const seenIdsRef = useRef(new Set());

  // ── Health Check (runs once, then every 10s) ──
  useEffect(() => {
    const check = async () => {
      try {
        const res = await fetch('/api/v1/logs');
        setIsBackendOnline(res.ok);
      } catch {
        setIsBackendOnline(false);
      }
    };

    // Also fetch existing blocked IPs
    const fetchBlocklist = async () => {
      try {
        const res = await fetch('/api/v1/blacklist');
        if (res.ok) {
          const data = await res.json();
          setBlockedIPs(data);
        }
      } catch { /* ignore */ }
    };

    check();
    fetchBlocklist();
    const id = setInterval(check, 10000);
    return () => clearInterval(id);
  }, []);

  // ── Block IP handler ──
  const handleBlockIP = useCallback(async (ip) => {
    try {
      const res = await fetch('/api/v1/block', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ip_address: ip }),
      });
      if (res.ok) {
        setBlockedIPs(prev => [...new Set([...prev, ip])]);
      }
    } catch (err) {
      console.warn('[Sentinel] Failed to block IP:', err.message);
    }
  }, []);

  // ── Process a single simulation tick ──
  const tick = useCallback(async () => {
    const packet = generatePacket();
    const response = await sendPacket(packet);

    if (!response) {
      setIsBackendOnline(false);
      return;
    }

    setIsBackendOnline(true);

    // Augment response with network metadata for LiveFeed
    const enrichedLog = {
      ...response,
      src_ip: packet.src_ip,
      dest_ip: packet.dest_ip,
      protocol: packet.protocol,
    };

    // Update logs (prepend → newest first)
    setLogs((prev) => [enrichedLog, ...prev].slice(0, MAX_LOGS));
    setLastLog(enrichedLog);

    // Update metrics
    setTotalPackets((prev) => prev + 1);

    if (response.analysis?.is_threat) {
      setThreatsBlocked((prev) => prev + 1);
      bucketRef.current.threats += 1;

      // Flash the background red briefly
      setRecentThreat(true);
      clearTimeout(threatTimeoutRef.current);
      threatTimeoutRef.current = setTimeout(() => setRecentThreat(false), 2000);
    } else {
      bucketRef.current.safe += 1;
    }

    if (response.analysis?.confidence_score) {
      setConfidenceSum((prev) => prev + response.analysis.confidence_score);
    }
  }, []);

  // ── Process new backend logs (Live Capture) ──
  const liveTick = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/live_feed');
      if (!res.ok) return;
      const feedLogs = await res.json();
      
      const newLogs = feedLogs.filter(log => !seenIdsRef.current.has(log.id));
      if (newLogs.length === 0) return;
      
      newLogs.forEach(log => seenIdsRef.current.add(log.id));
      
      setLogs((prev) => [...newLogs, ...prev].slice(0, MAX_LOGS));
      setLastLog(newLogs[0]);
      setTotalPackets(prev => prev + newLogs.length);
      
      let newThreats = 0;
      let confSum = 0;
      let hasRecentThreat = false;
      
      newLogs.forEach(log => {
        if (log.analysis?.is_threat) {
          newThreats++;
          bucketRef.current.threats++;
          hasRecentThreat = true;
        } else {
          bucketRef.current.safe++;
        }
        if (log.analysis?.confidence_score) {
          confSum += log.analysis.confidence_score;
        }
      });
      
      if (newThreats > 0) setThreatsBlocked(prev => prev + newThreats);
      if (confSum > 0) setConfidenceSum(prev => prev + confSum);
      
      if (hasRecentThreat) {
        setRecentThreat(true);
        clearTimeout(threatTimeoutRef.current);
        threatTimeoutRef.current = setTimeout(() => setRecentThreat(false), 2000);
      }
    } catch { /* suppress fetch errors cleanly */ }
  }, []);

  // ── Chart time bucketing (every 5s, push a data point) ──
  useEffect(() => {
    if (isSimulating) {
      chartIntervalRef.current = setInterval(() => {
        const now = new Date().toLocaleTimeString('en-GB', {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        });

        setTimeSeries((prev) => {
          const next = [
            ...prev,
            {
              time: now,
              threats: bucketRef.current.threats,
              safe: bucketRef.current.safe,
            },
          ].slice(-MAX_CHART_POINTS);

          // Reset bucket
          bucketRef.current = { safe: 0, threats: 0 };

          return next;
        });
      }, 5000);
    }

    return () => clearInterval(chartIntervalRef.current);
  }, [isSimulating]);

  // ── Start/Stop simulation interval ──
  useEffect(() => {
    let simId, liveId;
    if (isSimulating) {
      tick();
      simId = setInterval(tick, SIM_INTERVAL);
    }
    if (isLiveCapture) {
      liveTick();
      liveId = setInterval(liveTick, 1000);
    }
    return () => {
      clearInterval(simId);
      clearInterval(liveId);
    };
  }, [isSimulating, isLiveCapture, tick, liveTick]);

  // ── Derived metrics ──
  const avgConfidence = totalPackets > 0 ? confidenceSum / totalPackets : 0;

  return (
    <div className="min-h-screen flex flex-col relative">
      {/* ── Living Background ── */}
      <NetworkBackground threatActive={recentThreat} />

      {/* ── Content Layer (above canvas) ── */}
      <div className="relative z-10 flex flex-col min-h-screen">
        {/* ── Header ── */}
        <Header
          isOnline={isBackendOnline}
          isSimulating={isSimulating}
          onToggleSim={() => setIsSimulating((prev) => !prev)}
          isLiveCapture={isLiveCapture}
          onToggleLive={() => setIsLiveCapture((prev) => !prev)}
        />

        {/* ── Main Content ── */}
        <main className="flex-1 px-4 sm:px-6 py-6 space-y-5 max-w-[1600px] mx-auto w-full">
          {/* ── Backend Offline Banner ── */}
          {!isBackendOnline && (
            <div className="glass-card border-amber-warn/30 bg-amber-warn/5 px-4 py-3 flex items-center gap-3 text-xs">
              <div className="dot-threat" />
              <span className="text-amber-warn font-semibold">
                BACKEND OFFLINE
              </span>
              <span className="text-white/40">
                — Ensure FastAPI is running on{' '}
                <code className="text-cyber-blue/60">https://sentinel-api-6b8s.onrender.com</code>
              </span>
            </div>
          )}

          {/* ── Blocked IPs Banner ── */}
          {blockedIPs.length > 0 && (
            <div className="glass-card border-crimson/20 bg-crimson/5 px-4 py-2 flex items-center gap-3 text-xs">
              <span className="text-crimson font-semibold text-[10px] tracking-wider uppercase">
                🛡️ Active Defense
              </span>
              <span className="text-white/30 text-[10px]">
                {blockedIPs.length} IP{blockedIPs.length !== 1 ? 's' : ''} blocked:
              </span>
              <div className="flex gap-2 flex-wrap">
                {blockedIPs.slice(-5).map(ip => (
                  <code key={ip} className="text-[10px] text-crimson/70 bg-crimson/10 px-1.5 py-0.5 rounded">
                    {ip}
                  </code>
                ))}
                {blockedIPs.length > 5 && (
                  <span className="text-[10px] text-white/20">+{blockedIPs.length - 5} more</span>
                )}
              </div>
            </div>
          )}

          {/* ── KPI Metrics ── */}
          <MetricsRow
            totalPackets={totalPackets}
            threatsBlocked={threatsBlocked}
            confidence={avgConfidence}
          />

          {/* ── Network Topology (full width) ── */}
          <NetworkTopology lastLog={lastLog} />

          {/* ── Two-Column: Chart + Live Feed ── */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <ThreatRadar timeSeriesData={timeSeries} />
            <LiveFeed
              logs={logs}
              onBlockIP={handleBlockIP}
              blockedIPs={blockedIPs}
            />
          </div>

          {/* ── Footer ── */}
          <footer className="text-center text-[10px] text-white/15 py-4 tracking-widest uppercase">
            Sentinel AI v2.0 &middot; Cyber-Noir SOC Dashboard &middot;{' '}
            {new Date().getFullYear()}
          </footer>
        </main>
      </div>
    </div>
  );
}
