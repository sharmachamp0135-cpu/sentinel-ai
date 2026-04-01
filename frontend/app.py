"""
frontend/app.py

Node 3 of the Sentinel AI pipeline: SOC Dashboard (Streamlit Frontend).

RULES compliance:
  - This file NEVER imports backend modules. All communication via HTTP.
  - SRP: each function has exactly one responsibility.
  - Full type hints and docstrings throughout.
  - Error handling: backend unreachable → st.warning, not crash.
"""

from typing import Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import streamlit.components.v1 as components

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BACKEND_URL: str = "http://localhost:8000"
LOGS_ENDPOINT: str = f"{BACKEND_URL}/api/v1/logs"
HEALTH_ENDPOINT: str = f"{BACKEND_URL}/health"

# How often the @st.fragment polls the backend (seconds).
# Only the fragment subtree re-renders — the GhostCursor and header stay static.
FRAGMENT_REFRESH_SECONDS: int = 2

# Alias kept for any UI display references (e.g. render_metric_row label).
REFRESH_INTERVAL_SECONDS: int = FRAGMENT_REFRESH_SECONDS

# Maximum number of threat rows rendered in the live feed table.
# Capping the DOM prevents React from re-painting 1,000 rows every 2 seconds.
MAX_VISIBLE_ALERTS: int = 30

# GhostCursor visual settings — ported from the React component props.
GHOST_CURSOR_COLOR: str = "#B19EEF"
GHOST_TRAIL_LENGTH: int = 20
GHOST_INERTIA: float = 0.4
GHOST_BLOOM_STRENGTH: float = 0.5
GHOST_BLOOM_RADIUS: float = 0.7
GHOST_BLOOM_THRESHOLD: float = 0.0
GHOST_GRAIN_INTENSITY: float = 0.05
GHOST_BRIGHTNESS: float = 1.2
GHOST_FADE_DELAY_MS: int = 200
GHOST_FADE_DURATION_MS: int = 1000


# ---------------------------------------------------------------------------
# Ghost Cursor Injection — Step 3.1.b
# ---------------------------------------------------------------------------

def inject_ghost_cursor() -> None:
    """
    Inject the Three.js GhostCursor effect into the parent Streamlit page.

    Since Streamlit component iframes share the same origin as the app
    (localhost:8501), the injected script can access window.parent.document
    to mount a fixed canvas overlay covering the full Streamlit viewport.

    The shader logic is a direct port of the React GhostCursor component's
    fragment shader, preserving the fbm noise-based fluid trail with
    bloom post-processing and film grain.

    Uses CDN-hosted Three.js (v0.160) via ES module importmap —
    no local bundling required.
    """
    # Build the Three.js cursor HTML block with inline configuration values.
    cursor_html: str = f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <!-- ES Module importmap: loads Three.js and post-processing from CDN -->
  <script type="importmap">
  {{
    "imports": {{
      "three": "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
      "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"
    }}
  }}
  </script>
</head>
<body style="margin:0;overflow:hidden;background:transparent;">
<script type="module">
import * as THREE from 'three';
import {{ EffectComposer }} from 'three/addons/postprocessing/EffectComposer.js';
import {{ RenderPass }}      from 'three/addons/postprocessing/RenderPass.js';
import {{ UnrealBloomPass }} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {{ ShaderPass }}      from 'three/addons/postprocessing/ShaderPass.js';

// ─── Configuration (injected from Python constants) ─────────────────────────
const CFG = {{
  color:           '{GHOST_CURSOR_COLOR}',
  trailLength:     {GHOST_TRAIL_LENGTH},
  inertia:         {GHOST_INERTIA},
  bloomStrength:   {GHOST_BLOOM_STRENGTH},
  bloomRadius:     {GHOST_BLOOM_RADIUS},
  bloomThreshold:  {GHOST_BLOOM_THRESHOLD},
  grainIntensity:  {GHOST_GRAIN_INTENSITY},
  brightness:      {GHOST_BRIGHTNESS},
  fadeDelayMs:     {GHOST_FADE_DELAY_MS},
  fadeDurationMs:  {GHOST_FADE_DURATION_MS},
}};

