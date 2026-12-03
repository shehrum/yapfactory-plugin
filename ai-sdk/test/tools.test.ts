import { describe, expect, it, vi } from 'vitest';
import { createYapFactory, operations, yapfactoryTools } from '../src/index';

const ok = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const exec = async (tools: Record<string, any>, name: string, input: unknown, toolCallId = 'call_123') =>
  tools[name].execute(input, { toolCallId, messages: [], abortSignal: undefined, context: {} });

describe('createYapFactory', () => {
  it('makes one tool per API operation, camelCased', () => {
    const { tools } = createYapFactory({ apiKey: 'yf_live_x' });
    expect(Object.keys(tools)).toHaveLength(operations.length);
    expect(tools.searchCreators).toBeDefined();
    expect(tools.inviteCreators).toBeDefined();
  });

  it('asks the person before tools that reach other people', () => {
    const { toolApproval } = createYapFactory({ apiKey: 'k' });
    expect(toolApproval.inviteCreators).toBe('user-approval');
    expect(toolApproval.publishCampaign).toBe('user-approval');
    expect(toolApproval.schedulePost).toBe('user-approval');
    expect(toolApproval.searchCreators).toBeUndefined();
  });

  it('filters by access, side and name', () => {
    const read = Object.keys(yapfactoryTools({ access: 'read' }));
    expect(read).toContain('searchCreators');
    expect(read).not.toContain('createCampaignDraft');
    expect(read).not.toContain('inviteCreators');
    const write = Object.keys(yapfactoryTools({ access: 'write' }));
    expect(write).toContain('createCampaignDraft');
    expect(write).not.toContain('inviteCreators');
    const creator = Object.keys(yapfactoryTools({ side: 'creator' }));
    expect(creator).toContain('browseCampaigns');
    expect(creator).toContain('getAccount');
    expect(creator).not.toContain('searchCreators');
    expect(Object.keys(yapfactoryTools({ only: ['getCreator'] }))).toEqual(['getCreator']);
    expect(() => yapfactoryTools({ only: ['nope'] })).toThrow(/Unknown Yap Factory tool/);
  });
});

describe('calls', () => {
  it('sends query params, repeats arrays and the bearer token', async () => {
    const fetch = vi.fn(async () => ok({ data: [], nextCursor: null, hasMore: false }));
    const tools = yapfactoryTools({ apiKey: 'yf_live_abc', fetch });
    const out = await exec(tools, 'searchCreators', { niches: ['skincare', 'pets'], country: 'US', limit: 5 });
    expect(out).toEqual({ data: [], nextCursor: null, hasMore: false });
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://yapfactory.com/api/v1/creators?niches=skincare&niches=pets&country=US&limit=5');
    expect(init.method).toBe('GET');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer yf_live_abc');
    expect(init.body).toBeUndefined();
  });

  it('fills path params, sends the body and an idempotency key tied to the tool call', async () => {
    const fetch = vi.fn(async () => ok({ data: { invited: [] } }));
    const tools = yapfactoryTools({ apiKey: 'k', fetch, baseURL: 'http://localhost:3000/api/v1/' });
    const id = '3b2f6c1e-7a54-4d0b-9f1a-6e5d4c3b2a19';
    await exec(tools, 'inviteCreators', { campaignId: id, creatorIds: ['c1'] }, 'call_abc');
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(`http://localhost:3000/api/v1/campaigns/${id}/invites`);
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body as string)).toEqual({ creatorIds: ['c1'] });
    expect((init.headers as Record<string, string>)['Idempotency-Key']).toBe('aisdk-call_abc');
  });

  it('returns API errors as data the model can explain', async () => {
    const fetch = vi.fn(async () =>
      new Response(
        JSON.stringify({ error: { code: 'rate_limited', message: 'Slow down a little.', requestId: 'req_1' } }),
        { status: 429, headers: { 'Retry-After': '7' } },
      ),
    );
    const out = await exec(yapfactoryTools({ apiKey: 'k', fetch }), 'getAccount', {});
    expect(out).toEqual({
      error: { code: 'rate_limited', message: 'Slow down a little.', status: 429, requestId: 'req_1', retryAfterSeconds: 7 },
    });
  });

  it('explains a missing key', async () => {
    const prev = process.env.YAPFACTORY_API_KEY;
    delete process.env.YAPFACTORY_API_KEY;
    await expect(exec(yapfactoryTools(), 'getAccount', {})).rejects.toThrow(/YAPFACTORY_API_KEY/);
    if (prev) process.env.YAPFACTORY_API_KEY = prev;
  });

  it('every input schema is a closed object', () => {
    for (const op of operations) {
      expect(op.inputSchema.type).toBe('object');
      expect(op.inputSchema.additionalProperties).toBe(false);
    }
  });
});
