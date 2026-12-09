/**
 * What the /live-reports page derives from a run: which step it is on, and what
 * the buttons need from the files the agent wrote. The agent writes the
 * `live-reports` skill's files under `/live-report/`; the backend serves them by
 * their path in that folder (`GET /api/live-reports/{id}/files`), research
 * notes as `research/<id>.md`.
 *
 * The conversation behind the page is driven by the buttons: each sends one of
 * the messages below.
 */

export type Step = 'upload' | 'intake' | 'map' | 'plan' | 'research' | 'brief' | 'outputs';
export const STEPS: Step[] = ['upload', 'intake', 'map', 'plan', 'research', 'brief', 'outputs'];

export interface RunFile {
  name: string;
  content: string;
  /** When the agent last wrote it (ISO 8601, all in UTC, so they sort as text). */
  modified_at?: string | null;
}

export const FILE_OF: Partial<Record<Step, string>> = {
  intake: 'intake.md',
  map: 'reasoning-map.md',
  plan: 'research-plan.md',
  brief: 'research-brief.md',
};
export const OUTPUT_FILES = { addendum: 'addendum.md', changePlan: 'change-plan.md' } as const;

/** Where the brief's approval names the outputs wanted ("…\nI want the addendum."). */
export const WANTS = '\nI want ';

/** How a request to write the outputs a stopped turn left out ends. */
export const FINISH_OUTPUTS = ' as well, from the approved brief.';

/** The start of the message that approves the intake, whatever answers follow. */
export const INTAKE_APPROVED = 'The intake is right. Approved';

/** The messages the buttons send. Fixed, so the page can tell from history what was approved. */
export const MESSAGES = {
  start: 'Please bring this report up to date.',
  /** The intake approved with no answers; `intakeMessage` adds them. */
  approveIntake: `${INTAKE_APPROVED}.`,
  approveMap: 'The reasoning map is approved. Write the research plan.',
  approvePlan: 'The plan is approved. Yes, I consent to running web search on this document. Start the research.',
  approveOutputs: 'Approved.',
  /** After a stop during research: the items with no note, and again those the plan changed since, then the brief. */
  resumeResearch:
    'Continue the research: research the items that have no notes yet, and again any item the plan changed since its note was written, then write the brief.',
  /** A plan changed after research started: carry on with the changed scope. */
  approveRevisedPlan:
    'The revised plan is approved. Research the items that have no notes yet and again any item the change rewrote, then write the brief.',
  /** After a stop before the intake: start again on the report already attached. */
  retryIntake: 'Please read the attached report again and write the intake.',
};

/** What approving the plan agrees to, shown beside the button: the skill's own consent question. */
export const SEARCH_DISCLOSURE =
  "Starting the research sends parts of your document, and possibly the whole document, to a web search provider as search queries. Don't proceed if the document contains confidential information you aren't comfortable sharing with an external search engine.";

export interface Outputs {
  addendum: boolean;
  changePlan: boolean;
}

/** The start of the message that approves the brief, whatever answers and outputs follow. */
export const BRIEF_APPROVED = 'The brief is approved';

export function fileContent(files: RunFile[], name: string | undefined): string | undefined {
  return name ? files.find((f) => f.name === name)?.content : undefined;
}

/** One message of the conversation behind the buttons. */
export interface Exchange {
  from: 'you' | 'agent';
  text: string;
}

export interface FileLink {
  step: Step;
  file: string;
}

const STEP_OF_FILE: Record<string, Step> = {
  ...Object.fromEntries(Object.entries(FILE_OF).map(([step, file]) => [file, step as Step])),
  ...Object.fromEntries(Object.values(OUTPUT_FILES).map((file) => [file, 'outputs' as Step])),
};

/**
 * The step a link opens, when it points at one of the run's files. The agent
 * links them as `sandbox:/live-report/addendum.md`, `file:///live-report/…`,
 * `/live-report/…` or by bare name; research notes live under `research/`.
 */