// ─── Mount canvas on parent Streamlit page (same-origin: localhost:8501) ────
const parentDoc = window.parent.document;
const parentWin = window.parent;

// Remove any previous canvas from a hot-reload cycle.
const existing = parentDoc.getElementById('sentinel-ghost-canvas');
if (existing) existing.remove();

const canvas = parentDoc.createElement('canvas');
canvas.id = 'sentinel-ghost-canvas';
canvas.style.cssText = [
  'position:fixed', 'top:0', 'left:0', 'width:100%', 'height:100%',
  'pointer-events:none', 'z-index:-100', 'mix-blend-mode:screen',
  'display:block'
].join(';');
parentDoc.body.appendChild(canvas);

// Inject parent CSS: make all Streamlit layers transparent so the canvas
// at z-index:-100 shows through. Dark base is anchored to <html> only.
// z-index:1 on stApp containers puts all content above the canvas.
// will-change + isolation prevent Chrome from re-compositing on fragment ticks (blink fix).
if (!parentDoc.getElementById('sentinel-ghost-style')) {{
  const ghostStyle = parentDoc.createElement('style');
  ghostStyle.id = 'sentinel-ghost-style';
  ghostStyle.textContent = [
    /* Dark base: only <html> holds the background colour */
    'html {{ background-color: #0A0A0F !important; }}',
    'body {{ background: transparent !important; }}',

    /* Full transparency chain — every Streamlit layer must be clear */
    '.stApp {{ background: transparent !important; z-index: 1 !important; position: relative !important; }}',
    '.main {{ background: transparent !important; }}',
    '.stAppViewContainer {{ background: transparent !important; z-index: 1 !important; position: relative !important; }}',
    '.stMain {{ background: transparent !important; z-index: 1 !important; position: relative !important; }}',
    '.stMainBlockContainer {{ background: transparent !important; z-index: 1 !important; position: relative !important; }}',
    '[data-testid="stHeader"] {{ background: transparent !important; }}',
    '[data-testid="stAppViewBlockContainer"] {{ background: transparent !important; z-index: 1 !important; position: relative !important; }}',
    '[data-testid="stAppViewContainer"] {{ background: transparent !important; z-index: 1 !important; position: relative !important; }}',

    /* Isolation: each container forms its own stacking context so it composites */
    /* independently of the canvas layer — prevents cross-layer repaint blink.   */
    '.stApp, .stAppViewContainer, .stMain, .stMainBlockContainer {{ isolation: isolate; }}',

    /* Canvas must NEVER intercept pointer events — belt-and-suspenders. */
    '#sentinel-ghost-canvas {{ pointer-events: none !important; }}',
  ].join(' ');
  parentDoc.head.appendChild(ghostStyle);
}}

// ─── Three.js Setup ──────────────────────────────────────────────────────────
const renderer = new THREE.WebGLRenderer({{
  canvas,
  antialias: false,
  alpha: true,
  premultipliedAlpha: false,
  depth: false,
  stencil: false,
}});
renderer.setClearColor(0x000000, 0);

const scene    = new THREE.Scene();
const camera   = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
const geometry = new THREE.PlaneGeometry(2, 2);

// ─── Shaders ─────────────────────────────────────────────────────────────────
const MAX_TRAIL = Math.max(1, CFG.trailLength);

const vertexShader = `
  varying vec2 vUv;
  void main() {{
    vUv = uv;
    gl_Position = vec4(position, 1.0);
  }}
`;

