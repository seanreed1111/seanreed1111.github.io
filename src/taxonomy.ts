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

// The fixed set that every post is tagged from. Give a post the ones that name its main subject, not
// everything it touches: a tag on half the posts narrows nothing down. Don't add, rename or remove
// one to suit a new post. Changing the set is Sean's decision.
export const TAGS = {
  'claude-agent-sdk': {
    label: 'Claude Agent SDK',
    description: 'Building AI programs that carry out a task, with Anthropic’s toolkit for Python.',
  },
  'claude-code': {
    label: 'Claude Code',
    description: 'Working with, and extending, Anthropic’s AI coding assistant.',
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
  reliability: {
    label: 'Reliability',
    description: 'Software that copes with failures: limits, crash recovery and undoing work that went wrong.',
  },
  'system-architecture': {
    label: 'System architecture',
    description: 'How the parts of a system fit together, and what each design choice costs.',
  },
  'testing-and-code-quality': {
    label: 'Testing and code quality',
    description: 'Checking that code does what it claims, and keeping it easy to change.',
  },
} as const satisfies Record<string, Entry>;

export type Topic = keyof typeof TOPICS;
export type Tag = keyof typeof TAGS;

export const TOPIC_IDS = Object.keys(TOPICS) as [Topic, ...Topic[]];
export const TAG_IDS = Object.keys(TAGS) as [Tag, ...Tag[]];
