/**
 * tracelab_document get_content returns a document's stored text once.
 *
 * Until 3.0.0 the action joined the document's passages. Passages overlap, so text
 * repeated wherever two of them met, and text that no passage held was missing. The
 * action now reads the stored text through GET /documents/{id}/content, in windows
 * counted in characters, and says where the next window starts.
 */
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

const ID = '00000000-0000-4000-8000-000000000001';
const mockFetch = vi.fn();
const requests: string[] = [];
const saved = { ...process.env };

type ToolResult = { content: { text: string }[] };
type ContentAnswer = {
  document_id: string;
  url: string;
  content: string;
  note?: string;
  pagination: { offset: number; limit: number; total_characters: number; next_offset: number | null; has_more: boolean };
  metadata?: { name: string; file_type?: string; word_count?: number; chunk_count?: number };
  continuation?: { message: string; next_offset: number };
};

beforeAll(() => {
  vi.stubGlobal('fetch', mockFetch);
  delete process.env.TRACELAB_TOKEN;
  process.env.TRACELAB_API_KEY = 'tl_document-content-test';
  process.env.TRACELAB_API_URL = 'http://localhost:8000';
});
afterAll(() => {
  vi.unstubAllGlobals();
  process.env = saved;
});
beforeEach(() => {
  mockFetch.mockReset();
  requests.length = 0;
});

const okJson = (body: unknown) =>
  new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } });

/**
 * A stand-in for the API. `windows: true` answers as the API does from this release on:
 * it cuts the text by character (as Python counts them) and says where the next window
 * starts. `windows: false` answers as an older deployment does: the whole text, whatever
 * was asked.
 */
function api(text: string | null, { windows = true }: { windows?: boolean } = {}) {
  const characters = Array.from(text ?? '');
  mockFetch.mockImplementation(async (input: string) => {
    const url = new URL(input);
    requests.push(url.pathname + url.search);
    if (url.pathname === `/api/v1/documents/${ID}/content`) {
      const whole = { id: ID, name: 'notes.md', mime_type: 'text/markdown', content: text, links: [] };
      if (!windows) return okJson(whole);
      const offset = Number(url.searchParams.get('offset') ?? 0);
      const limit = url.searchParams.has('limit') ? Number(url.searchParams.get('limit')) : characters.length;
      const end = Math.min(characters.length, offset + limit);
      return okJson({
        ...whole,
        content: text === null ? null : characters.slice(offset, end).join(''),
        total_characters: characters.length,
        offset,
        next_offset: end < characters.length ? end : null,
      });
    }
    if (url.pathname === `/api/v1/documents/${ID}`) {
      return okJson({ id: ID, name: 'notes.md', file_type: 'markdown', word_count: 1200, chunk_count: 3 });
    }
    throw new Error(`unexpected request ${input}`);
  });
}

async function getContent(args: Record<string, unknown> = {}): Promise<ContentAnswer> {
  const { handleTracelabDocument } = (await import('./index.js')) as unknown as {
    handleTracelabDocument: (args: unknown) => Promise<ToolResult>;
  };
  const result = await handleTracelabDocument({ action: 'get_content', document_id: ID, include_metadata: false, ...args });
  return JSON.parse(result.content[0].text) as ContentAnswer;
}

/** Read a document to its end, each call starting where the last answer said the next starts. */
async function readAll(args: Record<string, unknown> = {}): Promise<ContentAnswer[]> {
  const answers: ContentAnswer[] = [];
  let offset: number | null = 0;
  while (offset !== null) {
    answers.push(await getContent({ ...args, offset }));
    offset = answers.at(-1)!.pagination.next_offset;
    if (answers.length > 2000) throw new Error('next_offset must move forward');
  }
  return answers;
}

const sentences = (count: number) =>
  Array.from({ length: count }, (_, n) => `Sentence ${n + 1} says something no other sentence says. `).join('');