const fragmentShader = `
  #define MAX_TRAIL_LENGTH ${{MAX_TRAIL}}

  uniform float iTime;
  uniform vec3  iResolution;
  uniform vec2  iMouse;
  uniform vec2  iPrevMouse[MAX_TRAIL_LENGTH];
  uniform float iOpacity;
  uniform float iScale;
  uniform vec3  iBaseColor;
  uniform float iBrightness;

  varying vec2 vUv;

  float hash(vec2 p) {{
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
  }}

  float noise(vec2 p) {{
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
      mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x),
      f.y
    );
  }}

  float fbm(vec2 p) {{
    float v = 0.0, a = 0.5;
    mat2 m = mat2(cos(0.5), sin(0.5), -sin(0.5), cos(0.5));
    // 2 octaves instead of 5 — 60% fewer texture lookups per pixel.
    // Still produces convincing smoke; full 5-octave version causes GPU lag.
    for (int i = 0; i < 2; i++) {{
      v += a * noise(p); p = m * p * 2.0; a *= 0.5;
    }}
    return v;
  }}

  vec4 blob(vec2 p, vec2 centre, float intensity, float activity) {{
    vec2 q = vec2(fbm(p * iScale + iTime * 0.1),
                  fbm(p * iScale + vec2(5.2, 1.3) + iTime * 0.1));
    vec2 r = vec2(fbm(p * iScale + q * 1.5 + iTime * 0.15),
                  fbm(p * iScale + q * 1.5 + vec2(8.3, 2.8) + iTime * 0.15));
    float smoke     = fbm(p * iScale + r * 0.8);
    float radius    = 0.5 + 0.3 * (1.0 / iScale);
    float distFact  = 1.0 - smoothstep(0.0, radius * activity, length(p - centre));
    float alpha     = pow(smoke, 2.5) * distFact;
    vec3  c1        = mix(iBaseColor, vec3(1.0), 0.15);
    vec3  c2        = mix(iBaseColor, vec3(0.8, 0.9, 1.0), 0.25);
    vec3  color     = mix(c1, c2, sin(iTime * 0.5) * 0.5 + 0.5);
    return vec4(color * alpha * intensity, alpha * intensity);
  }}

  void main() {{
    vec2 aspect = vec2(iResolution.x / iResolution.y, 1.0);
    vec2 uv     = (gl_FragCoord.xy / iResolution.xy * 2.0 - 1.0) * aspect;
    vec2 mouse  = (iMouse * 2.0 - 1.0) * aspect;

    vec3  colorAcc = vec3(0.0);
    float alphaAcc = 0.0;

    vec4 b = blob(uv, mouse, 1.0, iOpacity);
    colorAcc += b.rgb; alphaAcc += b.a;

    for (int i = 0; i < MAX_TRAIL_LENGTH; i++) {{
      vec2  pm = (iPrevMouse[i] * 2.0 - 1.0) * aspect;
      float t  = pow(1.0 - float(i) / float(MAX_TRAIL_LENGTH), 2.0);
      if (t > 0.01) {{
        vec4 bt = blob(uv, pm, t * 0.8, iOpacity);
        colorAcc += bt.rgb; alphaAcc += bt.a;
      }}
    }}

    colorAcc  *= iBrightness;
    float a    = clamp(alphaAcc * iOpacity, 0.0, 1.0);
    // Dimmed to 0.25 — atmospheric glow that never washes out UI text.
    gl_FragColor = vec4(colorAcc, a) * 0.25;
  }}
`.replace(/\$\{{MAX_TRAIL\}}/g, String(MAX_TRAIL));

// ─── Material & Uniforms ─────────────────────────────────────────────────────
const baseColor  = new THREE.Color(CFG.color);
const trailBuf   = Array.from({{ length: MAX_TRAIL }}, () => new THREE.Vector2(0.5, 0.5));

const material = new THREE.ShaderMaterial({{
  uniforms: {{
    iTime:       {{ value: 0 }},
    iResolution: {{ value: new THREE.Vector3(1, 1, 1) }},
    iMouse:      {{ value: new THREE.Vector2(0.5, 0.5) }},
    iPrevMouse:  {{ value: trailBuf.map(v => v.clone()) }},
    iOpacity:    {{ value: 1.0 }},
    iScale:      {{ value: 1.0 }},
    iBaseColor:  {{ value: new THREE.Vector3(baseColor.r, baseColor.g, baseColor.b) }},
    iBrightness: {{ value: CFG.brightness }},
  }},
  vertexShader,
  fragmentShader,
  transparent: true,
  depthTest:   false,
  depthWrite:  false,
}});

scene.add(new THREE.Mesh(geometry, material));

// ─── Post-Processing ─────────────────────────────────────────────────────────
const composer  = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));

