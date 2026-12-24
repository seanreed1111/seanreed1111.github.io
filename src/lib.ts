import { getCollection } from 'astro:content';
import { TAG_IDS } from './taxonomy';

// Drafts show in `npm run dev` but never in the built site.
const visible = ({ data }: { data: { draft: boolean } }) => import.meta.env.DEV || !data.draft;

export async function getPosts() {
  const posts = await getCollection('blog', visible);
  return posts.sort((a, b) => b.data.pubDate.valueOf() - a.data.pubDate.valueOf());
}

// Only tags that have posts, most used first.
export async function getPostsByTag() {
  const posts = await getPosts();
  return TAG_IDS.map((tag) => ({ tag, posts: posts.filter((post) => post.data.tags.includes(tag)) }))
    .filter(({ posts }) => posts.length > 0)
    .sort((a, b) => b.posts.length - a.posts.length);
}

export async function getProjects() {
  const projects = await getCollection('projects', visible);
  return projects.sort((a, b) => a.data.order - b.data.order);
}
