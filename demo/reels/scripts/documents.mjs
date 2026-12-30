// Reel `documents`: office files in the knowledge base. The demo video `documents`
// (demo/flow-documents.mjs, demo/teams/documents.py) shows the real run.
// Facts each scene depicts:
//   notice    Word, PowerPoint, Excel, EPUB and email files can be added (docs/user-guide/dashboard/knowledge.md).
//   toolrun   kb_add_file on five files, then kb_search; the answer came from an email and a lease.
//   notice    text extraction and the index run on the machine that runs Olano; MarkItDown is MIT, by Microsoft.
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your answers are stuck | in old files. |
      A lease in Word. | A price list in Excel. | A phone number | in some email. |
      Give them all | to your agent, | then just ask. |
      It searches the files, | finds the answer, | and names the source. |
      It's built into Olano, | with MarkItDown | from Microsoft.`,
  },
  keywords: ['old files', 'Word', 'Excel', 'email', 'just ask', 'names the source', 'MarkItDown'],
  scenes: [
    { at: 'Your answers', scene: 'mascot', orbit: ['file', 'folder', 'ledger'] },
    { at: 'A lease', lead: 0.2, scene: 'notice', icon: 'folder', label: 'Example from a demo',
      rows: [{ text: 'lease.docx' }, { text: 'service-costs.xlsx' }, { text: 'boiler-contract.eml' }],
      cues: { r0: 'A lease', r1: 'A price list', r2: 'A phone number' } },
    { at: 'Give them all', lead: 0.2, scene: 'toolrun', agent: 'Corwin', avatar: 'folder',
      q: 'My boiler stopped. Who pays?', label: 'Example from a demo',
      rows: [{ tool: 'kb_search', arg: 'boiler' }, { tool: 'lease', arg: 'landlord pays' }, { tool: 'email', arg: 'who to call' }],
      cues: { q: 'Give them all', r0: 'It searches the files', r1: 'finds the answer', r2: 'and names the source' } },
    { at: "It's built into Olano", lead: 0.2, scene: 'notice', icon: 'check',
      rows: [{ text: 'PowerPoint and EPUB too' }, { text: 'Indexed on your machine' }],
      cues: { r0: "It's built into Olano", r1: 'with MarkItDown' } },
  ],
  end: { line: 'Your files, answered.', hold: 2.8 },
};