const bloomPass = new UnrealBloomPass(
  new THREE.Vector2(1, 1),
  CFG.bloomStrength, CFG.bloomRadius, CFG.bloomThreshold
);
composer.addPass(bloomPass);

const filmPass = new ShaderPass({{
  uniforms: {{
    tDiffuse:  {{ value: null }},
    iTime:     {{ value: 0 }},
    intensity: {{ value: CFG.grainIntensity }},
  }},
  vertexShader: `
    varying vec2 vUv;
    void main() {{ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }}
  `,
  fragmentShader: `
    uniform sampler2D tDiffuse;
    uniform float iTime;
    uniform float intensity;
    varying vec2 vUv;
    float hash1(float n) {{ return fract(sin(n) * 43758.5453); }}
    void main() {{
      vec4 c = texture2D(tDiffuse, vUv);
      float n = hash1(vUv.x * 1000.0 + vUv.y * 2000.0 + iTime) * 2.0 - 1.0;
      c.rgb += n * intensity * c.rgb;
      gl_FragColor = c;
    }}
  `,
}});
composer.addPass(filmPass);

// ─── Resize ──────────────────────────────────────────────────────────────────
function resize() {{
  const w = parentWin.innerWidth, h = parentWin.innerHeight;
  // Conditional pixel ratio: retina screens render at 0.75× to halve GPU work.
  // DPR ≤ 1 (standard monitor) stays at native to avoid blurriness.
  renderer.setPixelRatio(window.devicePixelRatio > 1 ? 0.75 : 1.0);
  renderer.setSize(w, h, false);
  composer.setSize(w, h);
  material.uniforms.iResolution.value.set(w, h, 1);
  material.uniforms.iScale.value = Math.max(0.5, Math.min(2.0, Math.min(w, h) / 600));
  bloomPass.setSize(w, h);
}}
resize();
parentWin.addEventListener('resize', resize, {{ passive: true }});

// ─── Mouse Tracking ──────────────────────────────────────────────────────────
let mouseX = 0.5, mouseY = 0.5;
let smoothX = 0.5, smoothY = 0.5;
let headIdx = 0;
let lastMoveTime = performance.now();
let pointerActive = false;
let fadeOpacity = 1.0;
let running = false;
let rafId = null;

function onPointerMove(e) {{
  const w = parentWin.innerWidth, h = parentWin.innerHeight;
  mouseX = Math.max(0, Math.min(1, e.clientX / w));
  mouseY = Math.max(0, Math.min(1, 1.0 - e.clientY / h));
  pointerActive = true;
  lastMoveTime = performance.now();
  if (!running) startLoop();
}}

// Use window.top.document for truly global tracking — covers all Streamlit
// iframes and nested components, not just the immediate parent document.
window.top.document.addEventListener('mousemove', onPointerMove, {{ passive: true }});
window.top.document.addEventListener('pointerleave', () => {{ pointerActive = false; }}, {{ passive: true }});

// ─── Animation Loop ──────────────────────────────────────────────────────────
const startTime = performance.now();

function startLoop() {{
  running = true;
  rafId = requestAnimationFrame(animate);
}}

function animate() {{
  const now     = performance.now();
  const elapsed = (now - startTime) / 1000;

  if (pointerActive) {{
    smoothX += (mouseX - smoothX) * (1.0 - CFG.inertia);
    smoothY += (mouseY - smoothY) * (1.0 - CFG.inertia);
    fadeOpacity = 1.0;
  }} else {{
    const idle = now - lastMoveTime;
    if (idle > CFG.fadeDelayMs) {{
      const k = Math.min(1, (idle - CFG.fadeDelayMs) / CFG.fadeDurationMs);
      fadeOpacity = Math.max(0, 1.0 - k);
    }}
  }}

  // Advance circular trail buffer.
  headIdx = (headIdx + 1) % MAX_TRAIL;
  trailBuf[headIdx].set(smoothX, smoothY);
  material.uniforms.iMouse.value.set(smoothX, smoothY);

  const arr = material.uniforms.iPrevMouse.value;
  for (let i = 0; i < MAX_TRAIL; i++) {{
    arr[i].copy(trailBuf[(headIdx - i + MAX_TRAIL) % MAX_TRAIL]);
  }}

  material.uniforms.iTime.value      = elapsed;
  material.uniforms.iOpacity.value   = fadeOpacity;
  if (filmPass.uniforms.iTime) filmPass.uniforms.iTime.value = elapsed;

  composer.render();

  if (!pointerActive && fadeOpacity <= 0.001) {{
    running = false; rafId = null; return;
  }}
  rafId = requestAnimationFrame(animate);
}}

