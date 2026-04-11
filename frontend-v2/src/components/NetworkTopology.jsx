import { useEffect, useRef } from 'react';
import { Globe } from 'lucide-react';

/**
 * NetworkTopology — Animated network graph with flying packets.
 *
 * Renders a set of fixed "server" nodes connected by lines.
 * When logs arrive, animated packet dots fly between nodes.
 * Threats fly in RED, safe packets fly in GREEN.
 */

const NODES = [
  { id: 'fw',    label: 'FIREWALL',   x: 0.50, y: 0.12 },
  { id: 'ids',   label: 'SENTINEL',   x: 0.50, y: 0.50 },
  { id: 'web',   label: 'WEB-SRV',    x: 0.15, y: 0.30 },
  { id: 'db',    label: 'DATABASE',    x: 0.85, y: 0.30 },
  { id: 'ext1',  label: 'EXTERNAL',   x: 0.10, y: 0.85 },
  { id: 'ext2',  label: 'ATTACKER',   x: 0.90, y: 0.85 },
  { id: 'lan',   label: 'LAN',        x: 0.35, y: 0.75 },
  { id: 'cloud', label: 'CLOUD',      x: 0.65, y: 0.75 },
];

const EDGES = [
  ['ext1', 'fw'], ['ext2', 'fw'],
  ['fw', 'ids'],
  ['ids', 'web'], ['ids', 'db'],
  ['ids', 'lan'], ['ids', 'cloud'],
  ['lan', 'ext1'], ['cloud', 'ext2'],
];

// Route paths for animated packets
const ROUTES = {
  safe: [
    ['ext1', 'fw', 'ids', 'web'],
    ['ext1', 'fw', 'ids', 'lan'],
    ['cloud', 'ids', 'db'],
    ['lan', 'ids', 'fw'],
  ],
  threat: [
    ['ext2', 'fw', 'ids'],
    ['ext2', 'fw', 'ids', 'db'],
    ['ext1', 'fw', 'ids', 'web'],
  ],
};

