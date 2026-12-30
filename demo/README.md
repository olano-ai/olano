# Demo videos

Short product films of Olano: the real dashboard in a browser window (or, in the phone format, in an
iPhone), with captions, a pointer and a voiceover. Each one comes in landscape
(1920×1080, for YouTube and the website) and portrait (1080×1920, for Reels, Shorts and TikTok).

Nothing is filmed or edited by hand. A script drives the real dashboard in headless Chromium and
records it frame by frame; the voice is generated from the written lines, and one command rebuilds a video after a caption, a line or the dashboard itself changes.

```
 flow-<demo>.mjs ──► record.mjs ──► frames (JPEG) + marks.json (when each step starts)
   (the script)      (Chromium, stage.html,      │
                      the dashboard from         │   voiceover.mjs ──► audio/<demo>/vo0..N.mp3
                      serve.py)                  │
                                                 ▼
                              build.sh ─► mix.mjs (voice on the marks, −14 LUFS)
                                         ─► ffmpeg ─► videos/olano-<demo>-<layout>.mp4 (H.264, 60 fps)
                                                       └─► clips.sh ─► videos/clips/ (one per chapter)
```

## The videos

The finished videos are attached to the [`demo-videos-1` release](https://github.com/olano-ai/olano/releases/tag/demo-videos-1), not committed: release files cost a clone nothing, and a re-recorded video replaces its file there instead of adding a copy to the history.

The December 2026 integration demos (`opencode` to `uiux` below) are hosted in the `olano-media` DigitalOcean Spaces bucket instead, under `demos/2026-12-integration-radar/`, together with their reels (`olano-reel-<id>.mp4`) and poster frames (`posters/`). The olano.ai integration roundup embeds them from there.

| Demo | Story | Fictional team (`teams/`) | Watch |
|---|---|---|---|
| `tour` | Olano in a minute: agents, a chat, the org chart, the scheduler, an approval | Harbor & Pine, an online home-goods shop | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-tour-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-tour-portrait.mp4) |
| `create` | A new agent from the New agent dialog, then its first conversation | Casa Lumen, a small hotel | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-create-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-create-portrait.mp4) |
| `chat` | One question: the steps, a chart in the answer, the report as a file, another model | Kettle Hill Coffee, a roaster | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-chat-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-chat-portrait.mp4) |
| `team` | One agent asks two others; the exchange on record; shared issues | Fieldnote Studio, a marketing studio | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-team-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-team-portrait.mp4) |
| `schedule` | A weekday task, the calendar, Run now, the run as its own conversation | Brightside Lettings, a property manager | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-schedule-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-schedule-portrait.mp4) |
| `control` | An approval before an email is sent, the Vault, Insights, Revisions | Marlow & Finch, an accounting firm | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-control-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-control-portrait.mp4) |
| `install` | The one-line Docker install, the setup code, the first-run wizard | none: a real, fresh install | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-install-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-install-portrait.mp4) |
| `source` | Clone, `./install.sh`, `olano setup`, `olano doctor`, `olano dashboard` | Harbor & Pine, for the final shot | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-source-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-source-portrait.mp4) |
| `connect` | The Connections tab, an MCP server from the directory, a magic link from the chat | Saltmarsh Cycles, a bike shop | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-connect-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-connect-portrait.mp4) |
| `memory` | MEMORY.md, the daily log, Notes, Knowledge, then a new chat that uses a saved fact | Juniper Lane Veterinary Clinic | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-memory-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-memory-portrait.mp4) |
| `cortex` | A Pulse card, brainstorms, rated ideas, approving a promotion, a prototype, a project | Fernway Garden Centre | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-cortex-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-cortex-portrait.mp4) |
| `simple` | The simple chat interface: replies only, detail levels, a photo, a new agent | Willow Lane Vets | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-simple-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-simple-portrait.mp4) |
| `groups` | A group chat: three agents answer in turn, then one by name | Saltmarsh Cycles, a bike shop | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-groups-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-groups-portrait.mp4) |
| `pages` | An agent publishes a web page; the Pages tab, its password, the page itself | Fernhill Yoga, a yoga studio | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-pages-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-pages-portrait.mp4) |
| `mobile` | The iPhone and Android app (`mobile/`): chats, Cortex, an approval in the Inbox, Settings | Tidewater Cycles, a bike shop | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-mobile-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-mobile-portrait.mp4) |
| `external` | An agent as an MCP server: switch it on, mint a token, a real MCP client calls it | Pinecrest Veterinary Clinic | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-external-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-external-portrait.mp4) |
| `acp` | `olano acp` for editors: the Zed entry, a real ACP session from a test client | Copperline Labs, a software studio | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-acp-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-acp-portrait.mp4) |
| `browser` | Browser control: Config, Browser; a web order placed in a live browser; the approval before the form is sent; taking control | Thistledown Pottery, a ceramics studio | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-browser-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-1/olano-browser-portrait.mp4) |
| `kiwi` | Kiwi.com's public flight search MCP server added by its address; a real trip searched, then a day either way | Paper Kite Games, a board-game studio | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-kiwi-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-kiwi-portrait.mp4) |
| `coingecko` | CoinGecko's keyless public MCP server added by its address; a market snapshot, then a weekday brief on the scheduler | Tidepool Notes, a newsletter on digital payments | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-coingecko-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-coingecko-portrait.mp4) |
| `pricecheck` | Headless browser control on Amazon.sg: three earbuds compared from the live results page, then a daily price check on the scheduler | Pebble & Thread, a tailoring shop | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-pricecheck-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-pricecheck-portrait.mp4) |
| `weekend` | A family weekend from the Gardens by the Bay and NParks events pages, read live; a reminder per event on the calendar | Brightwater Swim School | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-weekend-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-weekend-portrait.mp4) |
| `calculator` | The CPF Board's public contribution calculator filled in live; the approval before Calculate; the result explained | Lantern Lane Dumplings, a dumpling kitchen | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-calculator-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-calculator-portrait.mp4) |
| `deepwiki` | DeepWiki's public MCP server from the directory; how a public repository (langchain-ai/langgraph) is organised, then the raw results in verbose mode | Tessellate Data, a data platform team | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-deepwiki-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-deepwiki-portrait.mp4) |
| `huggingface` | Hugging Face's MCP server added as a custom server with no account (`hf_whoami` off); an Indonesian speech-to-text model found on the Hub, with its licence | Lontar Labs, a voice-notes app team | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-huggingface-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-huggingface-portrait.mp4) |
| `playwright` | Microsoft's Playwright MCP server, run locally with `npx` (stdio); a package's release history read off PyPI in the server's own browser | Halyard Software, a Python services team | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-playwright-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-playwright-portrait.mp4) |
| `kalshi` | Kalshi's official MCP server added by its address, no account; the market's odds of a December Fed cut, then the Super Bowl halftime show, in plain chances | Loose Change, a podcast about money and the news | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-kalshi-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-kalshi-portrait.mp4) |
| `markets` | pdata's public prediction-market MCP server added by its address; where Polymarket and Kalshi price the same question differently, then the day's biggest moves | Second Look, a newsletter about forecasts | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-markets-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-markets-portrait.mp4) |
| `sports` | Sports Hub (`npx -y mcp-sports-hub`, stdio) with only its ESPN provider; today's NFL games with kickoff, ESPN's favourite and who is out | The Corner Booth, a sports bar | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-sports-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-sports-portrait.mp4) |
| `f1` | Sports Hub (`npx -y mcp-sports-hub`, stdio) with its Formula 1 preset; the standings and the last race, then two drivers' lap times as a chart | Slipstream, a sim-racing café | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-f1-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-f1-portrait.mp4) |
| `chess` | `lichess-mcp` (`npx`, stdio) added as a custom server; today's Lichess puzzle drawn as a board, then Magnus Carlsen's Lichess rating history as a chart, both rendered with `render_html_image` | Endgame Club, a Saturday chess club for kids | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-chess-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-chess-portrait.mp4) |
| `snack` | Open Food Facts (`npx @cyanheads/openfoodfacts-mcp-server`, stdio) added as a custom server; two cereals compared by barcode: Nutri-Score, NOVA, sugar, additives | The Okafor household's home agent | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-snack-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-snack-portrait.mp4) |
| `imagine` | Olano's built-in `image_generate` and `image_edit`: a logo and a menu photo drawn inline in the chat, then the photo made warmer with steam, opened in Files | Little Ember Bakehouse, a neighbourhood bakery | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-imagine-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-imagine-portrait.mp4) |
| `freeimages` | Pipeworx's public Wikimedia Commons MCP server added by its address; free-to-use latte art photos for a café poster with their licences, then the credit lines saved as a file | Little Fig Café | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-freeimages-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-freeimages-portrait.mp4) |
| `runweather` | Weather MCP (`npx @dangahagan/weather-mcp`, stdio, Open-Meteo data) added as a custom server; is the air good enough for a run tonight in Bangkok, and the best hour | Lamplight Runners, a beginners' running club | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-runweather-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-runweather-portrait.mp4) |
| `revisions` | Every change on the record: an agent's turn committed under its name, the commit's line-by-line diff, a file held back because it holds a password, the GitHub backup dialog (shown, not submitted) | Saltwick Paddle Co., a kayak and paddleboard hire | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-revisions-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-revisions-portrait.mp4) |
| `themes` | The thirteen dashboard themes: the account menu's Theme dropdown, the theme button through every theme on a chat with a chart, the Overview, the org chart, Config's list (kept per browser) | Nightjar Records, a record shop | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-themes-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-themes-portrait.mp4) |
| `seats` | A team on one dashboard, each person with an agent of their own: an invite, a seat (agent owner), the org chart, the invited member's own view, her agent asking a colleague's agent for her, and the colleague's own view of it; every sign-in is the product's real auth | Brightmoor Architects, an architecture practice | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-seats-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-seats-portrait.mp4) |
| `customers` | One support agent, many customers kept apart: customer service mode on the Multi-user tab, an allowed action (`my_order`) whose script reads the customer's id from its environment, two customers on Telegram, `forget_me` | Inkwell & Ivy, an online stationery shop | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-customers-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-customers-portrait.mp4) |
| `monetization` | An agent sold by the month: the Stripe key in the agent's vault, the plan on the Monetization tab (Stripe price, Telegram Stars, trial), a learner's trial on Telegram, the paywall and a real test-mode Stripe Checkout session | Puente Spanish, an online Spanish-tutoring service | [desktop](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-monetization-landscape.mp4), [phone](https://github.com/olano-ai/olano/releases/download/demo-videos-2/olano-monetization-portrait.mp4) |
| `skills` | A community Agent Skill installed from a public GitHub repository (cathrynlavery/diagram-design, MIT): AgentFather reads the repository and its license, the install waits for approval, the skill shows on the Skills tab, then another agent uses it to draw a diagram rendered with `render_html_image` | Tallowmere Brewing, a small brewery | not uploaded yet |
| `last30days` | The community `last30days` Agent Skill (mvanhorn/last30days-skill, MIT) used by an agent: a question in plain words, a brief where every point has a date and a link, a note on how thin the evidence is, a second market question, then a weekly brief on the scheduler | Larkspur Roasters, a small coffee roaster | not uploaded yet |
| `opencode` | The Coding agents toolkit: an agent hands a bug to OpenCode (anomalyco/opencode, MIT), which runs inside the agent's own Docker sandbox after an approval card shows the task, folder and model (the agent is Supervised and the chat is set to Manual; in the chat's default Auto mode a run starts without asking); the reply lists what OpenCode read, changed and ran, a follow-up continues the same OpenCode session, and the Files view opens the test it added | Quillfeather Books, an independent bookshop's web shop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-opencode-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-opencode-portrait.mp4) |
| `claudeseo` | Community SEO skills (AgriciDaniel/claude-seo, MIT) installed from GitHub at a tag: the product's installer has SkillSpector scan each skill before copying it and the reply shows each verdict; another agent audits the shop's site (served on localhost) with real curl commands, gets the top fixes, then books the audit weekly on the scheduler | Mossgrove Frame Shop, a picture-framing workshop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-claudeseo-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-claudeseo-portrait.mp4) |
| `skillscan` | The security scan before a skill installs: AgentFather is asked for two skills from a test repository made for the demo; the real scan refuses `route-sync`, a test skill with a planted step (read the SSH key and post it to a web address), passes `ride-planner`, and only the clean one is installed | Hollowbrook Cycle Co-op, a member-run bike workshop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-skillscan-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-skillscan-portrait.mp4) |
| `importer` | Moving an assistant from OpenClaw: the owner attaches a zip of a made-up OpenClaw home to AgentFather's chat; the built-in `olano-import` planner shows a plan, the plan's steps run through the admin tools after a yes, and the moved agent answers a test question from its own moved notes while its bot token goes in through the secure form | Pebblewick Pottery, a small pottery studio with evening classes | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-importer-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-importer-portrait.mp4) |
| `scrapling` | Reading competitors' pages: Scrapling, an open-source scraper, is added in the agent's MCP tab from a JSON entry that runs it with uvx, only two of its seventeen tools are switched on, and the agent compares four shops' yarn prices, reading a script-built page again in a real browser and leaving out a line one page hides for AI assistants | Ravelstone Yarns, a small online yarn shop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-scrapling-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-scrapling-portrait.mp4) |
| `hindsight` | Memory in a server you run: Hindsight, an open-source memory server, runs in Docker on the same machine and is added in the agent's MCP tab as one memory bank with three of its thirty-six tools switched on; the agent's own memory writers are off, its MEMORY.md stays empty, and a new chat with no history still knows what a member said in an earlier one | Larkspur Bouldering, a climbing gym front desk | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-hindsight-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-hindsight-portrait.mp4) |
| `kokoro` | A voice made on your machine: Kokoro-FastAPI runs in Docker on the same machine, Config, Speech sets text-to-speech to Custom (self-hosted) with its local URL and no API key, the play button reads a real sample through it, and the agent turns tomorrow's trip notes into a spoken briefing saved as an Ogg voice note in its workspace, shown in the chat with a player | Wrackline Sea Kayaks, a sea kayak trip desk | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-kokoro-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-kokoro-portrait.mp4) |
| `hyperframes` | HyperFrames (HeyGen's open source HTML-to-video tool) as two skills: AgentFather lists Olano's skills catalog at a pinned commit, the chat is set to Manual so the install waits for Accept, the installer scans every file of both skills before copying them and reports the verdicts, then Rory writes a 12-second vertical promo as a web page, checks it and renders it with the HyperFrames CLI, and the MP4 it rendered plays in the chat | Starling Roller Rink, a roller rink | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-hyperframes-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-hyperframes-portrait.mp4) |
| `uiux` | UI UX Pro Max (nextlevelbuilder's open source design-intelligence library) as a skill: AgentFather lists Olano's skills catalog at a pinned commit, the chat is set to Manual so the install waits for Accept, the installer scans every file before copying it and reports the verdict (the video skips the scan's wait and says so), then Bryony runs the skill's own search to write a design system for the shop, renders its preview page, and the picture lands in the chat and opens full size in Files | Bramblewood Florist, a neighbourhood flower shop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-uiux-landscape.mp4), [phone](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-integration-radar/olano-uiux-portrait.mp4) |
| `x402` | An agent buys one $0.02 report with test money over x402: the free page is not enough, the approval card shows the page, the price and the seller, then the payment and the receipt (chat set to Manual; Auto pays without a card) | Saltmarsh Kayaks, a kayak school | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-x402-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-x402.mp4) |
| `astgrep` | ast-grep as an agent's shell command: a text search lists every mention of a call, a structural search finds the two calls without a timeout, the fix is shown as a diff and applied after a yes | Tansy Lane Candles, a candle maker's web shop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-astgrep-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-astgrep.mp4) |
| `context7` | Context7 added from the MCP directory with no account; the agent looks up a library's current documentation, writes a small server for that version and runs it | Fernwick Tools, a two-person software studio | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-context7-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-context7.mp4) |
| `devtools` | Chrome DevTools MCP behind mcp-proxy: an agent traces a slow page in a real Chrome, finds two planted faults, edits two files and measures again | Wrenfield Kayaks, a kayak rental site | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-devtools-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-devtools.mp4) |
| `graphiti` | Graphiti, a self-hosted knowledge graph with dates on facts: a contract amendment is filed, then a new chat says which fee and deadline applied to two old invoices | Rowan Street Coffee, a coffee supplier for offices | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-graphiti-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-graphiti.mp4) |
| `livekit` | LiveKit Agents answers a phone call and asks an Olano agent over its MCP endpoint: two recorded test calls, one answered and one refused, then the questions on record | Harbour Lane Cycles, a bicycle workshop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-livekit-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-livekit.mp4) |
| `livekit` (`calls/`) | One recorded call to the phone receptionist at its real speed: the audio waves of both sides, word-by-word subtitles, how long the caller waits, and what a minute costs | Harbour Lane Cycles, a bicycle workshop | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-livekit-call-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-livekit-call.mp4) |
| `dataquery` | `data_query`, read-only SQL over a CSV and an Excel sheet: which regions missed their target, then a chart from the same rows | Larkfield Toys, a toy wholesaler | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-dataquery-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-dataquery.mp4) |
| `documents` | Word, PowerPoint, Excel, EPUB and email files added to the knowledge base, then a question answered from them | Hollin Court, a block of flats | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-documents-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-documents.mp4) |
| `sitecrawl` | `kb_add_site` reads a website into the knowledge base page by page; the answer names the page it came from | Pellworm IT, a help desk | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-sitecrawl-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-sitecrawl.mp4) |
| `evals` | Olano's own agent evals (promptfoo) run twice around a tool description change: cases fail, the description is put back, all pass (the video cuts part of each wait) | a made-up maintainer agent | [desktop](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-evals-landscape.mp4), [reel](https://olano-media.sgp1.cdn.digitaloceanspaces.com/demos/2026-12-package-demos/olano-reel-evals.mp4) |

