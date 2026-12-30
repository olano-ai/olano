// Reel `dataquery`: ask an agent a question about data files. The demo video `dataquery`
// (demo/flow-dataquery.mjs, demo/teams/dataquery.py) shows the real run.
// Facts each scene depicts:
//   notice    data_query reads CSV, Excel, Parquet and JSON files in the agent's workspace.
//   toolrun   two files described, joined with one SQL query, the result drawn as a chart.
//   notice    it is read-only, reads every row, and is built on DuckDB (MIT, not made by Olano).
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Stop pasting spreadsheets | into a chat. |
      Leave the file | where it is, | and ask your agent. |
      Which regions | missed their target? | It joins the orders | with the targets, |
      counts every row, | and draws the chart. |
      It only reads. | Your files | stay as they are. |
      Built into Olano, | on top of DuckDB.`,
  },
  keywords: ['spreadsheets', 'ask your agent', 'missed their target?', 'every row', 'the chart', 'only reads', 'DuckDB'],
  scenes: [
    { at: 'Stop pasting', scene: 'mascot', orbit: ['file', 'folder', 'x'] },
    { at: 'Leave the file', lead: 0.2, scene: 'notice', icon: 'folder',
      rows: [{ text: 'CSV and Excel' }, { text: 'Parquet and JSON' }],
      cues: { r0: 'Leave the file', r1: 'where it is' } },
    { at: 'Which regions', lead: 0.2, scene: 'toolrun', agent: 'Tally', avatar: 'ledger',
      q: 'Who fell short this year?', label: 'Example from a demo',
      rows: [{ tool: 'data_query', arg: '2 files' }, { tool: 'rows read', arg: '48,210' }, { tool: 'chart', arg: 'saved' }],
      cues: { q: 'Which regions', r0: 'It joins the orders', r1: 'counts every row', r2: 'and draws the chart' } },
    { at: 'It only reads', lead: 0.2, scene: 'notice', icon: 'lock',
      rows: [{ text: 'Read-only' }, { text: 'Originals untouched' }],
      cues: { r0: 'It only reads', r1: 'Your files' } },
    { at: 'Built into Olano', lead: 0.2, scene: 'notice', icon: 'check',
      rows: [{ text: 'On by default' }, { text: 'Open source' }],
      cues: { r0: 'Built into Olano', r1: 'on top of DuckDB' } },
  ],
  end: { line: 'Ask your files.', hold: 2.8 },
};
