// Reel `sleep`: the team keeps working at night. Real features: a scheduled task (weekdays at 08:00,
// the Scheduler's own summary line), the heartbeat (HEARTBEAT.md, every 60 minutes by default),
// Cortex brainstorming and rating ideas 1 to 10 (off until switched on), and approvals waiting in the
// Approvals inbox. Demo videos `schedule`, `cortex` and `mobile`; docs/user-guide/dashboard/cortex.md,
// feature-guides/cortex-and-pulse.md, feature-guides/scheduler-and-heartbeat.md. The idea titles and
// scores are the `cortex` video's, labelled as an example.
// Hidden captions (`~`): the task's name is typed into the form as it is said, HEARTBEAT.md is the
// card's title, and the approval card carries "Approvals" and the Approve button.
export default {
  voice: {
    text: `Your agents work while you sleep. |
      Put a job | on the scheduler: | ~a morning brief, | every weekday | at eight. |
      ~The heartbeat | wakes each agent | every hour | to check its list. |
      Switch on Cortex, | and between chats | your agents | brainstorm ideas | and score them. |
      Anything risky | waits in | ~Approvals. | You wake up, | ~tap approve, | done.`,
  },
  keywords: ['while you sleep', 'scheduler', 'weekday', 'eight', 'wakes', 'every hour', 'Cortex', 'brainstorm', 'score', 'risky', 'wake up', 'done'],
  scenes: [
    { at: 'Your agents', scene: 'night', time: '3:00 AM', orbit: ['calendar', 'heart', 'bulb'] },
    { at: 'Put a job', scene: 'schedule', name: 'Morning brief', prompt: 'Sum up overnight orders, emails and anything urgent.',
      time: '08:00', summary: 'Runs every week on Mon, Tue, Wed, Thu, Fri at 08:00',
      cues: { name: 'a morning brief', days: 'every weekday', time: 'at eight' } },
    { at: 'The heartbeat', scene: 'heartbeat', file: 'HEARTBEAT.md', tag: 'Every 60 min',
      lines: ['New support emails? Reply.', 'Low stock? Tell the team.', 'Anything overdue? Flag it.'],
      cues: { tag: 'every hour' } },
    { at: 'Switch on Cortex', scene: 'ideas',
      items: [
        { title: "Text me when it's back in stock", sub: 'A QR code on the empty shelf', score: 9, rec: 'promote' },
        { title: 'Loyalty points for repeat buyers', sub: 'A stamp card: every tenth plant free', score: 3, rec: 'discard' },
      ],
      label: 'Example from a demo', cues: { ideas: 'and between chats', score: 'and score them' } },
    { at: 'waits in', lead: 0.5, scene: 'approval', sunrise: true, title: 'Approvals', titleIcon: 'inbox',
      agent: 'Maya', role: 'Sales, overnight', avatar: 'trend',
      action: 'Email 12 customers?', detail: 'Follow-ups drafted', detailIcon: 'mail',
      cues: { tap: 'tap approve' } },
  ],
  end: { line: 'Your AI team, on the night shift.', hold: 2.8 },
};