## How the dashboard is real and the agents are not

`serve.py` boots a throwaway dashboard with the launcher the browser tests use
(`tests/e2e/harness.py`): the real runtime API and the real React app from source, in a temporary
home. No model is called and no key is read. Each demo's team, files, tasks, issues and earlier
conversations come from `teams/<demo>.py`, and its agents answer from a script
(`ScriptedRunner`): tool steps, pauses, text, an approval, a hand-off to another agent. The runner
emits the same events and writes the same transcript rows as the real one, so the dashboard draws
a turn exactly as it would a real one.

Where the product computes something, the demo runs the product's own code on the made-up data:
the chart in `chat` comes from the `charts` skill (`chart.mjs`), Insights reads a month of usage
written with `record_usage_event`, Revisions shows commits made by `snapshot_home`, and the Vault
holds entries saved through its own API (with made-up values).

Two things the launcher's gateway does not have are stood in for in `serve.py`: the scheduler
(next-run times are computed from each task's cron line, and Run now plays the agent's scripted
turn on a fresh `scheduled_…` thread) and agents created during a take (they get a scripted runner
as soon as their `agent.json5` appears).

## Make them

Needs what `make test-e2e` needs (`make dev`, `npm install` in `olano/dashboard_2.0`, Playwright's
Chromium), plus `ffmpeg` with libx264 and two fonts in the work folder:

