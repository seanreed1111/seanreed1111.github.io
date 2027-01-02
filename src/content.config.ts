import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';
import { TAG_IDS, TOPIC_IDS } from './taxonomy';

// Posts: add a Markdown (or MDX) file to src/content/blog/ and push.
const blog = defineCollection({
  loader: glob({ base: './src/content/blog', pattern: '**/*.{md,mdx}' }),
  schema: z.object({
    title: z.string(),
    description: z.string(),
    pubDate: z.coerce.date(),
    updatedDate: z.coerce.date().optional(),
    // true hides the dates on the post and in post lists; pubDate still orders posts and feeds RSS.
    isDateHidden: z.boolean().default(false),
    // true keeps the post in the "Start here" box on the home and Blog pages, whatever its date.
    isPinned: z.boolean().default(false),
    // Both lists are in src/taxonomy.ts. The Blog page groups posts by topic; each tag has a page.
    topic: z.enum(TOPIC_IDS),
    tags: z.array(z.enum(TAG_IDS)).default([]),
    draft: z.boolean().default(false),
  }),
});

// Projects: one file per portfolio project in src/content/projects/.
const projects = defineCollection({
  loader: glob({ base: './src/content/projects', pattern: '**/*.{md,mdx}' }),
  schema: z.object({
    title: z.string(),
    summary: z.string(),
    stack: z.array(z.string()).default([]),
    repo: z.url().optional(),
    demo: z.url().optional(),
    image: z.string().optional(), // path under public/, e.g. /images/demo.gif
    featured: z.boolean().default(false),
    order: z.number().default(100),
    draft: z.boolean().default(false),
  }),
});

export const collections = { blog, projects };
