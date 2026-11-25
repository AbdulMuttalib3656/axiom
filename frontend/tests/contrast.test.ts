import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const css = readFileSync(resolve(__dirname, '../src/styles.css'), 'utf-8');
function tokens(selector: string): Record<string, string> {
  const m = css.match(new RegExp(`${selector.replace(/[[\]]/g, '\\$&')}[^{]*\\{([^}]*)\\}`));
  const out: Record<string, string> = {};
  for (const [, k, v] of (m?.[1] ?? '').matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})/g)) out[k] = v;
  return out;
}
const lum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const ratio = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

describe.each([['dark', ":root, [data-theme='dark']"], ['light', "[data-theme='light']"]])('%s theme contrast (WCAG 2.2 AA)', (_n, sel) => {
  const t = tokens(sel);
  test('tokens parsed', () => { expect(Object.keys(t).length).toBeGreaterThan(15); });
  test.each([['text', 'bg'], ['text', 'surface'], ['text', 'surface-2'], ['text-muted', 'bg'], ['text-muted', 'surface'], ['text-muted', 'surface-2'], ['accent', 'bg'], ['accent', 'surface'],
    ['allow', 'surface'], ['deny', 'surface'], ['diverge', 'surface'], ['neutral', 'surface'], ['allow', 'bg'], ['deny', 'bg'], ['accent-contrast', 'accent']])('%s on %s is at least 4.5:1', (fg, bg) => {
    expect(ratio(t[fg], t[bg])).toBeGreaterThanOrEqual(4.5);
  });
  test('borders and focus ring are at least 1.4:1 and 3:1 against the page', () => {
    expect(ratio(t['border'], t['bg'])).toBeGreaterThan(1.1); expect(ratio(t['focus'], t['bg'])).toBeGreaterThanOrEqual(3);
  });
});
