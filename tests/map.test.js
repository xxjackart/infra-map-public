'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');

const atlas = require(path.join(__dirname, '..', 'docs', 'map.js'));

function nodeElement(overrides = {}) {
  const data = {
    node: 'workflow',
    layer: 'automation',
    position: '2',
    description: 'Workflows ingest and route content.',
    tools: 'n8n|ETL|Routing',
    boundary: 'Bounded by policy.',
    failure: 'Runs are retryable.',
    ...overrides
  };
  const text = {
    strong: overrides.title ?? 'Workflow engine',
    small: overrides.subtitle ?? 'ingest · route · enrich'
  };
  delete data.title;
  delete data.subtitle;
  return {
    dataset: data,
    classList: {
      contains(name) {
        return name === 'node-external' && Boolean(overrides.external);
      }
    },
    querySelector(selector) {
      if (selector === 'strong') return { textContent: text.strong };
      if (selector === 'small') return { textContent: text.small };
      return null;
    }
  };
}

function edgeElement(overrides = {}) {
  return {
    dataset: {
      edge: 'agenthub-tools',
      from: 'agenthub',
      to: 'tools',
      kind: 'flow',
      ...overrides
    }
  };
}

const ORDER_19 = [
  'human', 'workspace', 'surfaces',
  'agenthub', 'tools', 'gate',
  'rag', 'vector', 'local', 'models',
  'sources', 'workflow', 'records',
  'identity', 'edge', 'secrets', 'dns', 'observability', 'recovery'
];

const LAYER_BY_NODE = {
  human: 'surfaces', workspace: 'surfaces', surfaces: 'surfaces',
  agenthub: 'agency', tools: 'agency', gate: 'agency',
  rag: 'intelligence', vector: 'intelligence', local: 'intelligence', models: 'intelligence',
  sources: 'automation', workflow: 'automation', records: 'automation',
  identity: 'trust', edge: 'trust', secrets: 'trust', dns: 'trust', observability: 'trust', recovery: 'trust'
};

function fullModel() {
  return Object.fromEntries(ORDER_19.map((node, index) => [node, {
    node,
    layer: LAYER_BY_NODE[node],
    position: index + 1
  }]));
}

test('UMD module exposes exactly the documented API', () => {
  assert.deepEqual(Object.keys(atlas).sort(), [
    'LAYER_COLORS',
    'LAYER_NAMES',
    'LAYER_ORDER',
    'LEGACY_ALIASES',
    'adjacentId',
    'countByLayer',
    'createEdgeModel',
    'createNodeModel',
    'createOrder',
    'defaultMeta',
    'hasNode',
    'layerCount',
    'nodeHash',
    'nodeIdFromHash',
    'selectRelated'
  ]);
  for (const key of ['createNodeModel', 'createOrder', 'createEdgeModel', 'hasNode', 'adjacentId', 'layerCount', 'countByLayer', 'defaultMeta', 'selectRelated', 'nodeIdFromHash', 'nodeHash']) {
    assert.equal(typeof atlas[key], 'function', `${key} should be a function`);
  }
});

