import {test, expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';

test('production CSP permits private image previews and blocks remote images and inline scripts', async ({page}) => {
  const config = await readFile(fileURLToPath(new URL('../nginx.conf', import.meta.url)), 'utf8');
  const policy = config.match(/add_header Content-Security-Policy "([^"]+)" always;/)![1];
  await page.route('http://workbalance-policy.test/', route => route.fulfill({
    contentType: 'text/html', headers: {'Content-Security-Policy': policy},
    body: '<!doctype html><html lang="tr"><title>Kanıt önizlemesi</title><script>window.inlineExecuted = true</script></html>',
  }));
  await page.goto('http://workbalance-policy.test/');
  const result = await page.evaluate(async () => {
    const canvas = document.createElement('canvas'); canvas.width = canvas.height = 3;
    const blob = await new Promise<Blob>(resolve => canvas.toBlob(value => resolve(value!)));
    const url = URL.createObjectURL(blob);
    const load = (src: string) => new Promise<boolean>(resolve => {
      const img = new Image(); img.onload = () => resolve(true); img.onerror = () => resolve(false); img.src = src;
    });
    try {
      return {preview: await load(url), remote: await load('https://unapproved.workbalance.invalid/evidence.png'),
        inline: (window as Window & {inlineExecuted?: boolean}).inlineExecuted === true};
    } finally {URL.revokeObjectURL(url);}
  });
  expect(result).toEqual({preview: true, remote: false, inline: false});
});
