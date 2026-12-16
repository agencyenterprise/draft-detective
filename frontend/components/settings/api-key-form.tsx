'use client';

import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { setApiKeyApiUsersMeApiKeyPut } from '@/lib/generated-api';
import { USER_ME_QUERY_KEY } from '@/lib/hooks/use-user-me';
import { getErrorMessage } from '@/lib/api-error';
import { Loader2 } from 'lucide-react';

/** Lets the rest of the page see a save in flight (`useIsMutating`). */
export const SAVE_API_KEY_MUTATION_KEY = ['user', 'me', 'api-key', 'save'] as const;

interface ApiKeyFormProps {
  submitLabel?: string;
  /** Holds the form while something else on the page is busy with the key. */
  disabled?: boolean;
  /** Called as a save starts, before the request goes out. */
  onSubmit?: () => void;
}

/**
 * Saves the user's OpenAI API key, then refetches the user so `has_openai_api_key` updates.
 * A rejected key keeps the field filled for a retry and shows the server's reason.
 */
export function ApiKeyForm({ submitLabel = 'Save key', disabled = false, onSubmit }: ApiKeyFormProps) {
  const [apiKey, setApiKey] = useState('');
  const [error, setError] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const saveMutation = useMutation({
    mutationKey: SAVE_API_KEY_MUTATION_KEY,
    mutationFn: (openai_api_key: string) => setApiKeyApiUsersMeApiKeyPut({ body: { openai_api_key } }),
    // Awaiting the refetch keeps the save pending until `has_openai_api_key` updates: a page keyed on it
    // remounts this form then, and would drop anything typed in between.
    onSuccess: async () => {
      setApiKey('');
      setError(null);
      await queryClient.invalidateQueries({ queryKey: USER_ME_QUERY_KEY });
    },
    onError: (err: unknown) => setError(getErrorMessage(err, 'Failed to save API key. Please check that it is valid.')),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!apiKey.trim()) return;
    onSubmit?.();
    saveMutation.mutate(apiKey.trim());
  };

  const isBusy = disabled || saveMutation.isPending;

  return (
    <form onSubmit={handleSubmit} className="flex items-start gap-2">
      <div className="flex-1 space-y-1">
        <Label htmlFor="api-key-input" className="sr-only">
          OpenAI API Key
        </Label>
        <Input
          id="api-key-input"
          type="password"
          placeholder="sk-..."
          value={apiKey}
          onChange={(e) => {
            setApiKey(e.target.value);
            setError(null);
          }}
          disabled={isBusy}
        />
        {error && <p className="text-sm text-destructive">{error}</p>}
      </div>
      <Button type="submit" disabled={isBusy || !apiKey.trim()}>
        {saveMutation.isPending && <Loader2 className="h-4 w-4 animate-spin mr-1" />}
        {submitLabel}
      </Button>
    </form>
  );
}