export function fileLinkOf(href: string | null | undefined): FileLink | null {
  if (!href) return null;
  const path = href.replace(/^(?:sandbox:|file:\/\/)/, '').replace(/[?#].*$/, '');
  const file = path.replace(/^\/?live-report\//, '').replace(/^\//, '');
  if (/^research\/[^/]+\.md$/.test(file)) return { step: 'research', file };
  const step = STEP_OF_FILE[file];
  return step ? { step, file } : null;
}

/** The id a file's place on the page carries, so a link to the file can scroll to it. */
export function fileAnchor(file: string): string {
  return `live-report-${file.replace(/[^a-z0-9]+/gi, '-')}`;
}

export interface ResearchItem {
  id: string;
  text: string;
  /** The note's verdict, once the note exists. */
  verdict?: string;
  /** The researcher's full note, once written. */
  note?: string;
}

/**
 * The items the plan sends to research (recommendations, facts, data and argument
 * checks; claims aren't searched), each with its note's verdict once written. The
 * plan names an item of the reasoning map by its id and says what to look for, so
 * an item's text is the map's when the map has it; plans written before the map
 * restate the item themselves.
 */
export function researchItems(planText: string | undefined, files: RunFile[], map?: string): ResearchItem[] {
  if (!planText) return [];
  const plan = plainIds(planText);
  const mapped = mapItemTexts(map);
  // Only the sections that are researched: "Not included" lists candidates with ids too.
  const researched = plan
    .split(/^(?=## )/m)
    .filter((section) => RESEARCHED_SECTIONS.some((heading) => section.startsWith(`## ${heading}`)))
    .join('\n');
  const items: ResearchItem[] = [];
  for (const match of researched.matchAll(/^- \*\*([RFDA]\d+)\b([^*]*)\*\*\s*(.*)$/gm)) {
    const [, id, label, rest] = match;
    const note = fileContent(files, `research/${id}.md`);
    // An argument check names its target in the label: "A1 (on C2's premise that …)".
    const target = id.startsWith('A') ? label.match(/\((on .*)\)\s*\.?\s*$/)?.[1] : undefined;
    const text = mapped[id] ?? rest.replace(ITEM_LINKS, '').trim();
    items.push({
      id,
      text: target ? `${target.charAt(0).toUpperCase()}${target.slice(1)}. ${text}`.trim() : text,
      verdict: note ? verdictOf(note) : undefined,
      note,
    });
  }
  return items;
}

/**
 * The skill writes ids as plain text, but a model sometimes wraps them in HTML
 * anchors and Markdown links (`<a id="f1"></a>**F1.**`, `[F1](#f1)`): unwrap them,
 * so the page still finds the items.
 */
export function plainIds(markdown: string): string {
  return markdown.replace(/<a id="[^"]*"><\/a>\s*/g, '').replace(/\[([RCFDA]\d{1,2})\]\(#[^)]*\)/g, '$1');
}

/** Each item of the reasoning map by id: its own text, without its links. */
function mapItemTexts(map: string | undefined): Record<string, string> {
  const texts: Record<string, string> = {};
  for (const [, id, rest] of plainIds(map ?? '').matchAll(/^- \*\*([RCFD]\d+)\b[^*]*\*\*\s*(.*)$/gm)) {
    texts[id] = rest.replace(ITEM_LINKS, '').trim();
  }
  return texts;
}

/** The plan's sections whose items are researched, as the skill's template names them. */
const RESEARCHED_SECTIONS = [
  'Recommendations',
  'Facts to check',
  'Data',
  'Argument checks',
  // Plans written before argument checks replaced angles.
  'Angles beyond the report',
];

/** Where an item's own text ends and its links begin: after a sentence, what it rests on, why, where it's from. */
const ITEM_LINKS = /(?<=[."”)])\s+(?:Rests on|Because:|Derived:|Cited:|Supports|From:)[\s\S]*$/;

/** What a research verdict means for the report, which sets its badge's colour. */
export type VerdictKind = 'holds' | 'update' | 'caution' | 'broken' | 'nothing';

/**
 * The verdicts the skill's research step gives as examples (`steps/research.md`), by
 * what they mean. Researchers may coin their own word when none fits; those show
 * as neutral. The older words stay for reports researched before the examples changed.
 */
export const VERDICT_KINDS: Record<string, VerdictKind> = {
  stands: 'holds',
  'premise holds': 'holds',
  'newer edition': 'update',
  'newer release': 'update',
  adopted: 'update',
  'partly adopted': 'update',
  'new facts': 'update',
  'needs correction': 'caution',
  contradicted: 'caution',
  'alternative arguments': 'caution',
  'audience changed': 'caution',
  'contrary recommendations': 'caution',
  discontinued: 'caution',
  'not adopted': 'caution',
  'not independently verified': 'nothing',
  'nothing new found': 'nothing',
  'no newer release': 'nothing',
  // Earlier examples.
  'still holds': 'holds',
  'agreeing views only': 'holds',
  strengthened: 'update',
  'significant developments': 'update',
  'minor developments': 'update',
  weakened: 'caution',
  superseded: 'caution',
  contested: 'caution',
  'contrary views found': 'caution',
  'discontinued or replaced': 'caution',
  overturned: 'broken',
};

/** A verdict's kind; one the skill doesn't list (a model's own wording) is neutral. */
export function verdictKind(label: string): VerdictKind {
  return (
    VERDICT_KINDS[
      label
        .toLowerCase()
        .replace(/[.:]+$/, '')
        .trim()
    ] ?? 'nothing'
  );
}

/** A note's verdict, short: the label before any explanation. */
export function verdictOf(note: string): string {
  const raw = note.match(/\*\*Verdict:\*\*\s*([^\n]+)/)?.[1] ?? 'Done';
  const label = raw.split(/[.;(]/)[0].trim();
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export interface AuthorQuestion {
  /** The ids the question is about, as the brief writes them: "C3", "C6–C8 (A1)". */
  about: string;
  text: string;
}

/** A step's "Questions for the authors" (the intake's or the brief's), one per numbered item. */
export function authorQuestions(markdown: string | undefined): AuthorQuestion[] {
  const section = markdown?.match(/^## Questions for the authors\s*\n([\s\S]*?)(?=^## |(?![\s\S]))/m)?.[1];
  if (!section) return [];
  return [...section.matchAll(/^\d+\.\s+(?:\*\*([^*]+?)\.?\*\*\s*)?(.+)$/gm)].map(([, about, text]) => ({
    about: (about ?? '').trim(),
    text: text.trim(),
  }));
}

/** Which question an answer belongs to: its wording, not its place in the list. */
export function questionKey(question: AuthorQuestion): string {
  return `${question.about}|${question.text}`;
}

/**
 * The person's answers, each under its question's number and wording (two
 * questions can be about the same item); empty when nothing was answered.
 */
function answeredQuestions(answers: string[], questions: AuthorQuestion[]): string {
  const answered = questions
    .map((q, i) => ({ q, n: i + 1, answer: (answers[i] ?? '').trim() }))
    .filter(({ answer }) => answer);
  if (!answered.length) return '';
  const lines = answered.map(
    ({ q, n, answer }) => `${n}. ${q.about ? `${q.about}: ` : ''}${q.text}\n   Answer: ${answer}`,
  );
  return `My answers to the questions for the authors:\n${lines.join('\n')}`;
}

/** The message that approves the intake, with the person's answers to its questions, if any. */
export function intakeMessage(answers: string[], questions: AuthorQuestion[]): string {
  const answered = answeredQuestions(answers, questions);
  return answered
    ? `${MESSAGES.approveIntake} ${answered}\nKeep your reading for any other question.`
    : MESSAGES.approveIntake;
}

/** The message that approves the brief, with the person's answers and chosen outputs. */
export function outputsMessage(outputs: Outputs, answers: string[], questions: AuthorQuestion[]): string {
  const picked = [outputs.addendum && 'the addendum', outputs.changePlan && 'the change plan'].filter(Boolean);
  const answered = answeredQuestions(answers, questions);
  const answerText = answered
    ? `${answered}\nLeave any other question open.`
    : 'Leave the questions for the authors open.';
  return `${BRIEF_APPROVED}. ${answerText}${WANTS}${picked.join(' and ')}.`;
}

export const OUTPUT_NAMES: Record<keyof Outputs, string> = { addendum: 'the addendum', changePlan: 'the change plan' };

/** The names of some outputs, for a sentence: "the addendum and the change plan". */
export function outputNames(keys: (keyof Outputs)[]): string {
  return keys.map((key) => OUTPUT_NAMES[key]).join(' and ');
}

/** Asks for the outputs a stopped turn left unwritten. */
export function finishOutputsMessage(missing: (keyof Outputs)[]): string {
  return `Write ${outputNames(missing)}${FINISH_OUTPUTS}`;
}