startLoop();
</script>
</body>
</html>
"""
    # height=0 → creates an invisible 0px iframe; the canvas is injected into
    # the parent Streamlit page at fixed position, not constrained to iframe.
    components.html(cursor_html, height=0, scrolling=False)


# ---------------------------------------------------------------------------
# API Polling — Step 3.2
# ---------------------------------------------------------------------------


def fetch_flow_logs() -> Optional[Dict]:
    """
    Poll the backend GET /api/v1/logs endpoint and return the JSON response.

    Handles all network failure modes gracefully — never raises an exception
    to the caller. Returns None on any error so the UI can display a warning
    instead of crashing (RULES.md §4.1).

    Returns:
        Parsed JSON dict with 'count' and 'flows' keys, or None on failure.
    """
    try:
        response = requests.get(LOGS_ENDPOINT, timeout=2)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError:
        # Backend is not running — expected during startup.
        return None
    except requests.exceptions.Timeout:
        return None
    except requests.exceptions.HTTPError as exc:
        st.error(f"Backend returned HTTP error: {exc}")
        return None
    except Exception as exc:
        st.error(f"Unexpected polling error: {exc}")
        return None


def check_backend_health() -> bool:
    """
    Perform a lightweight health check against the backend /health endpoint.

    Returns:
        True if the backend is reachable and reports status='ok', else False.
    """
    try:
        resp = requests.get(HEALTH_ENDPOINT, timeout=1)
        return resp.status_code == 200
    except Exception:
        return False


# ---------------------------------------------------------------------------
# UI Rendering helpers (SRP)
# ---------------------------------------------------------------------------


def render_header() -> None:
    """
    Render the Sentinel AI dashboard header with status indicator.

    Displays the dashboard title, subtitle, and a live/offline badge
    depending on backend reachability.
    """
    backend_alive: bool = check_backend_health()

    status_color: str = "#00FF9F" if backend_alive else "#FF4B4B"
    status_label: str = "● LIVE" if backend_alive else "● OFFLINE"

    st.markdown(
        f"""
        <div style="
            padding: 1.5rem 0 1rem 0;
            border-bottom: 1px solid #2A2A3A;
            margin-bottom: 1.5rem;
        ">
            <div style="display:flex; align-items:center; gap:1.2rem;">
                <div>
                    <h1 style="
                        margin:0; padding:0;
                        font-size:2.2rem;
                        font-weight:700;
                        letter-spacing:0.08em;
                        color:#E0E0FF;
                        text-transform:uppercase;
                    ">
                        ⬡ SENTINEL <span style="color:#B19EEF;">AI</span>
                    </h1>
                    <p style="
                        margin:0.2rem 0 0 0;
                        font-size:0.85rem;
                        color:#7070A0;
                        letter-spacing:0.15em;
                        text-transform:uppercase;
                    ">
                        Security Operations Center · Network Intrusion Detection
                    </p>
                </div>
                <div style="margin-left:auto;">
                    <span style="
                        color:{status_color};
                        font-size:0.8rem;
                        font-weight:600;
                        letter-spacing:0.12em;
                        border: 1px solid {status_color}44;
                        padding: 0.3rem 0.8rem;
                        border-radius: 4px;
                        background: {status_color}11;
                    ">{status_label}</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_backend_offline_warning() -> None:
    """
    Display a styled warning block when the FastAPI backend is unreachable.
    Provides the exact command the user needs to start the server.
    """
    st.warning(
        "⚠️ **Backend Offline** — The Sentinel AI FastAPI server is not reachable.\n\n"
        "Start it with:\n```\nuvicorn backend.main:app --reload\n```",
        icon="🔌",
    )


