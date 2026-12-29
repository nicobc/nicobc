import mdx from '@astrojs/mdx';
import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://nicolascontreras.dev',
  integrations: [mdx()],
  // Walkthroughs read the experiment output from ../pipelines.
  vite: { server: { fs: { allow: ['..'] } } },
});
