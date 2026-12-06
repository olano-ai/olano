// Reel `label`: is that cereal actually healthy? The Open Food Facts MCP server reads two labels.
// Real feature: Open Food Facts as a custom stdio MCP server (npx @cyanheads/openfoodfacts-mcp-server),
// demo video `snack` (demo/README.md). Every value on the cards is what that video's real calls
// returned (Froot Loops vs Cheerios), labelled as an example. Facts from the labels, not dietary advice.
export default {
  voice: {
    tempo: 1.08, start: 0.15,
    text: `Ask your AI | if that cereal | is actually | healthy. |
      Add the | Open Food Facts | MCP server. | No key. |
      Send it | the barcodes | from both boxes. |
      It reads | both labels: | Nutri-Score, | how processed | it is, | sugar | per bowl, | and every additive, | explained. |
      Spoiler: | one bowl | has way more sugar. |
      Facts from the label, | not diet advice.`,
  },
  keywords: ['healthy', 'Open Food Facts', 'barcodes', 'Nutri-Score', 'way more sugar', 'sugar', 'explained', 'not diet advice'],
  scenes: [
    { at: 'Ask your AI', scene: 'mascot', tag: 'Is it healthy?', orbit: ['barcode', 'leaf', 'cube'], cues: { team: 'healthy' } },
    { at: 'Add the', scene: 'mcp', field: 'Command', transport: 'stdio', url: 'npx -y @cyanheads/openfoodfacts-mcp-server',
      tools: ['off_get_product', 'off_compare_products'], badge: 'No key',
      cues: { ready: 'MCP server', badge: 'No key' } },
    { at: 'Send it', scene: 'barcodes', q: 'Is this cereal actually healthy?',
      items: [{ name: 'Froot Loops', code: '0064100595729' }, { name: 'Cheerios', code: '0016000275263' }],
      cues: { scan: 'the barcodes', send: 'from both boxes' } },
    { at: 'It reads', scene: 'nutrition', a: 'Froot Loops', b: 'Cheerios', focus: 2,
      rows: [
        { label: 'Nutri-Score', a: 'D', b: 'C', kind: 'grade', worse: 'a' },
        { label: 'Processing (NOVA)', a: '4|ultra-processed', b: '3|processed', worse: 'a' },
        { label: 'Sugar per bowl', a: '14 g', b: '2 g', kind: 'sugar', worse: 'a' },
        { label: 'Additives', a: 'E160b|annatto, a colour', b: 'E340|potassium phosphates' },
      ],
      sticker: 'About 7× the sugar', label: 'Example from a demo · Open Food Facts',
      cues: { r0: 'Nutri-Score', r1: 'how processed', r2: 'sugar', r3: 'every additive', sticker: 'way more sugar' } },
    { at: 'Facts from the label', scene: 'notice', title: 'Not dietary advice', icon: 'leaf',
      rows: [{ text: "The label's own figures" }, { text: 'As entered on Open Food Facts' }, { text: 'Every additive in plain words' }],
      cues: { r0: 'Facts', r1: 'the label', r2: 'not diet' } },
  ],
  end: { line: 'Your AI reads the label.', hold: 2.8 },
};