describe('get_content reads the stored text', () => {
  it('asks the content route, not the passages', async () => {
    const text = sentences(20);
    api(text);
    const answer = await getContent();
    expect(requests).toEqual([`/api/v1/documents/${ID}/content?offset=0&limit=40000`]);
    expect(answer.content).toBe(text);
    expect(answer.document_id).toBe(ID);
    expect(answer.url).toContain(`/documents/${ID}`);
  });

  it('returns a short document whole, with nothing to continue', async () => {
    const text = sentences(20);
    api(text);
    const answer = await getContent();
    expect(answer.pagination).toEqual({
      offset: 0,
      limit: 40000,
      total_characters: text.length,
      next_offset: null,
      has_more: false,
    });
    expect(answer.continuation).toBeUndefined();
  });

  it('includes the document\'s details unless asked not to', async () => {
    api(sentences(5));
    const answer = await getContent({ include_metadata: undefined });
    expect(requests).toEqual([`/api/v1/documents/${ID}`, `/api/v1/documents/${ID}/content?offset=0&limit=40000`]);
    expect(answer.metadata).toEqual({ name: 'notes.md', file_type: 'markdown', word_count: 1200, chunk_count: 3 });
  });
});

describe('a long document comes in parts', () => {
  it('returns 40,000 characters by default and says where the next part starts', async () => {
    const text = sentences(2000);
    expect(text.length).toBeGreaterThan(100_000);
    api(text);
    const answer = await getContent();
    expect(answer.content).toBe(text.slice(0, 40000));
    expect(answer.pagination).toEqual({
      offset: 0,
      limit: 40000,
      total_characters: text.length,
      next_offset: 40000,
      has_more: true,
    });
    expect(answer.continuation?.next_offset).toBe(40000);
    expect(answer.continuation?.message).toContain('offset=40000');
    expect(answer.continuation?.message).toContain('get_content');
  });

  it('passes the caller\'s offset and limit to the API', async () => {
    const text = sentences(200);
    api(text);
    const answer = await getContent({ offset: 1234, limit: 500 });
    expect(requests).toEqual([`/api/v1/documents/${ID}/content?offset=1234&limit=500`]);
    expect(answer.content).toBe(text.slice(1234, 1734));
    expect(answer.pagination.next_offset).toBe(1734);
  });

  it('read to the end, the parts join into the stored text exactly', async () => {
    const text = sentences(2000);
    api(text);
    const answers = await readAll();
    expect(answers.map((a) => a.pagination.offset)).toEqual([0, 40000, 80000]);
    expect(answers.map((a) => a.content).join('')).toBe(text);
    expect(answers.at(-1)!.pagination.has_more).toBe(false);
    expect(answers.at(-1)!.continuation).toBeUndefined();
  });

  it('every part but the last says how to read on, and the last says nothing', async () => {
    api(sentences(2000));
    const answers = await readAll({ limit: 30000 });
    expect(answers.length).toBeGreaterThan(3);
    for (const answer of answers.slice(0, -1)) {
      expect(answer.pagination.has_more).toBe(true);
      expect(answer.continuation?.next_offset).toBe(answer.pagination.next_offset);
      expect(answer.continuation?.message).toContain(`offset=${answer.pagination.next_offset}`);
    }
    expect(answers.at(-1)!.pagination).toMatchObject({ has_more: false, next_offset: null });
    expect(answers.at(-1)!.continuation).toBeUndefined();
  });

  it.each([1, 2, 7, 8, 120, 121, 122])('at a limit of %i every part says where it starts and how large it was asked to be', async (limit) => {
    const text = 'é🙂字'.repeat(40) + '\n';
    api(text);
    const answers = await readAll({ limit });
    const starts = Array.from({ length: Math.ceil(121 / limit) }, (_, k) => k * limit);
    expect(answers.map((a) => a.content).join('')).toBe(text);
    expect(answers.map((a) => a.pagination.offset)).toEqual(starts);
    expect(answers.map((a) => a.pagination.next_offset)).toEqual([...starts.slice(1), null]);
    expect(answers.map((a) => a.pagination.limit)).toEqual(starts.map(() => limit));
    expect(answers.map((a) => a.pagination.total_characters)).toEqual(starts.map(() => 121));
  });

  it('repeats no 200-character passage that the source does not repeat', async () => {
    // The source repeats one paragraph on purpose; the output must repeat it as often, no more.
    const refrain = 'This paragraph appears twice in the source, and it is long enough to be a passage on its own. '.repeat(3);
    const text = sentences(300) + refrain + sentences(40) + refrain + sentences(300);
    api(text);
    const joined = (await readAll({ limit: 1500 })).map((a) => a.content).join('');
    const count = (haystack: string, needle: string) => haystack.split(needle).length - 1;
    for (let start = 0; start + 200 <= text.length; start += 97) {
      const passage = text.slice(start, start + 200);
      expect(count(joined, passage)).toBe(count(text, passage));
    }
    expect(count(joined, refrain)).toBe(2);
  });

  it('counts characters as the API does, so a part never ends inside one', async () => {
    const text = 'é🙂字'.repeat(40) + '\n';
    api(text);
    const answers = await readAll({ limit: 7 });
    expect(answers.map((a) => a.content).join('')).toBe(text);
    expect(answers[0].content).toBe('é🙂字é🙂字é');
    expect(answers[0].pagination.total_characters).toBe(121);
    expect(answers.at(-1)!.pagination.next_offset).toBeNull();
  });
});

