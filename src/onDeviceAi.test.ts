import { afterEach, describe, expect, it, vi } from 'vitest';
import { classifyDismissalFeedback, getOnDeviceFeedbackAvailability } from './onDeviceAi';

const originalLanguageModel = Object.getOwnPropertyDescriptor(globalThis, 'LanguageModel');

const setLanguageModel = (factory?: object) => {
  Object.defineProperty(globalThis, 'LanguageModel', { configurable: true, value: factory });
};

afterEach(() => {
  if (originalLanguageModel) Object.defineProperty(globalThis, 'LanguageModel', originalLanguageModel);
  else Reflect.deleteProperty(globalThis, 'LanguageModel');
  vi.restoreAllMocks();
});

describe('dismissal feedback on-device AI', () => {
  it('reports unavailable when Chrome Prompt API is absent', async () => {
    setLanguageModel();
    await expect(getOnDeviceFeedbackAvailability()).resolves.toBe('unavailable');
  });

  it('uses Chrome on-device AI with structured output and destroys the session', async () => {
    const destroy = vi.fn();
    const prompt = vi.fn().mockResolvedValue('{"category":"false_positive"}');
    const create = vi.fn().mockResolvedValue({ prompt, destroy });
    setLanguageModel({
      availability: vi.fn().mockResolvedValue('available'),
      create,
    });

    const result = await classifyDismissalFeedback(
      'This finding is not applicable',
      'Potential shared capability',
      'overlap',
      vi.fn(),
    );

    expect(result).toEqual({ category: 'false_positive', source: 'chrome-on-device' });
    expect(prompt).toHaveBeenCalledWith(
      expect.arrayContaining([expect.objectContaining({ role: 'user' })]),
      expect.objectContaining({ responseConstraint: expect.any(Object) }),
    );
    expect(destroy).toHaveBeenCalledOnce();
  });

  it('falls back to the backend when the browser model is unavailable', async () => {
    setLanguageModel();
    const backendFallback = vi.fn().mockResolvedValue({ category: 'evidence_quality' });

    const result = await classifyDismissalFeedback(
      'PDF extraction returned empty text',
      'Security review needed',
      'security_governance',
      backendFallback,
    );

    expect(result).toEqual({ category: 'evidence_quality', source: 'driftwatch-backend' });
    expect(backendFallback).toHaveBeenCalledWith({
      reason: 'PDF extraction returned empty text',
      finding_title: 'Security review needed',
      finding_type: 'security_governance',
    });
  });

  it('reports download progress and then uses the on-device result', async () => {
    const onDownloadProgress = vi.fn();
    setLanguageModel({
      availability: vi.fn().mockResolvedValue('downloadable'),
      create: vi.fn().mockImplementation(async (options) => {
        options.monitor({
          addEventListener: (_type: string, listener: (event: { loaded: number }) => void) => listener({ loaded: 0.42 }),
        });
        return { prompt: vi.fn().mockResolvedValue('{"category":"duplicate"}'), destroy: vi.fn() };
      }),
    });

    const result = await classifyDismissalFeedback('Already covered', 'Shared capability', 'overlap', vi.fn(), { onDownloadProgress });

    expect(result.category).toBe('duplicate');
    expect(onDownloadProgress).toHaveBeenCalledWith(42);
  });
});