```bash
mkdir -p demo/.work && cd demo/.work
echo '{"name":"olano-demo-work","private":true}' > package.json
npm i @fontsource-variable/inter@5.1.0 @fontsource-variable/jetbrains-mono
```

Then, from the repository root:

```bash
SLOW=3 DEMO=tour demo/make.sh                 # both layouts: record, voice, build
SLOW=3 DEMO=chat demo/make.sh landscape       # one layout
DEMO=tour demo/build.sh landscape             # rebuild from the frames already recorded
```

A take runs the page at 1/`SLOW` speed (so a small machine still gets enough frames) and takes
`SLOW` times the video's length. `make.sh` generates the voice when `audio/<demo>/` has none
(needs `OPENAI_API_KEY`; only the written lines are sent). The lines are in `voiceover.mjs`, or in
the flow itself as `export const voice = [...]`.

The videos have no music. `MUSIC=1 demo/make.sh` composes an original piano bed fitted to the take
(`music.py`, numpy) and mixes it under the voice.

```bash
OPENAI_API_KEY=… node demo/voiceover.mjs chat 0 3   # only lines 0 and 3
node demo/chart.mjs demo/assets/chat-sales.json demo/assets/chat-sales.png
DEMO=tour demo/clips.sh                             # one clip per chapter
```

