// Renders ```mermaid code blocks to inline SVG at build time, as a Sätteri mdast plugin.
// Mermaid 13 renders without a browser, so pages ship the finished diagram and no diagram JavaScript.
// A diagram that fails to parse fails the build, so a broken one never reaches the site.
import { createHash } from 'node:crypto';
import { render } from 'mermaid';

// Draw at natural size instead of shrinking to the column, which made wide diagrams' labels unreadable.
// Mermaid sets this per diagram type: add a line here when a post uses a new one.
const config = {
  flowchart: { useMaxWidth: false },
  sequence: { useMaxWidth: false },
};

export const mermaidPlugin = {
  name: 'mermaid-svg',
  async code(node) {
    if (node.lang !== 'mermaid') return;
    // The id is derived from the diagram's text, so it is stable between builds and unique on a page.
    const id = `mermaid-${createHash('sha256').update(node.value).digest('hex').slice(0, 10)}`;
    const { svg } = await render(id, node.value, { config });
    // Focusable, so that the arrow keys can scroll a wide diagram, as Astro does for code blocks.
    // The name is the diagram's accTitle, if it has one.
    const titleId = `${id}-title`;
    const name = svg.includes(`id="${titleId}"`) ? ` aria-labelledby="${titleId}"` : '';
    // The stylesheet widens the panel of a diagram that needs more room than the text column.
    const [, width] = svg.match(/viewBox="\S+ \S+ (\S+) \S+"/);
    return {
      raw: `<figure class="diagram" tabindex="0"${name} style="--diagram-width:${width}px">${svg}</figure>`,
      mdxExpressions: false,
    };
  },
};