export default function NetworkTopology({ lastLog }) {
  const canvasRef = useRef(null);
  const packetsRef = useRef([]);
  const nodesRef = useRef([]);
  const animRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    let w, h;

    function resize() {
      const rect = canvas.parentElement.getBoundingClientRect();
      w = canvas.width = rect.width;
      h = canvas.height = rect.height;
      // Recalc node positions
      nodesRef.current = NODES.map(n => ({
        ...n,
        px: n.x * w,
        py: n.y * h,
        pulse: 0,
      }));
    }

    function draw(time) {
      ctx.clearRect(0, 0, w, h);
      const nodes = nodesRef.current;
      const nodeMap = {};
      nodes.forEach(n => { nodeMap[n.id] = n; });

      // ── Draw edges ──
      EDGES.forEach(([a, b]) => {
        const na = nodeMap[a];
        const nb = nodeMap[b];
        if (!na || !nb) return;

        ctx.beginPath();
        ctx.moveTo(na.px, na.py);
        ctx.lineTo(nb.px, nb.py);
        ctx.strokeStyle = 'rgba(0, 212, 255, 0.08)';
        ctx.lineWidth = 1;
        ctx.stroke();

        // Animated dash flow
        ctx.setLineDash([4, 8]);
        ctx.lineDashOffset = -time * 0.02;
        ctx.beginPath();
        ctx.moveTo(na.px, na.py);
        ctx.lineTo(nb.px, nb.py);
        ctx.strokeStyle = 'rgba(0, 212, 255, 0.04)';
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.setLineDash([]);
      });

      // ── Draw nodes ──
      nodes.forEach(n => {
        // Decay pulse
        n.pulse *= 0.96;

        // Outer ring glow
        const glowR = 18 + n.pulse * 15;
        const glowAlpha = 0.06 + n.pulse * 0.15;
        ctx.beginPath();
        ctx.arc(n.px, n.py, glowR, 0, Math.PI * 2);
        const isCenter = n.id === 'ids';
        const glowColor = isCenter
          ? `rgba(0, 255, 136, ${glowAlpha})`
          : `rgba(0, 212, 255, ${glowAlpha})`;
        ctx.fillStyle = glowColor;
        ctx.fill();

        // Core dot
        const coreR = 5 + n.pulse * 3;
        ctx.beginPath();
        ctx.arc(n.px, n.py, coreR, 0, Math.PI * 2);
        ctx.fillStyle = isCenter ? '#00ff88' : '#00d4ff';
        ctx.fill();

        // Pulsing ring
        const ringR = 12 + Math.sin(time * 0.003 + n.x * 10) * 3;
        ctx.beginPath();
        ctx.arc(n.px, n.py, ringR, 0, Math.PI * 2);
        ctx.strokeStyle = isCenter
          ? 'rgba(0, 255, 136, 0.2)'
          : 'rgba(0, 212, 255, 0.15)';
        ctx.lineWidth = 1;
        ctx.stroke();

        // Label
        ctx.font = '9px "JetBrains Mono", monospace';
        ctx.fillStyle = 'rgba(255, 255, 255, 0.35)';
        ctx.textAlign = 'center';
        ctx.fillText(n.label, n.px, n.py + 24);
      });

      // ── Draw & update packets ──
      const packets = packetsRef.current;
      for (let i = packets.length - 1; i >= 0; i--) {
        const pkt = packets[i];
        pkt.progress += pkt.speed;

        if (pkt.progress >= pkt.route.length - 1) {
          // Arrived — pulse target node
          const targetId = pkt.route[pkt.route.length - 1];
          const targetNode = nodeMap[targetId];
          if (targetNode) targetNode.pulse = 1;
          packets.splice(i, 1);
          continue;
        }

        // Interpolate between waypoints
        const segIndex = Math.floor(pkt.progress);
        const segFrac = pkt.progress - segIndex;
        const fromId = pkt.route[segIndex];
        const toId = pkt.route[segIndex + 1];
        const from = nodeMap[fromId];
        const to = nodeMap[toId];
        if (!from || !to) { packets.splice(i, 1); continue; }

        const px = from.px + (to.px - from.px) * segFrac;
        const py = from.py + (to.py - from.py) * segFrac;

        // Trail
        const trailLen = 5;
        for (let t = 1; t <= trailLen; t++) {
          const tp = pkt.progress - t * 0.02;
          if (tp < 0) break;
          const ts = Math.floor(tp);
          const tf = tp - ts;
          const tfrom = nodeMap[pkt.route[ts]];
          const tto = nodeMap[pkt.route[Math.min(ts + 1, pkt.route.length - 1)]];
          if (!tfrom || !tto) break;
          const tx = tfrom.px + (tto.px - tfrom.px) * tf;
          const ty = tfrom.py + (tto.py - tfrom.py) * tf;
          const ta = (1 - t / trailLen) * 0.4;

          ctx.beginPath();
          ctx.arc(tx, ty, 2, 0, Math.PI * 2);
          ctx.fillStyle = pkt.isThreat
            ? `rgba(255, 45, 85, ${ta})`
            : `rgba(0, 255, 136, ${ta})`;
          ctx.fill();
        }

        // Main packet dot
        const dotR = pkt.isThreat ? 4 : 3;
        ctx.beginPath();
        ctx.arc(px, py, dotR, 0, Math.PI * 2);
        ctx.fillStyle = pkt.isThreat ? '#ff2d55' : '#00ff88';
        ctx.fill();

        // Glow
        ctx.beginPath();
        ctx.arc(px, py, dotR * 3, 0, Math.PI * 2);
        ctx.fillStyle = pkt.isThreat
          ? 'rgba(255, 45, 85, 0.15)'
          : 'rgba(0, 255, 136, 0.1)';
        ctx.fill();
      }

      animRef.current = requestAnimationFrame(draw);
    }

    resize();
    animRef.current = requestAnimationFrame(draw);
    window.addEventListener('resize', resize);

    return () => {
      cancelAnimationFrame(animRef.current);
      window.removeEventListener('resize', resize);
    };
  }, []);

  // Spawn a new packet whenever a new log arrives
  useEffect(() => {
    if (!lastLog) return;
    const isThreat = lastLog.analysis?.is_threat;
    const routes = isThreat ? ROUTES.threat : ROUTES.safe;
    const route = routes[Math.floor(Math.random() * routes.length)];

    packetsRef.current.push({
      route,
      progress: 0,
      speed: 0.012 + Math.random() * 0.008,
      isThreat,
    });
  }, [lastLog]);

  return (
    <div className="glass-card p-5 relative overflow-hidden">
      <div className="flex items-center gap-2 mb-2">
        <Globe size={18} className="text-cyber-blue" />
        <h2 className="text-sm font-semibold text-white/70 tracking-wide uppercase">
          Network Topology
        </h2>
        <div className="ml-auto flex items-center gap-3 text-[10px]">
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-neon-green inline-block" />
            <span className="text-white/30">Safe Packet</span>
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-crimson inline-block" />
            <span className="text-white/30">Threat Packet</span>
          </span>
        </div>
      </div>
      <div className="relative" style={{ height: '280px' }}>
        <canvas ref={canvasRef} className="absolute inset-0 w-full h-full" />
      </div>
    </div>
  );
}