test('layers are ordered and mapped to names and colours', () => {
  assert.deepEqual(atlas.LAYER_ORDER, ['surfaces', 'agency', 'intelligence', 'automation', 'trust']);
  assert.deepEqual(atlas.LAYER_NAMES, {
    surfaces: 'SURFACES',
    agency: 'AGENCY',
    intelligence: 'INTELLIGENCE',
    automation: 'AUTOMATION',
    trust: 'TRUST'
  });
  assert.deepEqual(Object.keys(atlas.LAYER_NAMES).sort(), Object.keys(atlas.LAYER_COLORS).sort());
  assert.deepEqual(Object.keys(atlas.LAYER_NAMES).sort(), [...atlas.LAYER_ORDER].sort());
  for (const colour of Object.values(atlas.LAYER_COLORS)) {
    assert.match(colour, /^#[0-9a-f]{6}$/i);
  }
});

test('legacy aliases point to non-empty canonical ids', () => {
  assert.ok(atlas.LEGACY_ALIASES.openwebui === 'rag');
  assert.ok(atlas.LEGACY_ALIASES.opencode === 'agenthub');
  assert.ok(atlas.LEGACY_ALIASES.n8n === 'workflow');
  for (const [legacy, canonical] of Object.entries(atlas.LEGACY_ALIASES)) {
    assert.equal(typeof legacy, 'string');
    assert.equal(typeof canonical, 'string');
    assert.notEqual(legacy, '');
    assert.notEqual(canonical, '');
  }
});

test('createNodeModel parses dataset, labels, tools, boundary and failure metadata', () => {
  const model = atlas.createNodeModel([nodeElement()]);
  assert.deepEqual(model, {
    workflow: {
      node: 'workflow',
      layer: 'automation',
      position: 2,
      title: 'Workflow engine',
      subtitle: 'ingest · route · enrich',
      description: 'Workflows ingest and route content.',
      tools: ['n8n', 'ETL', 'Routing'],
      boundary: 'Bounded by policy.',
      failure: 'Runs are retryable.',
      external: false
    }
  });
});

test('createNodeModel coerces positions, drops empty tools and detects external boundary nodes', () => {
  const model = atlas.createNodeModel([
    nodeElement({ node: 'a', position: '01', tools: 'one|two|three' }),
    nodeElement({ node: 'b', position: '0', tools: '' }),
    nodeElement({ node: 'models', layer: 'intelligence', position: '4', external: true, title: 'External model APIs' })
  ]);
  assert.equal(model.a.position, 1);
  assert.equal(model.b.position, 0);
  assert.deepEqual(model.a.tools, ['one', 'two', 'three']);
  assert.deepEqual(model.b.tools, []);
  assert.equal(model.models.external, true);
  assert.equal(model.a.external, false);
  assert.equal(model.models.title, 'External model APIs');
});

test('createNodeModel keeps document order and handles empty input', () => {
  const model = atlas.createNodeModel([
    nodeElement({ node: 'first' }),
    nodeElement({ node: 'second' })
  ]);
  assert.deepEqual(Object.keys(model), ['first', 'second']);
  assert.deepEqual(atlas.createNodeModel([]), {});
});

test('createNodeModel falls back to the node id when labels are missing', () => {
  const element = {
    dataset: { node: 'bare', layer: 'trust', position: '1', tools: '', description: '', boundary: '', failure: '' },
    querySelector() { return null; }
  };
  const model = atlas.createNodeModel([element]);
  assert.equal(model.bare.title, 'bare');
  assert.equal(model.bare.subtitle, '');
  assert.equal(model.bare.external, false);
});

test('createOrder follows DOM order', () => {
  const elements = ORDER_19.map(node => nodeElement({ node }));
  assert.deepEqual(atlas.createOrder(elements), ORDER_19);
  assert.deepEqual(atlas.createOrder([]), []);
});

test('createEdgeModel parses logical edges and defaults kind to flow', () => {
  const edges = atlas.createEdgeModel([
    edgeElement(),
    edgeElement({ edge: 'human-workspace', from: 'human', to: 'workspace', dir: 'both' }),
    edgeElement({ edge: 'agenthub-models', kind: 'boundary', from: 'agenthub', to: 'models' })
  ]);
  assert.deepEqual(edges, [
    { id: 'agenthub-tools', from: 'agenthub', to: 'tools', kind: 'flow', both: false },
    { id: 'human-workspace', from: 'human', to: 'workspace', kind: 'flow', both: true },
    { id: 'agenthub-models', from: 'agenthub', to: 'models', kind: 'boundary', both: false }
  ]);
  assert.deepEqual(atlas.createEdgeModel([]), []);
});

test('hasNode is safe against prototype keys', () => {
  const nodes = { workflow: { layer: 'automation' } };
  assert.equal(atlas.hasNode(nodes, 'workflow'), true);
  assert.equal(atlas.hasNode(nodes, 'toString'), false);
  assert.equal(atlas.hasNode(nodes, '__proto__'), false);
  assert.equal(atlas.hasNode(nodes, 'constructor'), false);
  assert.equal(atlas.hasNode(nodes, 'missing'), false);
});

test('adjacentId walks the ordered model cyclically', () => {
  assert.equal(atlas.adjacentId(ORDER_19, 'human', 1), 'workspace');
  assert.equal(atlas.adjacentId(ORDER_19, 'human', -1), 'recovery');
  assert.equal(atlas.adjacentId(ORDER_19, 'recovery', 1), 'human');
  assert.equal(atlas.adjacentId(ORDER_19, 'missing', 1), null);
  assert.equal(atlas.adjacentId([], 'human', 1), null);
  assert.equal(atlas.adjacentId(['only'], 'only', 1), 'only');
});

test('layer counts match the 19 capability model', () => {
  const nodes = fullModel();
  assert.equal(atlas.layerCount(nodes, ORDER_19), 5);
  assert.equal(atlas.countByLayer(nodes, ORDER_19, 'surfaces'), 3);
  assert.equal(atlas.countByLayer(nodes, ORDER_19, 'agency'), 3);
  assert.equal(atlas.countByLayer(nodes, ORDER_19, 'intelligence'), 4);
  assert.equal(atlas.countByLayer(nodes, ORDER_19, 'automation'), 3);
  assert.equal(atlas.countByLayer(nodes, ORDER_19, 'trust'), 6);
  assert.equal(atlas.countByLayer(nodes, ORDER_19, 'missing'), 0);
});

test('defaultMeta reports capability, layer and trust control totals', () => {
  const nodes = fullModel();
  assert.deepEqual(atlas.defaultMeta(nodes, ORDER_19), ['19 capabilities', '5 layers', '6 trust controls']);
  const single = { only: { layer: 'trust' } };
  assert.deepEqual(atlas.defaultMeta(single, ['only']), ['1 capability', '1 layer', '1 trust control']);
  assert.deepEqual(atlas.defaultMeta({}, []), ['0 capabilities', '0 layers', '0 trust controls']);
});

test('selectRelated returns active edges and distinct neighbour nodes', () => {
  const edges = [
    { id: 'e1', from: 'agenthub', to: 'tools' },
    { id: 'e2', from: 'rag', to: 'agenthub' },
    { id: 'e3', from: 'gate', to: 'human' },
    { id: 'e4', from: 'human', to: 'workspace' }
  ];
  const result = atlas.selectRelated(edges, 'agenthub');
  assert.deepEqual(result.edges, ['e1', 'e2']);
  assert.deepEqual(result.nodes, ['tools', 'rag']);
  assert.deepEqual(atlas.selectRelated(edges, 'missing'), { edges: [], nodes: [] });
});

test('selectRelated keeps a shared neighbour once', () => {
  const edges = [
    { id: 'a', from: 'rag', to: 'vector' },
    { id: 'b', from: 'workflow', to: 'vector' }
  ];
  const result = atlas.selectRelated(edges, 'vector');
  assert.deepEqual(result.edges, ['a', 'b']);
  assert.deepEqual(result.nodes, ['rag', 'workflow']);
});

test('nodeIdFromHash parses current deep links and legacy v6 aliases', () => {
  const nodes = fullModel();
  assert.equal(atlas.nodeIdFromHash('#atlas-rag', nodes), 'rag');
  assert.equal(atlas.nodeIdFromHash('#atlas-openwebui', nodes), 'rag');
  assert.equal(atlas.nodeIdFromHash('#atlas-models', nodes), 'models');
  assert.equal(atlas.nodeIdFromHash('#map-openwebui', nodes), 'rag');
  assert.equal(atlas.nodeIdFromHash('#map-opencode', nodes), 'agenthub');
  assert.equal(atlas.nodeIdFromHash('#map-n8n', nodes), 'workflow');
  assert.equal(atlas.nodeIdFromHash('#map-network', nodes), 'identity');
  assert.equal(atlas.nodeIdFromHash('#atlas-identity', nodes), 'identity');
});

test('nodeIdFromHash rejects unknown, malformed and prototype-pollution hashes', () => {
  const nodes = fullModel();
  for (const hash of ['', '#', '#atlas-', '#atlas-missing', '#map-missing', '#atlas-toString', '#atlas-__proto__', '#atlas-constructor', 'atlas-rag', '#other-rag', '#atlas-rag-extra!', null, undefined]) {
    assert.equal(atlas.nodeIdFromHash(hash, nodes), null, `hash ${String(hash)} should be rejected`);
  }
  const hostile = { rag: { layer: 'intelligence' } };
  assert.equal(atlas.nodeIdFromHash('#atlas-__proto__', hostile), null);
  assert.equal(atlas.nodeIdFromHash('#map-toString', hostile), null);
});

test('nodeHash returns a canonical atlas fragment', () => {
  assert.equal(atlas.nodeHash('rag'), '#atlas-rag');
  assert.equal(atlas.nodeHash('systems'), '#atlas-systems');
});
