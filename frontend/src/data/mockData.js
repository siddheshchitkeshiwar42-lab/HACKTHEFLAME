// Sample/demo datasets clearly labeled in the UI when the FastAPI backend is offline.

export const OVERVIEW_KPIS = [
  {
    id: 'searches',
    label: 'Total Searches',
    value: '1,284',
    trend: '16%',
    trendUp: true,
    accent: '#F97316',
    sparkline: [22, 28, 25, 34, 31, 42, 48],
  },
  {
    id: 'tokens',
    label: 'Tokens Saved',
    value: '82%',
    trend: '9%',
    trendUp: true,
    accent: '#22C55E',
    sparkline: [64, 68, 71, 74, 77, 80, 82],
  },
  {
    id: 'latency',
    label: 'Avg. Response Time',
    value: '0.8s',
    trend: '12%',
    trendUp: false,
    accent: '#94A3B8',
    sparkline: [1.2, 1.1, 1.05, 0.95, 0.9, 0.84, 0.8],
  },
  {
    id: 'agents',
    label: 'Connected Agents',
    value: '04',
    trend: '1',
    trendUp: true,
    accent: '#F97316',
    sparkline: [2, 2, 3, 3, 3, 4, 4],
  },
];

export const SEARCH_ACTIVITY_SERIES = {
  '24H': [
    { label: '00:00', searches: 120, tokensSaved: 76 },
    { label: '04:00', searches: 185, tokensSaved: 82 },
    { label: '08:00', searches: 310, tokensSaved: 190 },
    { label: '12:00', searches: 490, tokensSaved: 340 },
    { label: '16:00', searches: 420, tokensSaved: 290 },
    { label: '20:00', searches: 560, tokensSaved: 395 },
    { label: '23:59', searches: 460, tokensSaved: 320 },
  ],
  '7D': [
    { label: 'Dec 25', searches: 760, tokensSaved: 420 },
    { label: 'Dec 26', searches: 1080, tokensSaved: 720 },
    { label: 'Dec 27', searches: 990, tokensSaved: 680 },
    { label: 'Dec 28', searches: 1520, tokensSaved: 1020 },
    { label: 'Dec 29', searches: 1120, tokensSaved: 610 },
    { label: 'Dec 30', searches: 1360, tokensSaved: 840 },
    { label: 'Dec 31', searches: 980, tokensSaved: 530 },
  ],
  '30D': [
    { label: 'Wk 1', searches: 2400, tokensSaved: 1650 },
    { label: 'Wk 2', searches: 3100, tokensSaved: 2150 },
    { label: 'Wk 3', searches: 4250, tokensSaved: 3100 },
    { label: 'Wk 4', searches: 5180, tokensSaved: 3920 },
  ],
  '90D': [
    { label: 'Oct', searches: 6800, tokensSaved: 4600 },
    { label: 'Nov', searches: 10200, tokensSaved: 7450 },
    { label: 'Dec', searches: 14930, tokensSaved: 10820 },
  ],
};

export const RECENT_ACTIVITY = [
  {
    id: 'act-1',
    title: 'React documentation search completed',
    detail: 'Returned 420 / 4,800 tokens (91.25% saved)',
    time: '2 min ago',
    status: 'success',
  },
  {
    id: 'act-2',
    title: 'MCP tool invocation successful',
    detail: 'inspect(https://docs.python.org/3/library/venv.html)',
    time: '8 min ago',
    status: 'success',
  },
  {
    id: 'act-3',
    title: 'Benchmark test finished',
    detail: 'Problem 1 suite · 82.4% avg token reduction',
    time: '15 min ago',
    status: 'success',
  },
];

export const BENCHMARK_COMPARISON = [
  {
    method: 'Full Webpage',
    tokenReduction: 0,
    accuracy: 84,
    completeness: 92,
    latency: 2.4,
    avgTokens: 4850,
  },
  {
    method: 'Fixed Chunking',
    tokenReduction: 54,
    accuracy: 68,
    completeness: 61,
    latency: 1.1,
    avgTokens: 2230,
  },
  {
    method: 'Provider Snippets',
    tokenReduction: 76,
    accuracy: 63,
    completeness: 52,
    latency: 0.7,
    avgTokens: 1160,
  },
  {
    method: 'AgentSeek Adaptive',
    tokenReduction: 82,
    accuracy: 91,
    completeness: 89,
    latency: 0.8,
    avgTokens: 870,
  },
];

