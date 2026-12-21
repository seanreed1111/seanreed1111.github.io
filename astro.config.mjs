// @ts-check
import { defineConfig } from 'astro/config';
import mdx from '@astrojs/mdx';
import sitemap from '@astrojs/sitemap';
import { satteri } from '@astrojs/markdown-satteri';
import { mermaidPlugin } from './src/plugins/mermaid-svg.mjs';

// Change `site` to the custom domain once it is set up in Settings > Pages.
export default defineConfig({
  site: 'https://seanreed1111.github.io',
  integrations: [mdx(), sitemap()],
  markdown: {
    // Sätteri is Astro's default Markdown processor; this only adds a plugin that turns
    // ```mermaid blocks into inline SVG at build time (src/plugins/mermaid-svg.mjs).
    processor: satteri({ mdastPlugins: [mermaidPlugin] }),
    shikiConfig: { themes: { light: 'github-light', dark: 'github-dark' } },
  },
});