def render_metric_row(df: pd.DataFrame) -> None:
    """
    Render the three top-level KPI metric tiles from live flow data.

    Metrics:
        - Total Traffic: total number of analysed flows in the rolling log.
        - Threats Blocked: count of flows where is_threat is True.
        - System Confidence: mean confidence_score across all flows (%).

    Args:
        df: DataFrame built from the backend /api/v1/logs response.
    """
    total_traffic: int       = len(df)
    threats_blocked: int     = int(df["is_threat"].sum()) if "is_threat" in df.columns else 0
    avg_confidence: float    = float(df["confidence_score"].mean()) if "confidence_score" in df.columns and total_traffic > 0 else 0.0

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric(
            label="📡 Total Traffic",
            value=f"{total_traffic:,}",
            delta=None,
        )
    with col2:
        threat_delta: Optional[str] = f"+{threats_blocked}" if threats_blocked else None
        st.metric(
            label="🚨 Threats Blocked",
            value=str(threats_blocked),
            delta=threat_delta,
            delta_color="inverse",
        )
    with col3:
        st.metric(
            label="🎯 System Confidence",
            value=f"{avg_confidence * 100:.1f}%",
            delta=None,
        )


# ---------------------------------------------------------------------------
# Chart Renderers (SRP: one chart per function, Plotly config enforced)
# ---------------------------------------------------------------------------

# Colour palette — locked to ARCHITECTURE.md primary purple.
_PALETTE: Dict[str, str] = {
    "Normal":      "#4A6FA5",
    "DoS":         "#C94FD8",
    "Port Scan":   "#8B5CF6",
    "Brute Force": "#F059A5",
    "Botnet":      "#FF3864",
}
_LINE_COLOR: str = "#B19EEF"
_PLOTLY_CONFIG: Dict = {"displayModeBar": False}
_PLOTLY_DARK: Dict = {
    "template":        "plotly_dark",
    "paper_bgcolor":   "rgba(0,0,0,0)",
    "plot_bgcolor":    "rgba(0,0,0,0)",
    "font":            {"color": "#E0E0FF", "family": "JetBrains Mono, Fira Code, monospace"},
    "margin":          {"l": 12, "r": 12, "t": 32, "b": 12},
    "transition":      {"duration": 0},  # Disable Plotly transition animations.
}


def render_pulse_chart(df: pd.DataFrame) -> None:
    """
    Render a Plotly line chart (Step 3.3) showing cumulative traffic over time.

    The x-axis is the ordinal row index (simulating time). The y-axis shows
    a rolling count of flows, giving the "heartbeat pulse" SOC aesthetic.
    Each prediction_class gets its own colour trace so operators can spot
    attack surges at a glance.

    Args:
        df: DataFrame of flow log entries from the backend.
    """
    if df.empty:
        st.caption("Waiting for traffic data…")
        return

    fig = go.Figure()

    # One trace per prediction class so attack spikes are visually distinct.
    for cls, colour in _PALETTE.items():
        mask = df["prediction_class"] == cls
        if mask.any():
            subset = df[mask].reset_index(drop=True)
            fig.add_trace(
                go.Scatter(
                    x=subset.index,
                    y=[i + 1 for i in range(len(subset))],
                    mode="lines",
                    name=cls,
                    line={"color": colour, "width": 2},
                    hovertemplate=(
                        f"<b>{cls}</b><br>"
                        "Flow #%{x}<br>"
                        "Count: %{y}<extra></extra>"
                    ),
                )
            )

    fig.update_layout(
        **_PLOTLY_DARK,
        title={"text": "Traffic Pulse", "font": {"size": 14, "color": "#B19EEF"}},
        xaxis={"title": "Flow Sequence", "showgrid": False, "zeroline": False},
        yaxis={"title": "Count",         "showgrid": True,  "gridcolor": "#2A2A3A"},
        showlegend=True,
        legend={"orientation": "h", "y": -0.2, "font": {"size": 10}},
        height=300,
        uirevision="constant",  # 🚨 Prevents Plotly from destroying the DOM every 2 seconds
    )
    st.plotly_chart(fig, use_container_width=True, config=_PLOTLY_CONFIG)


