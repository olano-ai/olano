// Scene library for the reels. Each scene is `SCENES.<name> = (el, scene, timeline) => update(t)`:
// it builds its DOM once into `el` and returns a function that draws the state at absolute time t.
// `scene.start`, `scene.end`, `scene.cues` (absolute times) and `scene.props` (the rest of the
// script's scene entry) are its inputs. Use window.R (reel.html) for easing and placement, and keep
// graphics inside x 70..930, y 250..1060: the caption band sits below and the platform buttons on the right.
(() => {
  const { el, at, pop, prog, eo, back, lerp, clamp, float, typed, rand } = R;
  const CX = 500;

  // ---- icons (24x24 line icons, drawn in currentColor) ----------------------------------------
  const I = (d, extra = '') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" ${extra}>${d}</svg>`;
  const ICONS = {
    trend: I('<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>'),
    headset: I('<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="13" width="4" height="6" rx="1.5"/><rect x="17" y="13" width="4" height="6" rx="1.5"/><path d="M19 19a3 3 0 0 1-3 3h-3"/>'),
    ledger: I('<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/>'),
    shield: I('<path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>'),
    mail: I('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>'),
    bookmark: I('<path d="M6 3h12v18l-6-4-6 4z"/>'),
    check: I('<path d="M5 12.5l4.5 4.5L19 7.5"/>', 'stroke-width="3"'),
    monitor: I('<rect x="2.5" y="4" width="19" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>'),
    phone: I('<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M11 18.5h2"/>'),
    plane: I('<path d="M21.5 3.5L2.5 11l7 2.5 2.5 7 9.5-17z"/><path d="M9.5 13.5l12-10"/>'),
    bubble: I('<path d="M4 20l1.4-4A8.5 8.5 0 1 1 8.5 19.2z"/><path d="M9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.5-2-1-1 .8a4 4 0 0 1-2.3-2.3l.8-1-1-2z" stroke-width="1.6"/>'),
    book: I('<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z"/><path d="M5 19.5A1.5 1.5 0 0 0 6.5 21H19"/>'),
    star: I('<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8-4.3-4.1 5.9-.9z"/>'),
    fork: I('<circle cx="6" cy="5" r="2"/><circle cx="18" cy="5" r="2"/><circle cx="12" cy="19" r="2"/><path d="M6 7v2a3 3 0 0 0 3 3h6a3 3 0 0 0 3-3V7M12 12v5"/>'),
    code: I('<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>'),
    scale: I('<path d="M12 3v18M5 21h14M4 8h16M7 8l-3 7h6zM17 8l-3 7h6z"/>'),
    sun: I('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    moon: I('<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>'),
    percent: I('<path d="M19 5L5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>'),
    link: I('<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3.2-3.2a4.5 4.5 0 0 0-6.4-6.4L12 5.6"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3.2 3.2a4.5 4.5 0 0 0 6.4 6.4l1.2-1.2"/>'),
    plug: I('<path d="M9 2v5M15 2v5"/><path d="M6 7h12v4a6 6 0 0 1-12 0z"/><path d="M12 17v5"/>'),
    tool: I('<path d="M14.5 5.5a4 4 0 0 0 4.9 4.9L21 12l-9 9-3-3 9-9-1.6-1.6a4 4 0 0 1-4.9-4.9l2.6 2.6 2-2z"/>'),
    barcode: I('<path d="M4 5v14M7 5v14M10 5v14M13.5 5v14M17 5v14M20 5v14"/>'),
    leaf: I('<path d="M5 19c0-8 5-14 15-14 0 10-6 15-14 15"/><path d="M5 19l8-8"/>'),
    cube: I('<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>'),
    card: I('<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10h19M6 15h4"/>'),
    repeat: I('<path d="M4 12a8 8 0 0 1 13.7-5.7L20 8.5"/><path d="M20 3.5v5h-5"/><path d="M20 12a8 8 0 0 1-13.7 5.7L4 15.5"/><path d="M4 20.5v-5h5"/>'),
    key: I('<circle cx="8" cy="15" r="4.5"/><path d="M11.2 11.8L20 3M16.5 6.5l2.5 2.5M14 9l2 2"/>'),
    lock: I('<rect x="4.5" y="10.5" width="15" height="10.5" rx="2.5"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/>'),
    user: I('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
    users: I('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><circle cx="17" cy="9" r="2.8"/><path d="M15.5 14.2A5.5 5.5 0 0 1 21.5 20"/>'),
    calendar: I('<rect x="3" y="4.5" width="18" height="16.5" rx="2.5"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>'),
    clock: I('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>'),
    heart: I('<path d="M12 20s-8-4.6-8-10.5A4.5 4.5 0 0 1 12 7a4.5 4.5 0 0 1 8 2.5C20 15.4 12 20 12 20z"/>'),
    bulb: I('<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>'),
    inbox: I('<path d="M3 13l3-8h12l3 8v6H3z"/><path d="M3 13h5l1.5 2.5h5L16 13h5"/>'),
    sliders: I('<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>'),
    chat: I('<path d="M4 5h16v11H9l-5 4z"/>'),
    x: I('<path d="M6 6l12 12M18 6L6 18"/>', 'stroke-width="3"'),
    org: I('<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/>'),
  };
  const icon = (name, size, parent, cls = '') => { const e = el('div', 'icon ' + cls, ICONS[name], parent); e.style.width = e.style.height = size + 'px'; return e; };

  // ---- the Olano mark ---------------------------------------------------------------------------
  // `neon`: the logo's own lines on a dark tile, drawn in with a glow (the mascot). Otherwise the
  // real icon, white tile and all.
  function mark(parent, size, neon = true) {
    const e = el('div', 'c mark', window.LOGO.replace(/<!--[\s\S]*?-->/, ''), parent);
    e.style.width = e.style.height = size + 'px';
    const svg = e.querySelector('svg');
    svg.style.width = svg.style.height = '100%'; svg.style.display = 'block';
    if (neon) {
      const rect = svg.querySelector('rect');
      rect.setAttribute('fill', '#121216'); rect.setAttribute('stroke', 'rgba(255,106,61,.55)'); rect.setAttribute('stroke-width', '14');
      e.style.filter = 'drop-shadow(0 0 22px rgba(255,106,61,.55)) drop-shadow(0 20px 40px rgba(0,0,0,.6))';
    } else {
      e.style.borderRadius = size * .2 + 'px'; e.style.overflow = 'hidden';
      e.style.boxShadow = '0 24px 80px -10px rgba(255,106,61,.6)';
    }
    const lines = [...svg.querySelectorAll('line')], dots = [...svg.querySelectorAll('circle')];
    lines.forEach((l) => { l.setAttribute('pathLength', '1'); l.style.strokeDasharray = '1'; });
    dots.forEach((d) => { d.style.transformBox = 'fill-box'; d.style.transformOrigin = 'center'; });
    e.draw = (p) => {                                   // 0..1: lines draw in, dots pop
      lines.forEach((l, i) => { l.style.strokeDashoffset = 1 - clamp(p * 1.6 - i / lines.length * .6); });
      dots.forEach((d, i) => { d.style.transform = `scale(${back(clamp(p * 1.5 - i / dots.length * .5), 3)})`; });
    };
    return e;
  }

  function tag(parent, text, x, y, cls = '') { const e = el('div', 'tag c ' + cls, text, parent); at(e, x, y); return e; }

  // An SVG layer for connectors, in stage pixels
  function svgLayer(parent) {
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    s.setAttribute('width', 1080); s.setAttribute('height', 1920); s.style.position = 'absolute'; s.style.left = s.style.top = 0; s.style.overflow = 'visible';
    parent.appendChild(s);
    s.add = (name, attrs) => { const n = document.createElementNS('http://www.w3.org/2000/svg', name); for (const k in attrs) n.setAttribute(k, attrs[k]); s.appendChild(n); return n; };
    return s;
  }

  // Pulsing radar rings around a point
  function rings(parent, x, y, r, n = 3) {
    const out = [];
    for (let i = 0; i < n; i++) { const e = el('div', 'c', null, parent); at(e, x, y, r * 2, r * 2); e.style.borderRadius = '50%'; e.style.border = '3px solid rgba(255,106,61,.7)'; out.push(e); }
    return (t, a = 1) => out.forEach((e, i) => {
      const q = ((t / 1.8 + i / n) % 1);
      e.style.opacity = (1 - q) * .6 * a; e.style.transform = `translate(-50%,-50%) scale(${.55 + q * .75})`;
    });
  }

  // Agent card: avatar with a role icon, name, role
  function agentCard(parent, a, x, y, w = 340) {
    const c = el('div', 'card c', null, parent); at(c, x, y, w, 150); c.style.borderRadius = '28px';
    const av = el('div', 'avatar', ICONS[a.icon], c); at(av, 22, 24, 102, 102);
    el('div', 'abs', a.name, c).style.cssText = 'left:144px;top:30px;font-size:44px;font-weight:800;letter-spacing:-.03em';
    const r = el('div', 'abs muted', `<span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:var(--accent);margin-right:10px;box-shadow:0 0 10px var(--accent);vertical-align:3px"></span>${a.role}`, c);
    r.style.cssText += ';left:144px;top:88px;font-size:30px;font-weight:600;white-space:nowrap';
    return c;
  }

  // ===============================================================================================
  SCENES.mascot = (root, s) => {
    const X = CX, Y = 640;
    const ring = rings(root, X, Y, 260);
    const glow = el('div', 'c', null, root); at(glow, X, Y, 700, 700);
    glow.style.background = 'radial-gradient(closest-side, rgba(255,106,61,.35), transparent)'; glow.style.borderRadius = '50%';
    const orbit = (s.props.orbit ?? ['trend', 'headset', 'ledger']).map((i) => { const a = el('div', 'avatar', ICONS[i], root); at(a, 0, 0, 96, 96); return a; });
    const m = mark(root, 330); at(m, X, Y);
    const tg = tag(root, s.props.tag ?? 'AI team', X + 190, Y - 205);
    const team = s.cues.team ?? s.start + 1, orbitT = s.cues.orbit ?? team;
    return (t) => {
      const lt = t - s.start;
      ring(t, clamp(lt / .4));
      glow.style.opacity = .7 + .3 * Math.sin(t * 3);
      pop(m, t, s.start + .05, { d: .55, from: .2, dy: float(t, 12, 2.4) });
      m.draw(prog(t, s.start + .1, .9));
      pop(tg, t, Math.max(s.start + .45, team - .15), { rot: -7, rot0: -25, from: .3 });
      orbit.forEach((a, i) => {
        const ang = (t * .55 + i / orbit.length) * Math.PI * 2, r = 300;
        a.style.left = X + Math.cos(ang) * r - 48 + 'px'; a.style.top = Y + Math.sin(ang) * r * .62 - 48 + 'px';
        const p = back(prog(t, orbitT + i * .1, .4), 2.2);
        a.style.opacity = clamp(p * 3); a.style.transform = `scale(${p})`;
        a.style.zIndex = Math.sin(ang) > 0 ? 2 : 0;
      });
      m.style.zIndex = 1;
    };
  };

  // A storefront inside a 24/7 ring: the clock face fills and the badge lands on "24/7"
  SCENES.business = (root, s) => {
    const X = CX, Y = 620, RR = 270;
    const svg = svgLayer(root);
    const ticks = [];
    for (let i = 0; i < 48; i++) {
      const a = i / 48 * Math.PI * 2 - Math.PI / 2, long = i % 4 === 0;
      ticks.push(svg.add('line', { x1: X + Math.cos(a) * (RR - (long ? 30 : 18)), y1: Y + Math.sin(a) * (RR - (long ? 30 : 18)), x2: X + Math.cos(a) * RR, y2: Y + Math.sin(a) * RR,
        stroke: '#3f3f46', 'stroke-width': long ? 6 : 4, 'stroke-linecap': 'round' }));
    }
    const ring = svg.add('circle', { cx: X, cy: Y, r: RR + 22, fill: 'none', stroke: 'rgba(255,106,61,.35)', 'stroke-width': 3 });
    const sweep = el('div', 'c', null, root); at(sweep, X, Y, RR * 2, RR * 2);
    sweep.style.borderRadius = '50%'; sweep.style.background = 'conic-gradient(from 0deg, rgba(255,106,61,.38), rgba(255,106,61,0) 70deg, transparent 360deg)';
    sweep.style.webkitMaskImage = 'radial-gradient(closest-side, transparent 60%, #000 61%)';
    const shop = el('div', 'c', `<svg viewBox="0 0 200 180" width="300" height="270" fill="none">
      <path d="M20 70h160v100H20z" fill="#17171c" stroke="#e4e4e7" stroke-width="5" stroke-linejoin="round"/>
      <path d="M12 30h176l-8 40H20z" fill="#e4e4e7"/>
      ${[0, 1, 2, 3, 4, 5, 6, 7].map((k) => `<path d="M${20 + k * 20} 70a10 10 0 0 0 20 0v-0" fill="${k % 2 ? '#e4e4e7' : '#ff6a3d'}"/><path d="M${18 + k * 22} 30l-${k < 4 ? 4 : -4} 40h22l${k < 4 ? -2 : 2}-40z" fill="${k % 2 ? '#ff6a3d' : '#e4e4e7'}" opacity="${k % 2 ? 1 : 0}"/>`).join('')}
      <rect x="36" y="92" width="62" height="48" rx="4" fill="#0c0c0f" stroke="#a1a1aa" stroke-width="4"/>
      <rect x="116" y="92" width="48" height="78" rx="4" fill="#0c0c0f" stroke="#a1a1aa" stroke-width="4"/>
      <rect x="44" y="104" width="46" height="22" rx="4" fill="#ff6a3d"/><text x="67" y="120" text-anchor="middle" font-family="Inter" font-weight="800" font-size="15" fill="#fff">OPEN</text>
    </svg>`, root);
    at(shop, X, Y + 6); shop.style.filter = 'drop-shadow(0 0 24px rgba(255,106,61,.35))';
    const sun = icon('sun', 70, root, 'c'), moon = icon('moon', 62, root, 'c');
    sun.style.color = '#ff6a3d'; moon.style.color = '#e4e4e7';
    const badge = el('div', 'tag c', '24/7', root); at(badge, X, Y + RR + 50);
    badge.style.fontSize = '76px'; badge.style.padding = '10px 40px 14px'; badge.style.borderRadius = '30px';
    const ring24 = s.cues.ring ?? s.start + 1.5;
    return (t) => {
      const lt = t - s.start;
      pop(shop, t, s.start + .05, { d: .5, from: .5, dy: float(t, 6, 2.2) });
      sweep.style.transform = `translate(-50%,-50%) rotate(${t * 220}deg)`;
      sweep.style.opacity = clamp(lt / .3);
      const fill = eo(prog(t, ring24 - .25, .7));
      ticks.forEach((k, i) => {
        const lit = i / 48 < fill;
        k.setAttribute('stroke', lit ? '#ff6a3d' : '#3f3f46');
        k.style.opacity = clamp(lt * 3 - i / 48);
        k.style.filter = lit ? 'drop-shadow(0 0 6px rgba(255,106,61,.9))' : '';
      });
      ring.setAttribute('stroke', `rgba(255,106,61,${.25 + .55 * fill * (0.75 + .25 * Math.sin(t * 8))})`);
      const ang = t * 1.4;
      sun.style.left = X + Math.cos(ang) * (RR + 70) + 'px'; sun.style.top = Y + Math.sin(ang) * (RR + 70) + 'px';
      moon.style.left = X + Math.cos(ang + Math.PI) * (RR + 70) + 'px'; moon.style.top = Y + Math.sin(ang + Math.PI) * (RR + 70) + 'px';
      sun.style.opacity = moon.style.opacity = clamp(lt / .4);
      pop(badge, t, ring24 - .05, { d: .5, from: .2, over: 2.6, rot: -3 });
      badge.style.boxShadow = `0 0 ${40 + 30 * Math.sin(t * 6)}px rgba(255,106,61,.75), 0 10px 30px rgba(0,0,0,.5)`;
    };
  };

  // The name: the real icon, light rays, the wordmark
  SCENES.brand = (root, s) => {
    const X = CX, Y = 600;
    const rays = el('div', 'c', null, root); at(rays, X, Y, 1300, 1300);
    rays.style.background = 'repeating-conic-gradient(from 0deg, rgba(255,106,61,.16) 0deg 6deg, transparent 6deg 18deg)';
    rays.style.webkitMaskImage = 'radial-gradient(closest-side, #000 20%, transparent 70%)'; rays.style.borderRadius = '50%';
    const ring = rings(root, X, Y, 200, 2);
    const m = mark(root, 280, false); at(m, X, Y);
    const name = el('div', 'c', 'olano<span style="color:var(--accent)">.ai</span>', root); at(name, X, Y + 285);
    name.style.cssText += ';font-size:120px;font-weight:800;letter-spacing:-.05em;white-space:nowrap;text-shadow:0 0 40px rgba(255,106,61,.35)';
    const tg = tag(root, 'MIT licensed', X + 230, Y - 180, 'ghost');
    const nameT = s.cues.name ?? s.start + .4;
    return (t) => {
      rays.style.transform = `translate(-50%,-50%) rotate(${t * 14}deg) scale(${lerp(.6, 1, eo(prog(t, s.start, .5)))})`;
      rays.style.opacity = clamp((t - s.start) / .3);
      ring(t);
      pop(m, t, s.start + .02, { d: .5, from: .3, dy: float(t, 8, 2.4) });
      pop(name, t, nameT - .08, { d: .45, from: .6, y: 40 });
      pop(tg, t, nameT + .25, { rot: 6, rot0: 20 });
    };
  };

  // The team: three empty seats around the hub, each filled as its job is said
  const SEATS = [{ x: 285, y: 400 }, { x: 715, y: 400 }, { x: 500, y: 920 }];
  const HUB = { x: CX, y: 650 };
  function teamLayout(root, agents) {
    const svg = svgLayer(root);
    const links = SEATS.map((p) => svg.add('line', { x1: HUB.x, y1: HUB.y, x2: p.x, y2: p.y, stroke: 'rgba(255,106,61,.75)', 'stroke-width': 4, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 }));
    const hubRing = el('div', 'c', null, root); at(hubRing, HUB.x, HUB.y, 210, 210);
    hubRing.style.borderRadius = '50%'; hubRing.style.border = '3px dashed rgba(255,106,61,.5)';
    const hub = mark(root, 150); at(hub, HUB.x, HUB.y); hub.draw(1);
    const cards = agents.map((a, i) => agentCard(root, a, SEATS[i].x, SEATS[i].y));
    return { svg, links, hub, hubRing, cards };
  }

  SCENES.agents = (root, s) => {
    const agents = s.props.agents;
    const slots = SEATS.map((p) => { const e = el('div', 'c', null, root); at(e, p.x, p.y, 340, 150); e.style.border = '3px dashed rgba(255,255,255,.18)'; e.style.borderRadius = '28px'; return e; });
    const dotLayer = el('div', 'abs', null, root);           // under the cards
    const L = teamLayout(root, agents);
    root.insertBefore(dotLayer, L.cards[0]);
    const dots = SEATS.map(() => { const d = el('div', 'c', null, root); at(d, 0, 0, 18, 18); d.style.borderRadius = '50%'; d.style.background = '#fff'; d.style.boxShadow = '0 0 14px 4px rgba(255,106,61,.9)'; dotLayer.appendChild(d); return d; });
    const times = ['sales', 'support', 'books'].map((k, i) => s.cues[k] ?? s.start + .6 + i * .5);
    return (t) => {
      const lt = t - s.start;
      pop(L.hub, t, s.start, { d: .45, from: .4, dy: float(t, 5, 2.3) });
      L.hubRing.style.transform = `translate(-50%,-50%) rotate(${t * 40}deg)`;
      L.hubRing.style.opacity = clamp(lt / .3);
      slots.forEach((e, i) => { e.style.opacity = clamp(lt / .25) * (t < times[i] ? .9 : 0); });
      L.cards.forEach((c, i) => {
        const p = pop(c, t, times[i] - .06, { d: .45, from: .3, y: 20, dy: float(t, 6, 2.6, i * .3) });
        c.style.setProperty('--g', p > 0 ? Math.max(.25, 1 - prog(t, times[i] + .2, .6)) : 0);
        L.links[i].setAttribute('stroke-dashoffset', 1 - eo(prog(t, times[i] - .1, .3)));
        const q = ((t - times[i]) / 1.1) % 1, dp = SEATS[i];
        dots[i].style.left = lerp(HUB.x, dp.x, q) + 'px'; dots[i].style.top = lerp(HUB.y, dp.y, q) + 'px';
        dots[i].style.opacity = t > times[i] + .2 ? Math.sin(q * Math.PI) : 0;
      });
    };
  };

  // Agents talk: a message travels from one card to another, and the answer comes back
  SCENES.handoff = (root, s, tl) => {
    const agents = tl.scenes.find((x) => x.scene === 'agents')?.props.agents ?? [];
    const L = teamLayout(root, agents);
    L.links.forEach((l) => l.setAttribute('stroke-dashoffset', 0));
    const idx = (n) => Math.max(0, agents.findIndex((a) => a.name === n));
    const A = SEATS[idx(s.props.from)], B = SEATS[idx(s.props.to)];
    const ai = idx(s.props.from), bi = idx(s.props.to);
    const direct = L.svg.add('line', { x1: A.x, y1: A.y, x2: B.x, y2: B.y, stroke: '#ff6a3d', 'stroke-width': 7, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 });
    direct.style.filter = 'drop-shadow(0 0 10px rgba(255,106,61,.9))';
    const bubble = (text) => { const e = el('div', 'card c', `<b style="font-weight:700">${text}</b>`, root); e.style.cssText += ';padding:22px 32px;font-size:36px;white-space:nowrap;border-radius:26px;z-index:3'; return e; };
    const msg = bubble(s.props.message), rep = bubble(s.props.reply);
    rep.style.background = 'var(--accent)'; rep.style.color = '#fff';
    const replyT = s.cues.reply ?? s.start + .9;
    return (t) => {
      const lt = t - s.start;
      L.hub.style.opacity = .35; L.hubRing.style.opacity = .35; L.hub.style.transform = `translate(-50%,-50%) translateY(${float(t, 5, 2.3)}px)`;
      L.hubRing.style.transform = `translate(-50%,-50%) rotate(${t * 40}deg)`;
      L.links.forEach((l) => { l.style.opacity = .3; });
      L.cards.forEach((c, i) => {
        c.style.opacity = 1; c.style.transform = `translate(-50%,-50%) translateY(${float(t, 6, 2.6, i * .3)}px)`;
        const lit = (i === ai && t < replyT) || (i === bi && t >= s.start + .55);
        c.style.setProperty('--g', lit ? .6 + .4 * Math.sin(t * 9) : .15);
      });
      direct.setAttribute('stroke-dashoffset', 1 - eo(prog(lt, 0, .3)));
      const q = eo(prog(lt, .1, .55));
      const MX = Math.min(735, (A.x + B.x) / 2 + 130), MY = (A.y + B.y) / 2 - 40;    // beside the line, clear of the hub
      msg.style.left = lerp(A.x, MX, q) + 'px'; msg.style.top = lerp(A.y + 110, MY, q) + 'px';
      pop(msg, t, s.start + .05, { d: .35, from: .5, y: 0 });
      if (t > replyT) msg.style.opacity = 1 - prog(t, replyT, .15);
      const r = eo(prog(t, replyT, .5));
      rep.style.left = lerp(B.x + 60, Math.min(705, B.x + 170), r) + 'px'; rep.style.top = lerp(B.y - 60, MY + 115, r) + 'px';
      pop(rep, t, replyT, { d: .35, from: .5, y: 0 });
    };
  };

  // Memory: a fact is written down and checked
  SCENES.memory = (root, s) => {
    const X = CX, Y = 640, Wd = 780;
    const c = el('div', 'card c', null, root); at(c, X, Y, Wd, 470);
    const head = el('div', 'abs', '', c); head.style.cssText = 'left:40px;top:36px;right:40px;display:flex;align-items:center;gap:20px';
    const ic = icon('bookmark', 54, head); ic.style.color = 'var(--accent)';
    el('div', 'mono', 'MEMORY.md', head).style.cssText = 'font-size:38px;font-weight:700';
    const facts = [...(s.props.facts ?? []), s.props.fact];
    const rows = facts.map((f, i) => {
      const r = el('div', 'abs', '', c); r.style.cssText = `left:40px;right:40px;top:${140 + i * 100}px;height:84px;border-radius:18px;display:flex;align-items:center;gap:22px;padding:0 24px;font-size:40px;font-weight:600`;
      const dot = el('div', 'icon', ICONS.check, r); dot.style.cssText = 'width:44px;height:44px;border-radius:50%;flex:none;padding:8px;color:#fff';
      const tx = el('div', '', '', r);
      return { r, dot, tx, f, last: i === facts.length - 1 };
    });
    const tg = tag(root, 'Remembers', X + 250, Y - 250);
    return (t) => {
      const lt = t - s.start;
      pop(c, t, s.start, { d: .4, from: .7, y: 30, dy: float(t, 6, 2.6) });
      pop(tg, t, s.start + .15, { rot: -6, rot0: -20 });
      rows.forEach((o, i) => {
        if (!o.last) {
          o.tx.textContent = o.f; o.r.style.color = '#71717a'; o.dot.style.background = '#3f3f46';
          o.r.style.opacity = clamp(lt * 6 - i * .5); return;
        }
        const st = .12;
        o.tx.innerHTML = typed(o.f, lt, st, 34) + (lt < st + o.f.length / 34 ? '<span style="display:inline-block;width:4px;height:44px;background:#fff;vertical-align:-8px;margin-left:4px"></span>' : '');
        const done = prog(lt, st + o.f.length / 34, .25);
        o.r.style.background = `rgba(255,106,61,${.12 + .1 * done})`; o.r.style.boxShadow = `inset 0 0 0 2.5px rgba(255,106,61,${.4 + .5 * done})`;
        o.r.style.color = '#fff';
        o.dot.style.background = done > 0 ? 'var(--accent)' : 'transparent'; o.dot.style.transform = `scale(${back(done, 3)})`;
        c.style.setProperty('--g', .3 + .7 * done * (1 - prog(lt, st + o.f.length / 34 + .4, .5)));
      });
    };
  };

  // An approval card; a finger taps Approve
  SCENES.approval = (root, s) => {
    const X = CX, Y = 640, Wd = 800, Hd = 520;
    const c = el('div', 'card c', null, root); at(c, X, Y, Wd, Hd);
    const sun = s.props.sunrise ? el('div', 'c', null, root) : null;
    if (sun) { at(sun, X, Y + 120, 900, 900); sun.style.cssText += ';border-radius:50%;background:radial-gradient(closest-side, rgba(255,190,120,.55), rgba(255,106,61,.25) 45%, transparent 70%);z-index:0'; root.insertBefore(sun, c); }
    el('div', 'abs', `<span style="display:inline-flex;width:46px;height:46px;color:var(--accent);vertical-align:-10px;margin-right:14px">${ICONS[s.props.titleIcon ?? 'shield']}</span>${s.props.title ?? 'Approval needed'}`, c)
      .style.cssText = 'left:40px;top:38px;font-size:34px;font-weight:800;color:var(--accent);letter-spacing:-.01em';
    const who = el('div', 'abs', '', c); who.style.cssText = 'left:40px;top:118px;display:flex;align-items:center;gap:18px;font-size:32px;color:var(--dim);font-weight:600';
    const av = el('div', 'avatar', ICONS[s.props.avatar ?? 'ledger'], who); av.style.position = 'relative'; av.style.width = av.style.height = '62px';
    el('div', '', `<b style="color:#fff">${s.props.agent}</b> · ${s.props.role} asks`, who);
    el('div', 'abs', s.props.action, c).style.cssText = 'left:40px;top:208px;font-size:66px;font-weight:800;letter-spacing:-.04em';
    el('div', 'abs', `<span style="display:inline-flex;width:36px;height:36px;vertical-align:-8px;margin-right:12px">${ICONS[s.props.detailIcon ?? 'mail']}</span>${s.props.detail}`, c)
      .style.cssText = 'left:40px;top:300px;font-size:32px;color:var(--dim);font-weight:500';
    const btn = (label, x, primary) => {
      const b = el('div', 'abs', label, c);
      b.style.cssText = `left:${x}px;top:${Hd - 130}px;width:340px;height:96px;border-radius:22px;display:grid;place-items:center;font-size:38px;font-weight:800;`
        + (primary ? 'background:var(--accent);color:#fff;box-shadow:0 0 30px rgba(255,106,61,.55)' : 'border:3px solid #3f3f46;color:#d4d4d8');
      return b;
    };
    btn(s.props.no ?? 'Reject', 40, false);
    const ok = btn('Approve', Wd - 380, true);
    const finger = el('div', 'c', null, root); at(finger, 0, 0, 92, 92);
    finger.style.cssText += ';border-radius:50%;background:rgba(255,255,255,.92);box-shadow:0 0 0 6px rgba(255,255,255,.25),0 12px 30px rgba(0,0,0,.6);z-index:4';
    const ripple = el('div', 'c', null, root); at(ripple, 0, 0, 150, 150);
    ripple.style.cssText += ';border-radius:50%;border:5px solid #fff;z-index:4';
    const tap = s.cues.tap ?? s.start + 1;
    const bx = X - Wd / 2 + Wd - 380 + 170, by = Y - Hd / 2 + Hd - 130 + 48;
    return (t) => {
      const lt = t - s.start;
      pop(c, t, s.start, { d: .42, from: .6, y: 40, dy: float(t, 5, 2.6) });
      if (sun) { const q = eo(prog(t, s.start, 1.6)); sun.style.transform = `translate(-50%,-50%) translateY(${lerp(380, 0, q)}px) scale(${lerp(.6, 1, q)})`; sun.style.opacity = q; }
      const flo = float(t, 5, 2.6);
      const mv = eo(prog(t, tap - .55, .45));
      const away = eo(prog(t, tap + .16, .35));                 // presses, then gets out of the label's way
      finger.style.left = lerp(bx + 220, bx + 10, mv) + away * 150 + 'px'; finger.style.top = lerp(by + 380, by + 18 + flo, mv) + away * 230 + 'px';
      const down = prog(t, tap - .08, .08) * (1 - prog(t, tap + .1, .12));
      finger.style.opacity = clamp((t - (tap - .6)) / .15) * (1 - prog(t, tap + .3, .2));
      finger.style.transform = `translate(-50%,-50%) scale(${1 - .18 * down})`;
      const rp = prog(t, tap, .5);
      ripple.style.left = bx + 10 + 'px'; ripple.style.top = by + 18 + flo + 'px';
      ripple.style.opacity = t < tap ? 0 : (1 - rp) * .9; ripple.style.transform = `translate(-50%,-50%) scale(${.4 + rp * 1.3})`;
      const done = t >= tap;
      ok.innerHTML = done ? `<span style="display:inline-flex;align-items:center;gap:12px"><span style="width:40px;height:40px;display:inline-flex">${ICONS.check}</span>Approved</span>` : 'Approve';
      ok.style.transform = `scale(${1 - .06 * down + (done ? .06 * (1 - prog(t, tap, .3)) : 0)})`;
      c.style.setProperty('--g', done ? 1 - .6 * prog(t, tap + .2, .8) : .2 + .15 * Math.sin(lt * 7));
    };
  };

  // Where you talk to them: the dashboard (a real frame), the phone app (a real frame), messengers
  SCENES.channels = (root, s) => {
    const dash = el('div', 'card c', null, root); at(dash, 440, 560, 660, 456); dash.style.overflow = 'hidden'; dash.style.borderRadius = '22px';
    dash.innerHTML = `<img src="/assets/dashboard-chat.jpg" style="display:block;width:100%">`;
    const phone = el('div', 'c', `<div style="position:absolute;inset:10px;border-radius:38px;overflow:hidden;background:#000"><img src="/assets/phone-chat.jpg" style="width:100%;display:block"></div>`, root);
    at(phone, 790, 690, 250, 520);
    phone.style.cssText += ';border-radius:46px;background:linear-gradient(145deg,#4a4a4e,#1f1f22 45%,#38383c);box-shadow:0 0 0 2px rgba(255,106,61,.6),0 0 50px rgba(255,106,61,.35),0 40px 80px -20px rgba(0,0,0,.9);z-index:2';
    const chans = [['monitor', 'Dashboard', 'dashboard'], ['phone', 'Mobile', 'phone'], ['plane', 'Telegram', 'telegram'], ['bubble', 'WhatsApp', 'telegram']];
    const row = chans.map(([ic, label], i) => {
      const g = el('div', 'c', '', root); at(g, 150 + i * 128, 930, 112, 150);
      const b = el('div', 'icon', ICONS[ic], g); b.style.cssText = 'width:104px;height:104px;margin:0 auto;border-radius:30px;padding:24px;background:#141418;border:2.5px solid #3f3f46;color:#a1a1aa';
      el('div', '', label, g).style.cssText = 'text-align:center;margin-top:10px;font-size:23px;font-weight:700;color:#a1a1aa;white-space:nowrap';
      return { g, b, lab: g.lastChild };
    });
    const tDash = s.cues.dashboard ?? s.start + .6, tPhone = s.cues.phone ?? s.start + 1.1, tTg = s.cues.telegram ?? s.start + 1.6;
    const lightAt = [tDash, tPhone, tTg, tTg + .3];
    return (t) => {
      pop(dash, t, Math.min(s.start + .05, tDash - .3), { d: .45, from: .7, y: 40, dy: float(t, 5, 2.8) });
      dash.style.setProperty('--g', t > tDash - .1 ? 1 - .7 * prog(t, tDash + .2, .6) : .1);
      pop(phone, t, tPhone - .12, { d: .45, from: .5, y: 80, rot: 4, rot0: 14, dy: float(t, 7, 2.4, .4) });
      row.forEach((o, i) => {
        pop(o.g, t, s.start + .1 + i * .06, { d: .35, from: .6, y: 20 });
        const lit = t >= lightAt[i] - .05, q = prog(t, lightAt[i] - .05, .3);
        o.b.style.background = lit ? 'var(--accent)' : '#141418';
        o.b.style.borderColor = lit ? 'var(--accent)' : '#3f3f46';
        o.b.style.color = lit ? '#fff' : '#a1a1aa';
        o.b.style.boxShadow = lit ? `0 0 ${30 + 20 * (1 - q)}px rgba(255,106,61,.7)` : 'none';
        o.b.style.transform = `scale(${lit ? 1 + .25 * (1 - eo(q)) * Math.sin(q * 6) : 1})`;
        o.lab.style.color = lit ? '#fff' : '#a1a1aa';
      });
    };
  };

  // The repository card with a FREE sticker slapped on
  SCENES.github = (root, s) => {
    const X = CX, Y = 610, Wd = 800, Hd = 470;
    const c = el('div', 'card c', null, root); at(c, X, Y, Wd, Hd);
    const [owner, name] = (s.props.repo ?? 'olano-ai/olano').split('/');
    el('div', 'abs', `<span style="display:inline-flex;width:48px;height:48px;color:#a1a1aa;vertical-align:-11px;margin-right:16px">${ICONS.book}</span><span style="color:var(--dim);font-weight:600">${owner} /</span> ${name}`, c)
      .style.cssText = 'left:40px;top:40px;font-size:46px;font-weight:800;letter-spacing:-.02em';
    el('div', 'abs', 'Public', c).style.cssText = 'right:40px;top:46px;padding:6px 18px;border:2px solid #52525b;border-radius:999px;font-size:26px;color:var(--dim);font-weight:600';
    el('div', 'abs', s.props.about ?? '', c).style.cssText = 'left:40px;right:40px;top:130px;font-size:38px;line-height:1.3;color:#d4d4d8;font-weight:500';
    el('div', 'abs', `<span><span style="display:inline-block;width:20px;height:20px;border-radius:50%;background:#d4d4d8;margin-right:12px;vertical-align:-1px"></span>Python</span>
      <span><span style="display:inline-flex;width:32px;height:32px;vertical-align:-7px;margin-right:10px">${ICONS.scale}</span>MIT License</span>`, c)
      .style.cssText = 'left:40px;top:262px;display:flex;gap:44px;font-size:30px;color:var(--dim);font-weight:600';
    const btns = el('div', 'abs', '', c); btns.style.cssText = `left:40px;right:40px;top:${Hd - 120}px;display:flex;gap:18px`;
    [['star', 'Star'], ['fork', 'Fork'], ['code', 'Code']].forEach(([ic, l], i) => {
      el('div', '', `<span style="display:inline-flex;width:34px;height:34px;vertical-align:-8px;margin-right:12px">${ICONS[ic]}</span>${l}`, btns)
        .style.cssText = 'height:80px;padding:0 30px;display:flex;align-items:center;border-radius:18px;font-size:32px;font-weight:700;'
        + (i === 2 ? 'background:var(--accent);color:#fff;margin-left:auto' : 'border:2.5px solid #3f3f46;color:#d4d4d8');
    });
    const sticker = el('div', 'c', 'FREE', root); at(sticker, X + 205, Y - 245);
    sticker.style.cssText += ';padding:14px 46px 20px;background:var(--accent);color:#fff;font-size:110px;font-weight:900;letter-spacing:-.03em;border-radius:26px;'
      + 'border:7px solid #fff;box-shadow:0 0 60px rgba(255,106,61,.8),0 20px 40px rgba(0,0,0,.6);z-index:3';
    const os = tag(root, 'OPEN SOURCE', X - 200, Y + 290, 'ghost'); os.style.fontSize = '38px'; os.style.letterSpacing = '.06em';
    const conf = Array.from({ length: 18 }, (_, i) => { const d = el('div', 'c', null, root); at(d, 0, 0, 14, 14); d.style.borderRadius = i % 3 ? '50%' : '3px'; d.style.background = i % 2 ? 'var(--accent)' : '#fff'; d.style.zIndex = 2; return d; });
    const rnd = rand(42), dirs = conf.map(() => ({ a: rnd() * Math.PI * 2, v: 260 + rnd() * 260 }));
    const free = s.cues.free ?? s.start + .8, gh = s.cues.github ?? free + .4;
    return (t) => {
      pop(c, t, s.start, { d: .45, from: .6, y: 50, dy: float(t, 6, 2.6) });
      c.style.setProperty('--g', t > free ? 1 - .5 * prog(t, free + .2, .8) : .25);
      const p = prog(t, free - .04, .32);
      sticker.style.opacity = t < free - .04 ? 0 : 1;
      sticker.style.transform = `translate(-50%,-50%) rotate(${lerp(-30, -11, eo(p))}deg) scale(${lerp(1.9, 1, eo(p)) + .12 * Math.sin(p * Math.PI) * (p < 1 ? 1 : 0)})`;
      const shake = t > free + .24 && t < free + .45 ? Math.sin((t - free) * 90) * 6 : 0;
      c.style.transform += ` translate(${shake}px, 0)`;
      conf.forEach((d, i) => {
        const q = prog(t, free + .2, .8), o = dirs[i];
        d.style.left = X + 205 + Math.cos(o.a) * o.v * eo(q) + 'px'; d.style.top = Y - 245 + Math.sin(o.a) * o.v * eo(q) + 300 * q * q + 'px';
        d.style.opacity = t < free + .2 ? 0 : 1 - q;
      });
      pop(os, t, gh - .05, { rot: -4, rot0: 12 });
    };
  };
  // ===============================================================================================
  // Series 2: shared pieces for the feature reels (odds, label, sell, sleep, yours)

  const card = (root, x, y, w, h, r = 30) => { const c = el('div', 'card c', null, root); at(c, x, y, w, h); c.style.borderRadius = r + 'px'; return c; };
  const txt = (parent, html, css) => { const e = el('div', 'abs', html, parent); e.style.cssText += ';' + css; return e; };
  const icn = (name, size, color = 'currentColor') => `<span style="display:inline-flex;width:${size}px;height:${size}px;vertical-align:${-Math.round(size * .2)}px;color:${color};flex:none">${ICONS[name]}</span>`;
  /** A small mono pill under a card that says where its values come from ("example from a demo"). */
  function note(root, text, x, y) {
    const e = el('div', 'c mono', text, root); at(e, x, y);
    e.style.cssText += ';font-size:23px;color:#a1a1aa;letter-spacing:.06em;text-transform:uppercase;white-space:nowrap;padding:9px 20px;border:1.5px solid #3f3f46;border-radius:999px;background:rgba(10,10,12,.88)';
    return e;
  }
  const showNote = (e, t, at) => { e.style.opacity = clamp((t - at) / .3); e.style.transform = `translate(-50%,-50%) translateY(${(1 - eo(prog(t, at, .3))) * 14}px)`; };
  /** Fade-and-rise for a child laid out by the card (no centring transform). Returns progress. */
  const rise = (e, t, at, d = .28, y = 16) => {
    const q = prog(t, at, d);
    e.style.opacity = t < at ? 0 : eo(q); e.style.transform = `translateY(${(1 - eo(q)) * y}px)`;
    return t < at ? 0 : q;
  };
  /** A paragraph revealed word by word; **bold** spans are white and heavy. */
  function words(parent, text, css) {
    const e = el('div', '', '', parent); e.style.cssText = css;
    const spans = [];
    text.split(/(\*\*[^*]+\*\*)/).forEach((seg) => {
      const b = seg.startsWith('**'), body = b ? seg.slice(2, -2) : seg;
      body.split(/(\s+)/).forEach((w) => {
        if (!w) return;
        if (/^\s+$/.test(w)) { e.appendChild(document.createTextNode(' ')); return; }
        const sp = el('span', '', w, e); if (b) sp.style.cssText = 'font-weight:800;color:#fff';
        spans.push(sp);
      });
    });
    e.reveal = (t, at, wps = 13) => spans.forEach((sp, i) => { const a = at + i / wps; sp.style.opacity = t < a ? 0 : .25 + .75 * prog(t, a, .12); });
    return e;
  }
  const dot = (c = 'var(--accent)', s = 14) => `<span style="display:inline-block;width:${s}px;height:${s}px;border-radius:50%;background:${c};box-shadow:0 0 10px ${c};vertical-align:2px;margin-right:12px"></span>`;
  const initials = (n) => n.split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase();

  // A person (white ring, initials) as a card, the human counterpart of agentCard
  function personCard(parent, p, x, y, w = 320) {
    const c = el('div', 'card c', null, parent); at(c, x, y, w, 130); c.style.borderRadius = '26px';
    const av = el('div', 'abs', initials(p.name), c);
    av.style.cssText += ';left:20px;top:20px;width:90px;height:90px;border-radius:50%;display:grid;place-items:center;background:#f4f4f5;color:#111;font-size:34px;font-weight:800';
    txt(c, p.name, 'left:128px;top:24px;font-size:38px;font-weight:800;letter-spacing:-.03em;white-space:nowrap');
    txt(c, p.role ?? 'Person', 'left:128px;top:74px;font-size:27px;font-weight:600;color:var(--dim);white-space:nowrap');
    return c;
  }

  // ---- MCP: a custom server added by its address (or command); its tools appear ------------------
  SCENES.mcp = (root, s) => {
    const P = s.props, X = CX, Y = 640, tools = P.tools ?? [], rows = Math.ceil(tools.length / 2);
    const Hd = 440 + rows * 74;
    const c = card(root, X, Y, 820, Hd);
    txt(c, `${icn('plug', 44, 'var(--accent)')}<span style="margin-left:14px">Add MCP server</span>`, 'left:40px;top:36px;font-size:40px;font-weight:800;letter-spacing:-.02em;display:flex;align-items:center');
    txt(c, 'Custom', 'right:40px;top:40px;padding:6px 20px;border-radius:999px;background:rgba(255,106,61,.16);border:2px solid rgba(255,106,61,.7);font-size:26px;font-weight:700');
    txt(c, P.field ?? 'Address', 'left:40px;top:122px;font-size:26px;color:var(--dim);font-weight:600');
    const inp = txt(c, '', 'left:40px;right:40px;top:162px;height:80px;border-radius:18px;background:#0c0c0f;border:2.5px solid #3f3f46;display:flex;align-items:center;padding:0 22px;font-family:Mono;font-size:26px;white-space:nowrap;overflow:hidden');
    txt(c, `Transport <b style="color:#fff;margin-left:10px">${P.transport ?? 'HTTP'}</b>`, 'left:40px;top:274px;font-size:28px;color:var(--dim);font-weight:600');
    const btn = txt(c, 'Connect', 'right:40px;top:262px;width:200px;height:64px;border-radius:16px;background:var(--accent);color:#fff;display:grid;place-items:center;font-size:30px;font-weight:800');
    const ready = txt(c, `${dot('#4ade80', 16)}Connection ready`, 'left:40px;top:358px;font-size:32px;font-weight:700');
    const chips = tools.map((n, i) => txt(c, `${icn('tool', 26, 'var(--accent)')}<span style="margin-left:12px">${n}</span>`,
      `left:${40 + (i % 2) * 375}px;top:${424 + Math.floor(i / 2) * 74}px;width:355px;height:58px;border-radius:14px;background:#141418;border:2px solid #2e2e35;display:flex;align-items:center;padding:0 18px;font-family:Mono;font-size:23px;white-space:nowrap;overflow:hidden`));
    const badge = P.badge ? tag(root, P.badge, X + 245, Y - Hd / 2 - 26) : null;
    const tReady = s.cues.ready ?? s.start + 1.4, tBadge = s.cues.badge ?? tReady + .3;
    const t0 = s.start + .2, dur = Math.max(.45, Math.min(1.1, tReady - .45 - t0));
    return (t) => {
      pop(c, t, s.start, { d: .4, from: .7, y: 30, dy: float(t, 5, 2.6) });
      const n = Math.floor(clamp((t - t0) / dur) * P.url.length);
      inp.innerHTML = P.url.slice(0, n) + (n < P.url.length && t > t0 ? '<span style="display:inline-block;width:3px;height:34px;background:#fff;margin-left:2px"></span>' : '');
      inp.style.borderColor = t < tReady ? 'rgba(255,106,61,.8)' : '#3f3f46';
      const press = prog(t, tReady - .25, .1) * (1 - prog(t, tReady - .1, .12));
      btn.style.transform = `scale(${1 - .08 * press})`;
      btn.innerHTML = t >= tReady ? `${icn('check', 34)}` : 'Connect';
      rise(ready, t, tReady, .25);
      chips.forEach((e, i) => rise(e, t, tReady + .12 + i * .09, .25));
      c.style.setProperty('--g', t >= tReady ? 1 - .7 * prog(t, tReady + .2, .8) : .2);
      if (badge) pop(badge, t, tBadge - .05, { rot: -6, rot0: -24, from: .3 });
    };
  };

  // ---- A chat turn: the question, the tool calls, the answer word by word, a link ---------------
  SCENES.chat = (root, s) => {
    const P = s.props, X = CX, Y = P.y ?? 640;
    const c = card(root, X, Y, 840, 10);
    c.style.cssText += ';height:auto;padding:34px 40px 38px;display:flex;flex-direction:column;gap:20px';
    const head = el('div', '', `${icn('chat', 34, 'var(--accent)')}<span style="margin-left:12px">Chat</span><span style="color:var(--dim);font-weight:600;margin-left:12px">${P.agent}</span>`, c);
    head.style.cssText = 'font-size:30px;font-weight:800;display:flex;align-items:center';
    const qb = el('div', '', P.q, c);
    qb.style.cssText = 'align-self:flex-end;max-width:650px;padding:20px 28px;border-radius:26px 26px 6px 26px;background:rgba(255,106,61,.2);border:2px solid rgba(255,106,61,.55);font-size:35px;font-weight:600;line-height:1.25';
    const steps = (P.steps ?? []).map((n) => {
      const e = el('div', 'mono', `${icn('tool', 24, '#a1a1aa')}<span style="margin-left:12px">Calling ${n}</span>`, c);
      e.style.cssText = 'font-size:24px;color:#a1a1aa;margin:-8px 0;display:flex;align-items:center'; return e;
    });
    const ans = words(c, P.answer, 'font-size:37px;line-height:1.3;color:#e4e4e7;font-weight:500');
    let link = null, foot = null;
    if (P.link) { link = el('div', '', `${icn('link', 32)}<span style="margin-left:12px;text-decoration:underline;text-underline-offset:7px">${P.link}</span>`, c); link.style.cssText = 'font-size:33px;font-weight:700;color:var(--accent);display:flex;align-items:center'; }
    if (P.foot) { foot = el('div', '', P.foot, c); foot.style.cssText = 'font-size:27px;color:var(--dim);line-height:1.35'; }
    const lab = P.label ? note(root, P.label, X, 0) : null;
    const tA = s.cues.answer ?? s.start + 1.4, tL = s.cues.link ?? tA + 1.1, tF = s.cues.foot ?? tL + .5;
    return (t) => {
      pop(c, t, s.start, { d: .4, from: .7, y: 30, dy: float(t, 5, 2.6) });
      rise(qb, t, s.start + .1, .3, 24);
      const span = Math.max(.3, tA - .15 - (s.start + .4));
      steps.forEach((e, i) => rise(e, t, s.start + .4 + span * i / Math.max(1, steps.length), .2, 8));
      ans.reveal(t, tA, P.wps ?? 13);
      if (link) rise(link, t, tL, .25);
      if (foot) rise(foot, t, tF, .3);
      c.style.setProperty('--g', t > tL ? .25 + .55 * (1 - prog(t, tL + .2, .7)) : .2);
      if (lab) { lab.style.left = X + 'px'; lab.style.top = Y + c.offsetHeight / 2 + 46 + 'px'; showNote(lab, t, tA + .2); }
    };
  };

  // ---- Two sides of one question: two big numbers and the gap between them -------------------
  SCENES.versus = (root, s) => {
    const P = s.props, X = CX;
    const qc = card(root, X, 372, 840, 200, 26);
    txt(qc, P.kicker ?? 'Same question, two markets', 'left:36px;top:28px;font-size:24px;color:var(--accent);font-weight:800;letter-spacing:.08em;text-transform:uppercase');
    txt(qc, P.question, 'left:36px;right:36px;top:70px;font-size:42px;font-weight:800;line-height:1.18;letter-spacing:-.02em');
    const side = (o, x) => {
      const c = card(root, x, 735, 395, 330);
      txt(c, o.name, 'left:0;right:0;top:34px;text-align:center;font-size:38px;font-weight:800');
      const v = txt(c, '', 'left:0;right:0;top:96px;text-align:center;font-size:132px;font-weight:900;letter-spacing:-.05em');
      const bar = txt(c, '', 'left:44px;right:44px;top:262px;height:22px;border-radius:11px;background:#26262c;overflow:hidden');
      const fill = el('div', '', null, bar); fill.style.cssText = 'height:100%;width:0;background:var(--accent);border-radius:11px;box-shadow:0 0 16px rgba(255,106,61,.8)';
      return { c, v, fill, o };
    };
    const L = side(P.left, 290), Rt = side(P.right, 710);
    const gap = tag(root, P.gap, X, 522); gap.style.fontSize = '40px'; gap.style.zIndex = 3;
    const lab = P.label ? note(root, P.label, X, 960) : null;
    const tL = s.cues.left ?? s.start + .45, tR = s.cues.right ?? tL + .45, tG = s.cues.gap ?? tR + .6;
    return (t) => {
      pop(qc, t, s.start, { d: .4, from: .7, y: 30, dy: float(t, 4, 2.6) });
      [[L, tL], [Rt, tR]].forEach(([o, at0], i) => {
        pop(o.c, t, at0 - .1, { d: .42, from: .5, y: 40, dy: float(t, 6, 2.5, i * .4) });
        const q = eo(prog(t, at0, .7));
        o.v.innerHTML = `${Math.round(o.o.value * q)}<span style="font-size:70px;color:var(--dim)">%</span>`;
        o.fill.style.width = o.o.value * q + '%';
        const hi = o.o.value === Math.max(P.left.value, P.right.value) && t > tG;
        o.c.style.setProperty('--g', hi ? .55 + .3 * Math.sin(t * 6) : .15);
      });
      pop(gap, t, tG - .05, { rot: -4, rot0: -18, from: .2, over: 2.4 });
      if (lab) showNote(lab, t, tG + .3);
    };
  };

  // ---- A plain statement card: a title and checked (or crossed) lines ---------------------------
  SCENES.notice = (root, s) => {
    const P = s.props, X = CX, Y = P.y ?? 640, rows = P.rows ?? [];
    const Hd = 160 + rows.length * 104;
    const c = card(root, X, Y, 820, Hd);
    txt(c, `${icn(P.icon ?? 'shield', 50, 'var(--accent)')}<span style="margin-left:16px">${P.title}</span>`, 'left:40px;top:40px;font-size:46px;font-weight:800;letter-spacing:-.02em;display:flex;align-items:center');
    const rs = rows.map((r, i) => txt(c,
      `<span style="display:inline-grid;place-items:center;width:54px;height:54px;border-radius:50%;flex:none;padding:12px;${r.no ? 'background:#26262c;color:#d4d4d8' : 'background:var(--accent);color:#fff;box-shadow:0 0 16px rgba(255,106,61,.6)'}">${ICONS[r.no ? 'x' : 'check']}</span><span>${r.text}</span>`,
      `left:40px;right:30px;top:${136 + i * 104}px;height:84px;display:flex;align-items:center;gap:24px;font-size:38px;font-weight:650;line-height:1.15`));
    const tg = P.tag ? tag(root, P.tag, X + 240, Y - Hd / 2 - 22) : null;
    const lab = P.label ? note(root, P.label, X, Y + Hd / 2 + 46) : null;
    return (t) => {
      pop(c, t, s.start, { d: .42, from: .6, y: 40, dy: float(t, 5, 2.6) });
      rs.forEach((e, i) => rise(e, t, s.cues['r' + i] ?? s.start + .3 + i * .35, .28, 20));
      if (tg) pop(tg, t, s.cues.tag ?? s.start + .5, { rot: -6, rot0: -22, from: .3 });
      if (lab) showNote(lab, t, s.start + .6);
    };
  };

  // ---- Two barcodes scanned, then sent as one question -----------------------------------------
  function barcodeSvg(code, w, h) {
    const rnd = rand([...code].reduce((a, ch) => a * 31 + ch.charCodeAt(0), 7));
    let x = 0, bars = '';
    const unit = w / 95;
    const guard = () => { bars += `<rect x="${x}" y="0" width="${unit}" height="${h}" fill="#111"/>`; x += unit * 2; bars += `<rect x="${x}" y="0" width="${unit}" height="${h}" fill="#111"/>`; x += unit; };
    guard(); x += unit;
    while (x < w - unit * 4) { const bw = unit * (1 + Math.floor(rnd() * 3)); bars += `<rect x="${x}" y="0" width="${bw}" height="${h * .9}" fill="#111"/>`; x += bw + unit * (1 + Math.floor(rnd() * 3)); }
    x = w - unit * 3; guard();
    return `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" style="display:block">${bars}</svg>`;
  }
  SCENES.barcodes = (root, s) => {
    const P = s.props, items = P.items;
    const boxes = items.map((it, i) => {
      const x = i ? 710 : 290, c = card(root, x, 470, 390, 380);
      txt(c, it.name, 'left:0;right:0;top:30px;text-align:center;font-size:38px;font-weight:800;letter-spacing:-.02em');
      const tile = txt(c, barcodeSvg(it.code, 290, 150), 'left:30px;right:30px;top:96px;height:190px;border-radius:16px;background:#f4f4f5;display:grid;place-items:center;overflow:hidden');
      const beam = el('div', 'abs', null, tile); beam.style.cssText += ';left:0;right:0;height:6px;background:var(--accent);box-shadow:0 0 22px 6px rgba(255,106,61,.85)';
      const num = txt(c, it.code, 'left:0;right:0;top:304px;text-align:center;font-family:Mono;font-size:30px;font-weight:600;letter-spacing:.04em');
      return { c, beam, num };
    });
    const bub = el('div', 'c', '', root); at(bub, 560, 880);
    bub.style.cssText += ';max-width:760px;padding:24px 32px;border-radius:30px 30px 8px 30px;background:var(--accent);color:#fff;font-size:38px;font-weight:700;line-height:1.25;box-shadow:0 0 40px rgba(255,106,61,.55);white-space:nowrap';
    bub.innerHTML = P.q;
    const t0 = s.cues.scan ?? s.start + .2, tSend = s.cues.send ?? t0 + 1.6;
    return (t) => {
      boxes.forEach((b, i) => {
        const a = t0 + i * .45;
        pop(b.c, t, s.start + i * .12, { d: .42, from: .6, y: 40, dy: float(t, 6, 2.5, i * .4) });
        const q = prog(t, a, .55);
        b.beam.style.top = lerp(10, 176, Math.sin(q * Math.PI)) + 'px';
        b.beam.style.opacity = q > 0 && q < 1 ? 1 : 0;
        b.c.style.setProperty('--g', q >= 1 ? .3 + .5 * (1 - prog(t, a + .6, .6)) : .15);
        b.num.style.opacity = .25 + .75 * prog(t, a + .4, .2);
        b.num.style.color = q >= 1 ? '#fff' : '#71717a';
      });
      pop(bub, t, tSend, { d: .4, from: .5, y: 30, dy: float(t, 4, 2.4) });
    };
  };

  // ---- A label comparison: two products, rows of facts, the worse value lit -------------------
  SCENES.nutrition = (root, s) => {
    const P = s.props, X = CX, Y = P.y ?? 610, rows = P.rows;
    const RH = 106, Hd = 118 + rows.length * RH + 20;
    const c = card(root, X, Y, 860, Hd);
    const C1 = 300, C2 = 580;
    txt(c, P.a, `left:${C1}px;top:36px;width:260px;font-size:34px;font-weight:800;letter-spacing:-.02em`);
    txt(c, P.b, `left:${C2}px;top:36px;width:260px;font-size:34px;font-weight:800;letter-spacing:-.02em`);
    const cell = (v, kind, worse) => {
      if (kind === 'grade') return `<span style="display:inline-grid;place-items:center;width:66px;height:66px;border-radius:16px;font-size:42px;font-weight:900;${worse ? 'background:var(--accent);color:#fff;box-shadow:0 0 20px rgba(255,106,61,.7)' : 'border:3px solid #e4e4e7;color:#fff'}">${v}</span>`;
      if (kind === 'sugar') {
        const n = Math.max(1, Math.round(parseFloat(v) / 2));
        const cubes = Array.from({ length: n }, () => `<span style="display:inline-block;width:20px;height:20px;border-radius:4px;margin-right:5px;${worse ? 'background:var(--accent);box-shadow:0 0 8px rgba(255,106,61,.8)' : 'background:#e4e4e7'}"></span>`).join('');
        return `<div style="font-size:38px;font-weight:800;${worse ? 'color:var(--accent)' : ''}">${v}</div><div style="margin-top:6px;line-height:0">${cubes}</div>`;
      }
      const [main, sub] = String(v).split('|');
      return `<div style="font-size:36px;font-weight:800;${worse ? 'color:var(--accent)' : ''}">${main}</div>${sub ? `<div style="font-size:22px;color:var(--dim);font-weight:600;margin-top:4px">${sub}</div>` : ''}`;
    };
    const rs = rows.map((r, i) => {
      const top = 108 + i * RH;
      const line = txt(c, '', `left:30px;right:30px;top:${top - 6}px;height:2px;background:#26262c`);
      const lab = txt(c, r.label, `left:40px;top:${top + 22}px;width:250px;font-size:31px;font-weight:700;color:#d4d4d8;line-height:1.1`);
      const a = txt(c, cell(r.a, r.kind, r.worse === 'a'), `left:${C1}px;top:${top + 12}px;width:270px`);
      const b = txt(c, cell(r.b, r.kind, r.worse === 'b'), `left:${C2}px;top:${top + 12}px;width:270px`);
      const hl = txt(c, '', `left:18px;right:18px;top:${top}px;height:${RH - 10}px;border-radius:18px;background:rgba(255,106,61,.10);box-shadow:inset 0 0 0 2.5px rgba(255,106,61,.65)`);
      c.insertBefore(hl, c.firstChild);
      return { parts: [line, lab, a, b], hl, r };
    });
    const st = P.sticker ? tag(root, P.sticker, X + 250, Y - Hd / 2 - 24) : null;
    const lab = P.label ? note(root, P.label, X, Y + Hd / 2 + 46) : null;
    return (t) => {
      pop(c, t, s.start, { d: .42, from: .65, y: 40, dy: float(t, 5, 2.6) });
      rs.forEach((o, i) => {
        const at0 = s.cues['r' + i] ?? s.start + .35 + i * .4;
        o.parts.forEach((e) => rise(e, t, Math.min(at0 - .05, s.start + .3 + i * .12), .28, 16));
        const on = s.cues['r' + i] != null && t >= at0 && t < (i === rs.length - 1 ? (s.cues.sticker ?? Infinity) : (s.cues['r' + (i + 1)] ?? Infinity));
        const focus = P.focus === i && t >= (s.cues.sticker ?? Infinity);
        o.hl.style.opacity = on || focus ? 1 : 0;
      });
      if (st) pop(st, t, (s.cues.sticker ?? s.start + 2) - .05, { rot: -5, rot0: -20, from: .25, over: 2.4 });
      if (lab) showNote(lab, t, s.start + .8);
    };
  };

  // ---- The Monetization tab: trial, Stripe price, Telegram Stars ------------------------------
  SCENES.plan = (root, s) => {
    const P = s.props, X = CX, Y = 625, rows = P.rows, Hd = 200 + rows.length * 124 + 70;
    const c = card(root, X, Y, 840, Hd);
    const tabs = txt(c, '', 'left:40px;right:40px;top:30px;height:60px;display:flex;gap:34px;font-size:29px;font-weight:700;color:#71717a;border-bottom:2px solid #26262c');
    (P.tabs ?? ['Overview', 'Tools', 'Channels', 'Monetization']).forEach((n, i, a) => {
      const e = el('div', '', n, tabs); if (i === a.length - 1) e.style.cssText = 'color:#fff;box-shadow:inset 0 -4px 0 var(--accent);padding-bottom:16px';
    });
    txt(c, `${icn('card', 40, 'var(--accent)')}<span style="margin-left:14px">${P.title ?? 'Paid subscriptions'}</span>`, 'left:40px;top:118px;font-size:38px;font-weight:800;display:flex;align-items:center');
    const rs = rows.map((r, i) => {
      const top = 196 + i * 124;
      const e = txt(c, '', `left:40px;right:40px;top:${top}px;height:104px;border-radius:20px;background:#0f0f12;border:2.5px solid #2e2e35;display:flex;align-items:center;padding:0 26px;gap:22px`);
      e.innerHTML = `<span style="display:inline-grid;place-items:center;width:58px;height:58px;border-radius:16px;background:#1d1d22;color:var(--accent);padding:13px;flex:none">${ICONS[r.icon]}</span>`
        + `<div style="flex:1"><div style="font-size:30px;font-weight:700">${r.label}</div>${r.sub ? `<div style="font-size:22px;color:var(--dim);font-weight:600;margin-top:4px">${r.sub}</div>` : ''}</div>`
        + `<div style="font-size:36px;font-weight:800;white-space:nowrap">${r.value}</div>`;
      return e;
    });
    const foot = txt(c, P.foot ?? '', `left:40px;right:40px;top:${200 + rows.length * 124 + 6}px;font-size:28px;color:var(--dim);font-weight:600`);
    const lab = P.label ? note(root, P.label, X, Y + Hd / 2 + 46) : null;
    return (t) => {
      pop(c, t, s.start, { d: .42, from: .65, y: 40, dy: float(t, 5, 2.6) });
      rs.forEach((e, i) => {
        const at0 = s.cues['r' + i] ?? s.start + .4 + i * .4;
        rise(e, t, Math.min(at0 - .25, s.start + .3 + i * .12), .3, 18);
        const lit = t >= at0, q = prog(t, at0, .4);
        e.style.borderColor = lit ? `rgba(255,106,61,${.95 - .45 * q})` : '#2e2e35';
        e.style.boxShadow = lit ? `0 0 ${30 * (1 - q) + 6}px rgba(255,106,61,.45)` : 'none';
      });
      rise(foot, t, s.start + .7, .3);
      if (lab) showNote(lab, t, s.start + .7);
    };
  };

  // ---- The vault: secrets sealed, and a config file that holds none ---------------------------
  SCENES.vault = (root, s) => {
    const P = s.props, X = CX;
    const v = card(root, X, 455, 840, 360);
    txt(v, `${icn('lock', 44, 'var(--accent)')}<span style="margin-left:14px">Vault</span><span style="color:var(--dim);font-weight:600;margin-left:14px">${P.agent}</span>`, 'left:40px;top:36px;font-size:40px;font-weight:800;display:flex;align-items:center');
    const rows = (P.secrets ?? []).map((sec, i) => {
      const e = txt(v, '', `left:40px;right:40px;top:${118 + i * 104}px;height:88px;border-radius:18px;background:#0f0f12;border:2px solid #2e2e35;display:flex;align-items:center;padding:0 24px;gap:20px`);
      e.innerHTML = `${icn('key', 36, 'var(--accent)')}<span class="mono" style="font-size:28px;font-weight:700;flex:1">${sec.name}</span><span class="mono dots" style="font-size:28px;color:#a1a1aa"></span>`;
      return { e, d: e.querySelector('.dots'), sec };
    });
    const cfg = card(root, X, 835, 700, 250, 24);
    txt(cfg, `${icn('code', 30, '#a1a1aa')}<span style="margin-left:12px">agent.json5</span>`, 'left:34px;top:26px;font-family:Mono;font-size:28px;font-weight:700;color:#d4d4d8;display:flex;align-items:center');
    txt(cfg, (P.config ?? []).map((l) => `<div>${l}</div>`).join(''), 'left:34px;right:34px;top:84px;font-family:Mono;font-size:25px;line-height:1.5;color:#a1a1aa;white-space:pre');
    const stamp = tag(root, P.stamp ?? 'No keys in here', X + 190, 900);
    stamp.style.zIndex = 3; stamp.style.fontSize = '36px';
    const tCfg = s.cues.config ?? s.start + 1.6;
    return (t) => {
      pop(v, t, s.start, { d: .42, from: .65, y: 40, dy: float(t, 5, 2.6) });
      rows.forEach((o, i) => {
        const at0 = s.start + .35 + i * .3;
        rise(o.e, t, at0, .28, 14);
        const full = o.sec.mask, n = Math.floor(clamp((t - at0 - .15) / .5) * full.length);
        o.d.textContent = full.slice(0, n);
      });
      v.style.setProperty('--g', .2 + .3 * (0.5 + .5 * Math.sin(t * 3)));
      pop(cfg, t, tCfg - .45, { d: .42, from: .7, y: 40, dy: float(t, 5, 2.6, .3) });
      pop(stamp, t, tCfg, { rot: -7, rot0: -26, from: .25, over: 2.4 });
    };
  };

  // ---- A messenger chat on a phone: trial, then the paywall, and the checkout it opens ------------
  SCENES.tgchat = (root, s) => {
    const P = s.props, X = P.x ?? 430, Y = 640, Wd = 560, Hd = 790;
    const ph = el('div', 'c', '', root); at(ph, X, Y, Wd, Hd);
    ph.style.cssText += ';border-radius:58px;background:linear-gradient(145deg,#4a4a4e,#1f1f22 45%,#38383c);padding:12px;box-shadow:0 0 0 2px rgba(255,106,61,.6),0 0 50px rgba(255,106,61,.3),0 40px 80px -20px rgba(0,0,0,.9)';
    const scr = el('div', '', '', ph); scr.style.cssText = 'position:relative;width:100%;height:100%;border-radius:47px;overflow:hidden;background:#0e1014;display:flex;flex-direction:column';
    const hd = el('div', '', '', scr);
    hd.style.cssText = 'flex:none;height:128px;padding:44px 28px 0;display:flex;align-items:center;gap:18px;background:#17191f;border-bottom:1.5px solid #26262c';
    hd.innerHTML = `<span style="display:inline-grid;place-items:center;width:62px;height:62px;border-radius:50%;background:#111114;border:3px solid rgba(255,106,61,.85);color:var(--accent);padding:13px;flex:none">${ICONS[P.icon ?? 'bubble']}</span>`
      + `<div><div style="font-size:30px;font-weight:800">${P.bot}</div><div style="font-size:21px;color:var(--dim);font-weight:600">${P.sub ?? 'bot'}</div></div>`
      + `<div style="margin-left:auto;display:flex;align-items:center;gap:8px;font-size:21px;color:var(--dim);font-weight:700">${icn('plane', 24)}${P.channel ?? 'Telegram'}</div>`;
    const list = el('div', '', '', scr); list.style.cssText = 'flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:16px;padding:20px 20px 30px';
    const msgs = P.messages.map((m) => {
      const e = el('div', '', '', list);
      if (m.divider) { e.style.cssText = 'align-self:center;padding:6px 18px;border-radius:999px;background:#26262c;font-size:21px;font-weight:700;color:#d4d4d8'; e.textContent = m.divider; return { e, m }; }
      const me = m.who === 'user';
      e.style.cssText = `max-width:430px;padding:16px 20px;border-radius:24px;font-size:25px;line-height:1.3;font-weight:500;${me ? 'align-self:flex-end;background:#2b5278;border-bottom-right-radius:6px' : 'align-self:flex-start;background:#1f2229;border-bottom-left-radius:6px'}`;
      e.innerHTML = m.text + (m.buttons ? `<div style="display:flex;flex-direction:column;gap:10px;margin-top:14px">${m.buttons.map((b) => `<div class="b" style="padding:13px 14px;border-radius:14px;background:rgba(255,106,61,.16);border:2px solid rgba(255,106,61,.7);text-align:center;font-weight:800;font-size:24px;color:#fff">${b}</div>`).join('')}</div>` : '');
      return { e, m };
    });
    const co = P.checkout ? card(root, 745, 350, 360, 190, 24) : null;
    if (co) {
      co.style.zIndex = 3;
      txt(co, `${icn('card', 34, 'var(--accent)')}<span style="margin-left:12px">${P.checkout.title}</span>`, 'left:26px;top:24px;font-size:28px;font-weight:800;display:flex;align-items:center');
      txt(co, P.checkout.url, 'left:26px;right:20px;top:78px;font-family:Mono;font-size:20px;color:#a1a1aa;white-space:nowrap;overflow:hidden');
      txt(co, P.checkout.sub ?? '', 'left:26px;top:122px;padding:5px 14px;border-radius:999px;border:2px solid #52525b;font-size:20px;color:#d4d4d8;font-weight:700');
    }
    return (t) => {
      pop(ph, t, s.start, { d: .45, from: .6, y: 60, rot: -2, rot0: 8, dy: float(t, 6, 2.6) });
      msgs.forEach((o, i) => {
        const at0 = o.m.cue ? s.cues[o.m.cue] : s.start + .3 + i * .5;
        o.e.style.display = t >= at0 - .05 ? '' : 'none';
        const q = prog(t, at0 - .05, .3);
        o.e.style.opacity = eo(q); o.e.style.transform = `translateY(${(1 - eo(q)) * 30}px) scale(${lerp(.9, 1, eo(q))})`;
        o.e.style.transformOrigin = o.m.who === 'user' ? '100% 100%' : '0 100%';
      });
      if (co) {
        pop(co, t, s.cues.checkout ?? s.end - 1, { d: .45, from: .4, rot: 3, rot0: 14, dy: float(t, 5, 2.4, .5) });
        co.style.setProperty('--g', .5 + .4 * Math.sin(t * 5));
      }
    };
  };

  // ---- Customer service mode: one agent, each customer with a memory of their own ---------------
  SCENES.private = (root, s) => {
    const P = s.props, A = { x: CX, y: 420 };
    const svg = svgLayer(root);
    const xs = [215, 500, 785], cy = 720;
    const links = xs.map((x) => svg.add('line', { x1: A.x, y1: A.y, x2: x, y2: cy - 70, stroke: 'rgba(255,106,61,.7)', 'stroke-width': 4, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 }));
    const walls = [357, 643].map((x) => svg.add('line', { x1: x, y1: 640, x2: x, y2: 1020, stroke: '#a1a1aa', 'stroke-width': 4, 'stroke-dasharray': '10 12', 'stroke-linecap': 'round' }));
    const hub = mark(root, 170); at(hub, A.x, A.y); hub.draw(1);
    const tg = tag(root, P.tag ?? 'Customer service mode', A.x, 280, 'ghost');
    const cs = P.customers.map((cu, i) => {
      const av = el('div', 'c', initials(cu.name), root); at(av, xs[i], cy, 120, 120);
      av.style.cssText += ';border-radius:50%;display:grid;place-items:center;background:#f4f4f5;color:#111;font-size:44px;font-weight:800;box-shadow:0 0 0 5px rgba(255,255,255,.12)';
      const nm = el('div', 'c', cu.name, root); at(nm, xs[i], cy + 90); nm.style.cssText += ';font-size:32px;font-weight:800';
      const mem = card(root, xs[i], cy + 205, 262, 150, 22);
      txt(mem, `${icn('lock', 28, 'var(--accent)')}<span style="margin-left:10px">Memory</span>`, 'left:20px;top:18px;font-size:24px;font-weight:800;color:var(--accent);display:flex;align-items:center');
      txt(mem, cu.fact, 'left:20px;right:16px;top:62px;font-size:25px;font-weight:600;line-height:1.25;color:#e4e4e7');
      return { av, nm, mem };
    });
    const tMem = s.cues.memory ?? s.start + 1.2;
    return (t) => {
      pop(hub, t, s.start, { d: .45, from: .4, dy: float(t, 5, 2.3) });
      pop(tg, t, s.start + .2, { from: .5 });
      cs.forEach((o, i) => {
        const a = s.start + .2 + i * .15;
        links[i].setAttribute('stroke-dashoffset', 1 - eo(prog(t, a, .35)));
        pop(o.av, t, a + .1, { d: .4, from: .3, dy: float(t, 5, 2.4, i * .3) });
        pop(o.nm, t, a + .2, { d: .3, from: .7, y: 10 });
        pop(o.mem, t, tMem - .1 + i * .12, { d: .42, from: .5, y: 30 });
        o.mem.style.setProperty('--g', t > tMem + i * .12 ? .3 + .3 * (1 - prog(t, tMem + .5, .8)) : 0);
      });
      walls.forEach((w, i) => { w.style.opacity = clamp((t - tMem - .3 - i * .1) / .3) * .7; });
    };
  };

  // ---- Night: the team at work while the city sleeps ---------------------------------------
  SCENES.night = (root, s) => {
    const P = s.props, X = CX, Y = 650;
    const rnd = rand(11);
    const stars = Array.from({ length: 40 }, () => { const e = el('div', 'c', null, root); const z = 3 + rnd() * 5; at(e, 80 + rnd() * 840, 260 + rnd() * 760, z, z); e.style.borderRadius = '50%'; e.style.background = '#fff'; e.ph = rnd(); return e; });
    const moon = el('div', 'c', '', root); at(moon, 770, 340, 170, 170);
    moon.style.cssText += ';overflow:hidden;border-radius:50%;background:radial-gradient(circle at 35% 35%, #fff7ed, #fdba74 60%, #f97316);box-shadow:0 0 60px rgba(255,160,90,.7),0 0 140px rgba(255,106,61,.35)';
    const bite = el('div', 'abs', '', moon); bite.style.cssText += ';left:52px;top:-18px;width:160px;height:160px;border-radius:50%;background:#0b0b0e';
    const ring = rings(root, X, Y, 230);
    const orbit = (P.orbit ?? ['calendar', 'heart', 'bulb']).map((i) => { const a = el('div', 'avatar', ICONS[i], root); at(a, 0, 0, 96, 96); return a; });
    const m = mark(root, 280); at(m, X, Y);
    const clock = el('div', 'c mono', P.time ?? '3:00 AM', root); at(clock, X, 960);
    clock.style.cssText += ';font-size:64px;font-weight:700;letter-spacing:.04em;padding:10px 34px;border-radius:24px;background:rgba(18,18,22,.9);border:2px solid rgba(255,106,61,.6);box-shadow:0 0 30px rgba(255,106,61,.35)';
    const tg = tag(root, P.tag ?? 'Working', X - 210, Y - 210);
    return (t) => {
      const lt = t - s.start;
      stars.forEach((e) => { e.style.opacity = clamp(lt / .4) * (.3 + .6 * (0.5 + .5 * Math.sin((t / 1.7 + e.ph) * 6.28))); });
      pop(moon, t, s.start + .05, { d: .6, from: .5, y: 60, dy: float(t, 6, 3) });
      ring(t, clamp(lt / .4));
      pop(m, t, s.start + .02, { d: .55, from: .2, dy: float(t, 10, 2.4) });
      m.draw(prog(t, s.start + .05, .8));
      orbit.forEach((a, i) => {
        const ang = (t * .5 + i / orbit.length) * Math.PI * 2, r = 290;
        a.style.left = X + Math.cos(ang) * r - 48 + 'px'; a.style.top = Y + Math.sin(ang) * r * .55 - 48 + 'px';
        const p = back(prog(t, s.start + .3 + i * .1, .4), 2.2);
        a.style.opacity = clamp(p * 3); a.style.transform = `scale(${p})`; a.style.zIndex = Math.sin(ang) > 0 ? 2 : 0;
      });
      m.style.zIndex = 1;
      pop(clock, t, s.start + .25, { d: .4, from: .6, y: 20 });
      const mins = Math.floor(lt * 7) % 60, mm = String(mins).padStart(2, '0');
      clock.textContent = (P.time ?? '3:00 AM').replace(':00', ':' + mm);
      pop(tg, t, s.cues.tag ?? s.start + .5, { rot: -7, rot0: -25, from: .3 });
    };
  };

  // ---- The scheduler: a weekday task at a set time --------------------------------------------
  SCENES.schedule = (root, s) => {
    const P = s.props, X = CX, Y = 625, Hd = 690;
    const c = card(root, X, Y, 840, Hd);
    txt(c, `${icn('calendar', 42, 'var(--accent)')}<span style="margin-left:14px">New task</span>`, 'left:40px;top:36px;font-size:40px;font-weight:800;display:flex;align-items:center');
    const name = txt(c, '', 'left:40px;right:40px;top:110px;height:80px;border-radius:18px;background:#0c0c0f;border:2.5px solid #3f3f46;display:flex;align-items:center;padding:0 24px;font-size:34px;font-weight:700');
    const prompt = txt(c, P.prompt ?? '', 'left:40px;right:40px;top:206px;font-size:26px;color:var(--dim);font-weight:500;line-height:1.3');
    const seg = txt(c, '', 'left:40px;top:288px;display:flex;gap:10px');
    ['Hourly', 'Daily', 'Weekly', 'Monthly'].forEach((n) => { const e = el('div', '', n, seg); e.style.cssText = `padding:10px 22px;border-radius:14px;font-size:26px;font-weight:700;${n === 'Weekly' ? 'background:#26262c;color:#fff' : 'color:#71717a'}`; });
    const days = txt(c, '', 'left:40px;top:370px;display:flex;gap:12px');
    const D = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((n) => { const e = el('div', '', n, days); e.style.cssText = 'width:94px;height:70px;border-radius:16px;display:grid;place-items:center;font-size:26px;font-weight:800;border:2.5px solid #3f3f46;color:#a1a1aa'; return e; });
    const time = txt(c, '', 'left:40px;top:466px;height:80px;width:260px;border-radius:18px;background:#0c0c0f;border:2.5px solid #3f3f46;display:flex;align-items:center;gap:14px;padding:0 22px;font-family:Mono;font-size:36px;font-weight:700');
    time.innerHTML = `${icn('clock', 34, '#a1a1aa')}<span>--:--</span>`;
    const sum = txt(c, P.summary ?? '', 'left:40px;right:40px;top:568px;padding:18px 22px;border-radius:16px;background:rgba(255,106,61,.12);border:2px solid rgba(255,106,61,.5);font-size:27px;font-weight:700;line-height:1.3');
    const lab = P.label ? note(root, P.label, X, Y + Hd / 2 + 46) : null;
    const tDays = s.cues.days ?? s.start + .9, tTime = s.cues.time ?? tDays + .9;
    return (t) => {
      pop(c, t, s.start, { d: .42, from: .65, y: 40, dy: float(t, 5, 2.6) });
      const n = Math.floor(clamp((t - s.start - .15) / .55) * P.name.length);
      name.innerHTML = P.name.slice(0, n) + (n < P.name.length ? '<span style="display:inline-block;width:3px;height:38px;background:#fff;margin-left:2px"></span>' : '');
      rise(prompt, t, s.start + .5, .3, 10);
      D.forEach((e, i) => {
        const wk = i >= 1 && i <= 5, at0 = tDays + (i - 1) * .08, lit = wk && t >= at0, q = prog(t, at0, .3);
        e.style.background = lit ? 'var(--accent)' : 'transparent'; e.style.borderColor = lit ? 'var(--accent)' : '#3f3f46';
        e.style.color = lit ? '#fff' : '#a1a1aa'; e.style.boxShadow = lit ? `0 0 ${10 + 24 * (1 - q)}px rgba(255,106,61,.7)` : 'none';
        e.style.transform = `scale(${lit ? 1 + .15 * Math.sin(q * Math.PI) : 1})`;
      });
      const on = t >= tTime;
      time.lastChild.textContent = on ? (P.time ?? '08:00') : '--:--';
      time.style.borderColor = on ? 'var(--accent)' : '#3f3f46';
      time.style.boxShadow = on ? `0 0 ${10 + 26 * (1 - prog(t, tTime, .4))}px rgba(255,106,61,.6)` : 'none';
      rise(sum, t, tTime + .25, .3, 12);
      c.style.setProperty('--g', on ? .25 + .5 * (1 - prog(t, tTime + .3, .8)) : .2);
      if (lab) showNote(lab, t, tTime + .4);
    };
  };

  // ---- Heartbeat: a pulse line, and the standing instructions it reads -------------------------
  SCENES.heartbeat = (root, s) => {
    const P = s.props, X = CX;
    const svg = svgLayer(root);
    const pts = []; for (let x = 80; x <= 920; x += 10) pts.push(x);
    const y0 = 420;
    const shape = (x) => { const u = ((x - 80) % 280) / 280; if (u > .4 && u < .46) return -26; if (u >= .46 && u < .52) return 120; if (u >= .52 && u < .58) return -150; if (u >= .58 && u < .64) return 40; return 0; };
    const d = pts.map((x, i) => `${i ? 'L' : 'M'}${x} ${y0 - shape(x)}`).join(' ');
    const base = svg.add('path', { d, fill: 'none', stroke: 'rgba(255,106,61,.22)', 'stroke-width': 5, 'stroke-linejoin': 'round' });
    const live = svg.add('path', { d, fill: 'none', stroke: '#ff6a3d', 'stroke-width': 7, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': '0.16 0.84' });
    live.style.filter = 'drop-shadow(0 0 10px rgba(255,106,61,.95))';
    const heart = el('div', 'c', '', root); at(heart, X, 280, 92, 92);
    heart.style.cssText += ';border-radius:50%;display:grid;place-items:center;background:#111114;border:3px solid rgba(255,106,61,.85);color:var(--accent);padding:20px;box-shadow:0 0 30px rgba(255,106,61,.5)';
    heart.innerHTML = ICONS.heart;
    const c = card(root, X, 790, 800, 330);
    txt(c, `${icn('book', 36, 'var(--accent)')}<span style="margin-left:14px">${P.file ?? 'HEARTBEAT.md'}</span>`, 'left:40px;top:34px;font-family:Mono;font-size:34px;font-weight:700;display:flex;align-items:center');
    const lines = (P.lines ?? []).map((l, i) => txt(c, `<span style="color:var(--accent);margin-right:14px">-</span>${l}`, `left:40px;right:40px;top:${108 + i * 66}px;font-size:33px;font-weight:600;color:#e4e4e7;white-space:nowrap`));
    const tg = tag(root, P.tag ?? 'Every hour', X + 250, 630);
    return (t) => {
      const lt = t - s.start;
      base.style.opacity = clamp(lt / .3);
      live.setAttribute('stroke-dashoffset', -((lt * .55) % 1) + .16);
      live.style.opacity = clamp(lt / .3);
      const beat = (lt * 1.6) % 1, bq = beat < .15 ? Math.sin(beat / .15 * Math.PI) : 0;
      pop(heart, t, s.start, { d: .4, from: .3, scale: 1 + .22 * bq });
      pop(c, t, s.start + .1, { d: .42, from: .65, y: 40, dy: float(t, 5, 2.6) });
      lines.forEach((e, i) => rise(e, t, s.start + .45 + i * .3, .28, 12));
      pop(tg, t, s.cues.tag ?? s.start + .6, { rot: -6, rot0: -22, from: .3 });
    };
  };

  // ---- Cortex ideas: brainstorms appear, then each gets its score --------------------------------
  SCENES.ideas = (root, s) => {
    const P = s.props, X = CX, items = P.items;
    const head = tag(root, P.head ?? 'Cortex · Ideas', X, 345, 'ghost'); head.style.fontSize = '32px';
    const cards = items.map((it, i) => {
      const y = 520 + i * 220, c = card(root, X, y, 840, 186, 26);
      txt(c, `<span style="display:inline-grid;place-items:center;width:66px;height:66px;border-radius:18px;background:#1d1d22;color:var(--accent);padding:15px">${ICONS.bulb}</span>`, 'left:30px;top:30px');
      txt(c, it.title, 'left:120px;right:190px;top:30px;font-size:35px;font-weight:800;line-height:1.15;letter-spacing:-.02em');
      txt(c, it.sub ?? '', 'left:120px;right:190px;top:116px;font-size:24px;color:var(--dim);font-weight:600;white-space:nowrap;overflow:hidden');
      const box = txt(c, '', 'right:30px;top:24px;width:136px;height:136px');
      const ring = el('div', '', '', box); ring.style.cssText = 'position:absolute;inset:0;border-radius:50%';
      const num = el('div', '', '', box); num.style.cssText = 'position:absolute;inset:0;display:grid;place-items:center;font-size:40px;font-weight:900;letter-spacing:-.04em;color:#fff';
      const rec = txt(c, it.rec ?? '', `right:44px;top:142px;padding:3px 12px;border-radius:999px;font-size:19px;font-weight:800;text-transform:uppercase;letter-spacing:.06em;${it.score >= 7 ? 'background:var(--accent);color:#fff' : 'background:#26262c;color:#a1a1aa'}`);
      return { c, ring, num, rec, it };
    });
    const lab = P.label ? note(root, P.label, X, 520 + items.length * 220 - 50) : null;
    const tS = s.cues.score ?? s.start + 1.2;
    return (t) => {
      pop(head, t, s.start, { from: .5 });
      cards.forEach((o, i) => {
        pop(o.c, t, s.start + .15 + i * .25, { d: .42, from: .6, y: 40, dy: float(t, 5, 2.6, i * .3) });
        const a = tS + i * .35, q = eo(prog(t, a, .6)), sc = o.it.score;
        const good = sc >= 7, col = good ? '255,106,61' : '161,161,170';
        o.ring.style.background = `conic-gradient(rgba(${col},1) ${q * sc * 36}deg, #26262c 0deg)`;
        o.ring.style.webkitMaskImage = 'radial-gradient(closest-side, transparent 76%, #000 77%)';
        o.ring.style.opacity = t < a ? .35 : 1;
        o.num.textContent = t < a ? '' : `${Math.max(1, Math.round(sc * q))}/10`;
        o.c.style.setProperty('--g', good && t > a + .5 ? .4 + .3 * Math.sin(t * 5) : .12);
        o.c.style.opacity = !good && t > a + .7 ? 1 - .35 * prog(t, a + .7, .4) : o.c.style.opacity;
        o.rec.style.opacity = prog(t, a + .5, .25);
      });
      if (lab) showNote(lab, t, tS + .6);
    };
  };

  // ---- People and their agents, row by row -----------------------------------------------------
  SCENES.pairs = (root, s) => {
    const P = s.props, rows = P.pairs;
    const svg = svgLayer(root);
    const R = rows.map((r, i) => {
      const y = 400 + i * 240;
      const pc = personCard(root, r.person, 235, y, 310);
      const ac = agentCard(root, r.agent, 712, y, 376);
      const ln = svg.add('line', { x1: 390, y1: y, x2: 524, y2: y, stroke: '#ff6a3d', 'stroke-width': 5, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 });
      ln.style.filter = 'drop-shadow(0 0 8px rgba(255,106,61,.9))';
      const own = el('div', 'c', 'owns', root); at(own, 457, y - 30); own.style.cssText += ';font-size:24px;font-weight:800;color:var(--accent);letter-spacing:.06em;text-transform:uppercase';
      return { pc, ac, ln, own };
    });
    return (t) => {
      R.forEach((o, i) => {
        const a = s.cues['p' + i] ?? s.start + .1 + i * .35;
        pop(o.pc, t, a, { d: .4, from: .4, y: 20, dy: float(t, 5, 2.6, i * .3) });
        o.ln.setAttribute('stroke-dashoffset', 1 - eo(prog(t, a + .2, .3)));
        pop(o.own, t, a + .3, { d: .3, from: .6, y: 8 });
        const q = pop(o.ac, t, a + .35, { d: .42, from: .3, y: 20, dy: float(t, 6, 2.6, i * .3 + .2) });
        o.ac.style.setProperty('--g', q > 0 ? Math.max(.25, 1 - prog(t, a + .6, .6)) : 0);
      });
    };
  };

  // ---- Inviting a teammate: an email, a role, a one-time link ----------------------------------
  function qrSvg(seed, n = 21, size = 150) {
    const rnd = rand(seed), u = size / n; let r = '';
    const finder = (x, y) => `<rect x="${x * u}" y="${y * u}" width="${7 * u}" height="${7 * u}" fill="#111"/><rect x="${(x + 1) * u}" y="${(y + 1) * u}" width="${5 * u}" height="${5 * u}" fill="#f4f4f5"/><rect x="${(x + 2) * u}" y="${(y + 2) * u}" width="${3 * u}" height="${3 * u}" fill="#111"/>`;
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      if ((x < 8 && y < 8) || (x > n - 9 && y < 8) || (x < 8 && y > n - 9)) continue;
      if (rnd() < .48) r += `<rect x="${x * u}" y="${y * u}" width="${u + .3}" height="${u + .3}" fill="#111"/>`;
    }
    return `<svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" style="display:block">${r}${finder(0, 0)}${finder(n - 7, 0)}${finder(0, n - 7)}</svg>`;
  }
  SCENES.invite = (root, s) => {
    const P = s.props, X = CX, Y = 620, Hd = 640;
    const c = card(root, X, Y, 840, Hd);
    txt(c, `${icn('users', 44, 'var(--accent)')}<span style="margin-left:14px">Invite a teammate</span>`, 'left:40px;top:36px;font-size:40px;font-weight:800;display:flex;align-items:center');
    txt(c, 'Email', 'left:40px;top:118px;font-size:26px;color:var(--dim);font-weight:600');
    const em = txt(c, '', 'left:40px;right:40px;top:158px;height:80px;border-radius:18px;background:#0c0c0f;border:2.5px solid #3f3f46;display:flex;align-items:center;padding:0 24px;font-size:32px;font-weight:600');
    const roles = txt(c, '', 'left:40px;top:266px;display:flex;gap:12px');
    ['Member', 'Admin'].forEach((n, i) => { const e = el('div', '', n, roles); e.style.cssText = `padding:12px 26px;border-radius:14px;font-size:28px;font-weight:700;${i ? 'color:#71717a;border:2px solid #3f3f46' : 'background:#26262c;color:#fff;border:2px solid #52525b'}`; });
    const btn = txt(c, 'Invite', 'right:40px;top:262px;width:200px;height:66px;border-radius:16px;background:var(--accent);color:#fff;display:grid;place-items:center;font-size:30px;font-weight:800');
    const res = txt(c, '', 'left:40px;right:40px;top:370px;height:230px;border-radius:22px;background:#0f0f12;border:2.5px solid rgba(255,106,61,.6);display:flex;align-items:center;gap:30px;padding:0 30px');
    res.innerHTML = `<div style="width:170px;height:170px;border-radius:14px;background:#f4f4f5;display:grid;place-items:center;flex:none">${qrSvg(5, 21, 150)}</div>`
      + `<div><div style="font-size:34px;font-weight:800">${icn('link', 34, 'var(--accent)')}<span style="margin-left:12px">Invite link ready</span></div>`
      + `<div class="mono" style="font-size:24px;color:#a1a1aa;margin-top:12px">${P.link ?? 'Single use. She sets her own password.'}</div></div>`;
    const tg = P.tag ? tag(root, P.tag, X + 250, Y - Hd / 2 - 24) : null;
    const tLink = s.cues.link ?? s.start + 1.4;
    return (t) => {
      pop(c, t, s.start, { d: .42, from: .65, y: 40, dy: float(t, 5, 2.6) });
      const t0 = s.start + .15, n = Math.floor(clamp((t - t0) / Math.max(.4, tLink - .45 - t0)) * P.email.length);
      em.innerHTML = P.email.slice(0, n) + (n < P.email.length && t > t0 ? '<span style="display:inline-block;width:3px;height:38px;background:#fff;margin-left:2px"></span>' : '');
      const press = prog(t, tLink - .25, .1) * (1 - prog(t, tLink - .1, .12));
      btn.style.transform = `scale(${1 - .08 * press})`;
      btn.innerHTML = t >= tLink ? icn('check', 34) : 'Invite';
      const q = rise(res, t, tLink, .35, 24);
      res.style.boxShadow = q > 0 ? `0 0 ${40 * (1 - prog(t, tLink + .3, .8)) + 8}px rgba(255,106,61,.45)` : 'none';
      if (tg) pop(tg, t, s.cues.tag ?? tLink + .2, { rot: -6, rot0: -22, from: .3 });
    };
  };

  // ---- Agent access: give a person a seat (owner of an agent) ------------------------------------
  SCENES.seat = (root, s) => {
    const P = s.props, X = CX, Y = 630, rows = P.rows, Hd = 190 + rows.length * 120;
    const c = card(root, X, Y, 840, Hd);
    txt(c, `${icn('key', 40, 'var(--accent)')}<span style="margin-left:14px">Agent access</span>`, 'left:40px;top:36px;font-size:40px;font-weight:800;display:flex;align-items:center');
    txt(c, '<span style="width:330px;display:inline-block">AGENT</span><span>OWNER</span>', 'left:40px;top:112px;font-size:22px;font-weight:800;letter-spacing:.08em;color:#71717a');
    const rs = rows.map((r, i) => {
      const top = 160 + i * 120;
      const row = txt(c, '', `left:24px;right:24px;top:${top}px;height:104px;border-radius:20px;display:flex;align-items:center;padding:0 16px`);
      row.innerHTML = `<div style="width:330px;display:flex;align-items:center;gap:16px"><span style="display:inline-grid;place-items:center;width:62px;height:62px;border-radius:50%;background:#111114;border:3px solid rgba(255,106,61,.85);color:var(--accent);padding:14px;flex:none">${ICONS[r.icon]}</span><div><div style="font-size:33px;font-weight:800">${r.agent}</div><div style="font-size:22px;color:var(--dim);font-weight:600">${r.role}</div></div></div><div class="own" style="flex:1"></div>`;
      return { row, own: row.querySelector('.own'), r };
    });
    const who = (o) => `<div style="display:flex;align-items:center;gap:14px"><span style="display:inline-grid;place-items:center;width:54px;height:54px;border-radius:50%;background:#f4f4f5;color:#111;font-size:22px;font-weight:800;flex:none">${initials(o)}</span><span style="font-size:30px;font-weight:700">${o}</span><span style="padding:4px 12px;border-radius:999px;border:2px solid var(--accent);color:var(--accent);font-size:18px;font-weight:800;letter-spacing:.06em">OWNER</span></div>`;
    const tSeat = s.cues.seat ?? s.start + 1.2;
    return (t) => {
      pop(c, t, s.start, { d: .42, from: .65, y: 40, dy: float(t, 5, 2.6) });
      rs.forEach((o, i) => {
        rise(o.row, t, s.start + .3 + i * .15, .28, 14);
        const pending = o.r.pending, on = !pending || t >= tSeat;
        o.own.innerHTML = on ? who(o.r.owner) : '<span style="font-size:28px;font-weight:700;color:var(--accent)">Set an owner</span>';
        if (pending) {
          const q = prog(t, tSeat, .5);
          o.row.style.background = on ? `rgba(255,106,61,${.16 - .06 * q})` : 'transparent';
          o.row.style.boxShadow = on ? `inset 0 0 0 2.5px rgba(255,106,61,${.9 - .4 * q}), 0 0 ${30 * (1 - q)}px rgba(255,106,61,.5)` : 'none';
          o.own.style.transform = on ? `scale(${1 + .12 * Math.sin(q * Math.PI)})` : 'none'; o.own.style.transformOrigin = '0 50%';
        } else o.row.style.opacity = Math.min(+o.row.style.opacity, .75);
      });
    };
  };

  // ---- The org chart: people on top, the agents they own below -----------------------------------
  SCENES.orgchart = (root, s) => {
    const P = s.props, xs = [215, 500, 785], yp = 400, ya = 780;
    const svg = svgLayer(root);
    const node = (o, x, y, human) => {
      const c = card(root, x, y, 262, 120, 22);
      const av = human
        ? `<span style="display:inline-grid;place-items:center;width:66px;height:66px;border-radius:50%;background:#f4f4f5;color:#111;font-size:26px;font-weight:800;flex:none">${initials(o.name)}</span>`
        : `<span style="display:inline-grid;place-items:center;width:66px;height:66px;border-radius:50%;background:#111114;border:3px solid rgba(255,106,61,.85);color:var(--accent);padding:15px;flex:none">${ICONS[o.icon]}</span>`;
      txt(c, `${av}<div style="min-width:0"><div style="font-size:${human ? 29 : 31}px;font-weight:800;white-space:nowrap">${o.name}</div><div style="font-size:21px;color:var(--dim);font-weight:600;white-space:nowrap">${o.role}</div></div>`, 'left:20px;right:12px;top:0;bottom:0;display:flex;align-items:center;gap:16px');
      return c;
    };
    const links = xs.map((x) => svg.add('path', { d: `M${x} ${yp + 60} C ${x} ${yp + 180}, ${x} ${ya - 180}, ${x} ${ya - 60}`, fill: 'none', stroke: '#ff6a3d', 'stroke-width': 4, 'stroke-dasharray': '10 10', 'stroke-linecap': 'round' }));
    const talk = svg.add('path', { d: `M${xs[2] - 131} ${ya + 40} C ${xs[2] - 200} ${ya + 150}, ${xs[1] + 69} ${ya + 150}, ${xs[1] + 131} ${ya + 40}`, fill: 'none', stroke: '#e4e4e7', 'stroke-width': 4, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 });
    const ppl = P.people.map((o, i) => node(o, xs[i], yp, true));
    const ags = P.agents.map((o, i) => node(o, xs[i], ya, false));
    const ttl = tag(root, `${icn('org', 34)}<span style="margin-left:10px">Org chart</span>`, CX, 270, 'ghost');
    const tLinks = s.cues.links ?? s.start + .9, tTalk = s.cues.talk ?? Infinity;
    return (t) => {
      pop(ttl, t, s.start, { from: .5 });
      ppl.forEach((c, i) => pop(c, t, s.start + .1 + i * .12, { d: .4, from: .5, y: 20, dy: float(t, 5, 2.6, i * .3) }));
      ags.forEach((c, i) => {
        pop(c, t, tLinks - .2 + i * .15, { d: .4, from: .5, y: 20, dy: float(t, 5, 2.6, i * .3 + .2) });
        c.style.setProperty('--g', t > tLinks + i * .15 ? .3 + .4 * (1 - prog(t, tLinks + .5, .8)) : .1);
      });
      links.forEach((l, i) => { l.style.opacity = clamp((t - tLinks - i * .15) / .3); l.setAttribute('stroke-dashoffset', -t * 30); });
      talk.setAttribute('stroke-dashoffset', 1 - eo(prog(t, tTalk, .4)));
      talk.style.opacity = t >= tTalk ? 1 : 0;
    };
  };

  // ---- Agent asks agent on a person's behalf, and brings the answer back -------------------------
  SCENES.relay = (root, s) => {
    const P = s.props;
    const H = { x: CX, y: 340 }, A = { x: 255, y: 760 }, B = { x: 745, y: 760 };
    const svg = svgLayer(root);
    const line = (p, q) => { const l = svg.add('line', { x1: p.x, y1: p.y, x2: q.x, y2: q.y, stroke: 'rgba(255,106,61,.3)', 'stroke-width': 5, 'stroke-linecap': 'round' }); return l; };
    const lHA = line(H, A), lAB = line(A, B);
    const pc = personCard(root, P.person, H.x, H.y, 330);
    const ac = agentCard(root, P.from, A.x, A.y, 362), bc = agentCard(root, P.to, B.x, B.y, 362);
    const bubble = (html, x, y, accent) => {
      const e = el('div', 'c', html, root); at(e, x, y);
      e.style.cssText += `;padding:18px 26px;border-radius:24px;font-size:31px;font-weight:700;white-space:nowrap;z-index:3;${accent ? 'background:var(--accent);color:#fff;box-shadow:0 0 30px rgba(255,106,61,.6)' : 'background:var(--card);border:2px solid #3f3f46;box-shadow:0 20px 40px -10px rgba(0,0,0,.8)'}`;
      return e;
    };
    const m1 = bubble(P.m1, 330, 545, false), m2 = bubble(P.m2, CX, 640, false), m3 = bubble(P.m3, CX, 895, true);
    const m4 = bubble(`${icn('check', 30)}<span style="margin-left:10px">${P.m4}</span>`, 640, 545, true);
    const tAsk = s.cues.ask ?? s.start + 1, tRep = s.cues.reply ?? tAsk + .9, tBack = s.cues.back ?? tRep + .9;
    const show = (e, a, b) => { pop(e, t0, a, { d: .35, from: .5, y: 20 }); if (t0 > b) e.style.opacity = 1 - prog(t0, b, .2); };
    let t0 = 0;
    return (t) => {
      t0 = t;
      pop(pc, t, s.start, { d: .4, from: .5, y: 20, dy: float(t, 5, 2.6) });
      pop(ac, t, s.start + .12, { d: .4, from: .5, y: 20, dy: float(t, 5, 2.6, .3) });
      pop(bc, t, s.start + .24, { d: .4, from: .5, y: 20, dy: float(t, 5, 2.6, .6) });
      const glow = (l, a, b) => { const on = t >= a && t < b; l.setAttribute('stroke', on ? '#ff6a3d' : 'rgba(255,106,61,.3)'); l.style.filter = on ? 'drop-shadow(0 0 10px rgba(255,106,61,.9))' : ''; };
      glow(lHA, s.start + .3, tAsk); glow(lAB, tAsk, tBack);
      if (t >= tBack) glow(lHA, tBack, Infinity);
      show(m1, s.start + .3, tAsk - .1);
      show(m2, tAsk, tRep + .6);
      show(m3, tRep, tBack - .05);
      show(m4, tBack, Infinity);
      ac.style.setProperty('--g', (t > s.start + .4 && t < tAsk + .3) || t > tBack - .2 ? .7 : .15);
      bc.style.setProperty('--g', t > tAsk + .2 && t < tBack ? .7 : .15);
      pc.style.setProperty('--g', t > tBack ? .5 + .4 * Math.sin(t * 6) : .15);
    };
  };

  // ---- Each person's own view: only the agents they were given ------------------------------------
  SCENES.onlymine = (root, s) => {
    const P = s.props;
    const panel = (v, x) => {
      const c = card(root, x, 650, 400, 600);
      txt(c, `<span style="display:inline-grid;place-items:center;width:62px;height:62px;border-radius:50%;background:#f4f4f5;color:#111;font-size:24px;font-weight:800">${initials(v.name)}</span><span style="margin-left:16px">${v.name}</span>`, 'left:30px;top:30px;font-size:33px;font-weight:800;display:flex;align-items:center;white-space:nowrap');
      txt(c, 'AGENTS', 'left:30px;top:124px;font-size:21px;font-weight:800;letter-spacing:.1em;color:#71717a');
      const mine = txt(c, `<span style="display:inline-grid;place-items:center;width:58px;height:58px;border-radius:50%;background:#111114;border:3px solid rgba(255,106,61,.85);color:var(--accent);padding:13px;flex:none">${ICONS[v.icon]}</span><span>${v.agent}</span>`, 'left:20px;right:20px;top:166px;height:96px;border-radius:20px;display:flex;align-items:center;gap:18px;padding:0 16px;font-size:33px;font-weight:800;background:rgba(255,106,61,.14);box-shadow:inset 0 0 0 2.5px rgba(255,106,61,.7)');
      const locks = [0, 1].map((k) => txt(c, `${icn('lock', 30, '#71717a')}<span style="flex:1;height:22px;border-radius:11px;background:#26262c"></span>`, `left:20px;right:20px;top:${290 + k * 100}px;height:80px;border-radius:20px;display:flex;align-items:center;gap:18px;padding:0 22px;border:2px dashed #3f3f46`));
      txt(c, v.note ?? 'No admin pages', 'left:30px;right:30px;top:508px;font-size:24px;color:var(--dim);font-weight:600');
      return { c, mine, locks };
    };
    const V = P.views.map((v, i) => panel(v, i ? 720 : 280));
    const tOnly = s.cues.only ?? s.start + 1;
    return (t) => {
      V.forEach((o, i) => {
        pop(o.c, t, s.start + i * .15, { d: .42, from: .55, y: 40, dy: float(t, 5, 2.6, i * .4) });
        rise(o.mine, t, s.start + .3 + i * .15, .28, 12);
        o.locks.forEach((l, k) => { const q = rise(l, t, tOnly + k * .12 + i * .1, .25, 10); l.style.opacity = q ? .3 + .6 * eo(q) : 0; });
        o.c.style.setProperty('--g', t > tOnly ? .3 + .3 * (1 - prog(t, tOnly + .4, .8)) : .12);
      });
    };
  };
})();