export const DEMO_FIND_RESPONSE = (query) => ({
  query,
  provider: 'sample',
  response_tokens: 142,
  warnings: [],
  results: [
    {
      title: 'Built-in React Hooks – React Documentation',
      url: 'https://react.dev/reference/react/hooks',
      snippet:
        'Hooks let you use different React features from your components. You can either use the built-in Hooks or combine them to build your own.',
      published_date: null,
      source_date: null,
      trust_score: 0.92,
      why_it_fits: 'Official React documentation covering built-in Hooks.',
    },
    {
      title: 'useEffect – React Reference',
      url: 'https://react.dev/reference/react/useEffect',
      snippet:
        'useEffect is a React Hook that lets you synchronize a component with an external system. Call useEffect at the top level of your component.',
      published_date: null,
      source_date: null,
      trust_score: 0.9,
      why_it_fits: 'Direct reference for effect lifecycle and cleanup rules.',
    },
    {
      title: 'Rules of Hooks – React',
      url: 'https://react.dev/reference/rules/rules-of-hooks',
      snippet:
        'Only call Hooks at the top level. Do not call Hooks inside loops, conditions, or nested functions.',
      published_date: null,
      source_date: null,
      trust_score: 0.89,
      why_it_fits: 'Covers mandatory constraints and exceptions for Hooks.',
    },
  ],
});

export const DEMO_INSPECT_RESPONSE = (url) => ({
  url,
  final_url: url,
  title: 'Built-in React Hooks',
  snapshot_id: 'snap-local-01',
  raw_tokens: 4800,
  clean_tokens: 2140,
  response_tokens: 118,
  outline: [
    {
      slice_id: 'section-001',
      heading: 'Built-in React Hooks',
      heading_path: ['Reference', 'Hooks', 'Built-in React Hooks'],
      level: 2,
      score: 0.94,
      relevance_score: 0.94,
      summary: 'Overview of State, Context, Ref, Effect, and Performance Hooks.',
      token_count: 260,
    },
    {
      slice_id: 'section-002',
      heading: 'Effect Hooks & Cleanup Conditions',
      heading_path: ['Reference', 'Hooks', 'Effect Hooks & Cleanup Conditions'],
      level: 2,
      score: 0.88,
      relevance_score: 0.88,
      summary: 'When Effects run, dependency arrays, and cleanup exceptions.',
      token_count: 340,
    },
    {
      slice_id: 'section-003',
      heading: 'Rules & Caveats',
      heading_path: ['Reference', 'Hooks', 'Rules & Caveats'],
      level: 2,
      score: 0.79,
      relevance_score: 0.79,
      summary: 'Top-level call requirement and Strict Mode double-invocation note.',
      token_count: 190,
    },
  ],
  sections: [
    {
      slice_id: 'section-001',
      heading: 'Built-in React Hooks',
      heading_path: ['Reference', 'Hooks', 'Built-in React Hooks'],
      level: 2,
      score: 0.94,
      relevance_score: 0.94,
      summary: 'Overview of State, Context, Ref, Effect, and Performance Hooks.',
      token_count: 260,
    },
    {
      slice_id: 'section-002',
      heading: 'Effect Hooks & Cleanup Conditions',
      heading_path: ['Reference', 'Hooks', 'Effect Hooks & Cleanup Conditions'],
      level: 2,
      score: 0.88,
      relevance_score: 0.88,
      summary: 'When Effects run, dependency arrays, and cleanup exceptions.',
      token_count: 340,
    },
    {
      slice_id: 'section-003',
      heading: 'Rules & Caveats',
      heading_path: ['Reference', 'Hooks', 'Rules & Caveats'],
      level: 2,
      score: 0.79,
      relevance_score: 0.79,
      summary: 'Top-level call requirement and Strict Mode double-invocation note.',
      token_count: 190,
    },
  ],
  warnings: [],
});

export const DEMO_OPEN_RESPONSE = (url, slice_id, max_tokens = 500) => {
  const fullContent = `## Built-in React Hooks

State Hooks let a component remember information like user input:
- \`useState\` declares a state variable that you can update directly.
- \`useReducer\` declares a state variable with the update logic inside a reducer function.

Effect Hooks let a component connect to and synchronize with external systems (network, browser DOM, third-party widgets):
- \`useEffect\` connects a component to an external system.

Context & Ref Hooks:
- \`useContext\` reads and subscribes to context from your component.
- \`useRef\` declares a ref that holds a value not used for rendering (commonly a DOM node).

Important Conditions:
- Always call Hooks at the top level of your component or custom Hook—never inside loops, conditions, or nested functions.`;

  const returnedTokens = Math.min(max_tokens, 218);
  const originalTokens = 4800;
  const reduction = Number(((1 - returnedTokens / originalTokens) * 100).toFixed(2));
  const heading =
    slice_id === 'section-002'
      ? 'Effect Hooks & Cleanup Conditions'
      : slice_id === 'section-003'
        ? 'Rules & Caveats'
        : 'Built-in React Hooks';

  return {
    url,
    snapshot_id: 'snap-local-01',
    slice_id,
    heading,
    heading_path: ['Reference', 'Hooks', heading],
    text: fullContent,
    content: fullContent,
    token_count: returnedTokens,
    original_tokens: originalTokens,
    returned_tokens: returnedTokens,
    token_reduction_percent: reduction,
    max_tokens,
    evidence_status: 'sufficient',
    kept_conditions: 2,
    warnings: [],
  };
};

