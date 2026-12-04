// Phase A 补考 1 — LLM 端到端验收 · 15 Golden Cases
// promptfooconfig.js

const fs = require('fs');
const path = require('path');

const CASES_DIR = path.join(__dirname, 'cases');

const SYSTEM_PROMPT = fs.readFileSync(path.join(__dirname, 'prompt_system.md'), 'utf-8');
const USER_TEMPLATE = fs.readFileSync(path.join(__dirname, 'prompt_user.md'), 'utf-8');

// List GC-*.json case files
const caseFiles = fs.readdirSync(CASES_DIR)
  .filter(f => f.match(/^GC-\d+\.json$/))
  .sort();

function loadTests() {
  const tests = [];
  for (const file of caseFiles) {
    const raw = JSON.parse(fs.readFileSync(path.join(CASES_DIR, file), 'utf-8'));
    const packJson = JSON.stringify(raw.pack);
    tests.push({
      description: `${raw.case_id}: ${raw.name}`,
      vars: {
        case_id: raw.case_id,
        pack_json: packJson,
      },
    });
  }
  return tests;
}

module.exports = {
  description: 'Phase A 补考 1 — 真实 LLM 端到端验收 · 15 Golden Cases',

  // Function prompt: {raw: label, function: async fn} — required by processPrompt()
  prompts: [
    {
      raw: 'Pipeline Static Review — system + user chat messages',
      function: async ({ vars }) => [
        { role: 'system', content: SYSTEM_PROMPT },
        { role: 'user', content: USER_TEMPLATE.replace('{{pack_json}}', vars.pack_json) },
      ],
    },
  ],

  providers: [
    {
      id: 'openai:chat:deepseek-chat',
      config: {
        apiBaseUrl: 'https://api.deepseek.com/v1',
        apiKeyEnvar: 'DEEPSEEK_API_KEY',
        max_tokens: 4096,
        response_format: { type: 'json_object' },
      },
    },
  ],

  defaultTest: {
    assert: [
      { type: 'contains-json' },
      { type: 'python', value: `file://${path.join(__dirname, 'assert_linter.py')}:run_linter_assert` },
    ],
  },

  tests: loadTests(),

  outputPath: path.join(__dirname, 'results.json'),
};