describe('the old arguments are refused, not ignored', () => {
  // Unknown arguments are dropped silently, so a caller paging by `page` would be sent the
  // first part every time and never reach the end.
  it.each([
    { page: 2 }, { page: 1 }, { page: 0 }, { page: '2' }, { page: null }, { page: true },
    { page_size: 50 }, { page_size: '10' }, { page_size: null }, { page: 3, page_size: 10 },
  ])('%j', async (old) => {
    api(sentences(5));
    // Each refused argument gets the message that names offset and limit, which is the text the
    // server sends; zod's own "Invalid input" would tell the caller nothing.
    const refusal = await getContent(old).then(
      () => { throw new Error('the old argument was accepted'); },
      (error: { issues?: { path: (string | number)[]; message: string }[] }) => error.issues ?? []
    );
    expect(refusal.map((issue) => issue.path.join('.')).sort()).toEqual(Object.keys(old).sort());
    for (const issue of refusal) {
      expect(issue.message).toMatch(/^get_content no longer pages by passages\. Use offset and limit, both in characters/);
    }
    expect(requests).toEqual([]);
  });

  it.each([{ offset: 2 ** 53 }, { offset: 1e300 }])('an offset no caller can hold exactly: %j', async (bad) => {
    api(sentences(5));
    await expect(getContent(bad)).rejects.toThrow();
    expect(requests).toEqual([]);
  });

  it('accepts the largest offset that is exact, and passes it on as it is', async () => {
    api(sentences(5));
    const answer = await getContent({ offset: Number.MAX_SAFE_INTEGER });
    expect(requests).toEqual([`/api/v1/documents/${ID}/content?offset=9007199254740991&limit=40000`]);
    expect(answer.content).toBe('');
    expect(answer.pagination.next_offset).toBeNull();
  });

  it.each([{ limit: 0 }, { limit: -1 }, { limit: 200001 }, { limit: 1.5 }, { offset: -1 }, { offset: 2.5 }, { offset: '10' }])(
    'a window that is not a whole number in range: %j',
    async (bad) => {
      api(sentences(5));
      await expect(getContent(bad)).rejects.toThrow();
      expect(requests).toEqual([]);
    }
  );

  it('accepts the largest window', async () => {
    api(sentences(5));
    await getContent({ limit: 200000 });
    expect(requests).toEqual([`/api/v1/documents/${ID}/content?offset=0&limit=200000`]);
  });
});

describe('a document with no extracted text', () => {
  it('says so, and is not an error', async () => {
    api(null);
    const answer = await getContent();
    expect(answer.content).toBe('');
    expect(answer.note).toMatch(/no extracted text/i);
    expect(answer.pagination).toMatchObject({ total_characters: 0, next_offset: null, has_more: false });
  });

  it('is not confused with a document whose text is empty', async () => {
    api('');
    const answer = await getContent();
    expect(answer.content).toBe('');
    expect(answer.note).toBeUndefined();
  });
});

