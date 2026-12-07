import { test, expect } from '@playwright/test';

test('required local video studio controls are live', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', err => errors.push(err.message));
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });

  await page.route('**/api/narration/voicestudio/voices', route => route.fulfill({
    json: [{ id: 'brazilian-voice', name: 'Brazilian Portuguese' }],
  }));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Ollama Video Studio' })).toBeVisible();

  const duration = page.getByTestId('duration-select');
  await expect(duration.locator('option')).toHaveCount(10);
  await expect(duration.locator('option').first()).toHaveText('1 minute');
  await expect(duration.locator('option').last()).toHaveText('10 minutes');

  const styles = page.getByTestId('narration-style-select');
  await expect(styles.locator('option')).toHaveCount(7);
  for (const label of ['Calm', 'Documentary', 'Warm', 'Inspirational', 'Emotional', 'Dramatic', 'Sermon']) {
    await expect(styles.locator('option', { hasText: label })).toHaveCount(1);
  }
  await styles.selectOption({ label: 'Dramatic' });
  await expect(styles).toHaveValue('Dramatic');
  await styles.selectOption({ label: 'Sermon' });
  await expect(styles).toHaveValue('Sermon');

  const engine = page.getByTestId('narration-engine-select');
  await expect(engine).toHaveValue('chatterbox');
  await engine.selectOption('voicestudio');
  await expect(page.getByLabel('VoiceStudio Voice')).toBeVisible();
  await expect(page.locator('#saved-voicestudio-voices option')).toHaveAttribute('label', 'Brazilian Portuguese');
  await expect(page.getByTestId('reference-voice')).toHaveCount(0);
  await engine.selectOption('kokoro');
  await page.getByLabel('Kokoro Voice').selectOption('am_adam');
  await expect(page.getByLabel('Kokoro Voice')).toHaveValue('am_adam');
  await engine.selectOption('chatterbox');

  const source = page.getByTestId('media-source-select');
  await source.selectOption('wikimedia');
  await expect(source).toHaveValue('wikimedia');

  await expect(page.getByTestId('subtitle-controls')).toBeVisible();
  await expect(page.getByTestId('generate-button')).toBeVisible();
  expect(errors, `Active browser errors: ${errors.join(' | ')}`).toEqual([]);
});

test('pasted script reaches the selected narration provider unchanged', async ({ page }) => {
  const script = 'Ainda há luz em você.\n\nO céu floresce em luz.';
  await page.route('**/api/tasks', route => route.fulfill({
    json: { task_id: 'test-task', state: 'complete', progress: 100, stage: 'Complete', elapsed_seconds: 1 },
  }));
  await page.goto('/');
  await page.getByRole('button', { name: 'Script', exact: true }).click();
  await page.getByTestId('script-input').fill(script);
  await page.getByTestId('duration-select').selectOption('6');
  await page.getByLabel('Video Aspect').selectOption('1:1');
  await page.getByTestId('narration-engine-select').selectOption('kokoro');
  await page.getByLabel('Kokoro Voice').selectOption('pf_dora');
  await page.getByLabel('Narration Speed').selectOption('0.9');
  await page.getByLabel('Narration Delivery').selectOption('reflective');
  await page.getByTestId('media-source-select').selectOption('comfyui');

  const pendingRequest = page.waitForRequest(request => request.method() === 'POST' && request.url().endsWith('/api/tasks'));
  await page.getByTestId('generate-button').click();
  expect((await pendingRequest).postDataJSON()).toMatchObject({
    mode: 'script',
    script,
    script_action: 'Preserve',
    duration_minutes: 6,
    aspect: '1:1',
    narration_provider: 'kokoro',
    narration_voice: 'pf_dora',
    narration_speed: 0.9,
    narration_delivery: 'reflective',
    media_source: 'comfyui',
    reference_voice_path: null,
  });
});
