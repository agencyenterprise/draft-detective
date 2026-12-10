import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { MessageCircleQuestion } from 'lucide-react';

/**
 * Where the pane's feedback goes. A deployment that wants its own address changes
 * only this line, so the rest of the pane merges cleanly.
 */
export const FEEDBACK_EMAIL = 'carlos@ae.studio';

const MAILTO = `mailto:${FEEDBACK_EMAIL}?subject=${encodeURIComponent('Draft Detective Word add-in feedback')}`;

/** A small icon in the pane's header that opens an email to the team. */
export function FeedbackLink() {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <a
          href={MAILTO}
          target="_blank"
          rel="noreferrer"
          aria-label="Send feedback or ask for help"
          className="inline-flex size-6 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground"
        >
          <MessageCircleQuestion className="size-4" aria-hidden />
        </a>
      </TooltipTrigger>
      <TooltipContent side="bottom" align="end" className="max-w-56">
        Feedback or questions? Email {FEEDBACK_EMAIL}
      </TooltipContent>
    </Tooltip>
  );
}
