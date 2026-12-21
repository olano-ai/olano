// Scene library for the reels. Each scene is `SCENES.<name> = (el, scene, timeline) => update(t)`:
// it builds its DOM once into `el` and returns a function that draws the state at absolute time t.
// `scene.start`, `scene.end`, `scene.cues` (absolute times) and `scene.props` (the rest of the
// script's scene entry) are its inputs. Use window.R (reel.html) for easing and placement.
//
// Coordinates are DESIGN pixels: the stage scales every scene by 1.2 around (500, 650), so keep
// graphics inside x 152..848, y 242..1058 (BOX), which lands on x 87..923, y 255..1235 of the video
// (the camera's punch-ins take up the rest of the safe area, x 70..940, y 235..1255); the caption band
// sits below and the platform buttons on the right. Type here is 1.2 times larger on screen: nothing
// under 24px, so nothing under about 28px in the video.
//
// One rule for every scene: a graphic never spells out the words the caption is showing at that
// moment. Either the graphic shows something complementary, or the script hides that caption (`~`).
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
    cpu: I('<rect x="6" y="6" width="12" height="12" rx="2.5"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2.5v3.5M15 2.5v3.5M9 18v3.5M15 18v3.5M2.5 9H6M2.5 15H6M18 9h3.5M18 15h3.5"/>'),
    cloud: I('<path d="M6.5 19a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 17.6 8.6 5.2 5.2 0 0 1 17.5 19z"/>'),
    folder: I('<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5h4.6l2 2.5h8.4A1.5 1.5 0 0 1 21 9v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18z"/>'),
    file: I('<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>'),
    laptop: I('<rect x="4" y="5" width="16" height="11" rx="1.8"/><path d="M2 19.5h20"/>'),
    server: I('<rect x="3.5" y="4" width="17" height="6.5" rx="1.8"/><rect x="3.5" y="13.5" width="17" height="6.5" rx="1.8"/><path d="M7 7.25h.01M7 16.75h.01M11 7.25h6M11 16.75h6"/>'),
    chevron: I('<path d="M6 9.5l6 6 6-6"/>', 'stroke-width="3"'),
    disk: I('<path d="M4.5 13L7 5h10l2.5 8"/><rect x="3" y="13" width="18" height="6.5" rx="2"/><path d="M7 16.25h.01M11 16.25h6"/>'),
    org: I('<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/>'),
    film: I('<rect x="3" y="3.5" width="18" height="17" rx="2.5"/><path d="M7.5 3.5v17M16.5 3.5v17M3 8h4.5M3 12h4.5M3 16h4.5M16.5 8H21M16.5 12H21M16.5 16H21"/>'),
    play: I('<path d="M8 5.5v13l10.5-6.5z"/>'),
  };
  const icon = (name, size, parent, cls = '') => { const e = el('div', 'icon ' + cls, ICONS[name], parent); e.style.width = e.style.height = size + 'px'; return e; };

  // ---- layout box and shared pieces ---------------------------------------------------------------
  const BOX = { l: 152, r: 848, t: 242, b: 1058, w: 696 };
  /** Places a centred element at x (and y), pushed back inside the box if its width would leave it. */
  const keepIn = (e, x, y) => {
    const h = e.offsetWidth / 2;
    e.style.left = (h * 2 >= BOX.w ? CX : clamp(x, BOX.l + h, BOX.r - h)) + 'px';
    if (y != null) e.style.top = y + 'px';
  };

  // ---- the Olano mark: the orange network on a white tile ----------------------------------------
  function mark(parent, size) {
    const e = el('div', 'c mark', '<div class="tile"></div>', parent);
    // Parse the logo as SVG (no string surgery): the parser drops comments, and only the <svg>
    // element itself is inserted.
    const logo = new DOMParser().parseFromString(window.LOGO, 'image/svg+xml').documentElement;
    e.querySelector('.tile').appendChild(document.importNode(logo, true));
    e.style.width = e.style.height = size + 'px';
    const svg = e.querySelector('svg'), g = svg.querySelector('g');
    if (size < 240) g.setAttribute('stroke-width', size < 150 ? 13 : 10);      // optical size: the thin lines must survive at a small tile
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
    for (let i = 0; i < n; i++) { const e = el('div', 'c', null, parent); at(e, x, y, r * 2, r * 2); e.style.borderRadius = '50%'; e.style.border = '5px solid rgba(255,106,61,.8)'; out.push(e); }
    return (t, a = 1) => out.forEach((e, i) => {
      const q = ((t / 1.8 + i / n) % 1);
      e.style.opacity = (1 - q) * .7 * a; e.style.transform = `translate(-50%,-50%) scale(${.55 + q * .75})`;
    });
  }

  // Agent card: avatar with a role icon, name, and a role only when the script gives one
  function agentCard(parent, a, x, y, w = 300, h = 140) {
    const c = el('div', 'card c', null, parent); at(c, x, y, w, h); c.style.borderRadius = '30px';
    const av = el('div', 'avatar', ICONS[a.icon], c); at(av, 18, (h - 100) / 2 - 2, 100, 100);
    const n = el('div', 'abs', a.name, c);
    n.style.cssText = `left:134px;top:${a.role ? (h - 100) / 2 + 2 : (h - 62) / 2 - 2}px;font-size:${a.role ? 40 : 46}px;font-weight:800;letter-spacing:-.03em;white-space:nowrap`;
    if (a.role) el('div', 'abs muted', a.role, c).style.cssText = `left:136px;top:${(h - 100) / 2 + 58}px;font-size:23px;font-weight:600;white-space:nowrap;letter-spacing:-.02em`;
    return c;
  }

  // ===============================================================================================
  // The opening picture of a reel: the mark with three icons in orbit. No words: the hook is the caption.
  SCENES.mascot = (root, s) => {
    const X = CX, Y = 650;
    const ring = rings(root, X, Y, 300);
    const glow = el('div', 'c', null, root); at(glow, X, Y, 860, 860);
    glow.style.background = 'radial-gradient(closest-side, rgba(255,106,61,.45), transparent)'; glow.style.borderRadius = '50%';
    const orbit = (s.props.orbit ?? ['trend', 'headset', 'ledger']).map((i) => { const a = el('div', 'avatar', ICONS[i], root); at(a, 0, 0, 124, 124); a.style.borderWidth = '5px'; return a; });
    const m = mark(root, 380); at(m, X, Y);
    return (t) => {
      const lt = t - s.start;
      ring(t, clamp(lt / .4));
      glow.style.opacity = .75 + .25 * Math.sin(t * 3);
      pop(m, t, s.start + .05, { d: .55, from: .2, dy: float(t, 12, 2.4), scale: 1 + .025 * Math.sin(t * 4.2) });
      m.draw(prog(t, s.start + .1, .9));
      orbit.forEach((a, i) => {
        const ang = (t * .62 + i / orbit.length) * Math.PI * 2;
        a.style.left = X + Math.cos(ang) * 286 - 62 + 'px'; a.style.top = Y + Math.sin(ang) * 326 - 62 + 'px';
        const p = back(prog(t, s.start + .3 + i * .1, .4), 2.2);
        a.style.opacity = clamp(p * 3); a.style.transform = `scale(${p * (1 + .08 * Math.sin(t * 5 + i * 2))})`;
        a.style.zIndex = Math.sin(ang) > 0 ? 2 : 0;
      });
      m.style.zIndex = 1;
    };
  };

  // A storefront inside a clock ring: the face fills and the 24/7 badge lands (the script hides that caption)
  SCENES.business = (root, s) => {
    const X = CX, Y = 600, RR = 250;
    const svg = svgLayer(root);
    const ticks = [];
    for (let i = 0; i < 48; i++) {
      const a = i / 48 * Math.PI * 2 - Math.PI / 2, long = i % 4 === 0;
      ticks.push(svg.add('line', { x1: X + Math.cos(a) * (RR - (long ? 34 : 20)), y1: Y + Math.sin(a) * (RR - (long ? 34 : 20)), x2: X + Math.cos(a) * RR, y2: Y + Math.sin(a) * RR,
        stroke: '#5b5b68', 'stroke-width': long ? 9 : 6, 'stroke-linecap': 'round' }));
    }
    const ring = svg.add('circle', { cx: X, cy: Y, r: RR + 24, fill: 'none', stroke: 'rgba(255,106,61,.35)', 'stroke-width': 5 });
    const sweep = el('div', 'c', null, root); at(sweep, X, Y, RR * 2, RR * 2);
    sweep.style.borderRadius = '50%'; sweep.style.background = 'conic-gradient(from 0deg, rgba(255,106,61,.5), rgba(255,106,61,0) 80deg, transparent 360deg)';
    sweep.style.webkitMaskImage = 'radial-gradient(closest-side, transparent 58%, #000 59%)';
    const shop = el('div', 'c', `<svg viewBox="0 0 200 180" width="330" height="297" fill="none">
      <path d="M20 70h160v100H20z" fill="#1c1c25" stroke="#fff" stroke-width="6" stroke-linejoin="round"/>
      <path d="M12 30h176l-8 40H20z" fill="#fff"/>
      ${[0, 1, 2, 3, 4, 5, 6, 7].map((k) => `<path d="M${20 + k * 20} 70a10 10 0 0 0 20 0v-0" fill="${k % 2 ? '#fff' : '#ff6a3d'}"/>`).join('')}
      <rect x="36" y="92" width="62" height="48" rx="4" fill="#101016" stroke="#c9c9d3" stroke-width="5"/>
      <rect x="116" y="92" width="48" height="78" rx="4" fill="#101016" stroke="#c9c9d3" stroke-width="5"/>
      <circle cx="67" cy="116" r="13" fill="#ff6a3d"/><path d="M61 116l4.5 4.5 8-9" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
      <circle cx="154" cy="134" r="4" fill="#ff6a3d"/>
    </svg>`, root);
    at(shop, X, Y + 6); shop.style.filter = 'drop-shadow(0 0 30px rgba(255,106,61,.45))';
    const sun = icon('sun', 84, root, 'c'), moon = icon('moon', 74, root, 'c');
    sun.style.color = '#ff6a3d'; moon.style.color = '#fff';
    const badge = el('div', 'tag c', '24/7', root); at(badge, X, Y + RR + 128);
    badge.style.fontSize = '120px'; badge.style.fontWeight = '900'; badge.style.padding = '0 54px 4px'; badge.style.borderRadius = '40px'; badge.style.letterSpacing = '-.04em';
    const ring24 = s.cues.ring ?? s.start + 1.5;
    return (t) => {
      const lt = t - s.start;
      pop(shop, t, s.start + .05, { d: .4, from: .5, dy: float(t, 6, 2.2) });
      sweep.style.transform = `translate(-50%,-50%) rotate(${t * 260}deg)`;
      sweep.style.opacity = clamp(lt / .3);
      const fill = eo(prog(t, s.start + .15, Math.max(.5, ring24 - s.start)));
      ticks.forEach((k, i) => {
        const lit = i / 48 < fill;
        k.setAttribute('stroke', lit ? '#ff6a3d' : '#5b5b68');
        k.style.opacity = clamp(lt * 4 - i / 48);
        k.style.filter = lit ? 'drop-shadow(0 0 8px rgba(255,106,61,.95))' : '';
      });
      ring.setAttribute('stroke', `rgba(255,106,61,${.3 + .6 * fill * (0.75 + .25 * Math.sin(t * 8))})`);
      const ang = t * 1.6;
      sun.style.left = X + Math.cos(ang) * (RR + 50) + 'px'; sun.style.top = Y + Math.sin(ang) * (RR + 50) + 'px';
      moon.style.left = X + Math.cos(ang + Math.PI) * (RR + 50) + 'px'; moon.style.top = Y + Math.sin(ang + Math.PI) * (RR + 50) + 'px';
      sun.style.opacity = moon.style.opacity = clamp(lt / .4);
      pop(badge, t, ring24 - .05, { d: .4, from: .15, over: 3, rot: -4, rot0: -22, scale: 1 + .03 * Math.sin(t * 9) });
      badge.style.boxShadow = `0 0 ${50 + 30 * Math.sin(t * 6)}px rgba(255,106,61,.8), 0 14px 34px rgba(0,0,0,.5)`;
    };
  };

  // The name: the mark on its white tile, light rays, then the wordmark (the script hides the caption "Olano")
  SCENES.brand = (root, s) => {
    const X = CX, Y = 560;
    const rays = el('div', 'c', null, root); at(rays, X, Y, 1500, 1500);
    rays.style.background = 'repeating-conic-gradient(from 0deg, rgba(255,106,61,.24) 0deg 6deg, transparent 6deg 18deg)';
    rays.style.webkitMaskImage = 'radial-gradient(closest-side, #000 20%, transparent 70%)'; rays.style.borderRadius = '50%';
    const ring = rings(root, X, Y, 250, 2);
    const m = mark(root, 360); at(m, X, Y); m.draw(1);
    const name = el('div', 'c wordmark', 'olano<i>.ai</i>', root); at(name, X, Y + 330);
    name.style.cssText += ';font-size:150px;text-shadow:0 0 50px rgba(255,106,61,.4)';
    const tg = s.props.tag ? tag(root, s.props.tag, X + 200, Y - 235, 'ghost') : null;
    const nameT = s.cues.name ?? s.start + .4;
    return (t) => {
      rays.style.transform = `translate(-50%,-50%) rotate(${t * 16}deg) scale(${lerp(.6, 1, eo(prog(t, s.start, .5)))})`;
      rays.style.opacity = clamp((t - s.start) / .3);
      ring(t);
      pop(m, t, s.start + .02, { d: .4, from: .3, dy: float(t, 8, 2.4) });
      pop(name, t, nameT - .08, { d: .36, from: .5, y: 50, over: 2.8 });
      if (tg) { keepIn(tg, X + 200); pop(tg, t, s.cues.tag ?? s.start + .35, { rot: 6, rot0: 22 }); }
    };
  };

  // The team: three empty seats around the hub, each filled as its job is said. The card shows who
  // (a name and an icon); the caption says what the job is.
  const SEATS = [{ x: 304, y: 372 }, { x: 696, y: 372 }, { x: 500, y: 952 }];
  const HUB = { x: CX, y: 662 };
  const SEAT_W = 300, SEAT_H = 150;
  function teamLayout(root, agents) {
    const svg = svgLayer(root);
    const links = SEATS.map((p) => svg.add('line', { x1: HUB.x, y1: HUB.y, x2: p.x, y2: p.y, stroke: 'rgba(255,106,61,.85)', 'stroke-width': 7, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 }));
    const hubRing = el('div', 'c', null, root); at(hubRing, HUB.x, HUB.y, 270, 270);
    hubRing.style.borderRadius = '50%'; hubRing.style.border = '5px dashed rgba(255,106,61,.6)';
    const hub = mark(root, 200); at(hub, HUB.x, HUB.y); hub.draw(1);
    const cards = agents.map((a, i) => agentCard(root, { ...a, role: null }, SEATS[i].x, SEATS[i].y, SEAT_W, SEAT_H));
    return { svg, links, hub, hubRing, cards };
  }

  SCENES.agents = (root, s) => {
    const agents = s.props.agents;
    const slots = SEATS.map((p) => { const e = el('div', 'c', null, root); at(e, p.x, p.y, SEAT_W, SEAT_H); e.style.border = '4px dashed rgba(255,255,255,.3)'; e.style.borderRadius = '30px'; return e; });
    const dotLayer = el('div', 'abs', null, root);           // under the cards
    const L = teamLayout(root, agents);
    root.insertBefore(dotLayer, L.cards[0]);
    const dots = SEATS.map(() => { const d = el('div', 'c', null, root); at(d, 0, 0, 24, 24); d.style.borderRadius = '50%'; d.style.background = '#fff'; d.style.boxShadow = '0 0 18px 6px rgba(255,106,61,.95)'; dotLayer.appendChild(d); return d; });
    const times = ['sales', 'support', 'books'].map((k, i) => s.cues[k] ?? s.start + .6 + i * .5);
    return (t) => {
      const lt = t - s.start;
      pop(L.hub, t, s.start, { d: .36, from: .4, dy: float(t, 5, 2.3) });
      L.hubRing.style.transform = `translate(-50%,-50%) rotate(${t * 40}deg)`;
      L.hubRing.style.opacity = clamp(lt / .3);
      slots.forEach((e, i) => { e.style.opacity = clamp(lt / .25) * (t < times[i] ? .9 : 0); });
      L.cards.forEach((c, i) => {
        const p = pop(c, t, times[i] - .06, { d: .36, from: .2, y: 20, over: 2.8, dy: float(t, 6, 2.6, i * .3) });
        c.style.setProperty('--g', p > 0 ? Math.max(.3, 1 - prog(t, times[i] + .2, .6)) : 0);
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
    const direct = L.svg.add('line', { x1: A.x, y1: A.y, x2: B.x, y2: B.y, stroke: '#ff6a3d', 'stroke-width': 10, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 });
    direct.style.filter = 'drop-shadow(0 0 12px rgba(255,106,61,.95))';
    const bubble = (text) => { const e = el('div', 'card c', text, root); e.style.cssText += ';padding:22px 34px;font-size:40px;font-weight:700;white-space:nowrap;border-radius:30px;z-index:3'; return e; };
    const msg = bubble(s.props.message), rep = bubble(s.props.reply);
    rep.style.background = 'var(--accent)'; rep.style.color = '#fff'; rep.style.borderColor = '#fff';
    const replyT = s.cues.reply ?? s.start + .9;
    return (t) => {
      const lt = t - s.start;
      L.hub.style.opacity = .5; L.hubRing.style.opacity = .4; L.hub.style.transform = `translate(-50%,-50%) translateY(${float(t, 5, 2.3)}px)`;
      L.hubRing.style.transform = `translate(-50%,-50%) rotate(${t * 40}deg)`;
      L.links.forEach((l) => { l.style.opacity = .35; });
      L.cards.forEach((c, i) => {
        c.style.opacity = 1; c.style.transform = `translate(-50%,-50%) translateY(${float(t, 6, 2.6, i * .3)}px)`;
        const lit = (i === ai && t < replyT) || (i === bi && t >= s.start + .55);
        c.style.setProperty('--g', lit ? .6 + .4 * Math.sin(t * 9) : .15);
      });
      direct.setAttribute('stroke-dashoffset', 1 - eo(prog(lt, 0, .3)));
      const q = eo(prog(lt, .1, .45));
      keepIn(msg, lerp(A.x, 620, q), lerp(A.y + 110, 520, q));
      pop(msg, t, s.start + .05, { d: .3, from: .4, y: 0 });
      if (t > replyT) msg.style.opacity = 1 - prog(t, replyT, .15);
      const r = eo(prog(t, replyT, .4));
      keepIn(rep, lerp(B.x + 40, 560, r), lerp(B.y - 60, 800, r));
      pop(rep, t, replyT, { d: .3, from: .4, y: 0 });
    };
  };

  // Memory: a fact is written down and checked
  SCENES.memory = (root, s) => {
    const X = CX, Y = 650, Wd = BOX.w;
    const facts = [...(s.props.facts ?? []), s.props.fact];
    const c = el('div', 'card c', null, root); at(c, X, Y, Wd, 176 + facts.length * 134);
    const head = el('div', 'abs', '', c); head.style.cssText = 'left:40px;top:40px;right:40px;display:flex;align-items:center;gap:20px';
    const ic = icon('bookmark', 64, head); ic.style.color = 'var(--accent)';
    el('div', 'mono', 'MEMORY.md', head).style.cssText = 'font-size:46px;font-weight:700';
    const rows = facts.map((f, i) => {
      const r = el('div', 'abs', '', c); r.style.cssText = `left:34px;right:34px;top:${148 + i * 134}px;height:112px;border-radius:24px;display:flex;align-items:center;gap:22px;padding:0 24px;font-size:38px;font-weight:700;letter-spacing:-.025em;white-space:nowrap`;
      const dot = el('div', 'icon', ICONS.check, r); dot.style.cssText = 'width:56px;height:56px;border-radius:50%;flex:none;padding:11px;color:#fff';
      const tx = el('div', '', '', r);
      return { r, dot, tx, f, last: i === facts.length - 1 };
    });
    return (t) => {
      const lt = t - s.start;
      pop(c, t, s.start, { d: .34, from: .6, y: 30, dy: float(t, 6, 2.6) });
      rows.forEach((o, i) => {
        if (!o.last) {
          o.tx.textContent = o.f; o.r.style.color = 'var(--dim)'; o.dot.style.background = '#5b5b68';
          o.r.style.opacity = clamp(lt * 6 - i * .5); return;
        }
        const st = .12, cps = 34;
        o.tx.innerHTML = typed(o.f, lt, st, cps) + (lt < st + o.f.length / cps ? '<span style="display:inline-block;width:5px;height:44px;background:#fff;vertical-align:-8px;margin-left:4px"></span>' : '');
        const done = prog(lt, st + o.f.length / cps, .25);
        o.r.style.background = `rgba(255,106,61,${.18 + .12 * done})`; o.r.style.boxShadow = `inset 0 0 0 4px rgba(255,106,61,${.5 + .5 * done})`;
        o.r.style.color = '#fff';
        o.dot.style.background = done > 0 ? 'var(--accent)' : 'transparent'; o.dot.style.transform = `scale(${back(done, 3)})`;
        c.style.setProperty('--g', .3 + .7 * done * (1 - prog(lt, st + o.f.length / cps + .4, .5)));
      });
    };
  };

  // An approval card; a finger taps Approve
  SCENES.approval = (root, s) => {
    const P = s.props, X = CX, Y = P.sunrise ? 690 : 650, Wd = BOX.w;
    const sun = P.sunrise ? el('div', 'c', null, root) : null;
    if (sun) { at(sun, X, Y - 60, 1000, 1000); sun.style.cssText += ';border-radius:50%;background:radial-gradient(closest-side, rgba(255,200,130,.7), rgba(255,106,61,.3) 45%, transparent 70%)'; }
    const c = el('div', 'card c', null, root); at(c, X, Y, Wd);
    c.style.cssText += ';padding:40px;display:flex;flex-direction:column;gap:26px';
    el('div', '', `<span style="display:inline-flex;width:52px;height:52px;flex:none">${ICONS[P.titleIcon ?? 'shield']}</span>${P.title ?? 'Approval needed'}`, c)
      .style.cssText = 'font-size:40px;font-weight:800;color:var(--accent);display:flex;align-items:center;gap:16px';
    const who = el('div', '', '', c); who.style.cssText = 'display:flex;align-items:center;gap:18px;font-size:32px;color:var(--dim);font-weight:600;white-space:nowrap';
    const av = el('div', 'avatar', ICONS[P.avatar ?? 'ledger'], who); av.style.position = 'relative'; av.style.width = av.style.height = '72px'; av.style.flex = 'none';
    el('div', '', `<b style="color:#fff;font-weight:800">${P.agent}</b> · ${P.role}`, who);
    el('div', '', P.action, c).style.cssText = 'font-size:62px;font-weight:800;letter-spacing:-.04em;line-height:1.08';
    el('div', '', `<span style="display:inline-flex;width:40px;height:40px;flex:none">${ICONS[P.detailIcon ?? 'mail']}</span>${P.detail}`, c)
      .style.cssText = 'font-size:32px;color:var(--dim);font-weight:600;display:flex;align-items:center;gap:14px;margin-top:-10px';
    const btns = el('div', '', '', c); btns.style.cssText = 'display:flex;gap:22px;margin-top:6px';
    const btn = (label, primary) => {
      const b = el('div', '', label, btns);
      b.style.cssText = 'flex:1;height:108px;border-radius:26px;display:grid;place-items:center;font-size:42px;font-weight:800;'
        + (primary ? 'background:var(--accent);color:#fff;box-shadow:0 0 34px rgba(255,106,61,.6)' : 'border:4px solid var(--edge);color:#fff');
      return b;
    };
    btn(P.no ?? 'Reject', false);
    const ok = btn('Approve', true);
    const finger = el('div', 'c', null, root); at(finger, 0, 0, 104, 104);
    finger.style.cssText += ';border-radius:50%;background:rgba(255,255,255,.95);box-shadow:0 0 0 8px rgba(255,255,255,.28),0 12px 30px rgba(0,0,0,.6);z-index:4';
    const ripple = el('div', 'c', null, root); at(ripple, 0, 0, 170, 170);
    ripple.style.cssText += ';border-radius:50%;border:7px solid #fff;z-index:4';
    const tap = s.cues.tap ?? s.start + 1;
    return (t) => {
      const lt = t - s.start;
      pop(c, t, s.start, { d: .34, from: .55, y: 40, dy: float(t, 5, 2.6) });
      if (sun) { const q = eo(prog(t, s.start, 1.6)); sun.style.transform = `translate(-50%,-50%) translateY(${lerp(420, 0, q)}px) scale(${lerp(.6, 1, q)})`; sun.style.opacity = q; }
      const bx = X - c.offsetWidth / 2 + ok.offsetLeft + ok.offsetWidth / 2, by = Y - c.offsetHeight / 2 + ok.offsetTop + ok.offsetHeight / 2;
      const flo = float(t, 5, 2.6);
      const mv = eo(prog(t, tap - .5, .4));
      const away = eo(prog(t, tap + .16, .35));                 // presses, then gets out of the label's way
      finger.style.left = lerp(bx + 150, bx + 10, mv) + away * 60 + 'px'; finger.style.top = lerp(by + 170, by + 18 + flo, mv) + away * 130 + 'px';
      const down = prog(t, tap - .08, .08) * (1 - prog(t, tap + .1, .12));
      finger.style.opacity = clamp((t - (tap - .55)) / .15) * (1 - prog(t, tap + .3, .2));
      finger.style.transform = `translate(-50%,-50%) scale(${1 - .18 * down})`;
      const rp = prog(t, tap, .5);
      ripple.style.left = bx + 10 + 'px'; ripple.style.top = by + 18 + flo + 'px';
      ripple.style.opacity = t < tap ? 0 : (1 - rp) * .9; ripple.style.transform = `translate(-50%,-50%) scale(${.4 + rp * 1.4})`;
      const done = t >= tap;
      ok.innerHTML = done ? `<span style="display:inline-flex;width:64px;height:64px">${ICONS.check}</span>` : 'Approve';
      ok.style.transform = `scale(${1 - .06 * down + (done ? .1 * (1 - prog(t, tap, .3)) : 0)})`;
      c.style.setProperty('--g', done ? 1 - .6 * prog(t, tap + .2, .8) : .2 + .15 * Math.sin(lt * 7));
    };
  };

  // Where you talk to them: the dashboard (a real frame), the phone app (a real frame), messengers.
  // Icons only, no labels: the caption names each place as its icon lights.
  SCENES.channels = (root, s) => {
    const dash = el('div', 'card c', null, root); at(dash, 442, 462, 580, 401); dash.style.overflow = 'hidden'; dash.style.borderRadius = '24px';
    dash.innerHTML = `<img src="/assets/dashboard-chat.jpg" style="display:block;width:100%">`;
    const phone = el('div', 'c', `<div style="position:absolute;inset:11px;border-radius:40px;overflow:hidden;background:#000"><img src="/assets/phone-chat.jpg" style="width:100%;display:block"></div>`, root);
    at(phone, 706, 716, 276, 574);
    phone.style.cssText += ';border-radius:50px;background:linear-gradient(145deg,#6a6a70,#2a2a2e 45%,#4a4a50);box-shadow:0 0 0 4px var(--accent),0 0 60px rgba(255,106,61,.45),0 40px 80px -20px rgba(0,0,0,.9);z-index:2';
    const chans = ['monitor', 'phone', 'plane', 'bubble'];
    const row = chans.map((ic, i) => {
      const b = el('div', 'icon c', ICONS[ic], root); at(b, 202 + i * 104, 900, 94, 94);
      b.style.cssText += ';border-radius:28px;padding:20px;background:#15151c;border:4px solid var(--edge);color:var(--dim)';
      return b;
    });
    const tDash = s.cues.dashboard ?? s.start + .6, tPhone = s.cues.phone ?? s.start + 1.1, tTg = s.cues.telegram ?? s.start + 1.6;
    const lightAt = [tDash, tPhone, tTg, tTg + .3];
    return (t) => {
      pop(dash, t, Math.min(s.start + .05, tDash - .3), { d: .36, from: .7, y: 40, dy: float(t, 5, 2.8) });
      dash.style.setProperty('--g', t > tDash - .1 ? 1 - .7 * prog(t, tDash + .2, .6) : .1);
      pop(phone, t, tPhone - .12, { d: .36, from: .4, y: 80, rot: 4, rot0: 16, dy: float(t, 7, 2.4, .4) });
      row.forEach((b, i) => {
        const lit = t >= lightAt[i] - .05, q = prog(t, lightAt[i] - .05, .3);
        pop(b, t, s.start + .1 + i * .06, { d: .3, from: .5, y: 20, scale: lit ? 1 + .3 * (1 - eo(q)) * Math.sin(q * 6) : 1 });
        b.style.background = lit ? 'var(--accent)' : '#15151c';
        b.style.borderColor = lit ? '#fff' : 'var(--edge)';
        b.style.color = lit ? '#fff' : 'var(--dim)';
        b.style.boxShadow = lit ? `0 0 ${34 + 24 * (1 - q)}px rgba(255,106,61,.8)` : 'none';
      });
    };
  };

  // The repository card with a FREE sticker slapped on (the script hides the caption "free")
  SCENES.github = (root, s) => {
    const X = CX, Y = 772, Wd = BOX.w;
    const c = el('div', 'card c', null, root); at(c, X, Y, Wd);
    c.style.cssText += ';padding:40px;display:flex;flex-direction:column;gap:26px';
    const [owner, name] = (s.props.repo ?? 'olano-ai/olano').split('/');
    el('div', '', `<span style="display:inline-flex;width:54px;height:54px;color:var(--dim);flex:none">${ICONS.book}</span><span><span style="color:var(--dim);font-weight:600">${owner} /</span> ${name}</span>`, c)
      .style.cssText = `font-size:${Math.min(48, Math.floor(48 * 19 / (owner.length + name.length + 3)))}px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center;gap:16px;white-space:nowrap`;
    el('div', '', s.props.about ?? '', c).style.cssText = 'font-size:38px;line-height:1.25;color:#fff;font-weight:600';
    const lang = 'lang' in s.props ? s.props.lang : 'Python';           // `lang: null` leaves the language out
    el('div', '', `${lang ? `<span><span style="display:inline-block;width:24px;height:24px;border-radius:50%;background:#fff;margin-right:12px;vertical-align:-2px"></span>${lang}</span>` : ''}
      <span><span style="display:inline-flex;width:36px;height:36px;vertical-align:-8px;margin-right:10px">${ICONS.scale}</span>${s.props.license ?? 'MIT License'}</span>`, c)
      .style.cssText = 'display:flex;gap:40px;font-size:32px;color:var(--dim);font-weight:600';
    const btns = el('div', '', '', c); btns.style.cssText = 'display:flex;gap:18px;margin-top:6px';
    [['star', 'Star'], ['fork', 'Fork'], ['code', 'Code']].forEach(([ic, l], i) => {
      el('div', '', `<span style="display:inline-flex;width:38px;height:38px;flex:none">${ICONS[ic]}</span>${l}`, btns)
        .style.cssText = 'flex:1;height:92px;display:flex;align-items:center;justify-content:center;gap:12px;border-radius:22px;font-size:34px;font-weight:700;'
        + (i === 2 ? 'background:var(--accent);color:#fff' : 'border:4px solid var(--edge);color:#fff');
    });
    const SX = X + 96, SY = 412;
    const sticker = el('div', 'c', 'FREE', root); at(sticker, SX, SY);
    sticker.style.cssText += ';padding:0 50px 6px;background:var(--accent);color:#fff;font-size:150px;font-weight:900;letter-spacing:-.04em;border-radius:34px;'
      + 'border:9px solid #fff;box-shadow:0 0 70px rgba(255,106,61,.85),0 20px 40px rgba(0,0,0,.6);z-index:3';
    const conf = Array.from({ length: 22 }, (_, i) => { const d = el('div', 'c', null, root); at(d, 0, 0, 20, 20); d.style.borderRadius = i % 3 ? '50%' : '4px'; d.style.background = i % 2 ? 'var(--accent)' : '#fff'; d.style.zIndex = 2; return d; });
    const rnd = rand(42), dirs = conf.map(() => ({ a: rnd() * Math.PI * 2, v: 240 + rnd() * 240 }));
    const free = s.cues.free ?? s.start + .8;
    return (t) => {
      pop(c, t, s.start, { d: .36, from: .6, y: 50, dy: float(t, 6, 2.6) });
      c.style.setProperty('--g', t > free ? 1 - .5 * prog(t, free + .2, .8) : .25);
      const p = prog(t, free - .04, .28);
      sticker.style.opacity = t < free - .04 ? 0 : 1;
      sticker.style.transform = `translate(-50%,-50%) rotate(${lerp(-30, -9, eo(p))}deg) scale(${lerp(2.2, 1, eo(p)) + .12 * Math.sin(p * Math.PI) * (p < 1 ? 1 : 0)})`;
      const shake = t > free + .2 && t < free + .45 ? Math.sin((t - free) * 90) * 8 : 0;
      c.style.transform += ` translate(${shake}px, 0)`;
      conf.forEach((d, i) => {
        const q = prog(t, free + .16, .8), o = dirs[i];
        d.style.left = SX + Math.cos(o.a) * o.v * eo(q) + 'px'; d.style.top = SY + Math.sin(o.a) * o.v * eo(q) + 300 * q * q + 'px';
        d.style.opacity = t < free + .16 ? 0 : 1 - q;
      });
    };
  };

  // ===============================================================================================
  // Series 2: shared pieces for the feature reels (odds, label, sell, sleep, yours)

  const card = (root, x, y, w, h, r = 32) => { const c = el('div', 'card c', null, root); at(c, x, y, w, h); c.style.borderRadius = r + 'px'; return c; };
  /** A card that sizes itself: a column of rows. */
  const stack = (root, x, y, w = BOX.w, gap = 22, pad = '38px 40px 40px') => { const c = card(root, x, y, w); c.style.cssText += `;padding:${pad};display:flex;flex-direction:column;gap:${gap}px`; return c; };
  const txt = (parent, html, css) => { const e = el('div', 'abs', html, parent); e.style.cssText += ';' + css; return e; };
  const row = (parent, html, css) => { const e = el('div', '', html, parent); e.style.cssText = css; return e; };
  const icn = (name, size, color = 'currentColor') => `<span style="display:inline-flex;width:${size}px;height:${size}px;vertical-align:${-Math.round(size * .2)}px;color:${color};flex:none">${ICONS[name]}</span>`;
  const badgeIcon = (name, size, pad) => `<span style="display:inline-grid;place-items:center;width:${size}px;height:${size}px;border-radius:50%;background:#15151c;border:4px solid var(--accent);color:var(--accent);padding:${pad}px;flex:none">${ICONS[name]}</span>`;
  const face = (name, size, font) => `<span style="display:inline-grid;place-items:center;width:${size}px;height:${size}px;border-radius:50%;background:#fff;color:#15151c;font-size:${font}px;font-weight:800;flex:none;letter-spacing:0">${initials(name)}</span>`;
  /** A small mono pill under a card that says where its values come from ("example from a demo"). */
  function note(root, text, x, y) {
    const e = el('div', 'c mono', text, root); at(e, x, y);
    e.style.cssText += ';font-size:23px;font-weight:600;color:var(--dim);letter-spacing:.05em;text-transform:uppercase;white-space:nowrap;padding:9px 22px;border:2px solid var(--edge);border-radius:999px;background:rgba(10,10,13,.9)';
    return e;
  }
  const showNote = (e, t, at) => { e.style.opacity = clamp((t - at) / .3); e.style.transform = `translate(-50%,-50%) translateY(${(1 - eo(prog(t, at, .3))) * 14}px)`; };
  /** Fade-and-rise for a child laid out by the card (no centring transform). Returns progress. */
  const rise = (e, t, at, d = .24, y = 18) => {
    const q = prog(t, at, d);
    e.style.opacity = t < at ? 0 : eo(q); e.style.transform = `translateY(${(1 - eo(q)) * y}px) scale(${lerp(.94, 1, back(q, 2.2))})`;
    return t < at ? 0 : q;
  };
  /** A paragraph revealed word by word. `reveal(t, from, to)` spreads the words over that span. */
  function words(parent, text, css) {
    const e = el('div', '', '', parent); e.style.cssText = css;
    const spans = [];
    text.split(/(\s+)/).forEach((w) => {
      if (!w) return;
      if (/^\s+$/.test(w)) { e.appendChild(document.createTextNode(' ')); return; }
      spans.push(el('span', '', w, e));
    });
    e.reveal = (t, from, to) => spans.forEach((sp, i) => { const a = from + (to - from) * i / spans.length; sp.style.opacity = t < a ? 0 : .3 + .7 * prog(t, a, .1); });
    return e;
  }
  const dot = (c = 'var(--accent)', s = 18) => `<span style="display:inline-block;width:${s}px;height:${s}px;border-radius:50%;background:${c};box-shadow:0 0 12px ${c};vertical-align:2px;margin-right:14px"></span>`;
  const initials = (n) => n.split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase();

  // A person (white disc, initials) as a card, the human counterpart of agentCard
  function personCard(parent, p, x, y, w = 300) {
    const c = el('div', 'card c', null, parent); at(c, x, y, w, 140); c.style.borderRadius = '30px';
    txt(c, face(p.name, 96, 36), 'left:18px;top:20px');
    txt(c, p.name, `left:130px;top:${p.role ? 24 : 38}px;font-size:40px;font-weight:800;letter-spacing:-.03em;white-space:nowrap`);
    if (p.role) txt(c, p.role, 'left:132px;top:80px;font-size:23px;font-weight:600;color:var(--dim);white-space:nowrap;letter-spacing:-.02em');
    return c;
  }

  // ---- MCP: a custom server added by its address (or command); its tools appear ------------------
  SCENES.mcp = (root, s) => {
    const P = s.props, X = CX, Y = 706, tools = P.tools ?? [];
    const c = stack(root, X, Y, BOX.w, 20);
    row(c, `<span style="display:flex;align-items:center;gap:14px">${icn('plug', 50, 'var(--accent)')}${P.title ?? 'Add a server'}</span><span style="padding:6px 22px;border-radius:999px;background:rgba(255,106,61,.2);border:3px solid var(--accent);font-size:26px;font-weight:700">Custom</span>`,
      'font-size:44px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center;justify-content:space-between');
    row(c, P.field ?? 'Address', 'font-size:26px;color:var(--dim);font-weight:600;margin-bottom:-10px');
    const inp = row(c, '', 'min-height:84px;border-radius:20px;background:var(--field);border:4px solid var(--edge);padding:20px 22px;font-family:Mono;letter-spacing:0;font-size:27px;font-weight:600;line-height:1.3;word-break:break-all');
    const r2 = row(c, `<span>Transport <b style="color:#fff;margin-left:8px;font-weight:800">${P.transport ?? 'HTTP'}</b></span>`, 'font-size:30px;color:var(--dim);font-weight:600;display:flex;align-items:center;justify-content:space-between');
    const btn = row(r2, 'Connect', 'width:220px;height:76px;border-radius:20px;background:var(--accent);color:#fff;display:grid;place-items:center;font-size:34px;font-weight:800');
    const ready = row(c, `${dot('#4ade80', 20)}Connection ready`, 'font-size:34px;font-weight:700');
    const chips = tools.map((n) => row(c, `${icn('tool', 32, 'var(--accent)')}<span>${n}</span>`,
      'height:68px;border-radius:18px;background:#101016;border:3px solid var(--edge);display:flex;align-items:center;gap:14px;padding:0 20px;font-family:Mono;letter-spacing:0;font-size:28px;font-weight:600;white-space:nowrap;margin-top:-6px'));
    const badge = P.badge ? tag(root, P.badge, X, 0) : null;
    if (badge) { badge.style.fontSize = '50px'; badge.style.padding = '10px 34px 12px'; badge.style.zIndex = 3; badge.style.border = '5px solid #fff'; }
    const tReady = s.cues.ready ?? s.start + 1.4, tBadge = s.cues.badge ?? tReady + .3;
    const t0 = s.start + .2, dur = Math.max(.45, Math.min(1.1, tReady - .45 - t0));
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .65, y: 30, dy: float(t, 5, 2.6) });
      const n = Math.floor(clamp((t - t0) / dur) * P.url.length);
      inp.innerHTML = P.url.slice(0, n) + (n < P.url.length && t > t0 ? '<span style="display:inline-block;width:4px;height:32px;background:#fff;margin-left:2px;vertical-align:-5px"></span>' : '') + (n ? '' : '&nbsp;');
      inp.style.borderColor = t < tReady ? 'var(--accent)' : 'var(--edge)';
      const press = prog(t, tReady - .25, .1) * (1 - prog(t, tReady - .1, .12));
      btn.style.transform = `scale(${1 - .08 * press})`;
      btn.innerHTML = t >= tReady ? `${icn('check', 44)}` : 'Connect';
      rise(ready, t, tReady, .22);
      chips.forEach((e, i) => rise(e, t, tReady + .1 + i * .08, .22));
      c.style.setProperty('--g', t >= tReady ? 1 - .7 * prog(t, tReady + .2, .8) : .2);
      if (badge) { keepIn(badge, X + 150, Y - c.offsetHeight / 2 - 36); pop(badge, t, tBadge - .05, { rot: -5, rot0: -24, from: .15, over: 3 }); }
    };
  };

  // ---- A chat turn: the question (the script hides its caption), the tool calls, one big answer, a link
  SCENES.chat = (root, s) => {
    const P = s.props, X = CX, Y = P.y ?? 640;
    const c = stack(root, X, Y, BOX.w, 18, '30px 36px 32px');
    row(c, `${icn('chat', 40, 'var(--accent)')}<span style="margin-left:14px">Chat</span><span style="color:var(--dim);font-weight:600;margin-left:14px">${P.agent}</span>`, 'font-size:34px;font-weight:800;display:flex;align-items:center');
    const qb = words(c, P.q, 'align-self:flex-end;max-width:580px;padding:18px 28px;border-radius:30px 30px 8px 30px;background:var(--accent);color:#fff;font-size:37px;font-weight:700;line-height:1.2;letter-spacing:-.025em');
    const step = row(c, '', 'font-family:Mono;letter-spacing:0;font-size:27px;font-weight:600;color:var(--dim);display:flex;align-items:center;gap:12px;white-space:nowrap');
    const ans = row(c, `<div style="display:flex;align-items:baseline;gap:18px"><span style="font-size:40px;font-weight:700;color:var(--dim)">${P.pre ?? ''}</span><span class="big" style="display:inline-block;font-size:170px;font-weight:900;letter-spacing:-.06em;line-height:.95;color:var(--accent);transform-origin:0 70%">${P.big}</span></div><div style="font-size:34px;font-weight:700;line-height:1.2">${P.bigSub ?? ''}</div>`,
      'padding:14px 28px 22px;border-radius:28px;background:var(--field);border:3px solid var(--edge)');
    const big = ans.querySelector('.big');
    const link = P.link ? row(c, `${icn('link', 38)}<span style="text-decoration:underline;text-underline-offset:8px">${P.link}</span>`, 'font-size:38px;font-weight:800;color:var(--accent);display:flex;align-items:center;gap:14px') : null;
    const foot = P.foot ? row(c, P.foot, 'font-size:28px;color:var(--dim);font-weight:600;line-height:1.3;margin-top:-6px') : null;
    const lab = P.label ? note(root, P.label, X, 0) : null;
    const steps = P.steps ?? [];
    const tQ = s.cues.q ?? s.start + .2, tA = s.cues.answer ?? s.start + 1.4, tL = s.cues.link ?? tA + 1.1, tF = s.cues.foot ?? tL + .5;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .65, y: 30, dy: float(t, 5, 2.6) });
      rise(qb, t, s.start + .08, .26, 24);
      qb.reveal(t, tQ, Math.max(tQ + .5, tA - .75));
      const sp = Math.max(.3, tA - .1 - (tA - .7)), k = Math.min(steps.length - 1, Math.floor((t - (tA - .7)) / sp * steps.length));
      step.innerHTML = t >= tA ? `${icn('check', 30, '#4ade80')}<span>${steps.length} tool calls</span>` : k >= 0 ? `${icn('tool', 30, 'var(--accent)')}<span>${steps[k]}</span>` : '&nbsp;';
      step.style.opacity = t >= tA - .7 ? 1 : 0;
      const q = rise(ans, t, tA, .26, 26);
      big.style.transform = `scale(${lerp(.6, 1, back(prog(t, tA + .05, .34), 3))})`;
      if (link) rise(link, t, tL, .24);
      if (foot) rise(foot, t, tF, .26);
      c.style.setProperty('--g', q > 0 ? .3 + .6 * (1 - prog(t, tA + .2, .7)) : .2);
      if (lab) { lab.style.left = X + 'px'; lab.style.top = Y + c.offsetHeight / 2 + 44 + 'px'; showNote(lab, t, tA + .2); }
    };
  };

  // ---- Two sides of one question: two big numbers and the gap between them. Each side's name is its
  // own card title (the script hides those captions).
  SCENES.versus = (root, s) => {
    const P = s.props, X = CX;
    const qc = card(root, X, 368, BOX.w, 250, 28);
    txt(qc, P.kicker ?? 'Same question, two markets', 'left:34px;top:28px;font-size:25px;color:var(--accent);font-weight:800;letter-spacing:.06em;text-transform:uppercase;white-space:nowrap');
    txt(qc, P.question, 'left:34px;right:30px;top:74px;font-size:39px;font-weight:800;line-height:1.16;letter-spacing:-.03em');
    const side = (o, x) => {
      const c = card(root, x, 782, 336, 470);
      txt(c, o.name, 'left:0;right:0;top:38px;text-align:center;font-size:46px;font-weight:800;letter-spacing:-.03em');
      const v = txt(c, '', 'left:0;right:0;top:128px;text-align:center;font-size:190px;font-weight:900;letter-spacing:-.06em;line-height:1');
      const bar = txt(c, '', 'left:36px;right:36px;top:372px;height:40px;border-radius:17px;background:#3a3a46;overflow:hidden');
      const fill = el('div', '', null, bar); fill.style.cssText = 'height:100%;width:0;background:var(--accent);border-radius:17px;box-shadow:0 0 18px rgba(255,106,61,.9)';
      return { c, v, fill, o };
    };
    const L = side(P.left, 320), Rt = side(P.right, 680);
    const gap = tag(root, P.gap, X, 524); gap.style.fontSize = '50px'; gap.style.zIndex = 3; gap.style.border = '5px solid #fff'; gap.style.padding = '8px 32px 10px';
    const lab = P.label ? note(root, P.label, X, 1056) : null;
    const tL = s.cues.left ?? s.start + .45, tR = s.cues.right ?? tL + .45, tG = s.cues.gap ?? tR + .6;
    return (t) => {
      pop(qc, t, s.start, { d: .34, from: .65, y: 30, dy: float(t, 4, 2.6) });
      [[L, tL], [Rt, tR]].forEach(([o, at0], i) => {
        pop(o.c, t, at0 - .1, { d: .34, from: .35, y: 40, over: 2.8, dy: float(t, 6, 2.5, i * .4) });
        const q = eo(prog(t, at0, .6));
        o.v.innerHTML = `${Math.round(o.o.value * q)}<span style="font-size:84px;color:var(--dim);letter-spacing:0">%</span>`;
        o.fill.style.width = o.o.value * q + '%';
        const hi = o.o.value === Math.max(P.left.value, P.right.value) && t > tG;
        o.c.style.setProperty('--g', hi ? .55 + .3 * Math.sin(t * 6) : .15);
      });
      pop(gap, t, tG - .05, { rot: -4, rot0: -18, from: .15, over: 3 });
      if (lab) showNote(lab, t, tG + .3);
    };
  };

  // ---- A plain statement: a big emblem and checked lines. The caption says the headline; these lines add to it.
  SCENES.notice = (root, s) => {
    const P = s.props, X = CX, rows = P.rows ?? [];
    const em = el('div', 'c', ICONS[P.icon ?? 'shield'], root); at(em, X, 338, 190, 190);
    em.style.cssText += ';border-radius:50%;display:grid;place-items:center;background:var(--accent);color:#fff;padding:44px;border:8px solid #fff;box-shadow:0 0 70px rgba(255,106,61,.8);z-index:2';
    const ring = rings(root, X, 338, 170, 2);
    const Hd = 100 + rows.length * 138, Y = 448 + Hd / 2;
    const c = card(root, X, Y, BOX.w, Hd);
    const rs = rows.map((r, i) => txt(c,
      `<span style="display:inline-grid;place-items:center;width:72px;height:72px;border-radius:50%;flex:none;padding:16px;${r.no ? 'background:#3a3a46;color:#fff' : 'background:var(--accent);color:#fff;box-shadow:0 0 18px rgba(255,106,61,.7)'}">${ICONS[r.no ? 'x' : 'check']}</span><span>${r.text}</span>`,
      `left:36px;right:26px;top:${78 + i * 138}px;height:112px;display:flex;align-items:center;gap:26px;font-size:42px;font-weight:800;line-height:1.12;letter-spacing:-.03em`));
    const lab = P.label ? note(root, P.label, X, Y + Hd / 2 + 46) : null;
    return (t) => {
      ring(t, clamp((t - s.start) / .3));
      pop(em, t, s.start, { d: .36, from: .2, y: 0, over: 3, scale: 1 + .04 * Math.sin(t * 6) });
      pop(c, t, s.start + .06, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      rs.forEach((e, i) => rise(e, t, s.cues['r' + i] ?? s.start + .3 + i * .35, .26, 22));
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
      const x = i ? 680 : 320, c = card(root, x, 480, 336, 460);
      txt(c, it.name, 'left:0;right:0;top:34px;text-align:center;font-size:44px;font-weight:800;letter-spacing:-.03em;white-space:nowrap');
      const tile = txt(c, barcodeSvg(it.code, 250, 190), 'left:26px;right:26px;top:112px;height:240px;border-radius:20px;background:#fff;display:grid;place-items:center;overflow:hidden');
      const beam = el('div', 'abs', null, tile); beam.style.cssText += ';left:0;right:0;height:10px;background:var(--accent);box-shadow:0 0 26px 8px rgba(255,106,61,.9)';
      const num = txt(c, it.code, 'left:0;right:0;top:376px;text-align:center;font-family:Mono;letter-spacing:0;font-size:31px;font-weight:700');
      return { c, beam, num };
    });
    const bub = el('div', 'c', P.q, root); at(bub, 0, 0);
    bub.style.cssText += ';width:max-content;max-width:600px;padding:28px 36px;border-radius:36px 36px 10px 36px;background:var(--accent);color:#fff;font-size:46px;font-weight:800;line-height:1.16;letter-spacing:-.03em;box-shadow:0 0 50px rgba(255,106,61,.6);border:5px solid #fff';
    const t0 = s.cues.scan ?? s.start + .2, tSend = s.cues.send ?? t0 + 1.6;
    return (t) => {
      boxes.forEach((b, i) => {
        const a = t0 + i * .4;
        pop(b.c, t, s.start + i * .1, { d: .34, from: .5, y: 40, dy: float(t, 6, 2.5, i * .4) });
        const q = prog(t, a, .5);
        b.beam.style.top = lerp(10, 220, Math.sin(q * Math.PI)) + 'px';
        b.beam.style.opacity = q > 0 && q < 1 ? 1 : 0;
        b.c.style.setProperty('--g', q >= 1 ? .3 + .6 * (1 - prog(t, a + .5, .6)) : .15);
        b.num.style.opacity = .3 + .7 * prog(t, a + .35, .2);
        b.num.style.color = q >= 1 ? '#fff' : 'var(--mute)';
      });
      keepIn(bub, 560, 900);
      pop(bub, t, tSend, { d: .32, from: .3, y: 30, over: 2.8, dy: float(t, 4, 2.4) });
    };
  };

  // ---- Two labels side by side. Each beat reveals one pair of values; the caption says what the pair is
  // (Nutri-Score, processing, sugar, additives), so the tiles carry values only.
  const NUTRI = { A: '#038141', B: '#85bb2f', C: '#fecb02', D: '#ee8100', E: '#e63e11' };
  SCENES.nutrition = (root, s) => {
    const P = s.props, X = CX, rows = P.rows, xs = [320, 680], TW = 336, TH = 148, Y0 = 446, STEP = 162;
    const heads = [P.a, P.b].map((n, i) => {
      const e = el('div', 'c', n, root); at(e, xs[i], 300, TW, 92);
      e.style.cssText += ';border-radius:26px;background:#fff;color:#15151c;display:grid;place-items:center;font-size:42px;font-weight:800;letter-spacing:-.03em;white-space:nowrap;box-shadow:0 16px 40px -10px rgba(0,0,0,.8)';
      return e;
    });
    const cell = (v, kind, worse) => {
      const hot = worse ? 'color:var(--accent)' : 'color:#fff';
      if (kind === 'grade') return `<div style="display:flex;align-items:center;gap:7px">${'ABCDE'.split('').map((g) => g === v
        ? `<span style="display:grid;place-items:center;width:96px;height:112px;border-radius:22px;background:${NUTRI[g]};color:#fff;font-size:80px;font-weight:900;border:5px solid #fff;letter-spacing:0">${g}</span>`
        : `<span style="display:grid;place-items:center;width:42px;height:58px;border-radius:12px;background:${NUTRI[g]};opacity:.5"></span>`).join('')}</div>`;
      if (kind === 'steps') {
        const [n, of] = String(v).split('/').map(Number);
        return `<div style="display:flex;align-items:center;gap:20px"><span style="font-size:96px;font-weight:900;letter-spacing:-.05em;line-height:1;${hot}">${n}</span><span style="display:flex;gap:9px">${Array.from({ length: of }, (_, k) =>
          `<span style="width:38px;height:${44 + k * 14}px;border-radius:10px;align-self:flex-end;background:${k < n ? (worse ? 'var(--accent)' : '#fff') : '#4a4a57'}"></span>`).join('')}</span></div>`;
      }
      if (kind === 'sugar') {
        const n = Math.max(1, Math.round(parseFloat(v) / 2));
        const cubes = Array.from({ length: n }, () => `<span style="width:30px;height:30px;border-radius:7px;${worse ? 'background:var(--accent);box-shadow:0 0 10px rgba(255,106,61,.8)' : 'background:#fff'}"></span>`).join('');
        return `<div style="display:flex;align-items:center;gap:18px"><span style="font-size:76px;font-weight:900;letter-spacing:-.05em;line-height:1;white-space:nowrap;${hot}">${v}</span><span style="display:flex;flex-wrap:wrap;gap:6px;width:110px">${cubes}</span></div>`;
      }
      const [main, sub] = String(v).split('|');
      return `<div style="text-align:center"><div style="font-size:58px;font-weight:900;letter-spacing:-.04em;line-height:1.05;${hot}">${main}</div>${sub ? `<div style="font-size:26px;color:var(--dim);font-weight:700;margin-top:4px;white-space:nowrap">${sub}</div>` : ''}</div>`;
    };
    const rs = rows.map((r, i) => ['a', 'b'].map((k, j) => {
      const c = card(root, xs[j], Y0 + i * STEP, TW, TH, 28);
      c.style.cssText += ';display:grid;place-items:center';
      c.innerHTML = cell(r[k], r.kind, r.worse === k);
      return c;
    }));
    const ghosts = rows.map((r, i) => xs.map((x) => { const g = el('div', 'c', null, root); at(g, x, Y0 + i * STEP, TW, TH); g.style.cssText += ';border-radius:28px;border:4px dashed rgba(255,255,255,.22)'; root.insertBefore(g, root.firstChild); return g; }));
    const st = P.sticker ? tag(root, P.sticker, X - 62, Y0 + (P.focus ?? 2) * STEP - 8) : null;
    if (st) { st.style.cssText += ';font-size:104px;font-weight:900;padding:0 34px 4px;border-radius:30px;border:7px solid #fff;z-index:4;letter-spacing:-.04em'; }
    const lab = P.label ? note(root, P.label, X, 1036) : null;
    const tSt = s.cues.sticker ?? Infinity;
    return (t) => {
      heads.forEach((e, i) => pop(e, t, s.start + i * .08, { d: .32, from: .4, y: 20 }));
      rs.forEach((pair, i) => {
        const at0 = s.cues['r' + i] ?? s.start + .35 + i * .4, next = i === rs.length - 1 ? tSt : (s.cues['r' + (i + 1)] ?? Infinity);
        const cur = (t >= at0 && t < next) || (P.focus === i && t >= tSt);
        pair.forEach((c, j) => {
          pop(c, t, at0 - .04 + j * .09, { d: .32, from: .3, y: 24, over: 2.8 });
          c.style.setProperty('--g', cur ? .75 : 0);
          if (t >= at0 + .4) c.style.opacity = cur || t >= tSt ? 1 : .85;
          ghosts[i][j].style.opacity = t < at0 ? clamp((t - s.start) / .3) : 0;
        });
      });
      if (st) pop(st, t, tSt - .05, { rot: -8, rot0: -30, from: .15, over: 3, d: .34, scale: 1 + .04 * Math.sin(t * 8) });
      if (lab) showNote(lab, t, s.start + .8);
    };
  };

  // ---- The Monetization tab: trial, Stripe price, Telegram Stars. Rows show amounts only; the caption
  // names each one as it lights (and the script hides the caption for the tab's own name).
  SCENES.plan = (root, s) => {
    const P = s.props, X = CX, Y = 640, rows = P.rows, Hd = 236 + rows.length * 150 + 14;
    const c = card(root, X, Y, BOX.w, Hd);
    const tabs = txt(c, '', 'left:40px;right:40px;top:30px;height:70px;display:flex;gap:40px;font-size:34px;font-weight:700;color:var(--mute);border-bottom:3px solid #3a3a46');
    const tabEls = (P.tabs ?? ['Tools', 'Channels', 'Monetization']).map((n) => el('div', '', n, tabs));
    const act = tabEls.at(-1); act.style.cssText = 'position:relative;transform-origin:50% 80%';
    const bar = el('div', 'abs', '', act); bar.style.cssText += ';left:0;right:0;bottom:-3px;height:7px;border-radius:4px;background:var(--accent);box-shadow:0 0 14px rgba(255,106,61,.9)';
    txt(c, `${icn('card', 46, 'var(--accent)')}<span style="margin-left:16px">${P.title ?? 'Paid subscriptions'}</span>`, 'left:40px;top:134px;font-size:42px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center;white-space:nowrap');
    const rs = rows.map((r, i) => {
      const e = txt(c, '', `left:36px;right:36px;top:${226 + i * 150}px;height:128px;border-radius:26px;background:var(--field);border:4px solid var(--edge);display:flex;align-items:center;padding:0 26px;gap:26px`);
      e.innerHTML = `<span style="display:inline-grid;place-items:center;width:80px;height:80px;border-radius:22px;background:var(--accent);color:#fff;padding:17px;flex:none">${ICONS[r.icon]}</span>`
        + `<div style="font-size:60px;font-weight:900;letter-spacing:-.04em;white-space:nowrap">${r.value}</div>`;
      return e;
    });
    const lab = P.label ? note(root, P.label, X, Y + Hd / 2 + 46) : null;
    const tTab = s.cues.tab ?? s.start + .4;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      const on = t >= tTab, tq = prog(t, tTab, .3);
      act.style.color = on ? '#fff' : 'var(--mute)'; bar.style.transform = `scaleX(${eo(tq)})`;
      act.style.transform = `scale(${on ? 1 + .08 * Math.sin(tq * Math.PI) : 1})`;
      rs.forEach((e, i) => {
        const at0 = s.cues['r' + i] ?? s.start + .4 + i * .4;
        rise(e, t, Math.min(at0 - .2, s.start + .3 + i * .12), .26, 18);
        const lit = t >= at0, q = prog(t, at0, .4);
        e.style.borderColor = lit ? `rgba(255,106,61,${1 - .3 * q})` : 'var(--edge)';
        e.style.boxShadow = lit ? `0 0 ${40 * (1 - q) + 10}px rgba(255,106,61,.55)` : 'none';
        if (lit) e.style.transform = `scale(${1 + .05 * Math.sin(q * Math.PI)})`;
      });
      if (lab) showNote(lab, t, s.start + .7);
    };
  };

  // ---- Secrets sealed away, and a config file that holds none ---------------------------------
  SCENES.vault = (root, s) => {
    const P = s.props, X = CX, secrets = P.secrets ?? [];
    const VH = 150 + secrets.length * 116, VY = 262 + VH / 2;
    const v = card(root, X, VY, BOX.w, VH);
    txt(v, `<span style="display:inline-grid;place-items:center;width:76px;height:76px;border-radius:22px;background:var(--accent);color:#fff;padding:16px;flex:none">${ICONS.lock}</span><span style="margin-left:20px">${P.agent}</span><span style="color:var(--dim);font-weight:600;margin-left:14px">${P.sub ?? 'secrets'}</span>`, 'left:36px;top:32px;font-size:44px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center');
    const rows = secrets.map((sec, i) => {
      const e = txt(v, '', `left:36px;right:36px;top:${134 + i * 116}px;height:96px;border-radius:22px;background:var(--field);border:3px solid var(--edge);display:flex;align-items:center;padding:0 26px;gap:22px`);
      e.innerHTML = `${icn('key', 44, 'var(--accent)')}<span class="mono dots" style="font-size:38px;font-weight:700"></span>`;
      return { e, d: e.querySelector('.dots'), sec };
    });
    const CY2 = VY + VH / 2 + 60 + 170;
    const cfg = card(root, X - 20, CY2, 620, 340, 28);
    txt(cfg, `${icn('code', 38, 'var(--dim)')}<span style="margin-left:14px">agent.json5</span>`, 'left:34px;top:30px;font-family:Mono;letter-spacing:0;font-size:34px;font-weight:700;display:flex;align-items:center');
    txt(cfg, (P.config ?? []).map((l) => `<div>${l}</div>`).join(''), 'left:34px;right:20px;top:100px;font-family:Mono;letter-spacing:0;font-size:28px;font-weight:600;line-height:1.55;color:var(--dim);white-space:pre');
    const stamp = tag(root, P.stamp ?? 'No keys in here', X + 130, CY2 + 150);
    stamp.style.zIndex = 3; stamp.style.fontSize = '46px'; stamp.style.border = '5px solid #fff'; stamp.style.padding = '8px 30px 10px';
    const tCfg = s.cues.config ?? s.start + 1.6;
    return (t) => {
      pop(v, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      rows.forEach((o, i) => {
        const at0 = s.start + .3 + i * .25;
        rise(o.e, t, at0, .24, 14);
        const full = o.sec.mask, n = Math.floor(clamp((t - at0 - .1) / .45) * full.length);
        o.d.textContent = full.slice(0, n);
      });
      v.style.setProperty('--g', .3 + .4 * (0.5 + .5 * Math.sin(t * 3)));
      pop(cfg, t, s.start + .3, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6, .3) });
      keepIn(stamp, X + 130);
      pop(stamp, t, tCfg, { rot: -7, rot0: -26, from: .15, over: 3 });
    };
  };

  // ---- A messenger chat on a phone: trial, then the paywall, and the checkout it opens (the checkout
  // card carries its own name: the script hides that caption)
  SCENES.tgchat = (root, s) => {
    const P = s.props, X = P.x ?? 452, Y = 650, Wd = 544, Hd = 812;
    const ph = el('div', 'c', '', root); at(ph, X, Y, Wd, Hd);
    ph.style.cssText += ';border-radius:62px;background:linear-gradient(145deg,#6a6a70,#2a2a2e 45%,#4a4a50);padding:13px;box-shadow:0 0 0 4px var(--accent),0 0 60px rgba(255,106,61,.4),0 40px 80px -20px rgba(0,0,0,.9)';
    const scr = el('div', '', '', ph); scr.style.cssText = 'position:relative;width:100%;height:100%;border-radius:50px;overflow:hidden;background:#0e1014;display:flex;flex-direction:column';
    const hd = el('div', '', '', scr);
    hd.style.cssText = 'flex:none;height:136px;padding:40px 26px 0;display:flex;align-items:center;gap:18px;background:#1b1e26;border-bottom:2px solid #3a3a46';
    hd.innerHTML = `${badgeIcon(P.icon ?? 'bubble', 70, 14)}<div><div style="font-size:34px;font-weight:800;letter-spacing:-.03em">${P.bot}</div><div style="font-size:23px;color:var(--dim);font-weight:600">${P.sub ?? 'bot'}</div></div>`
      + `<div style="margin-left:auto;color:#5fb2f0">${icn('plane', 44)}</div>`;
    const list = el('div', '', '', scr); list.style.cssText = 'flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:16px;padding:20px 20px 30px';
    const msgs = P.messages.map((m) => {
      const e = el('div', '', '', list);
      if (m.divider) { e.style.cssText = 'align-self:center;padding:8px 22px;border-radius:999px;background:#3a3a46;font-size:25px;font-weight:700;color:#fff'; e.textContent = m.divider; return { e, m }; }
      const me = m.who === 'user';
      e.style.cssText = `max-width:430px;padding:16px 22px;border-radius:26px;font-size:29px;line-height:1.25;font-weight:600;letter-spacing:-.02em;${me ? 'align-self:flex-end;background:#2f6ea5;border-bottom-right-radius:8px' : 'align-self:flex-start;background:#262a33;border-bottom-left-radius:8px'}`;
      e.innerHTML = m.text + (m.buttons ? `<div style="display:flex;flex-direction:column;gap:10px;margin-top:14px">${m.buttons.map((b) => `<div class="b" style="padding:13px 14px;border-radius:16px;background:var(--accent);text-align:center;font-weight:800;font-size:27px;color:#fff;white-space:nowrap">${b}</div>`).join('')}</div>` : '');
      return { e, m };
    });
    const co = P.checkout ? stack(root, 676, 372, 344, 14, '26px 26px 28px') : null;
    if (co) {
      co.style.zIndex = 3; co.style.borderRadius = '28px'; co.style.background = '#fff'; co.style.color = '#15151c'; co.style.borderColor = '#fff';
      row(co, `${icn('card', 44, 'var(--accent)')}<span>${P.checkout.title}</span>`, 'font-size:32px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center;gap:12px;white-space:nowrap');
      row(co, P.checkout.url, 'font-family:Mono;letter-spacing:0;font-size:23px;font-weight:600;color:#55555f;white-space:nowrap;overflow:hidden');
      row(co, P.checkout.sub ?? '', 'align-self:flex-start;padding:5px 16px;border-radius:999px;background:#15151c;font-size:23px;color:#fff;font-weight:700;white-space:nowrap');
    }
    return (t) => {
      pop(ph, t, s.start, { d: .36, from: .55, y: 60, rot: -2, rot0: 8, dy: float(t, 6, 2.6) });
      msgs.forEach((o, i) => {
        const at0 = o.m.cue ? s.cues[o.m.cue] : s.start + .25 + i * .45;
        o.e.style.display = t >= at0 - .05 ? '' : 'none';
        const q = prog(t, at0 - .05, .26);
        o.e.style.opacity = eo(q); o.e.style.transform = `translateY(${(1 - eo(q)) * 30}px) scale(${lerp(.8, 1, back(q, 2.4))})`;
        o.e.style.transformOrigin = o.m.who === 'user' ? '100% 100%' : '0 100%';
      });
      if (co) {
        pop(co, t, s.cues.checkout ?? s.end - 1, { d: .34, from: .3, over: 2.8, rot: 4, rot0: 16, dy: float(t, 5, 2.4, .5) });
        co.style.setProperty('--g', .6 + .4 * Math.sin(t * 5));
      }
    };
  };

  // ---- Customer service mode: one agent, each customer with a memory of their own. A switch flips
  // on (the caption says which mode), and each customer gets a locked note.
  SCENES.private = (root, s) => {
    const P = s.props, A = { x: CX, y: 452 };
    const svg = svgLayer(root);
    const xs = [262, 500, 738], cy = 716;
    const links = xs.map((x) => svg.add('line', { x1: A.x, y1: A.y, x2: x, y2: cy - 62, stroke: 'rgba(255,106,61,.85)', 'stroke-width': 6, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 }));
    const walls = [381, 619].map((x) => svg.add('line', { x1: x, y1: 650, x2: x, y2: 1056, stroke: '#fff', 'stroke-width': 5, 'stroke-dasharray': '12 14', 'stroke-linecap': 'round' }));
    const sw = el('div', 'c', '<i></i>', root); at(sw, A.x, 290, 150, 80);
    sw.style.cssText += ';border-radius:40px;border:4px solid #fff';
    const knob = sw.firstChild; knob.style.cssText = 'position:absolute;top:6px;left:6px;width:60px;height:60px;border-radius:50%;background:#fff;box-shadow:0 4px 12px rgba(0,0,0,.5)';
    const hub = mark(root, 190); at(hub, A.x, A.y); hub.draw(1);
    const cs = P.customers.map((cu, i) => {
      const av = el('div', 'c', initials(cu.name), root); at(av, xs[i], cy, 120, 120);
      av.style.cssText += ';border-radius:50%;display:grid;place-items:center;background:#fff;color:#15151c;font-size:46px;font-weight:800;box-shadow:0 0 0 6px rgba(255,255,255,.2)';
      const nm = el('div', 'c', cu.name, root); at(nm, xs[i], cy + 92); nm.style.cssText += ';font-size:38px;font-weight:800;letter-spacing:-.03em';
      const mem = card(root, xs[i], cy + 232, 222, 196, 26);
      txt(mem, `<span style="display:inline-grid;place-items:center;width:52px;height:52px;border-radius:15px;background:var(--accent);color:#fff;padding:11px">${ICONS.lock}</span>`, 'left:18px;top:16px');
      txt(mem, cu.fact, 'left:18px;right:12px;top:80px;font-size:27px;font-weight:700;line-height:1.2;letter-spacing:-.025em');
      return { av, nm, mem };
    });
    const tMem = s.cues.memory ?? s.start + 1.2;
    return (t) => {
      const q0 = eo(prog(t, s.start + .22, .22));
      pop(sw, t, s.start + .04, { d: .3, from: .4, y: 0 });
      sw.style.background = `rgba(255,106,61,${q0})`; sw.style.boxShadow = `0 0 ${40 * q0}px rgba(255,106,61,.8)`;
      knob.style.transform = `translateX(${70 * q0}px)`;
      pop(hub, t, s.start, { d: .36, from: .4, dy: float(t, 5, 2.3) });
      cs.forEach((o, i) => {
        const a = s.start + .2 + i * .12;
        links[i].setAttribute('stroke-dashoffset', 1 - eo(prog(t, a, .3)));
        pop(o.av, t, a + .1, { d: .32, from: .3, dy: float(t, 5, 2.4, i * .3) });
        pop(o.nm, t, a + .2, { d: .26, from: .6, y: 10 });
        pop(o.mem, t, tMem - .1 + i * .12, { d: .34, from: .3, y: 30, over: 2.8 });
        o.mem.style.setProperty('--g', t > tMem + i * .12 ? .35 + .4 * (1 - prog(t, tMem + .5, .8)) : 0);
      });
      walls.forEach((w, i) => { w.style.opacity = clamp((t - tMem - .3 - i * .1) / .3) * .8; });
    };
  };

  // ---- Night: the team at work while the city sleeps (a moon and a running clock, no words) -------
  SCENES.night = (root, s) => {
    const P = s.props, X = CX, Y = 640;
    const rnd = rand(11);
    const stars = Array.from({ length: 46 }, () => { const e = el('div', 'c', null, root); const z = 5 + rnd() * 7; at(e, BOX.l + rnd() * BOX.w, 250 + rnd() * 780, z, z); e.style.borderRadius = '50%'; e.style.background = '#fff'; e.ph = rnd(); return e; });
    const moon = el('div', 'c', '', root); at(moon, 742, 348, 200, 200);
    moon.style.cssText += ';overflow:hidden;border-radius:50%;background:radial-gradient(circle at 35% 35%, #fff7ed, #fdba74 60%, #f97316);box-shadow:0 0 70px rgba(255,160,90,.8),0 0 160px rgba(255,106,61,.45)';
    const bite = el('div', 'abs', '', moon); bite.style.cssText += ';left:62px;top:-22px;width:190px;height:190px;border-radius:50%;background:#140e0d';
    const ring = rings(root, X, Y, 270);
    const orbit = (P.orbit ?? ['calendar', 'heart', 'bulb']).map((i) => { const a = el('div', 'avatar', ICONS[i], root); at(a, 0, 0, 120, 120); a.style.borderWidth = '5px'; return a; });
    const m = mark(root, 330); at(m, X, Y);
    const clock = el('div', 'c mono', P.time ?? '3:00 AM', root); at(clock, X, 988);
    clock.style.cssText += ';font-size:84px;font-weight:800;padding:6px 40px;border-radius:30px;background:#15151c;border:5px solid var(--accent);box-shadow:0 0 40px rgba(255,106,61,.5);white-space:nowrap';
    return (t) => {
      const lt = t - s.start;
      stars.forEach((e) => { e.style.opacity = clamp(lt / .4) * (.35 + .65 * (0.5 + .5 * Math.sin((t / 1.7 + e.ph) * 6.28))); });
      pop(moon, t, s.start + .05, { d: .5, from: .5, y: 60, dy: float(t, 6, 3) });
      ring(t, clamp(lt / .4));
      pop(m, t, s.start + .02, { d: .5, from: .2, dy: float(t, 10, 2.4), scale: 1 + .025 * Math.sin(t * 4.2) });
      m.draw(prog(t, s.start + .05, .8));
      orbit.forEach((a, i) => {
        const ang = (t * .6 + i / orbit.length) * Math.PI * 2;
        a.style.left = X + Math.cos(ang) * 286 - 60 + 'px'; a.style.top = Y + Math.sin(ang) * 190 - 60 + 'px';
        const p = back(prog(t, s.start + .3 + i * .1, .4), 2.2);
        a.style.opacity = clamp(p * 3); a.style.transform = `scale(${p})`; a.style.zIndex = Math.sin(ang) > 0 ? 2 : 0;
      });
      m.style.zIndex = 1;
      pop(clock, t, s.start + .25, { d: .34, from: .6, y: 20 });
      const mins = Math.floor(Math.max(0, t) * 7) % 60, mm = String(mins).padStart(2, '0');
      clock.textContent = (P.time ?? '3:00 AM').replace(':00', ':' + mm);
    };
  };

  // ---- The scheduler: a weekday task at a set time. The task's name is typed as it is said (the
  // script hides that caption); the days and the time light as the caption says "weekday" and "eight".
  SCENES.schedule = (root, s) => {
    const P = s.props, X = CX, Y = 664;
    const c = stack(root, X, Y, BOX.w, 18, '32px 40px 34px');
    row(c, `${icn('calendar', 50, 'var(--accent)')}<span style="margin-left:16px">${P.title ?? 'New task'}</span>`, 'font-size:44px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center');
    const name = row(c, '', 'height:92px;border-radius:22px;background:var(--field);border:4px solid var(--edge);display:flex;align-items:center;padding:0 26px;font-size:40px;font-weight:800;letter-spacing:-.03em;white-space:nowrap');
    const prompt = row(c, P.prompt ?? '', 'font-size:29px;color:var(--dim);font-weight:600;line-height:1.3;margin-top:-6px');
    const seg = row(c, '', 'display:flex;gap:8px');
    ['Hourly', 'Daily', 'Weekly', 'Monthly'].forEach((n) => { const e = el('div', '', n, seg); e.style.cssText = `padding:10px 20px;border-radius:16px;font-size:28px;font-weight:700;${n === 'Weekly' ? 'background:#fff;color:#15151c' : 'color:var(--mute)'}`; });
    const days = row(c, '', 'display:flex;gap:9px');
    const D = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((n) => { const e = el('div', '', n, days); e.style.cssText = 'flex:1;height:76px;border-radius:20px;display:grid;place-items:center;font-size:28px;font-weight:800;letter-spacing:-.03em;border:4px solid var(--edge);color:var(--dim)'; return e; });
    const time = row(c, `${icn('clock', 46, 'var(--dim)')}<span>--:--</span>`, 'align-self:flex-start;height:88px;border-radius:24px;background:var(--field);border:4px solid var(--edge);display:flex;align-items:center;gap:16px;padding:0 28px;font-family:Mono;letter-spacing:0;font-size:56px;font-weight:800');
    const sum = row(c, P.summary ?? '', 'padding:18px 24px;border-radius:20px;background:rgba(255,106,61,.2);border:3px solid var(--accent);font-size:29px;font-weight:700;line-height:1.3');
    const tName = s.cues.name ?? s.start + .15, tDays = s.cues.days ?? s.start + .9, tTime = s.cues.time ?? tDays + .9;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      const n = Math.floor(clamp((t - tName) / .5) * P.name.length);
      name.innerHTML = P.name.slice(0, n) + (n < P.name.length ? '<span style="display:inline-block;width:4px;height:44px;background:#fff;margin-left:2px"></span>' : '');
      name.style.borderColor = t >= tName && t < tDays ? 'var(--accent)' : 'var(--edge)';
      rise(prompt, t, tName + .45, .26, 10);
      D.forEach((e, i) => {
        const wk = i >= 1 && i <= 5, at0 = tDays + (i - 1) * .07, lit = wk && t >= at0, q = prog(t, at0, .3);
        e.style.background = lit ? 'var(--accent)' : 'transparent'; e.style.borderColor = lit ? 'var(--accent)' : 'var(--edge)';
        e.style.color = lit ? '#fff' : 'var(--dim)'; e.style.boxShadow = lit ? `0 0 ${12 + 26 * (1 - q)}px rgba(255,106,61,.8)` : 'none';
        e.style.transform = `scale(${lit ? 1 + .2 * Math.sin(q * Math.PI) : 1})`;
      });
      const on = t >= tTime, tq = prog(t, tTime, .3);
      time.lastChild.textContent = on ? (P.time ?? '08:00') : '--:--';
      time.style.borderColor = on ? 'var(--accent)' : 'var(--edge)';
      time.style.boxShadow = on ? `0 0 ${12 + 30 * (1 - prog(t, tTime, .4))}px rgba(255,106,61,.7)` : 'none';
      time.style.transform = `scale(${on ? 1 + .12 * Math.sin(tq * Math.PI) : 1})`; time.style.transformOrigin = '0 50%';
      rise(sum, t, tTime + .25, .26, 12);
      c.style.setProperty('--g', on ? .25 + .5 * (1 - prog(t, tTime + .3, .8)) : .2);
    };
  };

  // ---- Heartbeat: a pulse line, and the standing instructions it reads (the file's name is on the
  // card: the script hides the caption "The heartbeat")
  SCENES.heartbeat = (root, s) => {
    const P = s.props, X = CX;
    const svg = svgLayer(root);
    const pts = []; for (let x = BOX.l; x <= BOX.r; x += 8) pts.push(x);
    const y0 = 470, per = 232;
    const shape = (x) => { const u = ((x - BOX.l) % per) / per; if (u > .4 && u < .46) return -24; if (u >= .46 && u < .52) return 104; if (u >= .52 && u < .58) return -120; if (u >= .58 && u < .64) return 36; return 0; };
    const d = pts.map((x, i) => `${i ? 'L' : 'M'}${x} ${y0 - shape(x)}`).join(' ');
    const base = svg.add('path', { d, fill: 'none', stroke: 'rgba(255,106,61,.3)', 'stroke-width': 7, 'stroke-linejoin': 'round' });
    const live = svg.add('path', { d, fill: 'none', stroke: '#ff6a3d', 'stroke-width': 11, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': '0.18 0.82' });
    live.style.filter = 'drop-shadow(0 0 12px rgba(255,106,61,.95))';
    const heart = el('div', 'c', ICONS.heart, root); at(heart, X, 300, 116, 116);
    heart.style.cssText += ';border-radius:50%;display:grid;place-items:center;background:var(--accent);color:#fff;border:6px solid #fff;padding:22px;box-shadow:0 0 40px rgba(255,106,61,.7);z-index:2';
    const lines = P.lines ?? [];
    const CH = 142 + lines.length * 82, CYc = 1050 - CH / 2;
    const c = card(root, X, CYc, BOX.w, CH);
    txt(c, `${icn('book', 46, 'var(--accent)')}<span style="margin-left:16px">${P.file ?? 'HEARTBEAT.md'}</span>`, 'left:38px;top:34px;font-family:Mono;letter-spacing:0;font-size:42px;font-weight:800;display:flex;align-items:center');
    const ls = lines.map((l, i) => txt(c, `<span style="display:inline-block;width:18px;height:18px;border-radius:5px;background:var(--accent);margin-right:18px;vertical-align:4px"></span>${l}`, `left:38px;right:20px;top:${118 + i * 82}px;font-size:35px;font-weight:700;letter-spacing:-.03em;white-space:nowrap`));
    const tg = tag(root, P.tag ?? 'Every hour', X + 180, CYc - CH / 2 - 52);
    tg.style.fontSize = '50px'; tg.style.border = '5px solid #fff'; tg.style.padding = '8px 32px 10px'; tg.style.zIndex = 3;
    return (t) => {
      const lt = t - s.start;
      base.style.opacity = clamp(lt / .3);
      live.setAttribute('stroke-dashoffset', -((lt * .6) % 1) + .18);
      live.style.opacity = clamp(lt / .3);
      const beat = (lt * 1.7) % 1, bq = beat < .18 ? Math.sin(beat / .18 * Math.PI) : 0;
      pop(heart, t, s.start, { d: .34, from: .3, scale: 1 + .26 * bq });
      pop(c, t, s.start + .08, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      ls.forEach((e, i) => rise(e, t, s.start + .4 + i * .28, .24, 12));
      keepIn(tg, X + 180);
      pop(tg, t, s.cues.tag ?? s.start + .6, { rot: -5, rot0: -22, from: .15, over: 3 });
    };
  };

  // ---- Cortex ideas: brainstorms appear, then each gets its score --------------------------------
  SCENES.ideas = (root, s) => {
    const P = s.props, X = CX, items = P.items;
    const bulb = el('div', 'c', ICONS.bulb, root); at(bulb, X, 318, 140, 140);
    bulb.style.cssText += ';border-radius:50%;display:grid;place-items:center;background:var(--accent);color:#fff;border:6px solid #fff;padding:28px;box-shadow:0 0 60px rgba(255,106,61,.8);z-index:2';
    const ring = rings(root, X, 318, 130, 2);
    const cards = items.map((it, i) => {
      const y = 558 + i * 290, c = card(root, X, y, BOX.w, 262, 30);
      txt(c, it.title, 'left:34px;right:214px;top:30px;font-size:40px;font-weight:800;line-height:1.14;letter-spacing:-.035em');
      txt(c, it.sub ?? '', 'left:34px;right:214px;top:172px;font-size:26px;color:var(--dim);font-weight:600;line-height:1.2;letter-spacing:-.02em');
      const box = txt(c, '', 'right:30px;top:28px;width:160px;height:160px');
      const rg = el('div', '', '', box); rg.style.cssText = 'position:absolute;inset:0;border-radius:50%';
      const num = el('div', '', '', box); num.style.cssText = 'position:absolute;inset:0;display:flex;align-items:baseline;justify-content:center;padding-top:30px;font-size:70px;font-weight:900;letter-spacing:-.05em;line-height:1.3;color:#fff';
      const rec = txt(c, it.rec ?? '', `right:30px;width:160px;text-align:center;top:202px;padding:4px 0;border-radius:999px;font-size:24px;font-weight:800;text-transform:uppercase;letter-spacing:.04em;${it.score >= 7 ? 'background:var(--accent);color:#fff' : 'background:#3a3a46;color:#fff'}`);
      return { c, rg, num, rec, it };
    });
    const ghosts = items.map((it, i) => { const g = el('div', 'c', null, root); at(g, X, 558 + i * 290, BOX.w, 262); g.style.cssText += ';border-radius:30px;border:5px dashed rgba(255,255,255,.3)'; root.insertBefore(g, root.firstChild); return g; });
    const lab = P.label ? note(root, P.label, X, 558 + (items.length - 1) * 290 + 131 + 46) : null;
    const tS = s.cues.score ?? s.start + 1.2, tI = s.cues.ideas ?? s.start + .15;
    return (t) => {
      ring(t, clamp((t - s.start) / .3));
      pop(bulb, t, s.start, { d: .34, from: .2, y: 0, over: 3, scale: 1 + .05 * Math.sin(t * 6) });
      cards.forEach((o, i) => {
        ghosts[i].style.opacity = t < tI + i * .22 ? clamp((t - s.start - .1 - i * .1) / .25) * (.6 + .4 * Math.sin(t * 5 + i)) : 0;
        pop(o.c, t, tI + i * .22, { d: .34, from: .5, y: 40, over: 2.6, dy: float(t, 5, 2.6, i * .3) });
        const a = tS + i * .3, q = eo(prog(t, a, .5)), sc = o.it.score;
        const good = sc >= 7, col = good ? '255,106,61' : '255,255,255';
        o.rg.style.background = `conic-gradient(rgba(${col},1) ${q * sc * 36}deg, #3a3a46 0deg)`;
        o.rg.style.webkitMaskImage = 'radial-gradient(closest-side, transparent 72%, #000 73%)';
        o.rg.style.opacity = t < a ? .5 : 1;
        o.num.innerHTML = t < a ? '' : `${Math.max(1, Math.round(sc * q))}<span style="font-size:28px;color:var(--dim);letter-spacing:0">/10</span>`;
        o.num.style.transform = `scale(${t < a ? 1 : lerp(.6, 1, back(prog(t, a, .3), 3))})`;
        o.c.style.setProperty('--g', good && t > a + .4 ? .5 + .3 * Math.sin(t * 5) : .12);
        if (!good && t > a + .6) o.c.style.opacity = 1 - .35 * prog(t, a + .6, .4);
        o.rec.style.opacity = prog(t, a + .4, .2);
      });
      if (lab) showNote(lab, t, tS + .6);
    };
  };

  // ---- People and their agents, row by row: a line joins each pair (no label: the caption says "their own")
  SCENES.pairs = (root, s) => {
    const P = s.props, rows = P.pairs;
    const svg = svgLayer(root);
    const R2 = rows.map((r, i) => {
      const y = 372 + i * 278;
      const pc = personCard(root, r.person, 302, y, 300);
      const ac = agentCard(root, r.agent, 688, y, 320, 150);
      const ln = svg.add('line', { x1: 452, y1: y, x2: 528, y2: y, stroke: '#ff6a3d', 'stroke-width': 10, 'stroke-linecap': 'round' });
      ln.style.filter = 'drop-shadow(0 0 10px rgba(255,106,61,.95))';
      const dotE = el('div', 'c', null, root); at(dotE, 452, y, 22, 22); dotE.style.cssText += ';border-radius:50%;background:#fff;box-shadow:0 0 16px 5px rgba(255,106,61,.95)';
      return { pc, ac, ln, dotE, y };
    });
    return (t) => {
      R2.forEach((o, i) => {
        const a = s.start + .1 + i * .2, hi = s.cues['p' + i];
        pop(o.pc, t, a, { d: .34, from: .4, y: 20, dy: float(t, 5, 2.6, i * .3) });
        o.ln.style.opacity = clamp((t - a - .2) / .2);
        const pulse = hi != null && t >= hi ? 1 - prog(t, hi, .7) : 0;
        const q = pop(o.ac, t, a + .3, { d: .34, from: .3, y: 20, dy: float(t, 6, 2.6, i * .3 + .2), scale: 1 + .07 * Math.sin(pulse * Math.PI) });
        o.ac.style.setProperty('--g', q > 0 ? Math.max(.3, pulse) : 0);
        const tr = ((t + i * .4) / 1.1) % 1;
        o.dotE.style.left = lerp(452, 528, tr) + 'px'; o.dotE.style.opacity = t > a + .5 ? Math.sin(tr * Math.PI) : 0;
      });
    };
  };

  // ---- Inviting a teammate: an email, a role, a one-time link (the card's title is the first caption,
  // so the script hides it)
  function qrSvg(seed, n = 21, size = 150) {
    const rnd = rand(seed), u = size / n; let r = '';
    const finder = (x, y) => `<rect x="${x * u}" y="${y * u}" width="${7 * u}" height="${7 * u}" fill="#111"/><rect x="${(x + 1) * u}" y="${(y + 1) * u}" width="${5 * u}" height="${5 * u}" fill="#fff"/><rect x="${(x + 2) * u}" y="${(y + 2) * u}" width="${3 * u}" height="${3 * u}" fill="#111"/>`;
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      if ((x < 8 && y < 8) || (x > n - 9 && y < 8) || (x < 8 && y > n - 9)) continue;
      if (rnd() < .48) r += `<rect x="${x * u}" y="${y * u}" width="${u + .3}" height="${u + .3}" fill="#111"/>`;
    }
    return `<svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" style="display:block">${r}${finder(0, 0)}${finder(n - 7, 0)}${finder(0, n - 7)}</svg>`;
  }
  SCENES.invite = (root, s) => {
    const P = s.props, X = CX, Y = 650;
    const c = stack(root, X, Y, BOX.w, 22);
    row(c, `${icn('users', 52, 'var(--accent)')}<span style="margin-left:16px">${P.title ?? 'Invite a teammate'}</span>`, 'font-size:44px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center;white-space:nowrap');
    row(c, 'Email', 'font-size:27px;color:var(--dim);font-weight:600;margin-bottom:-12px');
    const em = row(c, '', 'height:92px;border-radius:22px;background:var(--field);border:4px solid var(--edge);display:flex;align-items:center;padding:0 24px;font-size:36px;font-weight:700;letter-spacing:-.03em;white-space:nowrap');
    const r2 = row(c, '', 'display:flex;align-items:center;gap:12px');
    ['Member', 'Admin'].forEach((n, i) => { const e = el('div', '', n, r2); e.style.cssText = `padding:12px 26px;border-radius:18px;font-size:30px;font-weight:700;${i ? 'color:var(--mute);border:3px solid var(--edge)' : 'background:#fff;color:#15151c;border:3px solid #fff'}`; });
    const btn = row(r2, P.button ?? 'Send', 'margin-left:auto;width:190px;height:78px;border-radius:20px;background:var(--accent);color:#fff;display:grid;place-items:center;font-size:34px;font-weight:800');
    const res = row(c, '', 'border-radius:26px;background:var(--field);border:4px solid var(--accent);display:flex;align-items:center;gap:28px;padding:26px');
    res.innerHTML = `<div style="width:196px;height:196px;border-radius:18px;background:#fff;display:grid;place-items:center;flex:none">${qrSvg(5, 21, 172)}</div>`
      + `<div><div style="font-size:42px;font-weight:800;letter-spacing:-.03em;line-height:1.1;display:flex;align-items:center;gap:12px">${icn('check', 46, 'var(--accent)')}${P.ready ?? 'Ready'}</div>`
      + `<div style="font-size:29px;color:var(--dim);font-weight:600;margin-top:14px;line-height:1.25">${P.link ?? 'Single use. She sets her password.'}</div></div>`;
    const tLink = s.cues.link ?? s.start + 1.4;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      const t0 = s.start + .15, n = Math.floor(clamp((t - t0) / Math.max(.4, tLink - .45 - t0)) * P.email.length);
      em.innerHTML = P.email.slice(0, n) + (n < P.email.length && t > t0 ? '<span style="display:inline-block;width:4px;height:42px;background:#fff;margin-left:2px"></span>' : '');
      const press = prog(t, tLink - .25, .1) * (1 - prog(t, tLink - .1, .12));
      btn.style.transform = `scale(${1 - .08 * press})`;
      btn.innerHTML = t >= tLink ? icn('check', 44) : (P.button ?? 'Send');
      const q = rise(res, t, tLink, .3, 26);
      res.style.boxShadow = q > 0 ? `0 0 ${50 * (1 - prog(t, tLink + .3, .8)) + 10}px rgba(255,106,61,.55)` : 'none';
    };
  };

  // ---- Access: give a person a seat (she becomes the owner of an agent: a key badge lands on her row)
  SCENES.seat = (root, s) => {
    const P = s.props, X = CX, Y = 650, rows = P.rows, Hd = 150 + rows.length * 156;
    const c = card(root, X, Y, BOX.w, Hd);
    txt(c, `${icn('key', 50, 'var(--accent)')}<span style="margin-left:16px">${P.title ?? 'Access'}</span>`, 'left:38px;top:36px;font-size:44px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center');
    const rs = rows.map((r, i) => {
      const e = txt(c, '', `left:24px;right:24px;top:${128 + i * 156}px;height:136px;border-radius:26px;display:flex;align-items:center;padding:0 18px`);
      e.innerHTML = `<div style="width:318px;display:flex;align-items:center;gap:18px">${badgeIcon(r.icon, 84, 18)}<div><div style="font-size:42px;font-weight:800;letter-spacing:-.03em">${r.agent}</div><div style="font-size:24px;color:var(--dim);font-weight:600;white-space:nowrap;letter-spacing:-.02em">${r.role}</div></div></div><div class="own" style="flex:1"></div>`;
      return { row: e, own: e.querySelector('.own'), r };
    });
    const who = (o) => `<div style="display:flex;align-items:center;gap:14px">${face(o, 72, 28)}<span style="font-size:38px;font-weight:800;letter-spacing:-.03em">${o}</span><span style="display:inline-grid;place-items:center;width:54px;height:54px;border-radius:50%;background:var(--accent);color:#fff;padding:11px;margin-left:auto">${ICONS.key}</span></div>`;
    const tSeat = s.cues.seat ?? s.start + 1.2;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      rs.forEach((o, i) => {
        rise(o.row, t, s.start + .25 + i * .12, .26, 14);
        const pending = o.r.pending, on = !pending || t >= tSeat;
        o.own.innerHTML = on ? who(o.r.owner) : `<div style="height:72px;border-radius:20px;border:4px dashed var(--accent);display:grid;place-items:center;color:var(--accent)"><span style="width:44px;height:44px;display:inline-flex">${ICONS.user}</span></div>`;
        if (pending) {
          const q = prog(t, tSeat, .5);
          o.row.style.background = on ? `rgba(255,106,61,${.24 - .06 * q})` : 'transparent';
          o.row.style.boxShadow = on ? `inset 0 0 0 4px rgba(255,106,61,${1 - .3 * q}), 0 0 ${36 * (1 - q)}px rgba(255,106,61,.6)` : 'none';
          o.own.style.transform = on ? `scale(${1 + .14 * Math.sin(q * Math.PI)})` : 'none'; o.own.style.transformOrigin = '0 50%';
        } else o.row.style.opacity = Math.min(+o.row.style.opacity, .8);
      });
    };
  };

  // ---- The org chart: people on top, the agents they own below -----------------------------------
  SCENES.orgchart = (root, s) => {
    const P = s.props, xs = [266, 500, 734], yp = 386, ya = 878, NW = 220, NH = 268;
    const svg = svgLayer(root);
    const node = (o, x, y, human) => {
      const c = card(root, x, y, NW, NH, 30);
      c.style.cssText += ';display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px';
      c.innerHTML = `${human ? face(o.name, 118, 46) : badgeIcon(o.icon, 118, 26)}<div style="font-size:${human ? 42 : 46}px;font-weight:800;letter-spacing:-.03em;margin-top:6px">${o.name}</div><div style="font-size:24px;color:var(--dim);font-weight:600;white-space:nowrap;letter-spacing:-.02em">${o.role}</div>`;
      return c;
    };
    const links = xs.map((x) => svg.add('line', { x1: x, y1: yp + NH / 2, x2: x, y2: ya - NH / 2, stroke: '#ff6a3d', 'stroke-width': 9, 'stroke-dasharray': '4 20', 'stroke-linecap': 'round' }));
    const rail = svg.add('line', { x1: xs[0], y1: (yp + ya) / 2, x2: xs[2], y2: (yp + ya) / 2, stroke: 'rgba(255,255,255,.3)', 'stroke-width': 5, 'stroke-linecap': 'round' });
    const ppl = P.people.map((o, i) => node(o, xs[i], yp, true));
    const ags = P.agents.map((o, i) => node(o, xs[i], ya, false));
    const ghosts = xs.map((x) => { const g = el('div', 'c', null, root); at(g, x, ya, NW, NH); g.style.cssText += ';border-radius:30px;border:5px dashed rgba(255,255,255,.3)'; root.insertBefore(g, ags[0]); return g; });
    const tLinks = s.cues.links ?? s.start + .9;
    return (t) => {
      ghosts.forEach((g, i) => { g.style.opacity = t < tLinks - .2 + i * .14 ? clamp((t - s.start - .3 - i * .1) / .25) * (.6 + .4 * Math.sin(t * 5 + i)) : 0; });
      ppl.forEach((c, i) => pop(c, t, s.start + .08 + i * .1, { d: .34, from: .4, y: 20, dy: float(t, 5, 2.6, i * .3) }));
      rail.style.opacity = clamp((t - s.start - .3) / .3);
      ags.forEach((c, i) => {
        pop(c, t, tLinks - .2 + i * .14, { d: .34, from: .3, y: 20, over: 2.8, dy: float(t, 5, 2.6, i * .3 + .2) });
        c.style.setProperty('--g', t > tLinks + i * .14 ? .35 + .5 * (1 - prog(t, tLinks + .5, .8)) : .1);
      });
      links.forEach((l, i) => { l.style.opacity = clamp((t - tLinks - i * .14) / .25); l.setAttribute('stroke-dashoffset', -t * 40); });
    };
  };

  // ---- Agent asks agent on a person's behalf, and brings the answer back -------------------------
  SCENES.relay = (root, s) => {
    const P = s.props;
    const H = { x: CX, y: 330 }, A = { x: 316, y: 880 }, B = { x: 684, y: 880 };
    const svg = svgLayer(root);
    const line = (p, q) => svg.add('line', { x1: p.x, y1: p.y, x2: q.x, y2: q.y, stroke: 'rgba(255,106,61,.35)', 'stroke-width': 8, 'stroke-linecap': 'round' });
    const lHA = line(H, A), lAB = line({ x: A.x, y: A.y + 110 }, { x: B.x, y: B.y + 110 });
    const pc = personCard(root, P.person, H.x, H.y, 330);
    const ac = agentCard(root, P.from, A.x, A.y, 320, 150), bc = agentCard(root, P.to, B.x, B.y, 320, 150);
    const bubble = (html, accent) => {
      const e = el('div', 'c', html, root);
      e.style.cssText += `;padding:20px 30px;border-radius:30px;font-size:38px;font-weight:800;letter-spacing:-.03em;white-space:nowrap;z-index:3;${accent ? 'background:var(--accent);color:#fff;border:4px solid #fff;box-shadow:0 0 36px rgba(255,106,61,.65)' : 'background:#fff;color:#15151c;box-shadow:0 20px 40px -10px rgba(0,0,0,.8)'}`;
      return e;
    };
    const m1 = bubble(P.m1, false), m2 = bubble(P.m2, false), m3 = bubble(P.m3, true);
    const m4 = bubble(`${icn('check', 38)}<span style="margin-left:10px">${P.m4}</span>`, true);
    m3.style.fontSize = '64px'; m3.style.padding = '10px 36px';
    const tAsk = s.cues.ask ?? s.start + 1, tRep = s.cues.reply ?? tAsk + .9, tBack = s.cues.back ?? tRep + .9;
    let t0 = 0;
    const show = (e, x, y, a, b) => { keepIn(e, x, y); pop(e, t0, a, { d: .3, from: .3, y: 20, over: 2.8 }); if (t0 > b) e.style.opacity = 1 - prog(t0, b, .18); };
    return (t) => {
      t0 = t;
      pop(pc, t, s.start, { d: .34, from: .5, y: 20, dy: float(t, 5, 2.6) });
      pop(ac, t, s.start + .1, { d: .34, from: .5, y: 20, dy: float(t, 5, 2.6, .3) });
      pop(bc, t, s.start + .2, { d: .34, from: .5, y: 20, dy: float(t, 5, 2.6, .6) });
      const glow = (l, a, b) => { const on = t >= a && t < b; l.setAttribute('stroke', on ? '#ff6a3d' : 'rgba(255,106,61,.35)'); l.style.filter = on ? 'drop-shadow(0 0 12px rgba(255,106,61,.95))' : ''; };
      glow(lHA, s.start + .3, tAsk); glow(lAB, tAsk, tBack);
      if (t >= tBack) glow(lHA, tBack, Infinity);
      show(m1, 420, 520, s.start + .3, tAsk - .08);
      show(m2, 500, 690, tAsk, tBack - .05);
      show(m3, 620, 1012, tRep, tBack - .05);
      show(m4, 500, 560, tBack, Infinity);
      ac.style.setProperty('--g', (t > s.start + .4 && t < tAsk + .3) || t > tBack - .2 ? .7 : .15);
      bc.style.setProperty('--g', t > tAsk + .2 && t < tBack ? .7 : .15);
      pc.style.setProperty('--g', t > tBack ? .5 + .4 * Math.sin(t * 6) : .15);
    };
  };

  // ---- Each person's own view: only the agents they were given ------------------------------------
  SCENES.onlymine = (root, s) => {
    const P = s.props;
    const panel = (v, x) => {
      const c = card(root, x, 650, 336, 700);
      txt(c, `${face(v.name, 84, 32)}<span style="margin-left:18px">${v.name}</span>`, 'left:28px;top:30px;font-size:46px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center;white-space:nowrap');
      const mine = txt(c, `${badgeIcon(v.icon, 84, 18)}<span>${v.agent}</span>`, 'left:20px;right:20px;top:160px;height:132px;border-radius:26px;display:flex;align-items:center;gap:18px;padding:0 18px;font-size:46px;font-weight:800;letter-spacing:-.03em;background:rgba(255,106,61,.24);box-shadow:inset 0 0 0 4px var(--accent)');
      const locks = [0, 1].map((k) => txt(c, `${icn('lock', 44, 'var(--mute)')}<span style="flex:1;height:26px;border-radius:13px;background:#3a3a46"></span>`, `left:20px;right:20px;top:${322 + k * 126}px;height:104px;border-radius:26px;display:flex;align-items:center;gap:18px;padding:0 22px;border:4px dashed var(--edge)`));
      txt(c, v.note ?? 'No admin pages', 'left:28px;right:20px;top:586px;font-size:29px;color:var(--dim);font-weight:700;line-height:1.2;letter-spacing:-.02em');
      return { c, mine, locks };
    };
    const V = P.views.map((v, i) => panel(v, i ? 680 : 320));
    const tOnly = s.cues.only ?? s.start + 1;
    return (t) => {
      V.forEach((o, i) => {
        pop(o.c, t, s.start + i * .12, { d: .34, from: .5, y: 40, dy: float(t, 5, 2.6, i * .4) });
        rise(o.mine, t, s.start + .25 + i * .12, .26, 12);
        o.locks.forEach((l, k) => { const q = rise(l, t, tOnly + k * .1 + i * .08, .22, 10); l.style.opacity = q ? .4 + .6 * eo(q) : 0; });
        o.c.style.setProperty('--g', t > tOnly ? .35 + .4 * (1 - prog(t, tOnly + .4, .8)) : .12);
      });
    };
  };
  // ===============================================================================================
  // Series 3: any model per agent (models), and Olano on your own machine (local)

  // ---- The team, one model each. A row is an agent (name and icon) and the model chip that snaps on:
  // the model's family, and under it how the setting is written (provider:model). The script hides the
  // caption for each family name; the caption says what that agent's job is.
  SCENES.modelteam = (root, s) => {
    const P = s.props, rows = P.rows, Y0 = 338, STEP = 208, AX = 318, CXX = 682, CW = 332, CH = 150;
    const svg = svgLayer(root);
    const R2 = rows.map((r, i) => {
      const y = Y0 + i * STEP;
      const link = svg.add('line', { x1: AX + 150, y1: y, x2: CXX - CW / 2, y2: y, stroke: '#ff6a3d', 'stroke-width': 8, 'stroke-linecap': 'round', pathLength: 1, 'stroke-dasharray': 1 });
      const a = agentCard(root, { name: r.name, icon: r.icon }, AX, y, 332, CH);
      const slot = el('div', 'c', null, root); at(slot, CXX, y, CW, CH); slot.style.cssText += ';border-radius:30px;border:4px dashed rgba(255,255,255,.3)';
      const chip = el('div', 'c', '', root); at(chip, CXX, y, CW, CH);
      chip.style.cssText += ';border-radius:30px;background:var(--accent);border:5px solid #fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;box-shadow:0 0 40px rgba(255,106,61,.7),0 16px 34px rgba(0,0,0,.55);z-index:2';
      el('div', '', r.model, chip).style.cssText = `font-size:${r.model.length > 7 ? 52 : 60}px;font-weight:900;letter-spacing:-.04em;line-height:1.05;color:#fff;white-space:nowrap`;
      el('div', 'mono', r.setting, chip).style.cssText = 'font-size:26px;font-weight:700;color:#160d09;white-space:nowrap';
      return { a, slot, chip, link, at: s.cues['m' + i] ?? s.start + .8 + i * .7 };
    });
    return (t) => {
      const lt = t - s.start;
      R2.forEach((o, i) => {
        pop(o.a, t, s.start + .04 + i * .07, { d: .34, from: .4, y: 24, over: 2.6, dy: float(t, 5, 2.6, i * .25) });
        o.slot.style.opacity = t < o.at - .05 ? clamp(lt * 4 - i * .3) * .9 : 0;
        pop(o.chip, t, o.at - .06, { d: .3, from: .3, over: 3.2, y: 0, dx: (1 - eo(prog(t, o.at - .06, .3))) * 160, rot0: 14, dy: float(t, 5, 2.6, i * .25) });
        o.link.setAttribute('stroke-dashoffset', 1 - eo(prog(t, o.at - .02, .25)));
        o.a.style.setProperty('--g', t >= o.at ? Math.max(.25, 1 - prog(t, o.at + .15, .6)) : .1);
      });
    };
  };

  // ---- One conversation, two models: the model chip opens, another provider is picked, and the chat
  // carries on below the same messages. Bubbles carry a small tag of the model that wrote them.
  SCENES.modelpick = (root, s) => {
    const P = s.props, X = CX, Y = 650, Hd = 730;
    const c = card(root, X, Y, BOX.w, Hd);
    c.style.overflow = 'visible';
    txt(c, `${badgeIcon(P.icon ?? 'headset', 84, 18)}<span style="margin-left:18px">${P.agent}</span>`, 'left:30px;top:26px;font-size:46px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center');
    const chip = txt(c, '', 'right:30px;top:32px;height:76px;border-radius:999px;border:4px solid var(--accent);background:#15151c;display:flex;align-items:center;gap:10px;padding:0 20px 0 22px;font-size:36px;font-weight:800;letter-spacing:-.03em;white-space:nowrap;transform-origin:100% 50%');
    txt(c, '', 'left:0;right:0;top:132px;height:3px;background:#3a3a46');
    const list = txt(c, '', 'left:26px;right:26px;top:158px;bottom:26px;display:flex;flex-direction:column;gap:16px');
    const bubble = (m) => {
      const me = m.who === 'user';
      const e = el('div', '', '', list);
      e.style.cssText = `max-width:520px;padding:18px 26px;border-radius:30px;font-size:35px;line-height:1.22;font-weight:700;letter-spacing:-.025em;${me ? 'align-self:flex-end;background:#fff;color:#15151c;border-bottom-right-radius:8px' : 'align-self:flex-start;background:#2a2a36;border:3px solid var(--edge);border-bottom-left-radius:8px'}`;
      e.innerHTML = m.text + (m.by ? `<div style="margin-top:10px;display:inline-flex;align-items:center;gap:8px;padding:3px 16px 4px 12px;border-radius:999px;background:var(--accent);color:#fff;font-size:25px;font-weight:800">${icn('cpu', 26)}${m.by}</div>` : '');
      return { e, me };
    };
    const before = P.before.map(bubble), after = P.after.map(bubble);
    const menu = txt(c, '', 'right:30px;top:120px;width:430px;border-radius:28px;background:#101016;border:4px solid var(--accent);padding:14px;display:flex;flex-direction:column;gap:8px;box-shadow:0 0 50px rgba(255,106,61,.5),0 30px 60px rgba(0,0,0,.8);z-index:5;transform-origin:100% 0');
    const opts = P.options.map((o) => {
      const e = el('div', '', `<span>${o.provider}</span><span class="mono" style="font-size:25px;font-weight:700;opacity:.85">${o.setting}</span>`, menu);
      e.style.cssText = 'height:86px;border-radius:18px;display:flex;align-items:center;justify-content:space-between;padding:0 22px;font-size:37px;font-weight:800;letter-spacing:-.03em;white-space:nowrap';
      return e;
    });
    const finger = el('div', 'c', null, root); at(finger, 0, 0, 96, 96);
    finger.style.cssText += ';border-radius:50%;background:rgba(255,255,255,.95);box-shadow:0 0 0 8px rgba(255,255,255,.28),0 12px 30px rgba(0,0,0,.6);z-index:6';
    const tOpen = s.cues.open ?? s.start + .5, tPick = s.cues.pick ?? tOpen + .7, tGo = s.cues.go ?? tPick + .8;
    const fromI = P.from ?? 0, toI = P.to ?? 1;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      const picked = t >= tPick;
      chip.innerHTML = `${icn('cpu', 38, 'var(--accent)')}<span>${P.options[picked ? toI : fromI].label}</span>${icn('chevron', 30, 'var(--dim)')}`;
      const cq = prog(t, tPick, .3);
      chip.style.transform = `scale(${1 + (picked ? .14 * Math.sin(cq * Math.PI) : .06 * Math.sin(prog(t, tOpen - .1, .25) * Math.PI))})`;
      chip.style.boxShadow = picked ? `0 0 ${30 + 30 * (1 - cq)}px rgba(255,106,61,.8)` : 'none';
      chip.style.background = picked && cq < 1 ? 'var(--accent)' : '#15151c';
      before.forEach((o, i) => { const q = prog(t, s.start + .12 + i * .14, .24); o.e.style.opacity = eo(q); o.e.style.transform = `translateY(${(1 - eo(q)) * 20}px)`; });
      after.forEach((o, i) => {
        const at0 = tGo + i * .42;
        o.e.style.visibility = t >= at0 - .04 ? 'visible' : 'hidden';
        const q = prog(t, at0 - .04, .26);
        o.e.style.opacity = eo(q); o.e.style.transform = `translateY(${(1 - eo(q)) * 30}px) scale(${lerp(.8, 1, back(q, 2.4))})`;
        o.e.style.transformOrigin = o.me ? '100% 100%' : '0 100%';
      });
      const mo = eo(prog(t, tOpen, .22)) * (1 - prog(t, tPick + .16, .16));
      menu.style.opacity = mo; menu.style.transform = `scale(${lerp(.7, 1, back(prog(t, tOpen, .22), 2))})`;
      menu.style.visibility = mo > 0 ? 'visible' : 'hidden';
      opts.forEach((e, i) => {
        const cur = picked ? i === toI : i === fromI, hov = !picked && i === toI && t > tPick - .3;
        e.style.background = cur ? 'var(--accent)' : hov ? '#2a2a36' : 'transparent';
        e.style.color = '#fff';
      });
      // the finger: to the chip, then down to the option it picks
      const top = Y - Hd / 2, cx0 = X + BOX.w / 2 - 130, cy0 = top + 70, ox = X + BOX.w / 2 - 150, oy = top + 120 + 14 + toI * 94 + 43;
      const a = eo(prog(t, tOpen - .45, .35)), b = eo(prog(t, tPick - .4, .32));
      const fx = lerp(lerp(cx0 + 150, cx0, a), ox, b), fy = lerp(lerp(cy0 + 220, cy0 + 8, a), oy + 8, b) + float(t, 5, 2.6);
      finger.style.left = fx + 'px'; finger.style.top = fy + 'px';
      const down = Math.max(prog(t, tOpen - .08, .08) * (1 - prog(t, tOpen + .08, .1)), prog(t, tPick - .08, .08) * (1 - prog(t, tPick + .08, .1)));
      finger.style.opacity = clamp((t - (tOpen - .5)) / .15) * (1 - prog(t, tPick + .22, .2));
      finger.style.transform = `translate(-50%,-50%) scale(${1 - .18 * down})`;
      c.style.setProperty('--g', t >= tGo ? .3 + .5 * (1 - prog(t, tGo + .2, .8)) : .2);
    };
  };

  // ---- A laptop with the Olano mark on its screen. `hero`: the cover picture (rings and three icons).
  // Otherwise: a model chip appears on the screen, a dashed line is drawn around the machine, and the
  // way out to a cloud is cut (no words: the caption says what stays inside).
  SCENES.laptop = (root, s) => {
    const P = s.props, hero = !!P.hero, X = CX, Y = hero ? 640 : 690, LW = hero ? 600 : 560, LH = hero ? 384 : 350;
    const ring = hero ? rings(root, X, Y - 30, 330) : null;
    const glow = el('div', 'c', null, root); at(glow, X, Y - 20, 900, 900);
    glow.style.cssText += ';border-radius:50%;background:radial-gradient(closest-side, rgba(255,106,61,.42), transparent)';
    const svg = svgLayer(root);
    const fence = hero ? null : svg.add('rect', { x: 160, y: 440, width: 680, height: 510, rx: 60, fill: 'rgba(255,106,61,.07)', stroke: '#ff6a3d', 'stroke-width': 7, 'stroke-dasharray': '26 18', 'stroke-linecap': 'round' });
    const way = hero ? null : svg.add('line', { x1: X + 120, y1: Y - LH / 2 - 10, x2: 716, y2: 362, stroke: '#c9c9d3', 'stroke-width': 7, 'stroke-dasharray': '4 18', 'stroke-linecap': 'round' });
    const lap = el('div', 'c', '', root); at(lap, X, Y, 696, LH + 50);
    const lid = el('div', 'abs', '', lap);
    lid.style.cssText += `;left:${(696 - LW) / 2}px;top:0;width:${LW}px;height:${LH}px;border-radius:30px 30px 8px 8px;background:linear-gradient(160deg,#8a8a92,#3a3a40 40%,#5a5a62);padding:14px;box-shadow:0 0 0 4px var(--accent),0 0 70px rgba(255,106,61,.5),0 40px 80px -20px rgba(0,0,0,.9)`;
    const scr = el('div', '', '', lid); scr.style.cssText = 'position:relative;width:100%;height:100%;border-radius:18px;background:radial-gradient(closest-side at 50% 45%, #2a1812, #0e0e13 90%);overflow:hidden';
    const base = el('div', 'abs', '', lap);
    base.style.cssText += `;left:0;right:0;top:${LH}px;height:44px;border-radius:6px 6px 26px 26px;background:linear-gradient(#b9b9c2,#6a6a72);box-shadow:0 22px 40px -8px rgba(0,0,0,.8)`;
    el('div', 'abs', '', base).style.cssText += ';left:50%;top:0;width:150px;height:14px;margin-left:-75px;border-radius:0 0 12px 12px;background:#3a3a40';
    const m = mark(scr, hero ? 210 : 150); at(m, hero ? (LW - 28) / 2 : 150, (LH - 28) / 2); m.draw(1);
    let chip = null, dotEl = null, cloudE = null, stop = null;
    if (!hero) {
      chip = el('div', 'c', `${icn('cpu', 44, '#fff')}<span>${P.chip ?? 'Ollama'}</span>`, scr); at(chip, 380, (LH - 28) / 2);
      chip.style.cssText += ';height:96px;border-radius:26px;background:var(--accent);border:4px solid #fff;display:flex;align-items:center;gap:12px;padding:0 24px 0 20px;font-size:44px;font-weight:900;letter-spacing:-.03em;white-space:nowrap;box-shadow:0 0 30px rgba(255,106,61,.8)';
      dotEl = el('div', 'c', null, scr); at(dotEl, 0, (LH - 28) / 2, 20, 20); dotEl.style.cssText += ';border-radius:50%;background:#fff;box-shadow:0 0 16px 6px rgba(255,106,61,.95);z-index:3';
      cloudE = el('div', 'c', ICONS.cloud, root); at(cloudE, 742, 318, 150, 150); cloudE.style.color = '#c9c9d3';
      stop = el('div', 'c', ICONS.x, root); at(stop, 0, 0, 84, 84);
      stop.style.cssText += ';border-radius:50%;background:#15151c;border:5px solid #fff;color:#fff;padding:18px;z-index:4;box-shadow:0 0 30px rgba(0,0,0,.7)';
    }
    const orbit = hero ? (P.orbit ?? ['code', 'cpu', 'lock']).map((i) => { const a = el('div', 'avatar', ICONS[i], root); at(a, 0, 0, 120, 120); a.style.borderWidth = '5px'; return a; }) : [];
    const tChip = s.cues.chip ?? s.start + .5, tFence = s.cues.fence ?? tChip + .7;
    return (t) => {
      const lt = t - s.start;
      glow.style.opacity = .7 + .3 * Math.sin(t * 3);
      pop(lap, t, s.start + .02, { d: .4, from: .5, y: 40, dy: float(t, 7, 2.6) });
      if (hero) {
        ring(t, clamp(lt / .4));
        m.style.transform = `translate(-50%,-50%) scale(${1 + .03 * Math.sin(t * 4.2)})`;
        orbit.forEach((a, i) => {
          const ang = (t * .62 + i / orbit.length) * Math.PI * 2;
          a.style.left = X + Math.cos(ang) * 290 - 60 + 'px'; a.style.top = Y - 30 + Math.sin(ang) * 350 - 60 + 'px';
          a.style.opacity = 1; a.style.transform = `scale(${1 + .08 * Math.sin(t * 5 + i * 2)})`;
          a.style.zIndex = Math.sin(ang) > 0 ? 3 : 0;
        });
        return;
      }
      pop(chip, t, tChip - .05, { d: .32, from: .2, y: 0, over: 3, rot0: -10 });
      const q = ((t - tChip) / .9) % 1;
      dotEl.style.left = lerp(150, 300, q) + 'px'; dotEl.style.opacity = t > tChip + .2 ? Math.sin(q * Math.PI) : 0;
      const fq = eo(prog(t, tFence - .1, .4));
      fence.style.opacity = fq; fence.setAttribute('stroke-dashoffset', -t * 30);
      fence.style.filter = `drop-shadow(0 0 ${10 + 14 * (1 - prog(t, tFence + .2, .6))}px rgba(255,106,61,.9))`;
      cloudE.style.opacity = clamp(lt / .3) * (t >= tFence ? .45 : 1);
      cloudE.style.transform = `translate(-50%,-50%) translateY(${float(t, 6, 3)}px)`;
      way.style.opacity = clamp(lt / .3) * (t >= tFence ? .3 : .9);
      way.setAttribute('stroke-dashoffset', t >= tFence ? 0 : -t * 60);
      at(stop, 652, 440);
      pop(stop, t, tFence, { d: .3, from: .2, y: 0, over: 3.2, rot0: -40 });
    };
  };

  // ---- Agents in someone else's cloud: three names in a cloud (names and makers in plain text, no
  // logos), then two badges below it light as the caption says where they run and on whose models.
  SCENES.clouds = (root, s) => {
    const P = s.props, X = CX, items = P.items;
    const cl = el('div', 'c', `<svg viewBox="0 0 24 24" width="720" height="720" fill="rgba(28,28,37,.92)" stroke="#c9c9d3" stroke-width=".3" stroke-linejoin="round"><path d="M6.5 19a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 17.6 8.6 5.2 5.2 0 0 1 17.5 19z"/></svg>`, root);
    at(cl, X, 520); cl.style.filter = 'drop-shadow(0 30px 50px rgba(0,0,0,.7))';
    const ys = [412, 532, 652], ws = [286, 470, 470];
    const pills = items.map((it, i) => {
      const e = el('div', 'c', `<span>${it.name}</span><span style="font-size:28px;font-weight:700;color:#55555f;letter-spacing:-.01em">${it.by}</span>`, root); at(e, X - 6, ys[i], ws[i], 104);
      e.style.cssText += ';border-radius:28px;background:#fff;color:#15151c;display:flex;align-items:baseline;justify-content:center;gap:18px;font-size:54px;font-weight:900;letter-spacing:-.04em;line-height:100px;white-space:nowrap;box-shadow:0 14px 34px rgba(0,0,0,.6);z-index:2';
      return e;
    });
    const svg = svgLayer(root);
    const bx = [330, 670], by = 930;
    const lines = bx.map((x) => svg.add('line', { x1: X + (x - X) * .5, y1: 742, x2: x, y2: by - 84, stroke: '#c9c9d3', 'stroke-width': 7, 'stroke-linecap': 'round', 'stroke-dasharray': '4 16' }));
    const badges = ['server', 'cpu'].map((ic, i) => {
      const b = el('div', 'icon c', ICONS[ic], root); at(b, bx[i], by, 160, 160);
      b.style.cssText += ';border-radius:44px;padding:34px;background:#15151c;border:5px solid var(--edge);color:var(--dim);z-index:2';
      return b;
    });
    const lock = el('div', 'icon c', ICONS.lock, root); at(lock, bx[1] + 70, by - 66, 76, 76);
    lock.style.cssText += ';border-radius:50%;background:#fff;color:#15151c;padding:15px;z-index:3;box-shadow:0 8px 20px rgba(0,0,0,.6)';
    const tN = items.map((_, i) => s.cues['n' + i] ?? s.start + .3 + i * .4), tB = [s.cues.cloud ?? tN[2] + 1, s.cues.models ?? tN[2] + 2];
    return (t) => {
      const lt = t - s.start;
      pop(cl, t, s.start, { d: .38, from: .6, y: 30, dy: float(t, 8, 3) });
      pills.forEach((e, i) => pop(e, t, tN[i] - .06, { d: .3, from: .25, over: 3, y: 20, rot0: i % 2 ? 8 : -8, dy: float(t, 8, 3) }));
      badges.forEach((b, i) => {
        const lit = t >= tB[i] - .05, q = prog(t, tB[i] - .05, .3);
        pop(b, t, s.start + .2 + i * .08, { d: .3, from: .5, y: 20, scale: lit ? 1 + .25 * (1 - eo(q)) * Math.sin(q * 6) : 1 });
        b.style.background = lit ? 'var(--accent)' : '#15151c'; b.style.borderColor = lit ? '#fff' : 'var(--edge)'; b.style.color = lit ? '#fff' : 'var(--dim)';
        b.style.boxShadow = lit ? `0 0 ${40 + 30 * (1 - q)}px rgba(255,106,61,.8)` : 'none';
        lines[i].style.opacity = clamp(lt / .3) * (lit ? 1 : .4); lines[i].setAttribute('stroke', lit ? '#ff6a3d' : '#c9c9d3');
        lines[i].setAttribute('stroke-dashoffset', -t * 40);
      });
      at(lock, bx[1] + 70, by - 66);
      pop(lock, t, tB[1] + .1, { d: .28, from: .2, over: 3.2, y: 0, rot0: 30 });
    };
  };

  // ---- A terminal: the one-line install is typed and run, the installer's own lines scroll by, and
  // the local address lights up
  SCENES.terminal = (root, s) => {
    const P = s.props, X = CX, Y = 640, Hd = 690;
    const c = card(root, X, Y, BOX.w, Hd); c.style.background = '#0c0c11'; c.style.overflow = 'hidden';
    txt(c, `<span style="display:flex;gap:14px">${['#ff5f57', '#febc2e', '#28c840'].map((k) => `<i style="width:26px;height:26px;border-radius:50%;background:${k};display:block"></i>`).join('')}</span><span style="margin-left:24px;display:flex;align-items:center;gap:12px;color:var(--dim)">${icn('laptop', 36)}${P.title ?? 'bash'}</span>`,
      'left:0;right:0;top:0;height:84px;padding:0 30px;display:flex;align-items:center;background:#1c1c25;border-bottom:3px solid #3a3a46;font-family:Mono;letter-spacing:0;font-size:28px;font-weight:700');
    const cmd = txt(c, '', 'left:34px;right:30px;top:114px;font-family:Mono;letter-spacing:0;font-size:33px;font-weight:700;line-height:1.38;word-break:break-all;color:#fff');
    const out = txt(c, '', 'left:34px;right:30px;top:312px;display:flex;flex-direction:column;gap:16px;font-family:Mono;letter-spacing:0;font-size:31px;font-weight:600;color:var(--dim)');
    const lines = (P.lines ?? []).map((l) => el('div', '', `<span style="color:${l.ok ? '#4ade80' : 'var(--accent)'};font-weight:800;margin-right:14px">${l.ok ? '✓' : '→'}</span>${l.text}`, out));
    const addr = txt(c, `${dot('#4ade80', 22)}<span>${P.address}</span>`, 'left:30px;right:30px;bottom:34px;height:118px;border-radius:26px;background:var(--accent);border:5px solid #fff;display:flex;align-items:center;justify-content:center;font-family:Mono;letter-spacing:0;font-size:42px;font-weight:800;color:#fff;white-space:nowrap;box-shadow:0 0 40px rgba(255,106,61,.7)');
    const tRun = s.cues.run ?? s.start + 1.2, tUp = s.cues.up ?? tRun + 1.2;
    const t0 = s.start + .15, dur = Math.max(.4, tRun - .12 - t0), full = P.command;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      const n = Math.floor(clamp((t - t0) / dur) * full.length);
      const blink = Math.floor(t * 3) % 2 === 0 || n < full.length;
      cmd.innerHTML = `<span style="color:var(--accent)">$ </span>${full.slice(0, n)}${t < tRun && blink ? '<span style="display:inline-block;width:18px;height:36px;background:#fff;vertical-align:-6px;margin-left:3px"></span>' : ''}`;
      const span = Math.max(.3, tUp - tRun - .15);
      lines.forEach((e, i) => { const a = tRun + .05 + span * i / lines.length; e.style.opacity = t < a ? 0 : .35 + .65 * prog(t, a, .12); e.style.transform = `translateY(${(1 - eo(prog(t, a, .14))) * 10}px)`; });
      const q = prog(t, tUp - .04, .3);
      addr.style.opacity = t < tUp - .04 ? 0 : 1; addr.style.transform = `scale(${lerp(.6, 1, back(q, 3))})`;
      c.style.setProperty('--g', t >= tUp ? 1 - .6 * prog(t, tUp + .2, .8) : .2);
    };
  };

  // ---- Your data: one directory. A big folder, its path, and what it holds
  SCENES.datafolder = (root, s) => {
    const P = s.props, X = CX, items = P.items ?? [];
    const fo = el('div', 'c', `<svg viewBox="0 0 200 160" width="330" height="264"><path d="M10 30a14 14 0 0 1 14-14h50l20 22h82a14 14 0 0 1 14 14v84a14 14 0 0 1-14 14H24a14 14 0 0 1-14-14z" fill="#c9502a"/><path d="M10 62a14 14 0 0 1 14-14h152a14 14 0 0 1 14 14v74a14 14 0 0 1-14 14H24a14 14 0 0 1-14-14z" fill="#ff6a3d"/></svg>`, root);
    at(fo, X, 392); fo.style.filter = 'drop-shadow(0 0 50px rgba(255,106,61,.6)) drop-shadow(0 24px 30px rgba(0,0,0,.6))';
    const m = mark(root, 120); at(m, X, 412); m.draw(1); m.style.zIndex = 2;
    const Hd = 150 + Math.ceil(items.length / 2) * 124, Y = 560 + Hd / 2;
    const c = card(root, X, Y, BOX.w, Hd);
    txt(c, `${icn('disk', 52, 'var(--accent)')}<span style="margin-left:16px">${P.path}</span>`, 'left:34px;top:34px;font-family:Mono;letter-spacing:0;font-size:46px;font-weight:800;display:flex;align-items:center;white-space:nowrap');
    const cells = items.map((it, i) => txt(c, `${icn(it.file ? 'file' : 'folder', 42, 'var(--accent)')}<span>${it.name}</span>`,
      `left:${34 + (i % 2) * 320}px;width:308px;top:${128 + Math.floor(i / 2) * 124}px;height:104px;border-radius:22px;background:var(--field);border:3px solid var(--edge);display:flex;align-items:center;gap:14px;padding:0 20px;font-family:Mono;letter-spacing:0;font-size:31px;font-weight:700;white-space:nowrap`));
    const tOpen = s.cues.open ?? s.start + .5;
    return (t) => {
      pop(fo, t, s.start, { d: .38, from: .3, y: 30, over: 2.8, dy: float(t, 7, 2.6) });
      pop(m, t, s.start + .12, { d: .34, from: .2, y: 30, over: 3, dy: float(t, 7, 2.6) });
      pop(c, t, tOpen - .1, { d: .34, from: .6, y: 50, dy: float(t, 5, 2.6, .3) });   // the path says "data": it waits for the caption to move on
      cells.forEach((e, i) => rise(e, t, tOpen + .08 + i * .09, .24, 14));
      c.style.setProperty('--g', t >= tOpen ? 1 - .7 * prog(t, tOpen + .2, .8) : 0);
    };
  };

  // ---- Side by side: agents in a vendor's cloud and Olano, three rows. A row is an icon and two short
  // values; the caption names what the row is about.
  SCENES.compare = (root, s) => {
    const P = s.props, X = CX, rows = P.rows, RH = 184, Hd = 190 + rows.length * RH + 20, Y = 650;
    const c = card(root, X, Y, BOX.w, Hd);
    const AXc = 268, BXc = 524, CWd = 250;
    txt(c, ICONS.cloud, `left:${AXc - 55}px;top:36px;width:110px;height:110px;color:var(--dim)`);
    const hm = mark(c, 112); at(hm, BXc, 92); hm.draw(1);
    const col = txt(c, '', `left:${BXc - CWd / 2 - 8}px;width:${CWd + 16}px;top:18px;bottom:18px;border-radius:30px;background:rgba(255,106,61,.16);box-shadow:inset 0 0 0 4px var(--accent)`);
    c.insertBefore(col, c.firstChild);
    const R3 = rows.map((r, i) => {
      const y = 180 + i * RH;
      const ic = txt(c, ICONS[r.icon], `left:28px;top:${y + 38}px;width:100px;height:100px;border-radius:28px;background:#15151c;border:4px solid var(--edge);color:#fff;padding:22px`);
      const a = txt(c, r.them, `left:${AXc - 112}px;width:224px;top:${y + 26}px;height:124px;border-radius:26px;background:var(--field);border:3px solid var(--edge);display:grid;place-items:center;font-size:44px;font-weight:800;letter-spacing:-.03em;color:var(--dim);white-space:nowrap`);
      const b = txt(c, r.us, `left:${BXc - CWd / 2 + 10}px;width:${CWd - 20}px;top:${y + 26}px;height:124px;border-radius:26px;background:var(--accent);border:5px solid #fff;display:grid;place-items:center;font-size:${r.us.length > 6 ? 44 : 52}px;font-weight:900;letter-spacing:-.04em;color:#fff;white-space:nowrap;box-shadow:0 0 30px rgba(255,106,61,.7)`);
      return { ic, a, b, at: s.cues['r' + i] ?? s.start + .5 + i * .6 };
    });
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .6, y: 40, dy: float(t, 5, 2.6) });
      R3.forEach((o, i) => {
        rise(o.ic, t, Math.min(o.at - .15, s.start + .2 + i * .1), .24, 14);
        rise(o.a, t, Math.min(o.at - .1, s.start + .26 + i * .1), .24, 14);
        const q = prog(t, o.at - .04, .3);
        o.b.style.opacity = t < o.at - .04 ? 0 : 1; o.b.style.transform = `scale(${lerp(.3, 1, back(q, 3))}) rotate(${(1 - eo(q)) * -8}deg)`;
        o.ic.style.borderColor = t >= o.at ? 'var(--accent)' : 'var(--edge)'; o.ic.style.color = t >= o.at ? 'var(--accent)' : '#fff';
      });
      c.style.setProperty('--g', .3 + .3 * Math.sin(t * 4));
    };
  };

  // ---- A diagram drawing itself: a file card whose boxes pop in one by one, each joined to the
  // one before by a line that draws itself, then a stamp naming the file type. Props: `file` (the
  // title bar), `nodes` [{ label, icon }] (three or four; the first sits on top, the second in the
  // middle, the rest along the bottom), `stamp`. Cues: n0..n3 (each box), `stamp`.
  SCENES.diagram = (root, s) => {
    const P = s.props, X = CX, Y = 660, W = BOX.w, H = 700, nodes = (P.nodes ?? []).slice(0, 4);
    const c = card(root, X, Y, W, H);
    txt(c, `${icn('file', 36, 'var(--accent)')}<span style="margin-left:12px">${P.file ?? 'diagram.png'}</span>`,
      'left:36px;top:26px;font-family:Mono;letter-spacing:0;font-size:30px;font-weight:600;color:var(--dim);display:flex;align-items:center');
    txt(c, '', 'left:0;right:0;top:86px;height:2px;background:var(--line)');
    const bottom = nodes.length - 2, NW = 250, NH = 120;
    const pos = nodes.map((_, i) => i === 0 ? [W / 2, 190] : i === 1 ? [W / 2, 380]
      : [bottom === 1 ? W / 2 : W / 2 + (i === 2 ? -170 : 170), 580]);
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.style.cssText = `position:absolute;left:0;top:0;width:${W}px;height:${H}px;overflow:visible`;
    c.appendChild(svg);
    const lines = pos.map((p, i) => {
      if (!i) return null;
      const from = i === 1 ? pos[0] : pos[1], l = document.createElementNS(NS, 'line');
      const len = Math.hypot(p[0] - from[0], p[1] - from[1]);
      l.setAttribute('x1', from[0]); l.setAttribute('y1', from[1]); l.setAttribute('x2', p[0]); l.setAttribute('y2', p[1]);
      l.setAttribute('stroke', '#ff6a3d'); l.setAttribute('stroke-width', 6); l.setAttribute('stroke-linecap', 'round');
      l.setAttribute('stroke-dasharray', len); l.setAttribute('stroke-dashoffset', len);
      svg.appendChild(l); l._len = len; return l;
    });
    const boxes = nodes.map((n, i) => {
      const b = txt(c, `${icn(n.icon ?? 'cube', 44, i === 1 ? '#fff' : 'var(--accent)')}<span>${n.label}</span>`,
        `left:${pos[i][0] - NW / 2}px;top:${pos[i][1] - NH / 2}px;width:${NW}px;height:${NH}px;border-radius:24px;display:flex;align-items:center;justify-content:center;gap:14px;`
        + `font-size:36px;font-weight:800;letter-spacing:-.02em;white-space:nowrap;`
        + (i === 1 ? 'background:var(--accent);color:#fff;box-shadow:0 0 30px rgba(255,106,61,.6)' : 'background:var(--field);border:4px solid var(--edge);color:#fff'));
      return b;
    });
    const stamp = el('div', 'c', P.stamp ?? 'PNG', root); at(stamp, X + 210, Y - H / 2 + 20);
    stamp.style.cssText += ';padding:6px 34px 10px;background:#fff;color:var(--accent);font-size:64px;font-weight:900;letter-spacing:-.02em;border-radius:22px;'
      + 'box-shadow:0 0 50px rgba(255,106,61,.8),0 14px 30px rgba(0,0,0,.6);z-index:3';
    const span = Math.max(1.2, s.end - s.start - 1.2);
    const tN = nodes.map((_, i) => s.cues['n' + i] ?? s.start + .35 + i * span / nodes.length);
    const tS = s.cues.stamp ?? tN[tN.length - 1] + .7;
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .65, y: 30, dy: float(t, 5, 2.6) });
      boxes.forEach((b, i) => {
        const p = prog(t, tN[i], .3);
        b.style.opacity = clamp((t - tN[i]) / .12);
        b.style.transform = `scale(${lerp(.5, 1, back(p, 2.4))})`;
        if (lines[i]) lines[i].setAttribute('stroke-dashoffset', lines[i]._len * (1 - eo(prog(t, tN[i] - .32, .3))));
      });
      const q = prog(t, tS, .28);
      stamp.style.opacity = t < tS ? 0 : 1;
      stamp.style.transform = `translate(-50%,-50%) rotate(${lerp(-24, 8, eo(q))}deg) scale(${lerp(2, 1, eo(q))})`;
      c.style.setProperty('--g', t > tS ? 1 - .6 * prog(t, tS + .2, .8) : .25);
    };
  };

  // ---- An agent at work in chat: the brief (the script hides its caption), then its tool calls, one
  // row each with the tool's name and its main argument, as the chat lists them; a row ticks off when
  // the next one starts. Props: `agent`, `avatar` (an icon), `q`, `rows` [{ tool, arg }] (three or
  // four), `label`. Cues: `q` (the brief starts), r0..r3 (each row).
  SCENES.toolrun = (root, s) => {
    const P = s.props, X = CX, Y = P.y ?? 640, rows = (P.rows ?? []).slice(0, 4);
    const c = stack(root, X, Y, BOX.w, 20, '30px 34px 34px');
    row(c, `${badgeIcon(P.avatar ?? 'user', 64, 12)}<span style="margin-left:18px">${P.agent}</span>`, 'font-size:38px;font-weight:800;letter-spacing:-.03em;display:flex;align-items:center');
    const qb = words(c, P.q, 'align-self:flex-end;max-width:560px;padding:18px 28px;border-radius:30px 30px 8px 30px;background:var(--accent);color:#fff;font-size:36px;font-weight:700;line-height:1.2;letter-spacing:-.025em');
    const rs = rows.map((r) => {
      const e = row(c, `<span class="st" style="display:inline-grid;place-items:center;width:52px;height:52px;border-radius:50%;flex:none;padding:11px"></span>`
        + `<span style="color:#fff;font-weight:800;flex:none">${r.tool}</span><span style="color:var(--dim);overflow:hidden;text-overflow:ellipsis">${r.arg ?? ''}</span>`,
      'display:flex;align-items:center;gap:16px;padding:12px 20px 12px 14px;border-radius:22px;background:var(--field);border:3px solid var(--edge);font-family:Mono;letter-spacing:0;font-size:29px;font-weight:600;white-space:nowrap');
      e.st = e.querySelector('.st');
      return e;
    });
    const lab = P.label ? note(root, P.label, X, 0) : null;
    const tQ = s.cues.q ?? s.start + .15;
    const tR = rows.map((_, i) => s.cues['r' + i] ?? s.start + .9 + i * .6);
    return (t) => {
      pop(c, t, s.start, { d: .34, from: .65, y: 30, dy: float(t, 5, 2.6) });
      rise(qb, t, s.start + .08, .26, 24);
      qb.reveal(t, tQ, Math.max(tQ + .5, (tR[0] ?? tQ + 1.2) - .25));
      rs.forEach((e, i) => {
        rise(e, t, tR[i] - .05, .24, 18);
        const done = t >= (i + 1 < tR.length ? tR[i + 1] : s.end - .5) - .1;
        const fresh = 1 - prog(t, (i + 1 < tR.length ? tR[i + 1] : s.end - .5) - .1, .3);
        e.st.innerHTML = done ? ICONS.check : ICONS.tool;
        e.st.style.background = done ? 'var(--accent)' : '#15151c';
        e.st.style.border = done ? '0' : '4px solid var(--accent)';
        e.st.style.color = done ? '#fff' : 'var(--accent)';
        e.st.style.transform = done ? `scale(${1 + .25 * fresh * Math.sin(fresh * Math.PI)})` : `rotate(${Math.sin(t * 9) * 14}deg)`;
        e.style.borderColor = !done && t >= tR[i] ? 'var(--accent)' : 'var(--edge)';
      });
      c.style.setProperty('--g', .2 + .15 * Math.sin((t - s.start) * 5));
      if (lab) { lab.style.left = X + 'px'; lab.style.top = Y + c.offsetHeight / 2 + 44 + 'px'; showNote(lab, t, tR[0] ?? s.start + .6); }
    };
  };

  // ---- A video, as frames of the real file on a phone: the frames take turns (a slow push-in on
  // each) while a progress bar runs under them. Props: `frames` (image URLs under /assets, 9:16),
  // `label` (a pill under the phone that says where the frames come from). Cues: f1..f5 (each frame
  // after the first; by default they are spread over the scene).
  SCENES.film = (root, s) => {
    const P = s.props, X = CX, Y = P.y ?? 615, frames = P.frames ?? [];
    const PW = 330, PH = 600;
    const glow = el('div', 'c', null, root); at(glow, X, Y, 760, 760);
    glow.style.background = 'radial-gradient(closest-side, rgba(255,106,61,.4), transparent)'; glow.style.borderRadius = '50%';
    const phone = el('div', 'c', '<div class="scr" style="position:absolute;inset:12px;border-radius:40px;overflow:hidden;background:#000"></div>', root);
    at(phone, X, Y, PW, PH);
    phone.style.cssText += ';border-radius:52px;background:linear-gradient(145deg,#6a6a70,#2a2a2e 45%,#4a4a50);box-shadow:0 0 0 4px var(--accent),0 0 60px rgba(255,106,61,.45),0 40px 80px -20px rgba(0,0,0,.9);z-index:2';
    const scr = phone.querySelector('.scr');
    const imgs = frames.map((src) => {
      const im = el('img', '', null, scr); im.src = src;
      im.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0;transform-origin:50% 35%';
      return im;
    });
    // `still: true` shows pictures, not a video: no play button and no progress bar.
    const still = !!P.still;
    const bar = el('div', '', null, scr); bar.style.cssText = 'position:absolute;left:20px;right:20px;bottom:22px;height:8px;border-radius:4px;background:rgba(255,255,255,.3);overflow:hidden' + (still ? ';display:none' : '');
    const fill = el('div', '', null, bar); fill.style.cssText = 'height:100%;width:0;background:#fff';
    const play = el('div', 'c', ICONS.play, root); at(play, X, Y, 150, 150);
    play.style.cssText += ';border-radius:50%;padding:38px 32px 38px 44px;background:var(--accent);color:#fff;border:7px solid #fff;box-shadow:0 0 50px rgba(255,106,61,.8);z-index:3' + (still ? ';display:none' : '');
    const lab = P.label ? note(root, P.label, X, Y + PH / 2 + 52) : null;
    const span = Math.max(1.2, s.end - s.start - .3);
    const tF = frames.map((_, i) => (i === 0 ? s.start + .2 : s.cues['f' + i] ?? s.start + .2 + span * i / frames.length));
    return (t) => {
      pop(phone, t, s.start, { d: .4, from: .45, y: 80, rot: 0, rot0: 12, dy: float(t, 6, 2.6) });
      glow.style.opacity = .7 + .3 * Math.sin(t * 3);
      imgs.forEach((im, i) => {
        im.style.opacity = clamp((t - tF[i]) / .16);
        im.style.transform = `scale(${1.02 + .06 * prog(t, tF[i], 2.4)})`;
      });
      fill.style.width = 100 * clamp((t - tF[0]) / Math.max(.5, s.end - .2 - tF[0])) + '%';
      const pq = prog(t, s.start + .05, .3), out = prog(t, tF[0] + .15, .25);
      play.style.opacity = t < s.start + .05 ? 0 : 1 - out;
      play.style.transform = `translate(-50%,-50%) scale(${lerp(.3, 1, back(pq, 3)) * (1 + .5 * out)})`;
      phone.style.setProperty('--g', .3);
      if (lab) showNote(lab, t, s.start + .5);
    };
  };
  // shared with components-film.js (the landscape, silent films)
  R.mark = mark; R.ICONS = ICONS; R.icon = icon;
})();
