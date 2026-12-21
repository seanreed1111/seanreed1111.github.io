// Renders ```mermaid code blocks to inline SVG at build time, as a Sätteri mdast plugin.
// Mermaid 13 renders without a browser, so pages ship the finished diagram and no diagram JavaScript.
// A diagram that fails to parse fails the build, so a broken one never reaches the site.
import { createHash } from 'node:crypto';
import { render } from 'mermaid';

export const mermaidPlugin = {
  name: 'mermaid-svg',
  async code(node) {
    if (node.lang !== 'mermaid') return;
    // The id is derived from the diagram's text, so it is stable between builds and unique on a page.
    const id = `mermaid-${createHash('sha256').update(node.value).digest('hex').slice(0, 10)}`;
    const { svg } = await render(id, node.value);
    return { raw: `<figure class="diagram">${svg}</figure>`, mdxExpressions: false };
  },
};
