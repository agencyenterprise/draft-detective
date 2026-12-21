import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { authorQuestions, researchItems, VERDICT_KINDS, verdictOf } from './live-report-state';
import { planCatalog } from '@/components/reasoning-map/references';

/**
 * The page parses what the skill's steps write, so it is checked against the
 * skill's own templates: a skill edit that changes a format fails here, not in
 * front of a user.
 */
function step(name: string): string {
  // Tests run from frontend/; the skill lives at the repo's root.
  return readFileSync(
    join(
      process.cwd(),
      '..',
      'skills',
      name === 'reasoning-map' ? 'reasoning-map' : 'live-reports',
      'steps',
      `${name}.md`,
    ),
    'utf8',
  );
}

/** The step's markdown template, between its ```markdown fence and the closing one. */
function template(name: string): string {
  const found = step(name).match(/```markdown\n([\s\S]*?)\n```/)?.[1];
  if (!found) throw new Error(`steps/${name}.md has no markdown template`);
  return found;
}

describe("the skill's templates", () => {
  it('give the research items the page lists', () => {
    expect(researchItems(template('research-plan'), []).map((item) => item.id)).toEqual(['R1', 'F1', 'D1', 'A1']);
  });

  it('give the map items the pills explain', () => {
    expect(Object.keys(planCatalog(template('reasoning-map')))).toEqual(['D1', 'F1', 'F2', 'C1', 'R1']);
  });

  it("give a note's verdict", () => {
    expect(verdictOf(template('research'))).toBe('<verdict>');
  });

  it('give the questions for the authors, on the intake and on the brief', () => {
    expect(authorQuestions(template('intake')).map((q) => q.about)).toEqual(['Audience']);
    expect(authorQuestions(template('research-brief')).map((q) => q.about)).toEqual(['C2']);
  });

  it('give as examples only verdicts the page knows how to show', () => {
    const section = step('research').match(/^## The verdict\n([\s\S]*?)^A fact is a finding/m)?.[1] ?? '';
    // One line per kind of item: "- **A fact:** Stands (…), Needs correction (…), …".
    const labels = [...section.matchAll(/^- \*\*[^*]+:\*\* (.+)$/gm)].flatMap(([, examples]) =>
      examples
        .replace(/\([^)]*\)/g, '')
        .split(',')
        .map((label) =>
          label
            .replace(/\.\s.*$|\.$/, '')
            .trim()
            .toLowerCase(),
        ),
    );
    expect(labels.length).toBeGreaterThan(15);
    expect(labels.filter((label) => !(label in VERDICT_KINDS))).toEqual([]);
  });
});
