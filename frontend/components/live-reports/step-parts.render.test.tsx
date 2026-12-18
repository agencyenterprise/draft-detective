import { describe, expect, it } from 'vitest';
import { renderInto } from '@/lib/test-render';
import { ReferencesProvider } from '@/components/reasoning-map/reference-pill';
import { planCatalog } from '@/components/reasoning-map/references';
import { Doc } from './step-parts';

const MAP =
  '## Facts\n\n- **F1 (Results).** Vacancy rose to 20 percent. Supports C1.\n- **F100 (Results).** Rents fell 3 percent. Supports C1.';

async function render(markdown: string) {
  const refs = { items: planCatalog(MAP), briefSources: {}, addendumSources: {} };
  return renderInto(
    <ReferencesProvider value={refs}>
      <Doc markdown={markdown} onFileLink={() => {}} />
    </ReferencesProvider>,
  );
}

describe('Doc', () => {
  it("turns an id a model linked to its anchor into the item's reference pill", async () => {
    const { container, unmount } = await render('<a id="c1"></a>**C1.** Offices stay empty. Rests on [F1](#f1).');
    const pill = [...container.querySelectorAll('button')].find((b) => b.textContent === 'F1');
    expect(pill).toBeDefined();
    expect(container.querySelector('a[href="#f1"]')).toBeNull();
    await unmount();
  });

  it('makes pills of ids past two digits, plain or linked', async () => {
    const { container, unmount } = await render('Rests on F100 and on [F100](#f100).');
    const pills = [...container.querySelectorAll('button')].filter((b) => b.textContent === 'F100');
    expect(pills).toHaveLength(2);
    expect(container.querySelector('a[href="#f100"]')).toBeNull();
    await unmount();
  });
});
