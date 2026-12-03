import { jsonSchema, tool, type Tool } from 'ai';
import { operations, type Operation, type Side, type Tier } from './operations';

export { operations };
export type { Operation, Side, Tier };

export const VERSION = '0.1.0';
const DEFAULT_BASE_URL = 'https://yapfactory.com/api/v1';

export interface YapFactoryOptions {
  /** A Yap Factory API key (yf_live_…) or OAuth access token. Defaults to the YAPFACTORY_API_KEY environment variable. */
  apiKey?: string;
  /** Defaults to https://yapfactory.com/api/v1. */
  baseURL?: string;
  /**
   * Which tools to include:
   * - 'read': tools that change nothing.
   * - 'write': also tools that change only your own things (drafts, briefs, scheduled posts).
   * - 'all' (default): also tools that reach other people (publishing, invites, messages, posting) and the tools that return a payment link.
   */
  access?: 'read' | 'write' | 'all';
  /** Only the tools for a brand or for a creator account (shared tools are always included). */
  side?: 'brand' | 'creator';
  /** Only these tools, by AI SDK tool name (e.g. ['searchCreators', 'getCreator']). */
  only?: string[];
  /** Extra headers sent with every request. */
  headers?: Record<string, string>;
  /** A custom fetch, e.g. for tests or proxies. */
  fetch?: typeof globalThis.fetch;
}

/** What a tool returns when the API refuses the call. `message` is written for people and safe to show them. */
export interface YapFactoryToolError {
  error: { code: string; message: string; status: number; requestId?: string; retryAfterSeconds?: number; meta?: unknown };
}

export type YapFactoryTool = Tool<Record<string, unknown>, unknown>;
export type YapFactoryTools = Record<string, YapFactoryTool>;

const TIER_RANK: Record<Tier, number> = { read: 0, write: 1, outbound: 2, money: 2 };
const ACCESS_RANK = { read: 0, write: 1, all: 2 } as const;

function select(options: YapFactoryOptions): Operation[] {
  const max = ACCESS_RANK[options.access ?? 'all'];
  const only = options.only ? new Set(options.only) : null;
  if (only) {
    const known = new Set(operations.map((o) => o.toolName));
    const unknown = [...only].filter((n) => !known.has(n));
    if (unknown.length) throw new Error(`Unknown Yap Factory tool: ${unknown.join(', ')}`);
  }
  return operations.filter(
    (op) =>
      TIER_RANK[op.tier] <= max &&
      (!options.side || op.side === 'everyone' || op.side === options.side) &&
      (!only || only.has(op.toolName)),
  );
}

function idempotencyKey(toolCallId: string | undefined): string {
  if (toolCallId && toolCallId.length >= 2) return `aisdk-${toolCallId}`.slice(0, 200);
  const c = (globalThis as { crypto?: { randomUUID?: () => string } }).crypto;
  return c?.randomUUID ? `aisdk-${c.randomUUID()}` : `aisdk-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

/** Calls one Yap Factory API operation. The tools use this; it's exported for direct use too. */
export async function callOperation(
  op: Operation,
  input: Record<string, unknown>,
  options: YapFactoryOptions = {},
  call: { abortSignal?: AbortSignal; toolCallId?: string } = {},
): Promise<unknown> {
  const apiKey = options.apiKey ?? (typeof process !== 'undefined' ? process.env?.YAPFACTORY_API_KEY : undefined);
  if (!apiKey) {
    throw new Error(
      'Yap Factory API key missing: set YAPFACTORY_API_KEY or pass apiKey. Make one at https://yapfactory.com/settings (AI agents).',
    );
  }
  const baseURL = (options.baseURL ?? DEFAULT_BASE_URL).replace(/\/+$/, '');
  let path = op.path;
  const query = new URLSearchParams();
  const body: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(input ?? {})) {
    if (value === undefined || value === null) continue;
    const where = op.fields[key];
    if (where === 'path') path = path.replace(`{${key}}`, encodeURIComponent(String(value)));
    else if (where === 'query') {
      if (Array.isArray(value)) for (const v of value) query.append(key, String(v));
      else query.set(key, String(value));
    } else body[key] = value;
  }
  const qs = query.toString();
  const headers: Record<string, string> = {
    Accept: 'application/json',
    Authorization: `Bearer ${apiKey}`,
    ...options.headers,
  };
  if (typeof window === 'undefined') headers['User-Agent'] = `yapfactory-ai-sdk/${VERSION}`;
  const init: RequestInit = { method: op.method, headers, signal: call.abortSignal };
  if (op.method !== 'GET') {
    headers['Content-Type'] = 'application/json';
    headers['Idempotency-Key'] = idempotencyKey(call.toolCallId);
    init.body = JSON.stringify(body);
  }
  const doFetch = options.fetch ?? globalThis.fetch;
  const res = await doFetch(`${baseURL}${path}${qs ? `?${qs}` : ''}`, init);
  const text = await res.text();
  let json: unknown = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }
  if (!res.ok) {
    const e = (json as { error?: Record<string, unknown> } | null)?.error ?? {};
    const retry = res.headers.get('Retry-After');
    const result: YapFactoryToolError = {
      error: {
        code: typeof e.code === 'string' ? e.code : 'http_error',
        message: typeof e.message === 'string' ? e.message : `Yap Factory returned HTTP ${res.status}.`,
        status: res.status,
        ...(typeof e.requestId === 'string' ? { requestId: e.requestId } : {}),
        ...(retry ? { retryAfterSeconds: Number(retry) } : {}),
        ...(e.meta !== undefined ? { meta: e.meta } : {}),
      },
    };
    return result;
  }
  return json;
}

/**
 * Creates the Yap Factory tools plus a `toolApproval` map that asks the person before any tool that reaches other
 * people (publishing a campaign, inviting creators, messages, scheduled posts). Pass both to generateText/streamText.
 */
export function createYapFactory(options: YapFactoryOptions = {}): {
  tools: YapFactoryTools;
  toolApproval: Record<string, 'user-approval'>;
  operations: Operation[];
} {
  const ops = select(options);
  const tools: YapFactoryTools = {};
  const toolApproval: Record<string, 'user-approval'> = {};
  for (const op of ops) {
    tools[op.toolName] = tool({
      description: op.description,
      inputSchema: jsonSchema<Record<string, unknown>>(op.inputSchema),
      execute: (input, { abortSignal, toolCallId }) => callOperation(op, input, options, { abortSignal, toolCallId }),
    });
    if (op.tier === 'outbound') toolApproval[op.toolName] = 'user-approval';
  }
  return { tools, toolApproval, operations: ops };
}

/** Just the tools: `tools: yapfactoryTools({ access: 'read' })`. */
export function yapfactoryTools(options: YapFactoryOptions = {}): YapFactoryTools {
  return createYapFactory(options).tools;
}
