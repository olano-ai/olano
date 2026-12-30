// Reel `sitecrawl`: an agent reads a website into its knowledge base. The demo video `sitecrawl`
// (demo/flow-sitecrawl.mjs, demo/teams/sitecrawl.py) shows the real run.
// Facts each scene depicts:
//   toolrun   kb_add_site with a page limit, then kb_search; the answer names its page.
//   notice    obeys robots.txt, stays under the start address, at most 200 pages, no key needed.
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Turn a website | into answers. |
      Give your agent | one link. | It reads the page, | follows the links, |
      and remembers | what it read. |
      Then ask it anything. | You get the answer, | and the page | it came from. |
      You set the limit. | It respects the site's rules, | and it needs no key. |
      Built into Olano.`,
  },
  keywords: ['answers', 'one link', 'follows the links', 'the page', 'the limit', 'no key', 'Olano'],
  scenes: [
    { at: 'Turn a website', scene: 'mascot', orbit: ['monitor', 'file', 'chat'] },
    { at: 'Give your agent', lead: 0.2, scene: 'toolrun', agent: 'Sable', avatar: 'headset',
      q: 'Read our help pages', label: 'Example from a demo',
      rows: [{ tool: 'kb_add_site', arg: '1 link' }, { tool: 'pages', arg: '8 read' }, { tool: 'saved', arg: 'searchable' }],
      cues: { q: 'Give your agent', r0: 'It reads the page', r1: 'follows the links', r2: 'and remembers' } },
    { at: 'Then ask', lead: 0.2, scene: 'notice', icon: 'chat',
      rows: [{ text: 'Searches what it read' }, { text: 'Quotes the text' }, { text: 'Links the source' }],
      cues: { r0: 'Then ask', r1: 'You get the answer', r2: 'and the page' } },
    { at: 'You set the limit', lead: 0.2, scene: 'notice', icon: 'sliders',
      rows: [{ text: 'Up to 200 pages' }, { text: 'Follows robots.txt' }, { text: 'Stays on that section' }],
      cues: { r0: 'You set the limit', r1: 'It respects', r2: 'and it needs no key' } },
  ],
  end: { line: 'From website to answers.', hold: 2.8 },
};
