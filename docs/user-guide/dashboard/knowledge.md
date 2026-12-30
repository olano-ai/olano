# Knowledge

The searchable document library (RAG). Add files, folders or URLs and they are
indexed so agents can search them by meaning. Documents you drop into an agent's
`knowledgebase/` folder are picked up automatically. Use this for manuals,
policies, contracts and reference material you want agents to cite.

| What you add | What gets indexed |
| --- | --- |
| Text, Markdown, code, JSON, YAML, CSV, HTML | The text itself |
| PDF | The text layer. A scanned PDF has none, so nothing is found in it: ask the agent to read it with OCR and save the text |
| Word (`.docx`), PowerPoint (`.pptx`) | Headings, tables, slide text, chart data and speaker notes |
| Excel (`.xlsx`, `.xlsm`) | Every sheet, in blocks that repeat the column names, up to 5,000 rows per sheet |
| EPUB | The chapters in reading order, with title and author |
| Email (`.eml`, Outlook `.msg`) | Sender, recipient, subject and body. Attached files are not opened: add them on their own |

Older and OpenDocument files (`.doc`, `.xls`, `.ppt`, `.odt`, `.ods`, `.odp`,
`.rtf`) are not indexed. Save them as one of the formats above first, or ask an
agent to convert them. Images, audio, video and archives are skipped.

The page has no store of its own: it runs every search, listing and ingest
through the knowledge-base tools of **the selected agent** — the agent picker in
the page's top bar, the same selection the sidebar's agent list drives, so the
agent named here is always the one named everywhere else. Those tools are not granted
automatically, so an agent has them only when its `tools` list names them (see
[`agent.json5` reference](../agent-json5.md#tools)). When the selected agent is missing them the page says so,
names exactly which are absent, and disables the controls it cannot serve —
pick another agent, or add the tools to that one and restart it. A knowledge
call needs a running agent: if the selected one is stopped, the page says so
and answers through another agent that is running until you start it.

## Add a whole website

The Add source tab takes one page at a time. To index a documentation site or
a help centre, ask an agent that has the `kb_add_site` tool, for example: "Add
https://example.com/docs to the knowledge base, up to 50 pages." The agent
follows the links from that page, stores each page under its own address, and
can then answer from them and say which page an answer came from. It needs no
API key.

What a crawl covers, and the limits you can ask the agent to change:

| Setting | Default | What it does |
|---|---|---|
| Start address | required | Only pages on the same host, at or under this path, are visited. Starting at `https://example.com/docs` leaves the blog out. |
| `max_pages` | 25 | The most pages to add, from 1 to 200. |
| `max_depth` | 3 | How many links away from the start page to go, from 0 (that page only) to 10. |
| `include` | everything | Keep only pages whose path matches, such as `/docs/api/*`. Separate several with commas. |
| `exclude` | nothing | Never visit pages whose path matches, such as `*/changelog/*`. |
| `collection` | `knowledgebase` | The store the pages go into. |

A crawl obeys the site's `robots.txt`, pauses between pages, follows the
agent's outbound-access lists, and stops after ten minutes. The result says
how many pages were added and what was skipped. Crawling again refreshes the
pages it visits. A page that has since disappeared from the site stays in the
store until you delete it from the sources list. To keep a store current,
schedule the same request.

### Sites that need JavaScript

Some sites send an almost empty page and draw the text with JavaScript. The
built-in reader cannot run it, and the agent tells you when it finds no
readable text. For those, run your own
[Crawl4AI](https://github.com/unclecode/crawl4ai) server, which opens each page
in a real browser, and add two entries in the Vault:

| Vault entry | Value |
|---|---|
| `CRAWL4AI_URL` | The server's address, for example `http://crawler.example.com:11235`. It must be reachable from your Olano deployment. Empty means the built-in reader is used. |
| `CRAWL4AI_API_TOKEN` | The access token the server was started with. |

From then on `kb_add_site` and `kb_add_url` read pages through that server.
Plan for a separate machine with at least 4 GB of memory. If the agent has an
outbound allow list, add the server's host to it. Olano checks every page
address against the agent's lists, but the images and scripts a page loads are
fetched by the Crawl4AI server under its own rules.
