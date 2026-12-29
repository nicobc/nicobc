/** Output of `run-experiments`, read at build time so pages never retype it. */
import type { ImageMetadata } from 'astro';

const ROOT = '../../../pipelines/orders/output/';
const texts = import.meta.glob<string>('../../../pipelines/orders/output/*/*.txt', {
  eager: true,
  query: '?raw',
  import: 'default',
});
const images = import.meta.glob<ImageMetadata>('../../../pipelines/orders/output/*/*.png', {
  eager: true,
  import: 'default',
});
const numbers = import.meta.glob<Numbers>('../../../pipelines/orders/output/*/numbers.json', {
  eager: true,
  import: 'default',
});

interface Numbers {
  customers: number;
  orders: number;
  partitions: number;
  cores: number;
  settings: Record<string, string>;
}

function find<T>(files: Record<string, T>, path: string): T {
  const file = files[ROOT + path];
  if (file === undefined) throw new Error(`No experiment output at ${path}`);
  return file;
}

export const readText = (path: string) => find(texts, path).trimEnd();
export const readImage = (path: string) => find(images, path);
export const readNumbers = (experiment: string) => find(numbers, `${experiment}/numbers.json`);

/** Split the output of `explain(True)` into its logical and physical plans. */
export function splitPlans(explain: string): { logical: string; physical: string } {
  const [logical, physical] = explain.split('\n\n== Physical Plan ==\n');
  if (physical === undefined) throw new Error('No physical plan in the explain output');
  return { logical, physical };
}