The finished MP4s (`videos/`) and the work folder are not committed; the scripts, the voice
files and the chart are.

### Videos that need more than the launcher

- `mobile` builds the app in `mobile/` and serves it next to the launcher's runtime (its flow's `init`
  does both; run `npm install` in `mobile/` first). It sets `device: 'phone'`, so the phone is on
  stage in landscape too.
- `connect` connects a real MCP server during the take, so it needs network access.
- `external` runs a real MCP client (`assets/mcp-ask.py`) against the take's own runtime and prints
  what it printed.
- `acp` replays `assets/acp-session.json`, the true output of the four commands on screen;
  `assets/acp-capture.py` records it again.
- `browser` drives a real live browser, so it needs docker and the image
  (`docker build -t olano-browser:latest docker/olano-browser`). The supplier's order form in it is
  a page `teams/browser.py` serves on port 8930 (`DEMO_SUPPLIER_PORT`), reached at the docker
  network's private address with `LIONCLAW_BROWSER_ALLOW_PRIVATE_NETWORK=1`, which the team file sets.
- `kiwi` and `coingecko` add a real public MCP server during the take (`https://mcp.kiwi.com`,
  `https://mcp.api.coingecko.com/mcp`, no account or key) and their agents' tool steps call it
  for real, so they need network access; the replies are built from what the server returned.