describe('against an API from before it could answer in parts', () => {
  // Such an API ignores offset and limit and returns the whole text. The package then cuts
  // the part itself, by character as the API counts them, so the answer is the same.
  it('cuts the part itself', async () => {
    const text = sentences(2000);
    api(text, { windows: false });
    const answer = await getContent();
    expect(answer.content).toBe(text.slice(0, 40000));
    expect(answer.pagination).toEqual({
      offset: 0,
      limit: 40000,
      total_characters: text.length,
      next_offset: 40000,
      has_more: true,
    });
  });

  it('still joins into the stored text exactly, and never splits a character', async () => {
    const text = 'é🙂字'.repeat(40) + '\n';
    api(text, { windows: false });
    const answers = await readAll({ limit: 7 });
    expect(answers.map((a) => a.content).join('')).toBe(text);
    expect(answers[0].content).toBe('é🙂字é🙂字é');
    expect(answers[0].pagination.total_characters).toBe(121);
  });

  // 121 characters: a limit of 1 ends on the last character, 120 leaves one over, 121 is exact.
  it.each([1, 2, 7, 8, 120, 121, 122])('at a limit of %i it reaches the last character, and every part says where it starts', async (limit) => {
    const text = 'é🙂字'.repeat(40) + '\n';
    api(text, { windows: false });
    const answers = await readAll({ limit });
    const starts = Array.from({ length: Math.ceil(121 / limit) }, (_, k) => k * limit);
    expect(answers.map((a) => a.content).join('')).toBe(text);
    expect(answers.map((a) => a.pagination.offset)).toEqual(starts);
    expect(answers.map((a) => a.pagination.next_offset)).toEqual([...starts.slice(1), null]);
    expect(answers.map((a) => a.pagination.limit)).toEqual(starts.map(() => limit));
    expect(answers.map((a) => a.pagination.total_characters)).toEqual(starts.map(() => 121));
    expect(answers.slice(0, -1).every((a) => a.continuation?.next_offset === a.pagination.next_offset)).toBe(true);
  });

  it('does not confuse a document whose text is empty with one that has none', async () => {
    api('', { windows: false });
    const answer = await getContent();
    expect(answer.content).toBe('');
    expect(answer.note).toBeUndefined();
    expect(answer.pagination).toMatchObject({ offset: 0, total_characters: 0, next_offset: null, has_more: false });
  });

  it('returns nothing, and nothing to continue, for an offset past the end', async () => {
    api('abc', { windows: false });
    const answer = await getContent({ offset: 10 });
    expect(answer.content).toBe('');
    expect(answer.note).toBeUndefined();
    expect(answer.pagination).toMatchObject({ offset: 10, total_characters: 3, next_offset: null, has_more: false });
  });

  it('still reports a document with no extracted text', async () => {
    api(null, { windows: false });
    const answer = await getContent();
    expect(answer.content).toBe('');
    expect(answer.note).toMatch(/no extracted text/i);
    expect(answer.pagination).toMatchObject({ total_characters: 0, next_offset: null, has_more: false });
  });
});

describe('an answer from the API that cannot be right', () => {
  // A reader follows next_offset. One that does not move forward would have it read the same
  // part for ever, so the answer is refused instead of passed on.
  it.each([
    { offset: 100, next_offset: 95 },
    { offset: 100, next_offset: 100 },
    { offset: 0, next_offset: 0 },
    { offset: 0, next_offset: -1 },
    { offset: 0, next_offset: 1.5 },
  ])('a next_offset that does not move forward: %j', async ({ offset, next_offset }) => {
    mockFetch.mockImplementation(async () =>
      okJson({ id: ID, name: 'notes.md', mime_type: 'text/markdown', content: 'some text', links: [], total_characters: 500, offset, next_offset })
    );
    await expect(getContent({ offset })).rejects.toThrow(/next_offset/);
  });

  it('is passed on when it moves forward', async () => {
    mockFetch.mockImplementation(async () =>
      okJson({ id: ID, name: 'notes.md', mime_type: 'text/markdown', content: 'some text', links: [], total_characters: 500, offset: 100, next_offset: 109 })
    );
    expect((await getContent({ offset: 100 })).pagination).toMatchObject({ offset: 100, next_offset: 109, has_more: true });
  });
});

describe('what the tool advertises for get_content', () => {
  it('matches what it accepts: whole numbers, the same bounds, and no paging by passages', async () => {
    const { TOOLS } = (await import('./index.js')) as unknown as {
      TOOLS: { name: string; inputSchema: { properties: Record<string, { type?: string; minimum?: number; maximum?: number; description?: string }> } }[];
    };
    const properties = TOOLS.find((tool) => tool.name === 'tracelab_document')!.inputSchema.properties;
    expect(properties.offset).toMatchObject({ type: 'integer', minimum: 0, maximum: Number.MAX_SAFE_INTEGER });
    expect(properties.limit).toMatchObject({ type: 'integer', minimum: 1, maximum: 200000 });
    expect(properties.offset.description).toMatch(/get_content.*characters.*next_offset/s);
    expect(properties.limit.description).toMatch(/get_content.*characters.*40000.*next_offset/s);
    // page and page_size stay for action="list" and say they are not for get_content.
    expect(properties.page.description).toMatch(/action="list".*Not for get_content/s);
    expect(properties.page_size.description).toMatch(/action="list".*Not for get_content/s);
  });
});