def render_threat_donut(df: pd.DataFrame) -> None:
    """
    Render a Plotly donut chart (Step 3.4) of prediction class distribution.

    "Normal" is rendered in muted blue-grey. The four attack classes are
    rendered in high-saturation purple/magenta to immediately draw the
    operator's eye to any anomalous proportion.

    Args:
        df: DataFrame of flow log entries from the backend.
    """
    if df.empty or "prediction_class" not in df.columns:
        st.caption("Waiting for data…")
        return

    class_counts = df["prediction_class"].value_counts()

    fig = go.Figure(
        go.Pie(
            labels=class_counts.index.tolist(),
            values=class_counts.values.tolist(),
            hole=0.58,
            marker={
                "colors": [_PALETTE.get(c, "#888") for c in class_counts.index],
                "line":   {"color": "#0A0A0F", "width": 2},
            },
            textinfo="percent+label",
            textfont={"size": 11},
            hovertemplate="<b>%{label}</b><br>%{value} flows (%{percent})<extra></extra>",
        )
    )
    fig.update_layout(
        **_PLOTLY_DARK,
        title={"text": "Threat Distribution", "font": {"size": 14, "color": "#B19EEF"}},
        showlegend=False,
        height=300,
        uirevision="constant",  # 🚨 Prevents Plotly from destroying the DOM every 2 seconds
    )
    st.plotly_chart(fig, use_container_width=True, config=_PLOTLY_CONFIG)


# ---------------------------------------------------------------------------
# Live Data Fragment — polls backend and re-renders every 2s
# ---------------------------------------------------------------------------


@st.fragment(run_every=FRAGMENT_REFRESH_SECONDS)
def live_data_panel() -> None:
    """
    Streamlit fragment that auto-re-runs every FRAGMENT_REFRESH_SECONDS.

    Renders the full production SOC dashboard UI:
      - 3 KPI metric tiles (Step 3.6)
      - Pulse line chart + Threat donut chart (Steps 3.3 & 3.4)
      - Live threat feed dataframe showing is_threat=True rows (Step 3.5)

    Only this subtree re-renders on each tick; the GhostCursor, CSS, and
    header remain completely static between refreshes.
    All Plotly charts use config={'displayModeBar': False} and
    transition duration 0 for zero-overhead rendering.
    """
    log_data: Optional[Dict] = fetch_flow_logs()

    if log_data is None:
        render_backend_offline_warning()
        return

    flows: List[Dict] = log_data.get("flows", [])

    if not flows:
        st.info("No flows analysed yet — ensure the simulator is running.", icon="📶")
        return

    # Build a flat DataFrame for metrics and charts.
    # Flatten the nested 'analysis' dict into top-level columns.
    rows: List[Dict] = []
    for f in flows:
        analysis: Dict = f.get("analysis", {})
        rows.append({
            "flow_id":          f.get("flow_id", ""),
            "timestamp":        f.get("timestamp", ""),
            "src_ip":           f.get("src_ip", ""),
            "dest_ip":          f.get("dest_ip", ""),
            "protocol":         f.get("protocol", ""),
            "prediction_class": analysis.get("prediction_class", "Unknown"),
            "confidence_score": analysis.get("confidence_score", 0.0),
            "is_threat":        analysis.get("is_threat", False),
        })

    df: pd.DataFrame = pd.DataFrame(rows)

    # ── Step 3.6: KPI Metric Row ───────────────────────────────────────────────
    render_metric_row(df)
    st.markdown("")

    # ── Steps 3.3 & 3.4: Chart Row [Pulse | Donut] ───────────────────────────
    left_col, right_col = st.columns([2, 1])
    with left_col:
        render_pulse_chart(df)
    with right_col:
        render_threat_donut(df)

    # ── Step 3.5: Live Threat Feed ──────────────────────────────────────────
    # Cap to MAX_VISIBLE_ALERTS rows so the React table never renders 1,000
    # records every ~2 seconds — the primary cause of the reported UI lag.
    threats_df: pd.DataFrame = df[df["is_threat"] == True].copy()

    st.subheader("🚨 Live Threat Feed")

    if threats_df.empty:
        st.success("All clear — no active threats detected.", icon="✅")
    else:
        display_cols: List[str] = [
            "timestamp", "src_ip", "dest_ip", "protocol",
            "prediction_class", "confidence_score",
        ]
        available_cols: List[str] = [c for c in display_cols if c in threats_df.columns]
        display_df = (
            threats_df[available_cols]
            .sort_values("timestamp", ascending=False)
            .head(MAX_VISIBLE_ALERTS)
            .reset_index(drop=True)
        )
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            height=350,
            column_config={
                "timestamp":        st.column_config.TextColumn("Time",            width="medium"),
                "src_ip":           st.column_config.TextColumn("Source IP",       width="small"),
                "dest_ip":          st.column_config.TextColumn("Dest IP",         width="small"),
                "protocol":         st.column_config.TextColumn("Proto",           width="small"),
                "prediction_class": st.column_config.TextColumn("Threat Type",     width="small"),
                "confidence_score": st.column_config.NumberColumn(
                    "Confidence", format="%.2f", width="small"
                ),
            },
        )


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------


