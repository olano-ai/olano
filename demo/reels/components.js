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
    const orbit = [{ i: 'trend' }, { i: 'headset' }, { i: 'ledger' }].map((o) => { const a = el('div', 'avatar', ICONS[o.i], root); at(a, 0, 0, 96, 96); return a; });
    const m = mark(root, 330); at(m, X, Y);
    const tg = tag(root, s.props.tag ?? 'AI team', X + 190, Y - 205);
    const team = s.cues.team ?? s.start + 1;
    return (t) => {
      const lt = t - s.start;
      ring(t, clamp(lt / .4));
      glow.style.opacity = .7 + .3 * Math.sin(t * 3);
      pop(m, t, s.start + .05, { d: .55, from: .2, dy: float(t, 12, 2.4) });
      m.draw(prog(t, s.start + .1, .9));
      pop(tg, t, Math.max(s.start + .45, team - .15), { rot: -7, rot0: -25, from: .3 });
      orbit.forEach((a, i) => {
        const ang = (t * .55 + i / 3) * Math.PI * 2, r = 300;
        a.style.left = X + Math.cos(ang) * r - 48 + 'px'; a.style.top = Y + Math.sin(ang) * r * .62 - 48 + 'px';
        const p = back(prog(t, team + i * .1, .4), 2.2);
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
    el('div', 'abs', `<span style="display:inline-flex;width:46px;height:46px;color:var(--accent);vertical-align:-10px;margin-right:14px">${ICONS.shield}</span>Approval needed`, c)
      .style.cssText = 'left:40px;top:38px;font-size:34px;font-weight:800;color:var(--accent);letter-spacing:-.01em';
    const who = el('div', 'abs', '', c); who.style.cssText = 'left:40px;top:118px;display:flex;align-items:center;gap:18px;font-size:32px;color:var(--dim);font-weight:600';
    const av = el('div', 'avatar', ICONS.ledger, who); av.style.position = 'relative'; av.style.width = av.style.height = '62px';
    el('div', '', `<b style="color:#fff">${s.props.agent}</b> · ${s.props.role} asks`, who);
    el('div', 'abs', s.props.action, c).style.cssText = 'left:40px;top:208px;font-size:66px;font-weight:800;letter-spacing:-.04em';
    el('div', 'abs', `<span style="display:inline-flex;width:36px;height:36px;vertical-align:-8px;margin-right:12px">${ICONS.mail}</span>${s.props.detail}`, c)
      .style.cssText = 'left:40px;top:300px;font-size:32px;color:var(--dim);font-weight:500';
    const btn = (label, x, primary) => {
      const b = el('div', 'abs', label, c);
      b.style.cssText = `left:${x}px;top:${Hd - 130}px;width:340px;height:96px;border-radius:22px;display:grid;place-items:center;font-size:38px;font-weight:800;`
        + (primary ? 'background:var(--accent);color:#fff;box-shadow:0 0 30px rgba(255,106,61,.55)' : 'border:3px solid #3f3f46;color:#d4d4d8');
      return b;
    };
    btn('Reject', 40, false);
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
})();
