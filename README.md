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
   tags: [agents, testing]
   # draft: true   # shows in `npm run dev`, hidden from the live site
   ---

   Write here.
   ```

2. Open a PR (or push to `main`). The site rebuilds and deploys when it lands on `main`.

The file name becomes the URL: `/blog/my-post/`.

Every post needs one `topic`, which is its heading on the Blog page. `tags` are optional, and each one links to a page of its posts. Both have to be in the lists in `src/taxonomy.ts`, or the build fails; to add one, add its name and a one-line description there.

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