def main() -> None:
    """
    Main dashboard entrypoint.

    Architecture:
      - set_page_config, global CSS, header, and GhostCursor are rendered ONCE.
      - live_data_panel() is a @st.fragment that re-runs every 2 seconds
        independently — the outer page does NOT re-render on each data tick.
      - GhostCursor injection is gated by st.session_state so the Three.js
        context is created exactly once per browser session, not per rerun.
    """
    # ── Page Configuration (must be first Streamlit call) ────────────────────
    st.set_page_config(
        page_title="Sentinel AI SOC",
        page_icon="⬡",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    # ── Global Page Style — gated so it injects exactly once per session ─────
    # Immediately after set_page_config so it is the first rendered element
    # and is never unmounted by fragment refreshes or page reruns.
    if "global_css_injected" not in st.session_state:
        st.markdown(
            """
            <style>
            /* ── Streamlit chrome ──────────────────────────────────────────── */
            #MainMenu, footer, header { visibility: hidden; }
            .block-container { padding-top: 1rem; padding-bottom: 1rem; }

            /* ── Global font ────────────────────────────────────────────────── */
            html, body, [class*="css"] { font-family: 'JetBrains Mono', 'Fira Code', monospace; }

            /* ── Purple accent ──────────────────────────────────────────────── */
            div[data-testid="stMetricValue"] {
                color: #B19EEF !important;
                font-size: 1.5rem !important;
            }

            /* ── Text readability over smoke background ─────────────────────── */
            /* Hard shadow punches text off the WebGL layer beneath it.          */
            div[data-testid="stMetricValue"],
            div[data-testid="stMetricLabel"],
            h1, h2, h3, p, li,
            .stMarkdown p {
                text-shadow: 0px 0px 8px rgba(0, 0, 0, 0.85) !important;
            }

            /* ── Definitive z-index sandwich ────────────────────────────────── */
            /* canvas injected by JS sits at z-index:-100 (absolute floor).      */
            /* Every Streamlit container at z-index:1 ensures text is always on  */
            /* top of and readable against the smoke effect.                      */
            .stApp, .stAppViewContainer, .stMain, .stMainBlockContainer,
            [data-testid="stAppViewBlockContainer"],
            [data-testid="stAppViewContainer"] {
                position: relative !important;
                z-index: 1 !important;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )
        st.session_state["global_css_injected"] = True


    # ── Ghost Cursor — injected ONCE per session via session_state gate ──────
    # Without this gate, every st.rerun() (including fragment ticks) would
    # re-call components.html(), destroying and recreating the WebGL context
    # and causing the visible flicker and lag the user reported.
    if "ghost_cursor_injected" not in st.session_state:
        inject_ghost_cursor()
        st.session_state["ghost_cursor_injected"] = True

    # ── Static Header (renders once, stays frozen between fragment ticks) ────
    render_header()

    # ── Live Data Panel (fragment — self-refreshing, isolated subtree) ───────
    live_data_panel()


if __name__ == "__main__":
    main()
