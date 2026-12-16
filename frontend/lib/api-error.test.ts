import { describe, expect, it } from 'vitest';
import { ApiError, getErrorMessage } from './api-error';

describe('getErrorMessage', () => {
  it("shows the server's reason an API error carries", () => {
    expect(getErrorMessage(new ApiError(422, 'Incorrect API key provided'), 'fallback')).toBe(
      'Incorrect API key provided',
    );
  });

  it('keeps the message our own code gave an error', () => {
    expect(getErrorMessage(new Error('Pick a file first'), 'fallback')).toBe('Pick a file first');
  });

  it.each([
    ['an API error with no reason, not "HTTP <status>"', new ApiError(502)],
    ['an API error with a blank reason', new ApiError(422, '')],
    ['a network failure, not "Failed to fetch"', new TypeError('Failed to fetch')],
    ["a cut-off stream, not the parser's text", new SyntaxError('Unexpected end of JSON input')],
    ['an aborted request', new DOMException('The operation was aborted.', 'AbortError')],
    ['a non-error value', 'boom'],
  ])('shows the fallback for %s', (_case, error) => {
    expect(getErrorMessage(error, 'fallback')).toBe('fallback');
  });
});
