// Topics and tags readers can browse by. src/content.config.ts checks every post against these
// lists, so a typo or an unlisted value fails the build instead of creating a stray page.
// Descriptions are shown on the site: keep them readable for someone who isn't a developer.

interface Entry {
  label: string;
  description: string;
}

// One per post. The Blog page shows them in this order.
export const TOPICS = {
  'claude-code-tooling': {
    label: 'Claude Code tooling',
    description: 'Add-ons that make AI coding assistants check their work and follow a team’s standards.',
  },
  'building-agents': {
    label: 'Building agents',
    description: 'AI programs that carry out a task step by step, and how to measure whether they do it well.',
  },
  'rag-and-document-pipelines': {
    label: 'RAG and document pipelines',
    description: 'Getting documents ready to search, and having AI answer questions from them with sources (RAG).',
  },
  'about-this-site': {
    label: 'About this site',
    description: 'What this blog is for.',
  },
} as const satisfies Record<string, Entry>;

// Zero or more per post. Add one when at least two posts share it; single words that appear in
// only one post are what search is for.
export const TAGS = {
  agents: {
    label: 'Agents',
    description: 'AI programs that use tools to get a task done, not just answer a question.',
  },
  'claude-code': {
    label: 'Claude Code',
    description: 'Working with, and extending, Anthropic’s AI coding assistant.',
  },
  'code-quality': {
    label: 'Code quality',
    description: 'Finding code that is wrong or hard to maintain before it causes trouble.',
  },
  evals: {
    label: 'Evals',
    description: 'Scoring an AI system on fixed test cases instead of trusting that it seems fine.',
  },
  mcp: {
    label: 'MCP',
    description: 'The Model Context Protocol, a standard way to give AI assistants new tools.',
  },
  rag: {
    label: 'RAG',
    description: 'Retrieval-augmented generation: AI answers based on your own documents.',
  },
  testing: {
    label: 'Testing',
    description: 'Automated tests that prove software does what it claims.',
  },
  tutorial: {
    label: 'Tutorial',
    description: 'Step-by-step guides you can follow and run yourself.',
  },
} as const satisfies Record<string, Entry>;

export type Topic = keyof typeof TOPICS;
export type Tag = keyof typeof TAGS;

export const TOPIC_IDS = Object.keys(TOPICS) as [Topic, ...Topic[]];
export const TAG_IDS = Object.keys(TAGS) as [Tag, ...Tag[]];
