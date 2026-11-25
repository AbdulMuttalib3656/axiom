import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { operations, api } from '../src/api/client';

const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
const SRC = resolve(__dirname, '../src');

test('UI source contains none of the banned marketing phrases', () => {
  const banned = ['unlock', 'supercharge', 'seamless', 'next-generation', 'cutting-edge', 'revolutioniz', 'transform your', 'intelligent insights', 'powerful insights', 'ai-powered', 'command center', 'leverage', 'game-chang', 'effortless', 'at your fingertips', 'security score', 'welcome back', '✨'];
  for (const f of walk(SRC).filter((x) => /\.(tsx?|css|html)$/.test(x))) {
    const t = readFileSync(f, 'utf-8').toLowerCase();
    for (const b of banned) expect(t.includes(b), `${f} contains "${b}"`).toBe(false);
  }
});

test('no mock data, placeholder numbers or hard-coded results in the UI source', () => {
  for (const f of walk(SRC).filter((x) => /\.tsx?$/.test(x) && !x.includes('/api/'))) {
    const t = readFileSync(f, 'utf-8');
    expect(/Math\.random\(|lorem ipsum|MOCK|mockData|fakeData/i.test(t), f).toBe(false);
  }
});

test('the generated client exposes exactly the operations in contracts/openapi.yaml', () => {
  const yaml = readFileSync(resolve(__dirname, '../../contracts/openapi.yaml'), 'utf-8');
  const ids = [...yaml.matchAll(/operationId: (\w+)/g)].map((m) => m[1]).sort();
  expect([...operations].sort()).toEqual(ids);
  expect(Object.keys(api).sort()).toEqual(ids);
  expect(ids.length).toBe(47);
});

test('every operation is used by at least one page or hook, or is declared API-only', () => {
  const all = walk(SRC).filter((x) => /\.tsx?$/.test(x) && !x.includes('/api/')).map((f) => readFileSync(f, 'utf-8')).join('\n');
  const viaLink = (o: string) => o === 'downloadReport' && all.includes('downloadUrl(');   // file download is a plain link to the endpoint
  const unused = operations.filter((o) => !all.includes(`api.${o}(`) && !viaLink(o));
  expect(unused).toEqual([]);
});

test('every visible nav label comes from the copy module', () => {
  const app = readFileSync(join(SRC, 'App.tsx'), 'utf-8');
  expect(app).toContain('copy.nav[');
});
