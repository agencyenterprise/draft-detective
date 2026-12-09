import { describe, expect, it } from 'vitest';
import {
  authorQuestions,
  fileLinkOf,
  INTAKE_APPROVED,
  intakeMessage,
  MESSAGES,
  verdictKind,
  outputsMessage,
  researchItems,
  verdictOf,
  type RunFile,
} from './live-report-state';
import { mapChecks } from './reasoning-map';

const file = (name: string, content = '') => ({ name, content });

const PLAN = `## Audience

The city's planning department, which wants an occupied downtown (read from the text).

## Recommendations

- **R1 (Summary).** Fund office conversions. Rests on C1. Because: the city wants downtown occupied (inferred).

## Claims

- **C1 (Summary).** Vacancy will stay high. Rests on F1. Because: demand follows remote work (stated, p. 4). Supports R1.

## Facts to check

- **F1 (Section 1).** Vacancy was 17 percent in 2024 Q4. Derived: average over D1. Supports C1.
- **F2 (Section 2).** About 30 percent of workdays were remote in 2024. Cited: the 2024 time-use survey. Supports C1.

## Data

- **D1.** Quarterly vacancy series. Supports F1.

## Argument checks

- **A1 (on C1's premise that demand follows remote work).** Studies of office demand since 2024.`;

describe('researchItems', () => {
  it('lists recommendations, facts, data and argument checks but not claims, with verdicts once their notes exist', () => {
    const files: RunFile[] = [file('research/F1.md', '# F1\n\n- **Verdict:** Newer edition\n')];
    expect(researchItems(PLAN, files)).toEqual([
      { id: 'R1', text: 'Fund office conversions.', verdict: undefined },
      { id: 'F1', text: 'Vacancy was 17 percent in 2024 Q4.', verdict: 'Newer edition', note: files[0].content },
      { id: 'F2', text: 'About 30 percent of workdays were remote in 2024.', verdict: undefined },
      { id: 'D1', text: 'Quarterly vacancy series.', verdict: undefined },
      {
        id: 'A1',
        text: "On C1's premise that demand follows remote work. Studies of office demand since 2024.",
        verdict: undefined,
      },
    ]);
  });

  it("takes an item's text from the reasoning map when the plan only says what to look for", () => {
    const map = `## Facts

- **F1 (Section 2).** Vacancy was 17 percent in 2024 Q4. Derived: average over D1. Supports C1.`;
    const plan = `## Facts to check

- **F1.** Look for: the 2025 Q4 release of the vacancy series. Where: the statistics office.`;
    expect(researchItems(plan, [], map)).toEqual([
      { id: 'F1', text: 'Vacancy was 17 percent in 2024 Q4.', verdict: undefined },
    ]);
  });

  it('finds items whose ids a model wrapped in anchors and links', () => {
    const map =
      '## Facts\n\n- <a id="f1"></a>**F1 (Section 2).** Vacancy was 17 percent. Derived: average over [D1](#d1).';
    const plan = '## Facts to check\n\n- <a id="f1"></a>**F1.** Look for: the 2025 release.';
    expect(researchItems(plan, [], map)).toEqual([{ id: 'F1', text: 'Vacancy was 17 percent.', verdict: undefined }]);
  });

  it('still lists the angles of a plan written before argument checks replaced them', () => {
    const plan = `## Facts to check

- **F1 (Section 1).** "Vacancy is 17 percent." From: inference over D1.

## Angles beyond the report

- **A1.** New conversion incentives.`;
    const files: RunFile[] = [file('research/A1.md', '# A1\n\n- **Verdict:** Significant developments\n')];
    expect(researchItems(plan, files)).toEqual([
      { id: 'F1', text: '"Vacancy is 17 percent."', verdict: undefined },
      { id: 'A1', text: 'New conversion incentives.', verdict: 'Significant developments', note: files[0].content },
    ]);
  });

  it("keeps an argument check's premise whole when it has parentheses of its own", () => {
    const plan =
      "## Argument checks\n\n- **A1 (on C2's premise that survey answers (self-reported) reflect behaviour).** Look for validation studies.";
    expect(researchItems(plan, [])[0].text).toBe(
      "On C2's premise that survey answers (self-reported) reflect behaviour. Look for validation studies.",
    );
  });

  it('keeps a word like "Supports" that is part of the item itself', () => {
    const plan = '## Recommendations\n\n- **R1 (S).** Supports for renters should grow. Rests on C1.';
    expect(researchItems(plan, []).map((item) => item.text)).toEqual(['Supports for renters should grow.']);
  });

  it('leaves out the candidates the plan did not include', () => {
    const plan = `${PLAN}\n\n## Not included\n\n- **F16 (S4).** A fact left out.`;
    expect(researchItems(plan, []).map((item) => item.id)).toEqual(['R1', 'F1', 'F2', 'D1', 'A1']);
  });

  it('is empty before there is a plan', () => {
    expect(researchItems(undefined, [])).toEqual([]);
  });
});

