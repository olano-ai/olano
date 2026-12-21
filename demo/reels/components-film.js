// Scenes for the landscape, silent films (script options format: 'landscape', silent: true; see
// make.mjs). Same contract as components.js: `SCENES.<name> = (el, scene) => update(t)`, the scene
// builds its DOM once and draws the state at absolute time t. Three differences from the 9:16 reels:
//
//   - coordinates are VIDEO pixels (1920x1080); the stage adds no scale of its own;
//   - a scene moves its own camera: everything sits in a `world` layer and `camera(world, keys)`
//     eases it between keys {t, x, y, z} (the world point x,y is put at the centre of the frame at
//     zoom z; t is seconds from the scene's start);
//   - the on-screen text is the product's own UI text and two headline lines, so nothing here is
//     under about 24px in the frame once the camera has pushed in.
//
// The stylised dashboard is drawn after the real one (olano/dashboard_2.0): dark panels, one orange
// accent, line icons. Services are named in text with neutral glyphs; there are no third-party logos.
(() => {
  const { el, prog, eo, eio, back, lerp, clamp, float, mark, ICONS } = R;
  const W = 1920, H = 1080;

  const st = document.createElement('style');
  st.textContent = `
  .f { position: absolute; }
  .f-world { position: absolute; left: 0; top: 0; width: ${W}px; height: ${H}px; transform-origin: 0 0; will-change: transform; }
  .f-win { position: absolute; border-radius: 24px; background: #121217; border: 1.5px solid rgba(255,255,255,.14); overflow: hidden;
    box-shadow: 0 0 0 1px rgba(0,0,0,.6), 0 60px 140px -30px rgba(0,0,0,.9), 0 0 160px rgba(var(--accent-rgb),.14); }
  .f-bar { position: absolute; left: 0; right: 0; top: 0; height: 46px; background: #1a1a20; border-bottom: 1px solid rgba(255,255,255,.08); }
  .f-bar i { position: absolute; top: 16px; width: 14px; height: 14px; border-radius: 50%; }
  .f-url { position: absolute; left: 50%; top: 9px; width: 420px; margin-left: -210px; height: 28px; border-radius: 8px; background: #101014;
    color: #b9b9c4; font-size: 15px; font-weight: 500; text-align: center; line-height: 28px; letter-spacing: 0; }
  .f-side { position: absolute; border-radius: 18px; background: #18181e; border: 1px solid rgba(255,255,255,.09); }
  .f-side .row { position: absolute; left: 22px; right: 22px; font-size: 17px; font-weight: 500; color: #c9c9d3; white-space: nowrap; }
  .f-side .cap { position: absolute; left: 24px; font-size: 13px; font-weight: 600; letter-spacing: .09em; color: #8d8d99; }
  .f-btn { position: absolute; border-radius: 10px; font-weight: 600; font-size: 19px; text-align: center; white-space: nowrap; letter-spacing: -.005em;
    display: flex; align-items: center; justify-content: center; gap: 10px; }
  .f-btn.pri { background: var(--accent); color: #fff; box-shadow: 0 6px 20px -6px rgba(var(--accent-rgb),.7); }
  .f-btn.sec { background: #23232b; color: #e6e6ec; border: 1px solid rgba(255,255,255,.08); }
  .f-btn.busy { background: #2b2b34; color: #c9c9d3; box-shadow: none; }
  .f-card { position: absolute; border-radius: 16px; background: #1b1b22; border: 1px solid rgba(255,255,255,.09); }
  .f-ico { position: absolute; border-radius: 12px; background: #25252e; color: #d9d9e2; display: grid; place-items: center; }
  .f-ico svg { width: 56%; height: 56%; }
  .f-h { position: absolute; font-weight: 600; color: #f1f1f5; white-space: nowrap; letter-spacing: -.01em; }
  .f-p { position: absolute; font-weight: 500; color: #a5a5b1; line-height: 1.38; letter-spacing: -.003em; }
  .f-p b { color: #dcdce3; font-weight: 600; }
  .f-badge { position: absolute; padding: 5px 13px 6px 11px; border-radius: 999px; font-size: 15px; font-weight: 600; white-space: nowrap; background: #2a2a33; color: #a5a5b1; letter-spacing: 0; }
  .f-badge::before { content: ''; display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: currentColor; margin-right: 8px; vertical-align: 1px; }
  .f-badge.ok { background: rgba(52,199,123,.16); color: #4fdc97; }
  .f-chips { position: absolute; display: flex; flex-wrap: wrap; gap: 8px 8px; }
  .f-chip { font-family: 'Mono', monospace; font-size: 15px; font-weight: 500; letter-spacing: 0; padding: 5px 12px 6px; border-radius: 999px; background: #2a2a33; color: #c3c3ce; white-space: nowrap; }
  .f-chip.ok { background: rgba(52,199,123,.16); color: #5fe3a2; }
  .f-spin { width: 18px; height: 18px; border-radius: 50%; border: 3px solid rgba(255,255,255,.25); border-top-color: #fff; flex: none; }
  .f-ptr { position: absolute; width: 40px; height: 40px; margin: -4px 0 0 -6px; filter: drop-shadow(0 4px 8px rgba(0,0,0,.7)); transform-origin: 6px 4px; }
  .f-rip { position: absolute; width: 90px; height: 90px; margin: -45px 0 0 -45px; border-radius: 50%; border: 4px solid rgba(255,255,255,.9); opacity: 0; }
  .f-tile { position: absolute; border-radius: 23%; background: linear-gradient(160deg, #ffffff, #f1eeea); color: #23232b; display: grid; place-items: center;
    box-shadow: 0 0 0 1px rgba(0,0,0,.08), 0 22px 50px -12px rgba(0,0,0,.7); }
  .f-tile .n { position: absolute; left: 0; right: 0; bottom: 14%; text-align: center; font-weight: 700; letter-spacing: -.03em; color: #23232b; }
  .f-tile svg { position: absolute; left: 27%; top: 14%; width: 46%; height: 46%; }
  .f-tog { position: absolute; width: 78px; height: 44px; border-radius: 22px; background: #3a3a45; }
  .f-tog i { position: absolute; top: 5px; left: 5px; width: 34px; height: 34px; border-radius: 50%; background: #fff; box-shadow: 0 2px 6px rgba(0,0,0,.4); }
  `;
  document.head.appendChild(st);

  const I = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  const G = {
    globe: I('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.8 2.6 4.2 5.6 4.2 9S14.8 18.4 12 21c-2.8-2.6-4.2-5.6-4.2-9S9.200 5.600 12 3z"/>'),
    mail: ICONS.mail, calendar: ICONS.calendar, folder: ICONS.folder,
    doc: I('<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>'),
    sheet: I('<rect x="3.500" y="4" width="17" height="16" rx="2"/><path d="M3.500 9.500h17M3.500 14.500h17M9.500 4v16"/>'),
    hash: I('<path d="M9 4L7 20M17 4l-2 16M4 9h17M3 15h17"/>'),
    note: I('<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/>'),
    search: I('<circle cx="11" cy="11" r="6.500"/><path d="M16 16l4.500 4.500"/>'),
    bell: I('<path d="M6 16V11a6 6 0 0 1 12 0v5l1.500 2h-15z"/><path d="M10 20.500h4"/>'),
    shield: ICONS.shield, check: ICONS.check, bot: ICONS.user,
  };
  // The five services of the `google` toolkit, with two of each one's real tool names
  // (olano/tools/google_tools.py: 10 + 9 + 8 + 5 + 17 = 49 tools).
  const SERVICES = [
    { name: 'Gmail', glyph: 'mail', n: 10, tools: ['gmail_read', 'gmail_send'] },
    { name: 'Calendar', glyph: 'calendar', n: 9, tools: ['calendar_list_events', 'calendar_create_event'] },
    { name: 'Drive', glyph: 'folder', n: 8, tools: ['drive_search', 'drive_upload'] },
    { name: 'Docs', glyph: 'doc', n: 5, tools: ['docs_read', 'docs_create'] },
    { name: 'Sheets', glyph: 'sheet', n: 17, tools: ['sheets_read', 'sheets_write'] },
  ];

  const box = (parent, cls, x, y, w, h, html) => {
    const e = el('div', cls, html, parent);
    e.style.left = x + 'px'; e.style.top = y + 'px';
    if (w != null) e.style.width = w + 'px';
    if (h != null) e.style.height = h + 'px';
    return e;
  };
  const text = (parent, cls, x, y, size, html, w) => { const e = box(parent, cls, x, y, w, null, html); e.style.fontSize = size + 'px'; return e; };

  /** Eases the world layer between camera keys {t, x, y, z}; t is seconds from the scene's start. */
  function camera(world, keys) {
    return (lt, drift = 1) => {
      let a = keys[0], b = keys[0];
      for (let i = 0; i + 1 < keys.length; i++) if (lt >= keys[i].t) { a = keys[i]; b = keys[i + 1]; }
      if (lt >= keys.at(-1).t) a = b = keys.at(-1);
      const p = a === b ? 0 : eio(clamp((lt - a.t) / (b.t - a.t)));
      const z = lerp(a.z, b.z, p);
      const x = lerp(a.x, b.x, p) + float(lt, 5 * drift, 7, .2), y = lerp(a.y, b.y, p) + float(lt, 4 * drift, 5.5, .6);
      world.style.transform = `translate(${W / 2 - x * z}px, ${H / 2 - y * z}px) scale(${z})`;
    };
  }

  /** A pointer that travels between keys {t, x, y} (world pixels) and clicks at the given times. */
  function pointer(world, keys, clicks) {
    const rip = clicks.map(() => el('div', 'f-rip', null, world));
    const p = el('div', 'f-ptr', '<svg viewBox="0 0 24 24"><path d="M4 2.500l15.500 9.200-6.700 1.500 4 7.300-2.900 1.500-3.900-7.400-4.700 4.700z" fill="#fff" stroke="#111" stroke-width="1.500" stroke-linejoin="round"/></svg>', world);
    const posAt = (lt) => {
      let a = keys[0], b = keys[0];
      for (let i = 0; i + 1 < keys.length; i++) if (lt >= keys[i].t) { a = keys[i]; b = keys[i + 1]; }
      if (lt >= keys.at(-1).t) a = b = keys.at(-1);
      const q = a === b ? 0 : eio(clamp((lt - a.t) / (b.t - a.t)));
      // a slightly curved path, like a hand
      const bow = a === b ? 0 : Math.sin(q * Math.PI) * 26;
      return [lerp(a.x, b.x, q) + bow * .4, lerp(a.y, b.y, q) - bow];
    };
    return (lt) => {
      const [x, y] = posAt(lt);
      let s = 1;
      clicks.forEach((c, i) => {
        const q = (lt - c) / .5, r = rip[i], [cx, cy] = posAt(c);
        r.style.left = cx + 'px'; r.style.top = cy + 'px';
        r.style.opacity = q >= 0 && q < 1 ? (1 - q) * .9 : 0;
        r.style.transform = `scale(${.25 + eo(clamp(q)) * 1.1})`;
        const d = (lt - c + .08) / .22; if (d >= 0 && d < 1) s = 1 - .2 * Math.sin(d * Math.PI);
      });
      p.style.left = x + 'px'; p.style.top = y + 'px';
      p.style.opacity = clamp((lt - keys[0].t) / .25);
      p.style.transform = `scale(${s})`;
    };
  }

  const spinHtml = '<span class="f-spin"></span>';
  const spin = (root, t) => root.querySelectorAll('.f-spin').forEach((e) => { e.style.transform = `rotate(${t * 520}deg)`; });

  // ---- the dashboard window: title bar, sidebar, and an empty main area (local pixels 1600x940) ----
  const WX = 160, WY = 70, MX = 330;          // window origin in the world; the main column's left edge inside the window
  function dashboard(world) {
    const win = box(world, 'f-win', WX, WY, 1600, 940);
    const bar = el('div', 'f-bar', '<i style="left:22px;background:#ff5f57"></i><i style="left:46px;background:#febc2e"></i><i style="left:70px;background:#28c840"></i><div class="f-url">your Olano dashboard</div>', win);
    void bar;
    const side = box(win, 'f-side', 16, 62, 270, 862);
    const lg = mark(side, 38); lg.style.left = '41px'; lg.style.top = '42px'; lg.draw(1);
    lg.querySelector('.tile').style.boxShadow = 'none';
    text(side, 'f-h wordmark', 70, 26, 22, 'olano<i>.ai</i>');
    const sb = box(side, 'f', 20, 78, 230, 42, `<span style="position:absolute;left:12px;top:10px;width:20px;height:20px;color:#8d8d99">${G.search}</span><span style="position:absolute;left:42px;top:9px;font-size:16px;font-weight:500;color:#8d8d99">Search...</span>`);
    sb.style.cssText += ';border-radius:10px;background:#121217;border:1px solid rgba(255,255,255,.08)';
    box(side, 'f-btn pri', 20, 134, 230, 46, '+ New agent').style.fontSize = '17px';
    text(side, 'cap', 24, 206, 13, 'ALL AGENTS');
    [['milo', 240], ['wren', 290], ['iris', 340]].forEach(([n, y]) => {
      const r = box(side, 'row', 22, y, null, null, `<span style="display:inline-block;width:30px;height:30px;border-radius:50%;background:#2a2a33;vertical-align:middle;margin-right:12px;position:relative"><i style="position:absolute;right:-1px;bottom:-1px;width:10px;height:10px;border-radius:50%;background:#34c77b;border:2px solid #18181e"></i></span>${n}`);
      void r;
    });
    text(side, 'cap', 24, 410, 13, 'GROUP CHATS');
    box(side, 'row', 22, 806, null, null, `<span style="display:inline-block;width:34px;height:34px;border-radius:50%;border:2px solid var(--accent);vertical-align:middle;margin-right:12px;text-align:center;line-height:30px;font-size:14px;color:#fff">O</span>Owner`);
    return win;
  }

  // One Connections card, as the dashboard draws it: icon, name, status badge, description, the
  // tools the service brings, Connect and Setup guide.
  function serviceCard(win, x, y, w, h, c) {
    const card = box(win, 'f-card', x, y, w, h);
    box(card, 'f-ico', 24, 24, 56, 56, G[c.glyph]);
    text(card, 'f-h', 100, 22, 27, c.name);
    const badge = el('div', 'f-badge', 'Not connected', card); badge.style.right = '22px'; badge.style.top = '24px';
    text(card, 'f-p', 100, 62, 18, c.desc, w - 126);
    const chips = box(card, 'f-chips', 24, h - 158, w - 48);
    c.chips.forEach((n) => el('span', 'f-chip', n, chips));
    const btn = box(card, 'f-btn pri', 24, h - 68, 124, 46, 'Connect');
    box(card, 'f-btn sec', w - 24 - 148, h - 68, 148, 46, 'Setup guide');
    return { card, btn, badge, chips };
  }

  // The white tile for Google in the logo pair: the dashboard's own neutral globe and the name in text.
  function googleTile(parent, size) {
    const e = el('div', 'f-tile', `${G.globe}<div class="n" style="font-size:${Math.round(size * .19)}px">Google</div>`, parent);
    e.style.width = e.style.height = size + 'px'; e.style.marginLeft = e.style.marginTop = -size / 2 + 'px';
    return e;
  }
  const centre = (e, x, y) => { e.style.left = x + 'px'; e.style.top = y + 'px'; return e; };

  // ===============================================================================================
  // Intro and outro: the Olano tile, then Google beside it with a "+", a headline and a grey line.
  // The outro adds the five services in a row, the wordmark and the closing line.
  function pair(world, y, size, gap) {
    const glow = box(world, 'f', W / 2 - 520, y - 520, 1040, 1040); glow.style.cssText += ';border-radius:50%;background:radial-gradient(closest-side, rgba(255,106,61,.42), rgba(255,106,61,.1) 55%, transparent)';
    const o = mark(world, size); centre(o, W / 2, y);
    const plus = text(world, 'f-h', W / 2, y, Math.round(size * .3), '+'); plus.style.cssText += ';transform:translate(-50%,-50%);color:#b9b9c4;font-weight:500';
    const g = googleTile(world, size); centre(g, W / 2, y);
    return (lt, t0, t1) => {            // t0: the Olano tile pops; t1: it steps aside and Google slides in
      const a = prog(lt, t0, .45), b = eio(prog(lt, t1, .6));
      o.style.opacity = clamp(a * 4);
      o.style.transform = `translate(-50%,-50%) translateX(${-b * gap}px) scale(${lerp(.3, 1, back(a, 2.2))})`;
      o.draw(clamp(prog(lt, t0 + .05, .7)));
      g.style.opacity = clamp(prog(lt, t1 + .08, .3));
      g.style.transform = `translateX(${lerp(gap * 2.2, gap, eo(prog(lt, t1, .6)))}px) scale(${lerp(.7, 1, back(prog(lt, t1, .6), 1.8))})`;
      plus.style.opacity = clamp(prog(lt, t1 + .3, .3));
      glow.style.opacity = clamp(a * 2) * (.8 + .2 * Math.sin(lt * 1.7));
      glow.style.transform = `scale(${1 + .04 * Math.sin(lt * 1.3)})`;
    };
  }
  const rise = (e, lt, at, d = .5, dy = 26) => { const q = prog(lt, at, d); e.style.opacity = eo(q); e.style.transform = `translateY(${(1 - eo(q)) * dy}px)`; };

  SCENES.pairintro = (root, s) => {
    const world = el('div', 'f-world', null, root), p = s.props;
    const draw = pair(world, 400, 230, 165);
    const h = text(world, 'f-h', 0, 610, 84, p.headline, W); h.style.cssText += ';text-align:center;font-weight:700;letter-spacing:-.03em';
    const sub = text(world, 'f-p', 0, 742, 38, p.sub, W); sub.style.cssText += ';text-align:center;color:#b9b9c4';
    const cam = camera(world, [{ t: 0, x: 960, y: 540, z: 1 }, { t: s.end - s.start, x: 960, y: 548, z: 1.07 }]);
    return (t) => {
      const lt = t - s.start;
      cam(lt, 0);
      draw(lt, -.6, s.cues.join - s.start);          // the tile is already there on the first frame (the cover)
      rise(h, lt, s.cues.headline - s.start);
      rise(sub, lt, s.cues.sub - s.start);
    };
  };

  SCENES.pairoutro = (root, s) => {
    const world = el('div', 'f-world', null, root), p = s.props;
    const draw = pair(world, 270, 190, 135);
    const tiles = SERVICES.map((v, i) => {
      const x = W / 2 + (i - 2) * 176;
      const ic = box(world, 'f-ico', x - 42, 420, 84, 84, G[v.glyph]); ic.style.cssText += ';background:#22222b;color:var(--accent);border:1px solid rgba(255,255,255,.12);border-radius:20px';
      const lb = text(world, 'f-p', x - 88, 514, 25, v.name, 176); lb.style.cssText += ';text-align:center;color:#dcdce3';
      return [ic, lb];
    });
    const wm = text(world, 'f-h wordmark', 0, 596, 104, 'olano<i>.ai</i>', W); wm.style.cssText += ';text-align:center;font-weight:500';
    const line = text(world, 'f-h', 0, 762, 40, p.line, W); line.style.cssText += ';text-align:center;font-weight:600';
    const url = text(world, 'f-p', 0, 842, 30, p.url, W); url.style.cssText += ';text-align:center;color:#a5a5b1';
    const cam = camera(world, [{ t: 0, x: 960, y: 540, z: 1.05 }, { t: 3.5, x: 960, y: 540, z: 1 }]);
    return (t) => {
      const lt = t - s.start;
      cam(lt, 0);
      draw(lt, -1, -1);
      tiles.forEach(([ic, lb], i) => {
        const q = prog(lt, .35 + i * .11, .4);
        ic.style.opacity = clamp(q * 3); ic.style.transform = `scale(${lerp(.4, 1, back(q, 2.4))})`;
        rise(lb, lt, .45 + i * .11, .35, 12);
      });
      rise(wm, lt, 1.05); rise(line, lt, 1.45); rise(url, lt, 1.75);
    };
  };

  // ===============================================================================================
  // The Connections page: one card per service. The camera pushes in on Google, the pointer clicks
  // Connect, and the connect panel comes up: sign in on Google's own consent screen, in the browser.
  // cues: click (Connect), modal, click2 (the panel's button), done.
  SCENES.connectpage = (root, s) => {
    const world = el('div', 'f-world', null, root), p = s.props;
    const win = dashboard(world);
    const C = { click: s.cues.click - s.start, modal: s.cues.modal - s.start, click2: s.cues.click2 - s.start, done: s.cues.done - s.start };

    text(win, 'f-h', MX, 84, 36, 'Connections');
    const sr = box(win, 'f', 1280, 78, 280, 46, `<span style="position:absolute;left:14px;top:12px;width:20px;height:20px;color:#8d8d99">${G.search}</span><span style="position:absolute;left:44px;top:11px;font-size:16px;font-weight:500;font-style:italic;color:#8d8d99">Search connections...</span>`);
    sr.style.cssText += ';border-radius:10px;border:1px solid rgba(255,255,255,.14)';
    text(win, 'f-p', MX, 146, 19, 'Connect external services to your agents. <b>System</b> connections are shared by all agents. <b>Per-agent</b> connections let each agent use their own account.', 1160);
    box(win, 'f-btn pri', MX, 218, 176, 44, 'System (shared)').style.fontSize = '17px';
    box(win, 'f-btn sec', MX + 188, 218, 124, 44, 'Per agent').style.fontSize = '17px';

    const CW = 605, CH = 300, Y1 = 290, Y2 = 610, X2 = MX + CW + 20;
    const g = serviceCard(win, MX, Y1, CW, CH, { name: 'Google', glyph: 'globe', desc: 'Gmail, Google Calendar, Drive, Docs, and Sheets for reading, sending, and managing content.',
      chips: ['gmail_read', 'gmail_send', 'calendar', 'drive', 'docs', 'sheets'] });
    serviceCard(win, X2, Y1, CW, CH, { name: 'Microsoft 365', glyph: 'mail', desc: 'Outlook mail, drafts and calendar invites, contacts, To Do, OneDrive and SharePoint files.',
      chips: ['ms365_send_mail', 'ms365_create_draft', 'ms365_create_event', 'ms365_search_files'] });
    serviceCard(win, MX, Y2, CW, CH, { name: 'Slack', glyph: 'hash', desc: 'Post messages, read channels and threads, and search your Slack workspace as a bot.',
      chips: ['slack_send_message', 'slack_list_channels', 'slack_get_thread', 'slack_search'] });
    serviceCard(win, X2, Y2, CW, CH, { name: 'Notion', glyph: 'note', desc: 'Search, read, create and update Notion pages and databases.',
      chips: ['notion_search', 'notion_get_page', 'notion_create_page', 'notion_query_database'] });
    const ring = box(win, 'f', MX - 3, Y1 - 3, CW + 6, CH + 6); ring.style.cssText += ';border-radius:19px;border:2px solid var(--accent);box-shadow:0 0 34px rgba(255,106,61,.35);pointer-events:none';

    // the connect panel, over the dimmed page
    const dim = box(world, 'f', WX, WY, 1600, 940); dim.style.cssText += ';border-radius:24px;background:rgba(6,6,9,.72)';
    const MW = 760, MH = 560, MXw = 960 - MW / 2, MYw = 545 - MH / 2;
    const modal = box(world, 'f-card', MXw, MYw, MW, MH); modal.style.cssText += ';background:#1c1c24;border-radius:22px;border:1px solid rgba(255,255,255,.14);box-shadow:0 50px 120px -20px rgba(0,0,0,.9), 0 0 0 1px rgba(0,0,0,.5);transform-origin:50% 50%';
    const mo = mark(modal, 84); centre(mo, MW / 2 - 96, 84); mo.draw(1); mo.querySelector('.tile').style.boxShadow = '0 0 30px rgba(255,106,61,.4)';
    const dots = box(modal, 'f', MW / 2 - 40, 82, 80, 4); dots.style.cssText += ';background:radial-gradient(circle, #8d8d99 2px, transparent 2.5px) 0 0/13.300px 4px';
    centre(googleTile(modal, 84), MW / 2 + 96, 84);
    const mh = text(modal, 'f-h', 0, 150, 34, 'Connect Google to Olano', MW); mh.style.textAlign = 'center';
    const mp = text(modal, 'f-p', 0, 202, 20, 'Sign in once. Your agents get these tools:', MW); mp.style.textAlign = 'center';
    SERVICES.forEach((v, i) => {
      const x = MW / 2 + (i - 2) * 128;
      const ic = box(modal, 'f-ico', x - 31, 254, 62, 62, G[v.glyph]); ic.style.cssText += ';color:var(--accent);background:#272730;border-radius:15px';
      const lb = text(modal, 'f-p', x - 64, 324, 18, v.name, 128); lb.style.cssText += ';text-align:center;color:#dcdce3';
    });
    const note = text(modal, 'f-p', 40, 384, 17, '', MW - 80); note.style.cssText += ';text-align:center;height:50px';
    const NOTE0 = 'You approve access on Google\'s own consent screen, in your browser.<br>With Olano\'s app on Olano Cloud, or your own OAuth app when self-hosted.';
    const cancel = box(modal, 'f-btn sec', 40, MH - 96, 330, 56, 'Cancel'); void cancel;
    const go = box(modal, 'f-btn pri', MW - 40 - 330, MH - 96, 330, 56, 'Connect');

    const BTN1 = [WX + MX + 24 + 62, WY + Y1 + CH - 68 + 25], BTN2 = [MXw + MW - 40 - 165, MYw + MH - 96 + 30];
    const cam = camera(world, [
      { t: 0, x: 960, y: 540, z: 1 },
      { t: C.click + .1, x: 800, y: 560, z: 1.42 },
      { t: C.modal - .05, x: 800, y: 560, z: 1.42 },
      { t: C.modal + .9, x: 960, y: 545, z: 1.5 },
      { t: C.done + 1.2, x: 960, y: 548, z: 1.58 },
    ]);
    const ptr = pointer(world, [
      { t: .5, x: 1330, y: 860 }, { t: C.click - .25, x: BTN1[0], y: BTN1[1] }, { t: C.modal + .5, x: BTN1[0] + 6, y: BTN1[1] + 4 },
      { t: C.click2 - .25, x: BTN2[0], y: BTN2[1] }, { t: C.done, x: BTN2[0], y: BTN2[1] }, { t: C.done + .7, x: BTN2[0] + 130, y: BTN2[1] + 90 },
    ], [C.click, C.click2]);
    void p;
    return (t) => {
      const lt = t - s.start;
      cam(lt);
      ptr(lt);
      ring.style.opacity = eo(prog(lt, C.click - 1.1, .5)) * .9;
      const busy = lt >= C.click + .06;
      g.btn.className = 'f-btn ' + (busy ? 'busy' : 'pri'); g.btn.style.width = (busy ? 176 : 124) + 'px';
      g.btn.innerHTML = busy ? spinHtml + 'Connecting' : 'Connect';
      const hov = !busy && lt > C.click - .3; g.btn.style.filter = hov ? 'brightness(1.12)' : '';
      const m = prog(lt, C.modal, .4);
      dim.style.opacity = eo(m);
      modal.style.opacity = clamp(m * 3);
      modal.style.transform = `scale(${lerp(.82, 1, back(m, 1.7))}) translateY(${(1 - eo(m)) * 30}px)`;
      const wait = lt >= C.click2 + .06, ok = lt >= C.done;
      go.className = 'f-btn ' + (ok ? 'pri' : wait ? 'busy' : 'pri');
      go.innerHTML = ok ? 'Connected' : wait ? spinHtml + 'Signing in' : 'Connect';
      go.style.background = ok ? '#2aa568' : ''; go.style.boxShadow = ok ? '0 6px 24px -6px rgba(52,199,123,.8)' : '';
      go.style.filter = !wait && lt > C.click2 - .3 ? 'brightness(1.12)' : '';
      note.innerHTML = ok ? '<span style="color:#5fe3a2;font-size:20px;font-weight:600">Connected successfully!</span>'
        : wait ? '<span style="color:#dcdce3;font-size:19px">Waiting for you to approve in the browser…</span>' : NOTE0;
      spin(root, t);
    };
  };

  // ===============================================================================================
  // After the sign-in: the five Google services light up one after another and their tools go green
  // (49 tools). Then the control the owner has: the agent's Oversight switch "Ask before write
  // actions", and the approval it produces. Then the camera pulls back to the whole window.
  // cues: on (first service), control, click (the switch), approval, pullback.
  SCENES.googletools = (root, s) => {
    const world = el('div', 'f-world', null, root), p = s.props;
    const win = dashboard(world);
    const C = Object.fromEntries(Object.entries(s.cues).map(([k, v]) => [k, v - s.start]));
    const total = SERVICES.reduce((a, v) => a + v.n, 0);

    const PW = 1230, panel = box(win, 'f-card', MX, 72, PW, 502); panel.style.background = '#17171d';
    box(panel, 'f-ico', 28, 26, 58, 58, G.globe);
    text(panel, 'f-h', 104, 22, 30, 'Google');
    text(panel, 'f-p', 104, 62, 18, 'System connection: shared by all agents');
    const badge = el('div', 'f-badge', 'Not connected', panel); badge.style.cssText += ';left:226px;top:27px;font-size:16px';
    const count = text(panel, 'f-h', 0, 30, 30, '', PW - 30); count.style.cssText += ';text-align:right;font-weight:600';
    const CWd = 219, GAP = 20;
    const cards = SERVICES.map((v, i) => {
      const c = box(panel, 'f-card', 28 + i * (CWd + GAP), 114, CWd, 360); c.style.background = '#1e1e26';
      const ic = box(c, 'f-ico', 20, 22, 78, 78, G[v.glyph]); ic.style.borderRadius = '19px';
      text(c, 'f-h', 20, 118, 33, v.name);
      text(c, 'f-p', 20, 164, 19, v.n + ' tools');
      const chips = box(c, 'f-chips', 20, 208, CWd - 30); chips.style.gap = '9px';
      v.tools.forEach((n) => { const ch = el('span', 'f-chip', n, chips); ch.style.fontSize = n.length > 18 ? '12.800px' : '15.500px'; ch.style.padding = '5px 10px 6px'; });
      const pill = el('div', 'f-badge', '', c); pill.style.cssText += ';left:20px;bottom:20px;font-size:16px';
      return { c, ic, chips: [...chips.children], pill, v };
    });

    // the owner's control: Oversight on the agent's page
    const ctl = box(win, 'f-card', MX, 594, PW, 150); ctl.style.background = '#17171d';
    text(ctl, 'f-p', 30, 20, 15, 'YOU STAY IN CONTROL &nbsp;·&nbsp; EACH AGENT\'S OVERSIGHT').style.cssText += ';color:var(--accent);font-weight:600;letter-spacing:.09em';
    const tog = box(ctl, 'f-tog', 30, 70, 78, 44); const knob = el('i', null, null, tog);
    text(ctl, 'f-h', 132, 58, 27, 'Ask before write actions');
    text(ctl, 'f-p', 132, 98, 18, 'Reading runs on its own. Sending email, creating calendar events and uploading to Drive wait for you.');
    const apr = box(win, 'f-card', MX, 762, PW, 122); apr.style.cssText += ';background:#1e1e26;border-color:rgba(255,106,61,.55);box-shadow:0 0 40px rgba(255,106,61,.16)';
    box(apr, 'f-ico', 26, 30, 62, 62, G.shield).style.cssText += ';color:var(--accent);background:rgba(255,106,61,.14);border-radius:16px';
    text(apr, 'f-p', 108, 24, 15, 'APPROVAL NEEDED').style.cssText += ';color:var(--accent);font-weight:600;letter-spacing:.09em';
    text(apr, 'f-h', 108, 50, 26, 'milo wants to send an email <span class="f-chip" style="margin-left:12px;font-size:17px;vertical-align:3px">gmail_send</span>');
    box(apr, 'f-btn sec', PW - 26 - 150 - 14 - 150, 34, 150, 54, 'Reject');
    box(apr, 'f-btn pri', PW - 26 - 150, 34, 150, 54, 'Approve');

    const TOG = [WX + MX + 30 + 39, WY + 594 + 70 + 22], APR = [WX + MX + PW - 26 - 75, WY + 762 + 34 + 27];
    const cam = camera(world, [
      { t: 0, x: 1105, y: 396, z: 1.22 },
      { t: C.control - .5, x: 1105, y: 404, z: 1.29 },
      { t: C.control + .7, x: 1030, y: 640, z: 1.22 },
      { t: C.click + .2, x: 960, y: 700, z: 1.34 },
      { t: C.approval + .9, x: 1050, y: 730, z: 1.24 },
      { t: C.pullback, x: 1050, y: 734, z: 1.26 },
      { t: C.pullback + 1.1, x: 960, y: 540, z: 1 },
    ]);
    const ptr = pointer(world, [
      { t: C.control + .3, x: 1250, y: 930 }, { t: C.click - .25, x: TOG[0] + 6, y: TOG[1] + 4 },
      { t: C.approval + .25, x: TOG[0] + 6, y: TOG[1] + 4 }, { t: C.approval + 1.25, x: APR[0] + 34, y: APR[1] + 16 },
    ], [C.click]);
    void p;
    return (t) => {
      const lt = t - s.start;
      cam(lt);
      ptr(lt);
      let live = 0, done = 0;
      cards.forEach((k, i) => {
        const at = C.on + i * .42, q = prog(lt, at, .4), on = lt >= at;
        if (on) { live += Math.round(k.v.n * clamp((lt - at) / .3)); done++; }
        k.c.style.borderColor = on ? `rgba(79,220,151,${.3 + .5 * (1 - prog(lt, at, .9))})` : 'rgba(255,255,255,.09)';
        k.c.style.transform = `scale(${1 + .045 * Math.sin(clamp(q) * Math.PI)})`;
        k.ic.style.color = on ? '#ff6a3d' : '#7d7d89'; k.ic.style.background = on ? 'rgba(255,106,61,.14)' : '#25252e';
        k.chips.forEach((ch) => ch.classList.toggle('ok', on));
        k.pill.className = 'f-badge' + (on ? ' ok' : ''); k.pill.textContent = on ? 'Connected' : 'Not connected';
        k.c.style.opacity = on ? 1 : .62;
      });
      const all = done === cards.length;
      badge.className = 'f-badge' + (all ? ' ok' : ''); badge.textContent = all ? 'Connected' : done ? 'Connecting' : 'Not connected';
      count.innerHTML = `<span style="color:${all ? '#4fdc97' : '#f1f1f5'}">${live}</span><span style="color:#8d8d99"> / ${total} tools live</span>`;
      const c = prog(lt, C.control, .5);
      ctl.style.opacity = eo(c); ctl.style.transform = `translateY(${(1 - eo(c)) * 30}px)`;
      const k = eio(prog(lt, C.click + .04, .22));
      knob.style.transform = `translateX(${k * 34}px)`;
      tog.style.background = k > .5 ? '#ff6a3d' : '#3a3a45'; tog.style.boxShadow = k > .5 ? '0 0 22px rgba(255,106,61,.5)' : '';
      const a = prog(lt, C.approval, .45);
      apr.style.opacity = clamp(a * 3); apr.style.transform = `translateY(${(1 - eo(a)) * 34}px) scale(${lerp(.96, 1, back(a, 2))})`;
    };
  };
})();
