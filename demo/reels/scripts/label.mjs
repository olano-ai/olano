// Reel `label`: is that cereal actually healthy? The Open Food Facts MCP server reads two labels.
// Real feature: Open Food Facts as a custom stdio MCP server (npx @cyanheads/openfoodfacts-mcp-server),
// demo video `snack` (demo/README.md). Every value on the cards is what that video's real calls
// returned (Froot Loops vs Cheerios), labelled as an example. Facts from the labels, not dietary advice.
// The comparison tiles carry values only (a Nutri-Score letter, a NOVA group out of 4, grams, an
// E-number): the caption says what each pair is, so nothing is written twice.
export default {
  voice: {
    tempo: 1.08, start: 0.15,
    text: `Is that cereal actually healthy? | Ask your AI. |
      Add the | Open Food Facts | MCP server. | ~No key. |
      Send it | the barcodes | from both boxes. |
      It reads | both labels: | Nutri-Score, | how processed | it is, | sugar | per bowl, | and every additive, | explained. |
      Spoiler: | one bowl | has way more sugar. |
      Facts from the label, | not diet advice.`,
  },
  keywords: ['healthy', 'your AI', 'Open Food Facts', 'barcodes', 'both labels', 'Nutri-Score', 'processed', 'sugar', 'additive', 'explained', 'Spoiler', 'way more', 'not diet advice'],
  scenes: [
    { at: 'Is that cereal', scene: 'mascot', orbit: ['barcode', 'leaf', 'cube'] },
    { at: 'Add the', scene: 'mcp', title: 'Add a server', field: 'Command', transport: 'stdio', url: 'npx -y @cyanheads/openfoodfacts-mcp-server',
      tools: ['off_get_product', 'off_compare_products'], badge: 'No key',
      cues: { ready: 'MCP server', badge: 'No key' } },
    { at: 'Send it', scene: 'barcodes', q: 'Is this cereal actually healthy?',
      items: [{ name: 'Froot Loops', code: '0064100595729' }, { name: 'Cheerios', code: '0016000275263' }],
      cues: { scan: 'the barcodes', send: 'from both boxes' } },
    { at: 'It reads', scene: 'nutrition', a: 'Froot Loops', b: 'Cheerios', focus: 2,
      rows: [
        { a: 'D', b: 'C', kind: 'grade', worse: 'a' },
        { a: '4/4', b: '3/4', kind: 'steps', worse: 'a' },
        { a: '14 g', b: '2 g', kind: 'sugar', worse: 'a' },
        { a: 'E160b|annatto, a colour', b: 'E340|a phosphate salt' },
      ],
      sticker: '7×', label: 'Example from a demo · Open Food Facts',
      cues: { r0: 'Nutri-Score', r1: 'how processed', r2: 'sugar', r3: 'every additive', sticker: 'way more sugar' } },
    { at: 'Facts from the label', scene: 'notice', icon: 'leaf',
      rows: [{ text: 'Open Food Facts data' }, { text: 'As printed on the pack' }, { text: 'Your call what to eat' }],
      cues: { r0: 'Facts', r1: 'the label', r2: 'not diet' } },
  ],
  end: { line: 'Your AI reads the label.', hold: 2.8 },
};