describe('fileLinkOf', () => {
  it('finds the step for each way the agent links its files', () => {
    expect(fileLinkOf('sandbox:/live-report/addendum.md')).toEqual({ step: 'outputs', file: 'addendum.md' });
    expect(fileLinkOf('/live-report/research-plan.md')).toEqual({ step: 'plan', file: 'research-plan.md' });
    expect(fileLinkOf('reasoning-map.md')).toEqual({ step: 'map', file: 'reasoning-map.md' });
    expect(fileLinkOf('file:///live-report/reasoning-map.md')).toEqual({ step: 'map', file: 'reasoning-map.md' });
    expect(fileLinkOf('intake.md')).toEqual({ step: 'intake', file: 'intake.md' });
    expect(fileLinkOf('sandbox:/live-report/research/F1.md')).toEqual({ step: 'research', file: 'research/F1.md' });
    expect(fileLinkOf('/live-report/map-checks/decisions.md')).toEqual({
      step: 'map',
      file: 'map-checks/decisions.md',
    });
    expect(fileLinkOf('map-checks/C3.md')).toEqual({ step: 'map', file: 'map-checks/C3.md' });
  });

  it('leaves other links alone', () => {
    expect(fileLinkOf('https://example.org/report.md')).toBeNull();
    expect(fileLinkOf('/live-report/notes.md')).toBeNull();
    expect(fileLinkOf(undefined)).toBeNull();
  });
});

describe('verdictOf', () => {
  it('keeps the label and drops the explanation', () => {
    expect(verdictOf('- **Verdict:** newer release. Many models came out.')).toBe('Newer release');
    expect(verdictOf('- **Verdict:** Contrary views found (on C3); agreeing on C4')).toBe('Contrary views found');
  });
});

const BRIEF = `## Claims that stand

C7.

## Questions for the authors

1. **C3 (F3).** Should the claim stay historical?
2. **C6–C8 (A1).** Should the framework cover agentic tasks?

## Nothing new found

- **D1.** No newer release.`;

describe('authorQuestions', () => {
  it('reads the numbered questions and what each is about', () => {
    expect(authorQuestions(BRIEF)).toEqual([
      { about: 'C3 (F3)', text: 'Should the claim stay historical?' },
      { about: 'C6–C8 (A1)', text: 'Should the framework cover agentic tasks?' },
    ]);
  });

  it('is empty when the brief has none', () => {
    expect(authorQuestions('## What changed\n\nNothing.')).toEqual([]);
  });
});

describe('intakeMessage', () => {
  const questions = authorQuestions(
    '## Questions for the authors\n\n1. **Audience.** Is the planning department the audience?\n2. **Audience.** What can it fund?',
  );

  it('is the plain approval when nothing was answered', () => {
    expect(intakeMessage(['', ' '], questions)).toBe(MESSAGES.approveIntake);
  });

  it('passes on the answers given, still reading as an approval of the intake', () => {
    const message = intakeMessage(['', 'Only planning grants.'], questions);
    expect(message.startsWith(INTAKE_APPROVED)).toBe(true);
    expect(message).toContain('2. Audience: What can it fund?\n   Answer: Only planning grants.');
    expect(message).not.toContain('1. Audience');
  });
});

describe('outputsMessage', () => {
  const questions = authorQuestions(BRIEF);

  it('names the chosen outputs and leaves unanswered questions open', () => {
    const message = outputsMessage({ addendum: true, changePlan: false }, [], questions);
    expect(message).toContain('Leave the questions for the authors open.');
    expect(message).toContain('I want the addendum.');
  });

  it('passes on the answers given, by what they are about', () => {
    const message = outputsMessage({ addendum: true, changePlan: true }, ['', 'Yes, cover them.'], questions);
    expect(message).toContain('2. C6–C8 (A1): Should the framework cover agentic tasks?\n   Answer: Yes, cover them.');
    expect(message).toContain('I want the addendum and the change plan.');
  });
});

describe('verdictKind', () => {
  it('tells apart verdicts that share words', () => {
    expect(verdictKind('Newer release')).toBe('update');
    expect(verdictKind('No newer release')).toBe('nothing');
    expect(verdictKind('Discontinued or replaced')).toBe('caution');
    expect(verdictKind('Still holds')).toBe('holds');
  });

  it("is neutral for a verdict the skill doesn't list", () => {
    expect(verdictKind('Done')).toBe('nothing');
  });
});

describe('mapChecks', () => {
  it('gives the decisions and each check, recommendations first and the whole map last', () => {
    const files = [
      file('reasoning-map.md', '# Reasoning map'),
      file('map-checks/map.md', 'Map: no findings'),
      file('map-checks/C10.md', 'C10: no findings'),
      file('map-checks/decisions.md', '# Decisions'),
      file('map-checks/C2.md', 'C2: 1 findings'),
      file('map-checks/R1.md', 'R1: no findings'),
    ];
    const { decisions, findings } = mapChecks(files);
    expect(decisions).toBe('# Decisions');
    expect(findings.map((f) => f.name)).toEqual([
      'map-checks/R1.md',
      'map-checks/C2.md',
      'map-checks/C10.md',
      'map-checks/map.md',
    ]);
  });

  it("leaves out an earlier pass's checks, written before the intake changed", () => {
    const at = (name: string, modified_at: string) => ({ name, content: name, modified_at });
    const files = [
      at('map-checks/decisions.md', '2026-12-09T10:00:00Z'),
      at('map-checks/C1.md', '2026-12-09T09:50:00Z'),
      at('map-checks/C2.md', '2026-12-09T11:10:00Z'),
    ];
    expect(mapChecks(files, '2026-12-09T11:00:00Z')).toEqual({ decisions: null, findings: [files[2]] });
  });

  it('is empty before the checks have run', () => {
    expect(mapChecks([file('reasoning-map.md', '# Reasoning map')])).toEqual({ decisions: null, findings: [] });
  });
});
