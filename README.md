# seanreed1111.github.io

Source for Sean Reed's blog and portfolio, built with [Astro](https://astro.build/) 7 and served by GitHub Pages.

## Write a post

1. Add a Markdown file to `src/content/blog/`, for example `src/content/blog/my-post.md`:

   ```markdown
   ---
   title: My post
   description: One line for the post list, RSS and link previews.
   pubDate: 2026-12-20
   topic: building-agents
   tags: [claude-agent-sdk, reliability]
   # draft: true   # shows in `npm run dev`, hidden from the live site
   ---

   Write here.
   ```

2. Open a PR (or push to `main`). The site rebuilds and deploys when it lands on `main`.

The file name becomes the URL: `/blog/my-post/`.

`isPinned: true` keeps a post in the "Start here" box on the home and Blog pages, however many posts come later.

Every post needs one `topic`, which is its heading on the Blog page. Each of its `tags` links to a page of its posts. Both have to be in the lists in `src/taxonomy.ts`, or the build fails.

Tag every new post from this fixed set of eight. Pick the ones that name its main subject, usually one to three, and not everything it touches:

| Tag | Use it when the post is about |
|---|---|
| `claude-agent-sdk` | building with the Claude Agent SDK |
| `claude-code` | using or extending Claude Code: plugins, skills, hooks |
| `evals` | scoring an AI system on fixed test cases |
| `mcp` | building or using MCP servers |
| `rag` | preparing, searching or answering from documents |
| `reliability` | failures, crashes, limits, and undoing work |
| `system-architecture` | how the parts of a system fit together, and the tradeoffs |
| `testing-and-code-quality` | testing or reviewing code, when that's the main subject |

If none fits, leave `tags` empty. Don't add, rename or remove a tag to suit a post: changing the set is Sean's decision.

## Keep the Agent SDK index current

[`src/content/blog/claude-agent-sdk-index.md`](src/content/blog/claude-agent-sdk-index.md) lists every post and project that uses the Claude Agent SDK. Update it in the same PR as the change that makes it out of date:

- a new post or project that uses the SDK (`claude-agent-sdk` in its `pyproject.toml`),
- a new SDK feature in a project that's listed already,
- a project that is finished, or that has run with a real model for the first time.

**Why always comes first.** Every entry and every topic says what goes wrong without it, and only then what was built.

To add a post or project:

1. Add a `### ` section to "The posts, in order" or "The projects", with a **Why:** and a **What:** paragraph. Mark unfinished work **(in progress)**.
2. Under "The index by topic", add a row, or a link to an existing row, for each SDK feature that it uses. If no topic fits, add one with its **Why:** first.
3. Show the exact SDK version from the `pyproject.toml`, with no date: in a line right under the entry's heading (*SDK: `claude-agent-sdk` 0.2.200*), and in a row in "Versions". In the topic tables, a link to a post means 0.2.200, so put any other version in brackets after the link. Link code at a full commit hash, not at `main`.
4. Add a line to "Start with your problem" if it answers a question that no line covers, and a box to the diagram if it builds on an earlier post.
5. If it was under "Coming next", take it out there.
6. Update "Contents" if a heading changed. Check that "Where it stands", at the top, is still true, and so is the last bullet of "Good to know", at the end. That bullet says that nothing has run with a real model yet. Keep the statement there, not at the top.
7. In the new post, add the line that links to the index, as in the older ones, below "The rest of this post is for developers.", and name the SDK version near the top too.

## Add a project

Add a file to `src/content/projects/`. Front matter fields: `title`, `summary`, `stack`, `repo`, `demo` (live app URL), `image` (a path under `public/`, e.g. a GIF), `featured`, `order`, `draft`. Featured projects show on the home page, lowest `order` first.

## Site settings

Name, description and contact links live in `src/consts.ts`. Empty links are hidden. When the custom domain is set up, change `site` in `astro.config.mjs` to it.

## Run it locally

Needs Node 22.23.4 or later (CI uses the version in `.nvmrc`).

```bash
npm ci
npm run dev      # http://localhost:4321
npm run build    # static site in dist/, with the search index in dist/pagefind/
npm run preview  # serve dist/ locally, search included
```

Search on the Blog page uses [Pagefind](https://pagefind.app/), which indexes the built posts except their code blocks and diagrams, so it works after `npm run build` but not in `npm run dev`.

## Deploy

`.github/workflows/site.yml` builds the site and lints the workflow with [zizmor](https://docs.zizmor.sh/) on every PR and push. On `main` it then deploys to GitHub Pages. Pages must be set to **Settings > Pages > Source: GitHub Actions**.

The previous hand-written version of this site is in the git history at commit `66a6e4d`.