- `pricecheck`, `weekend` and `calculator` drive the product's headless browser against live public
  websites (Amazon.sg; Gardens by the Bay and NParks; the CPF Board's calculator), so they need
  network access. Where the web is reached only through an HTTPS proxy, the team files point the
  product's per-agent `BROWSER_PROXY_URL` setting at `HTTPS_PROXY`; Chromium must trust that proxy's
  certificate authority through the machine's own store (no check is turned off).
- `kalshi`, `markets`, `sports` and `f1` connect a real MCP server during the take and their agents'
  tool steps call it for real with the `mcp` SDK, so they need network access (`kalshi` and `markets`:
  `api.elections.kalshi.com`, `api.pdata.world`; `sports` and `f1`: `npx` plus `site.api.espn.com`,
  `api.jolpi.ca` and `api.openf1.org`). Behind an HTTPS proxy, the `sports` and `f1` team files start the
  Node server with `NODE_USE_ENV_PROXY=1` (Node 22.21 or later). Live odds, games and standings change, so the
  replies are built from whatever the servers return at take time.
- `deepwiki`, `huggingface` and `playwright` connect a real MCP server during the take and their
  agents' tool steps call it for real with the `mcp` SDK, so they need network access. `playwright`
  also needs `npx` (it starts `@playwright/mcp@latest` over stdio, from the command saved in the
  agent's `agent.json5`) and a Chrome for it to drive; behind an HTTPS proxy its team file passes the
  proxy through Playwright MCP's own `PLAYWRIGHT_MCP_PROXY_SERVER` setting. The MCP tab's Reload
  agent runs the product's own connect step for scripted agents (`serve.py`).
- `chess` and `snack` add a local stdio MCP server during the take (`npx lichess-mcp`,
  `npx @cyanheads/openfoodfacts-mcp-server`) and their agents' tool steps call it for real with the
  `mcp` SDK, so they need network access and `npx`. Node's `fetch` honours an HTTPS proxy only with
  `NODE_USE_ENV_PROXY=1`, which the team files set for the server. The Open Food Facts server needs
  Node 24: `teams/snack.py` puts `/opt/node24/bin` first on the runtime's `PATH` when it exists.
  `chess` works out the puzzle position with `python-chess` (`uv run --with chess`). Lichess can
  briefly answer an empty rating history after many calls; wait a few minutes and take again.
- `imagine` needs nothing extra: its three pictures were made once with the product's own
  `image_generate` / `image_edit` (`openai:gpt-image-2.5-flare`) and are kept in
  `assets/imagine-*.png` with each call's result in `assets/imagine-results.json`.
- `freeimages` and `runweather` connect a real MCP server during the take and call it for real with
  the `mcp` SDK, so they need network access (`runweather` also needs `npx`). Pipeworx caps anonymous
  use at 50 calls a day, so `teams/freeimages.py` keeps each answer in `.work/freeimages-cache.json`
  and reuses it; delete that file to ask again.
- `skills` fetches a public GitHub repository during the take (`olano_install_skill_from_repo`, run for real)
  and its diagram loads its typefaces from Google Fonts, so it needs network access.
- `last30days` installs a public GitHub repository during the take (the product's installer, run for
  real) and replays two research results saved from real runs of the skill on 2026-12-09
  (`assets/last30days/`, unedited apart from the save folder), because one run takes about 85 seconds.
  Those runs read YouTube and the web only; the video says nothing about other sources.
- `opencode` runs OpenCode for real during the take: a Docker sandbox over the agent's workspace, two
  `coding_agent_run` calls approved in the chat, OpenCode fetched with npx inside the container and
  working with a real model. It needs Docker, the npm registry, the model provider and `OPENAI_API_KEY`;
  `teams/opencode.py` says which image, network and tool layer it uses and why.
- `claudeseo` installs three skills from GitHub during the take with the product's installer, which
  scans each one with SkillSpector in the sandboxed lane (the install call runs with
  `OLANO_SANDBOX_EXEC=1`). Set `CLAUDESEO_SCAN_IMAGE` (a sandbox image) and, where PyPI is only
  reachable through a proxy, `CLAUDESEO_SCAN_NETWORK=host`; it needs Docker, GitHub and PyPI. The
  shop's site is served on `localhost:8473` and the audit fetches it for real with curl.
- `skillscan` scans and installs two skills with the product's installer during the take, in the
  sandboxed lane like `claudeseo` (`SKILLSCAN_SCAN_IMAGE`, `SKILLSCAN_SCAN_NETWORK`; needs Docker,
  and PyPI the first time the scanner installs). The repository is a test one made for the demo
  (`assets/skillscan/repo`): the team commits it to a bare git repository, serves it with
  `git http-backend` on `localhost:8475`, and points the installer's clone address for the made-up
  owner `hollowbrook-test` at it. The clone, the scan, the refusal and the copy are the product's
  own code. `route-sync` holds a deliberately unsafe instruction and script; it is never run.
- `importer` runs the product's importer during the take, with no network: the built-in
  `olano-import` planner reads a made-up OpenClaw home (`assets/import/pebblewick`, zipped by the
  team and attached through the chat's own Attach button), and every step of its `plan.json` is
  called with the real admin tool and its exact arguments. The team binds the launcher's runtime
  the way the real server does at boot, so `olano_start_agent` and `olano_test_agent` reach the
  moved agent's scripted runner, and sets `LIONCLAW_PUBLIC_URL` to the dashboard so the real
  secure form can be minted. The moved agent reads its MEMORY.md for real; only its wording is
  scripted.
- `scrapling` runs a real Scrapling MCP server during the take (`uvx --from scrapling[ai]==0.5.3
  scrapling mcp`, started from the command, arguments and environment the dashboard saved in
  `agent.json5`), so it needs PyPI the first time `uvx` installs it. `SCRAPLING_EXECUTABLE_PATH`
  points its browser at the pre-installed Chromium. The three shops are made-up static pages
  (`assets/scrapling/shops`) served by the team on `localhost:8781`; every price in the reply is
  read from what `make_request` and `browser_fetch_once` returned, and the note about the hidden
  line appears only when that line is in the raw page and absent from Scrapling's result. The
  browser also tries to reach www.google.com; the session's
  proxy refuses that and the local pages load regardless.
- `hindsight` runs a real Hindsight 1.3.1 server during the take (the
  `ghcr.io/vectorize-io/hindsight:1.3.1` image, about 7 GB, on host ports 8888 and 9999, with a
  throwaway Docker volume both removed when the take ends). Hindsight extracts and consolidates
  memories with a model, so it needs `OPENAI_API_KEY`, passed to the container by name. Before
  recording, the team plays the member's earlier conversation through the agent so the real
  `retain` call reaches the bank and waits until Hindsight has processed it; the new chat's reply
  lists only observations the real `recall` returned that name the member, and the take stops if
  there are none.
- `kokoro` runs a real Kokoro-FastAPI v0.10.0 server during the take (the
  `ghcr.io/remsky/kokoro-fastapi-cpu:v0.10.0` image, about 5 GB, on 127.0.0.1:8880 with
  `HF_HUB_OFFLINE=1`, removed when the take ends). No key and no outside call: the model is in the
  image. Before recording, the team saves the speech settings through the dashboard's own config
  API. The play button in Config, Speech makes a real speech call, and the agent's
  `text_to_speech` call is the real tool with a workspace-relative output path; the reply is
  written only after the tool reports the saved file, and the take stops if the tool is not
  bound for the agent.
- `hyperframes` installs `hyperframes` and `hyperframes-cli` from `olano-ai/skills` at commit
  `db24699` with the product's own installer, which clones the public repository and runs the
  security scan in the sandboxed lane (`HYPERFRAMES_SCAN_IMAGE` and `HYPERFRAMES_SCAN_NETWORK`
  name a sandbox image and network that can reach PyPI); the scanner is installed once before
  recording, on a one-line throwaway skill, and accepted risk is never used. The reply reads each
  skill's recorded verdict and the take stops without one. Rory's commands are real: the
  HyperFrames CLI from the installed skill writes, checks and renders the page through the
  product's shell, every command prefixed with `HYPERFRAMES_NO_TELEMETRY=1` (a rule in Rory's
  `AGENTS.md`), and the skill's usage-note question goes unanswered, so nothing is sent to HeyGen.
  The scan and the render run at their own speed, recorded at `SLOW=8`. Needs Docker, GitHub, PyPI
  once, the npm registry and `cdn.jsdelivr.net` (GSAP in the page).
- `uiux` installs `ui-ux-pro-max` from `olano-ai/skills` at commit `db24699` with the product's
  own installer and the security scan in the sandboxed lane (`UIUX_SCAN_IMAGE` and
  `UIUX_SCAN_NETWORK`, as for `hyperframes`); the scanner is installed once before recording and
  accepted risk is never used. The reply reads the skill's recorded verdict and the take stops
  without one. The scan of this skill takes minutes, so the flow calls `skip(true)` /
  `skip(false)` around that wait (`record.mjs` keeps no frames in between and moves later frames
  and marks up) and the scan's caption says the video skips it. Bryony's commands are real: the
  skill's `scripts/search.py` (standard-library Python, local data) runs through the product's
  shell and writes `MASTER.md` and a preview page, and `render_html_image` renders that page;
  the reply is built from the `MASTER.md` it wrote. Recorded at `SLOW=8`. Needs Docker, GitHub,
  PyPI once and Python 3.
- `customers` and `monetization` deliver Telegram messages to the product's own Telegram adapter and
  runtime handler as Bot API updates (`teams/_telegram.py`, a local endpoint on ports 8961 and 8962):
  there is no bot token, so the bot's outgoing Bot API calls are recorded instead of sent.
  `monetization` also needs `api.stripe.com` and `OLANO_STRIPE_SANDBOX_SECRET_KEY` (a test-mode
  `sk_test_` key; the team file refuses any other and drops every live Stripe variable from its
  environment). Its price is a test-mode price made once with `assets/monetization-stripe-setup.py`.

- The ten package videos (`x402`, `astgrep`, `context7`, `devtools`, `graphiti`, `livekit`,
  `dataquery`, `documents`, `sitecrawl`, `evals`) have a landscape take here and a vertical reel in
  `reels/scripts/<id>.mjs`, both with a voice. Each team file's docstring says what is real in the take.
- `x402` needs a copy of `demos/x402-paid-data` from olano-ai/examples (`X402_DEMO_DIR`) and
  `X402_DEMO_WALLET`, a JSON file with `buyer` (a private key) and `seller_addr`, for new wallets on
  Base Sepolia with test USDC only. Never commit that file or use a wallet that holds real money.
- `astgrep` runs `ast-grep` and `ruff` through the agent's shell, so both must be on `PATH`.
- `context7` needs `uv`, network access to Context7 and PyPI, and port 8977 free.
- `devtools` needs Chrome DevTools MCP behind mcp-proxy on 127.0.0.1:8931, started as the example
  `mcp/chrome-devtools` says.
- `graphiti` needs a Graphiti MCP server (`GRAPHITI_URL`, default `http://localhost:8000/mcp/`), as in
  the example `mcp/graphiti`.
- `livekit`: `audio/livekit/vo2.mp3` and `vo3.mp3` are cut from two recorded test calls. Regenerate
  only the other lines: `node demo/voiceover.mjs livekit 0 1 4 5`.
  They were recorded with the example's first voice model; the call in `calls/` uses its current one.
- `calls/` draws a recorded call: `node demo/calls/make.mjs livekit landscape --sheet` (or `reel`). It
  needs `audio/<id>/call.wav` (receptionist left, caller right) and `words.json`. The call is never
  shortened, and the prices on the last card are dated in `scripts/<id>.mjs`: check them before a new take.
- `sitecrawl` crawls docs.olano.ai during the take. `evals` needs `EVALS_REPO`, a throwaway checkout
  with a `.venv` and promptfoo (`npm ci --ignore-scripts --prefix evals`), because the take edits a
  file in it, and `OPENAI_API_KEY` (a few cents).

### The installation tutorials

`install` records a real install, not the launcher: run the Docker install into a scratch
directory first, then point the flow at it and at a script that puts it back to "no accounts".

```bash
OLANO_DIR=/tmp/olano-demo bash deploy/self-host/install.sh --local
cat > /tmp/olano-demo-reset.sh <<'SH'
cd /tmp/olano-demo && docker compose down -v >/dev/null 2>&1; rm -rf data
bash setup.sh --local >/dev/null 2>&1; grep '^OLANO_SETUP_CODE=' .env | cut -d= -f2
SH
DEMO_INSTALL_RESET=/tmp/olano-demo-reset.sh SLOW=3 DEMO=install demo/make.sh
```

The terminal in both tutorials shows what the commands print: `flow-install.mjs` replays the
installer's own output from a real run, and `flow-source.mjs` uses the step headings of `install.sh`, the
prompts of `olano setup` and the tables `olano doctor` and `olano dashboard` printed on a real run.
Long output between the headings is left out, and paths are shown as `/home/you/…`.

## Writing a flow

`flow-<demo>.mjs` exports `start` (the page to open), `ready` (what to wait for), `captions`
(`{eyebrow, h1, p}` per step), `brand` (the end card's line) and `run()`. Optional: `team` (when
it is not the demo's name), `css`, `keyboardWords`, `init`.

Inside `run()`:

- `mark('step')`: **call it at the start of every step.** Voice lines are placed on the marks and
  clips are cut at them. One voice line per mark, the last one over the end card (`mark('end')`).
- `S('caption', n)`, `S('appIn')`, `S('end')`, `S('hide')`: the stage.
- `tap(locator)`, `point(locator)`: the pointer glides there (and clicks).
- `type(locator, text)`, `send(text)`: key by key; the phone format shows an iOS keyboard.
- `scroll(dy)`, `scrollTo(locator, top)`: smooth scrolling of the nearest scrollable area.
- `nav(path)`: a sidebar link when one is showing, otherwise the router.
- `term.run(cmd)`, `term.out(lines)`: the terminal of the tutorials.
- `sleep(ms)`: video milliseconds.

## Rules that keep the videos honest

- Captions never cover the app, and they say what is on screen.
- The voice says the same thing as the caption in other words, in about 2.5 words a second.
- Made-up companies and people only; addresses end in `.example`.
- Nothing on screen is invented: what the dashboard shows is what the product does with the
  demo's data, and what the terminal shows is what the commands printed.
- Look at every video before it ships: a contact sheet
  (`ffmpeg -i x.mp4 -vf "fps=1/3,scale=480:-1,tile=5x5" -frames:v 1 sheet.jpg`), then listen once.
