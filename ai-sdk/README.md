# @yapfactory/ai-sdk

[Yap Factory](https://yapfactory.com) tools for the [Vercel AI SDK](https://ai-sdk.dev). Give your agent the Yap Factory UGC marketplace as tools. It can:

- search UGC creators and read their profiles;
- draft, publish and manage campaigns, and invite creators;
- keep deals moving: messages and draft feedback;
- schedule finished videos to the brand's own TikTok and Instagram.

Creators can browse campaigns, ask to join and answer invites.

Every [Yap Factory API operation](https://yapfactory.com/developers/api) is one tool. No tool moves money: starting a deal and approving a draft return a link to finish on yapfactory.com.

## Install

```bash
npm install @yapfactory/ai-sdk ai
```

Works with AI SDK 5, 6 and 7 on Node 18+ and edge runtimes.

## API key

In Yap Factory, open **Settings → AI agents → Make an API key** and set it as `YAPFACTORY_API_KEY`. The tools act as that account: a brand key gets the brand tools, a creator key the creator tools. To act for other people, get each person's token with [OAuth](https://yapfactory.com/developers/oauth) and pass it as `apiKey`.

## Quick start

```ts
import { generateText, isStepCount } from 'ai';
import { yapfactoryTools } from '@yapfactory/ai-sdk';

const { text } = await generateText({
  model: 'anthropic/claude-sonnet-4.5',
  prompt: 'Find three UGC creators for my skincare campaign and say why each one fits.',
  tools: yapfactoryTools({ access: 'read' }),
  stopWhen: isStepCount(5),
});

console.log(text);
```

## Ask before anything reaches people

Some tools tell other people straight away:
- publishing, pausing or closing a campaign;
- inviting or passing on a creator;
- asking for changes to a draft;
- messages;
- asking to join or answering an invite;
- scheduled posts.

`createYapFactory()` returns a `toolApproval` map (AI SDK 7) that marks each of them `user-approval`, so the call waits for your user's yes:

```ts
import { generateText, isStepCount } from 'ai';
import { createYapFactory } from '@yapfactory/ai-sdk';

const yapfactory = createYapFactory();

const result = await generateText({
  model: 'anthropic/claude-sonnet-4.5',
  prompt: 'Draft a UGC campaign for my app, then invite the three best-fitting creators.',
  tools: yapfactory.tools,
  toolApproval: yapfactory.toolApproval,
  stopWhen: isStepCount(8),
});
```

On AI SDK 5 or 6, use `access: 'write'` (no tools that reach people) or check `operations` yourself.

## Options

| Option | Default | |
|---|---|---|
| `apiKey` | `process.env.YAPFACTORY_API_KEY` | An API key (`yf_live_…`) or OAuth access token |
| `access` | `'all'` | `'read'`: only tools that change nothing. `'write'`: also your own drafts, briefs and scheduled posts. `'all'`: also tools that reach people, and the payment links |
| `side` | both | `'brand'` or `'creator'`: only that side's tools (shared tools stay) |
| `only` | every tool | Tool names, e.g. `['searchCreators', 'getCreator']` |
| `baseURL` | `https://yapfactory.com/api/v1` | Another Yap Factory host |
| `headers`, `fetch` | none | Extra headers, or your own fetch |

## Results and errors

- Each tool returns the API's JSON:
  - `{ data }` for single results;
  - lists also carry `nextCursor` and `hasMore`;
  - money is `{ minor, currency, formatted }`.
- If the API refuses a call, the tool returns `{ error: { code, message, status, requestId } }` instead of throwing, so the model can explain it. `message` is safe to show people.
- Calls that change something send an `Idempotency-Key` made from the tool call id, so a retried step never runs twice.
- Rate limits are per key, per minute: 120 reads, 20 writes and 10 calls that reach people.

## Tools

`getAccount`, `listDeals`, `getDeal`, `sendDealMessage`, `searchCreators`, `getCreator`, `listProducts`, `listCampaigns`, `createCampaignDraft`, `getCampaign`, `updateCampaignBrief`, `publishCampaign`, `setCampaignStatus`, `inviteCreators`, `passOnCreator`, `requestRevision`, `browseCampaigns`, `viewCampaignBrief`, `askToJoin`, `respondToInvite`, `listPostAccounts`, `getPostAccount`, `listPostableVideos`, `preparePostUpload`, `schedulePost`, `listPosts`, `updatePost`, `cancelPost`, `startDeal`, `approveDraft`.

Details for each: [yapfactory.com/developers/ai-sdk](https://yapfactory.com/developers/ai-sdk). The tool definitions are generated from the [OpenAPI spec](https://yapfactory.com/api/v1/openapi.json) (`npm run generate`).

## Links

- Docs: https://yapfactory.com/developers/ai-sdk
- MCP server (for ChatGPT, Claude and other assistants): https://yapfactory.com/developers/mcp
- Support: support@yapfactory.com

MIT licence.
