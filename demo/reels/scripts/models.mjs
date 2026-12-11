// Reel `models`: any model you want, and a different one for each agent.
// Facts each scene depicts (docs/user-guide/models-and-credits.md, docs/user-guide/agent-json5.md):
//   mascot     the hook, no claim of its own.
//   modelteam  every agent has its own `model` setting, written `provider:model`. The catalog's
//              providers include OpenAI (GPT), Anthropic (Claude), DeepSeek and Ollama (local models on
//              your own machine). Chips show the model family and the provider prefix only (no version
//              names, which date). Which model suits which job is the owner's choice, not a benchmark.
//   modelpick  an agent's model can be changed from the chat's model chip (or /model) for a
//              conversation, and the conversation continues (thread state survives a model switch).
//   laptop     a local model through Ollama runs on your own machine.
//   vault      bring your own provider API keys; they are stored in the Vault, and agent.json5 holds
//              the model setting, not a key.
// Providers are named in text only: no third-party logos. The captions for the model family names and
// for "with Ollama" are hidden (`~`): the chip on screen spells them at that moment (see team.mjs).
export default {
  voice: {
    tempo: 1.06, maxPause: 0.26, start: 0.15,
    text: `One AI team. Every model. |
      Give each agent | its own. |
      ~GPT | for sales. | ~Claude | for support. | ~DeepSeek | for the books. | ~And a local model | for the private stuff. |
      Switch models | mid chat, | and the conversation | keeps going. |
      That local one | ~runs with Ollama, | right on | your laptop. |
      Bring your own keys. | They stay | in your Vault.`,
  },
  keywords: ['Every model', 'its own', 'sales', 'support', 'books', 'private', 'Switch', 'mid chat', 'keeps going', 'local', 'your laptop', 'your own keys', 'Vault'],
  scenes: [
    { at: 'One AI team', scene: 'mascot', orbit: ['cpu', 'sliders', 'repeat'] },
    { at: 'Give each agent', scene: 'modelteam',
      rows: [
        { name: 'Maya', icon: 'trend', model: 'GPT', setting: 'openai:…' },
        { name: 'Theo', icon: 'headset', model: 'Claude', setting: 'anthropic:…' },
        { name: 'Iris', icon: 'ledger', model: 'DeepSeek', setting: 'deepseek:…' },
        { name: 'Otto', icon: 'lock', model: 'Local', setting: 'ollama:…' },
      ],
      cues: { m0: 'GPT', m1: 'Claude', m2: 'DeepSeek', m3: 'And a local model' } },
    { at: 'Switch models', scene: 'modelpick', agent: 'Theo', icon: 'headset', from: 1, to: 0,
      options: [
        { provider: 'OpenAI', label: 'GPT', setting: 'openai:' },
        { provider: 'Anthropic', label: 'Claude', setting: 'anthropic:' },
        { provider: 'DeepSeek', label: 'DeepSeek', setting: 'deepseek:' },
        { provider: 'Ollama', label: 'Local', setting: 'ollama:' },
      ],
      before: [
        { who: 'user', text: 'Draft a reply to Lena.' },
        { who: 'bot', text: 'Here is a first draft.', by: 'Claude' },
      ],
      after: [
        { who: 'user', text: 'Shorter, please.' },
        { who: 'bot', text: 'Done. Same draft, half the length.', by: 'GPT' },
      ],
      cues: { open: 'Switch models', pick: 'mid chat', go: 'keeps going' } },
    { at: 'That local one', scene: 'laptop', chip: 'Ollama', cues: { chip: 'runs with Ollama', fence: 'your laptop' } },
    { at: 'Bring your own keys', scene: 'vault', agent: 'Team', sub: 'secrets',
      secrets: [{ mask: 'sk-proj-••••••••' }, { mask: 'sk-ant-••••••••' }],
      config: ['{', '  name: "theo",', '  model: "anthropic:…",', '}'],
      stamp: 'No keys in here', cues: { config: 'in your Vault' } },
  ],
  end: { line: 'Any model. A different one per agent.', hold: 2.8 },
};
