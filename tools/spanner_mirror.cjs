// Optional local SpannerCG adapter. Only feed trusted, prefiltered snapshots.
// stdin and stdout are private JSON Lines, one request and result per line.
const packageRoot = require.resolve("@google-cloud/spannercg/package.json");
if (require(packageRoot).version !== "0.1.19")
  throw Error("Expected SpannerCG 0.1.19");
const root = require("node:path").dirname(packageRoot) + "/dist/";
const g = require(root + "extraction/grammars");
const { extractFromSource } = require(root + "extraction/tree-sitter");
const { MemoryMirrorStore } = require(root + "db/memory-mirror");
const readline = require("node:readline");
let entries = new Map(),
  mirror;
async function handle({ docs, q }) {
  const start = performance.now();
  let errors = 0;
  if (docs) {
    if (!entries.size && !Object.keys(docs).length)
      throw Error("Empty snapshot");
    for (const [p, src] of Object.entries(docs)) {
      if (!/\.(py|tsx?)$/.test(p) || typeof src !== "string")
        throw Error("Invalid input");
      const v = extractFromSource(p, src);
      errors += v.errors?.length || 0;
      entries.set(p, v);
    }
    const nodes = new Map(),
      edges = [];
    for (const v of entries.values()) {
      for (const n of v.nodes) nodes.set(n.id, n);
      edges.push(...v.edges);
    }
    mirror = await MemoryMirrorStore.load({
      getNodeAndEdgeCount: () => ({ nodes: nodes.size, edges: edges.length }),
      getAllFiles: () => [],
      getNodesByIds: () => nodes,
      getAllNodeIds: () => [...nodes.keys()],
      getEdgesForNodes: () => edges,
      hasSearchShim: () => false,
      getProjectNameTokens: () => new Set(),
    });
    if (!mirror) throw Error("row budget");
    await mirror.searchNodes("warmup", { limit: 1 });
  }
  const mid = performance.now();
  let ranked = new Map();
  for (const term of q) {
    const found = await mirror.searchNodes(term, { limit: 100 });
    found.forEach(({ node }, i) => {
      const k = node.filePath;
      if (!ranked.has(k))
        ranked.set(k, { path: k, line: node.startLine - 1, score: 0 });
      ranked.get(k).score += 1 / (i + 10);
    });
  }
  const hits = [...ranked.values()]
    .sort((a, b) => b.score - a.score || a.path.localeCompare(b.path))
    .slice(0, 15);
  return { hits, errors, build: mid - start, query: performance.now() - mid };
}
(async () => {
  await g.initGrammars();
  await g.loadGrammarsForLanguages(["python", "typescript", "tsx"]);
  for await (const line of readline.createInterface({ input: process.stdin }))
    console.log(JSON.stringify(await handle(JSON.parse(line))));
})().catch((e) => {
  console.error("Local search failed");
  process.exit(1);
});
