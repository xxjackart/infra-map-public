(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.InfraAtlas = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  const LAYER_NAMES = {
    surfaces: 'SURFACES',
    agency: 'AGENCY',
    intelligence: 'INTELLIGENCE',
    automation: 'AUTOMATION',
    trust: 'TRUST'
  };

  const LAYER_COLORS = {
    surfaces: '#efb562',
    agency: '#ff8b70',
    intelligence: '#6bd5e6',
    automation: '#8ad9a8',
    trust: '#9db7ff'
  };

  const LAYER_ORDER = ['surfaces', 'agency', 'intelligence', 'automation', 'trust'];

  // Old v6.2 deep links keep working after the redesign.
  const LEGACY_ALIASES = {
    n8n: 'workflow',
    openwebui: 'rag',
    qdrant: 'vector',
    opencode: 'agenthub',
    mcp: 'tools',
    decisions: 'gate',
    outcomes: 'surfaces',
    network: 'identity',
    caddy: 'edge',
    infisical: 'secrets'
  };

  const HASH_PATTERN = /^#(?:atlas-|map-)([a-z0-9-]+)$/;
  const hasOwn = (object, key) => Object.prototype.hasOwnProperty.call(object, key);

  function createNodeModel(elements) {
    return Object.fromEntries(elements.map(element => {
      const data = element.dataset;
      const strong = element.querySelector('strong');
      const small = element.querySelector('small');
      return [data.node, {
        node: data.node,
        layer: data.layer,
        position: Number(data.position),
        title: strong ? strong.textContent : data.node,
        subtitle: small ? small.textContent : '',
        description: data.description || '',
        tools: (data.tools || '').split('|').filter(Boolean),
        boundary: data.boundary || '',
        failure: data.failure || '',
        external: Boolean(element.classList && element.classList.contains('node-external'))
      }];
    }));
  }

  function createOrder(elements) {
    return elements.map(element => element.dataset.node);
  }

  function createEdgeModel(elements) {
    return elements.map(element => ({
      id: element.dataset.edge,
      from: element.dataset.from,
      to: element.dataset.to,
      kind: element.dataset.kind || 'flow',
      both: element.dataset.dir === 'both'
    }));
  }

  function hasNode(nodes, id) {
    return hasOwn(nodes, id);
  }

  function adjacentId(order, id, delta) {
    const index = order.indexOf(id);
    if (index < 0 || !order.length) return null;
    return order[(index + delta + order.length) % order.length];
  }

  function layerCount(nodes, order) {
    return new Set(order.map(id => nodes[id] && nodes[id].layer).filter(Boolean)).size;
  }

  function countByLayer(nodes, order, layer) {
    return order.filter(id => nodes[id] && nodes[id].layer === layer).length;
  }

  function defaultMeta(nodes, order) {
    const total = order.length;
    const layers = layerCount(nodes, order);
    const trust = countByLayer(nodes, order, 'trust');
    return [
      `${total} ${total === 1 ? 'capability' : 'capabilities'}`,
      `${layers} ${layers === 1 ? 'layer' : 'layers'}`,
      `${trust} trust ${trust === 1 ? 'control' : 'controls'}`
    ];
  }

  function selectRelated(edges, id) {
    const active = [];
    const related = new Set();
    for (const edge of edges) {
      if (edge.from === id || edge.to === id) {
        active.push(edge.id);
        if (edge.from !== id) related.add(edge.from);
        if (edge.to !== id) related.add(edge.to);
      }
    }
    related.delete(id);
    return { edges: active, nodes: [...related] };
  }

  function nodeIdFromHash(hash, nodes, aliases = LEGACY_ALIASES) {
    const match = HASH_PATTERN.exec(String(hash || ''));
    if (!match) return null;
    let id = match[1];
    if (!hasNode(nodes, id)) {
      if (aliases && hasOwn(aliases, id)) id = aliases[id];
      else return null;
    }
    return hasNode(nodes, id) ? id : null;
  }

  function nodeHash(id) {
    return `#atlas-${id}`;
  }

  return {
    LAYER_NAMES,
    LAYER_COLORS,
    LAYER_ORDER,
    LEGACY_ALIASES,
    createNodeModel,
    createOrder,
    createEdgeModel,
    hasNode,
    adjacentId,
    layerCount,
    countByLayer,
    defaultMeta,
    selectRelated,
    nodeIdFromHash,
    nodeHash
  };
});

if (typeof document !== 'undefined') {
  const InfraAtlas = globalThis.InfraAtlas;
  const nodeElements = [...document.querySelectorAll('.node')];
  const edgeElements = [...document.querySelectorAll('.edge')];
  const NODES = InfraAtlas.createNodeModel(nodeElements);
  const ORDER = InfraAtlas.createOrder(nodeElements);
  const EDGES = InfraAtlas.createEdgeModel(edgeElements);
  const { LAYER_NAMES, LAYER_COLORS, LEGACY_ALIASES } = InfraAtlas;
  const shell = document.getElementById('atlas-shell');
  const viewport = document.getElementById('atlas-viewport');
  const resetButton = document.getElementById('atlas-reset');
  const status = document.getElementById('atlas-status');
  const viewButtons = [...document.querySelectorAll('.view-btn')];
  const edgeLabels = [...document.querySelectorAll('.edge-label')];
  const panHint = document.querySelector('.map-pan-hint');
  const detailIcon = document.getElementById('detail-icon');
  const detailKicker = document.getElementById('detail-kicker');
  const detailTitle = document.getElementById('detail-title');
  const detailDescription = document.getElementById('detail-description');
  const detailTools = document.getElementById('detail-tools');
  const detailBoundary = document.getElementById('detail-boundary');
  const detailFailure = document.getElementById('detail-failure');
  const previousButton = document.getElementById('detail-prev');
  const nextButton = document.getElementById('detail-next');
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const SCROLL_BEHAVIOR = reduceMotion ? 'auto' : 'smooth';
  const DEFAULT = {
    icon: detailIcon.cloneNode(true),
    kicker: detailKicker.textContent,
    title: detailTitle.textContent,
    description: detailDescription.textContent,
    boundary: detailBoundary.textContent,
    failure: detailFailure.textContent,
    tools: [...detailTools.childNodes].map(node => node.cloneNode(true))
  };
  let selectedId = null;
  let currentView = 'system';

  function makeChip(text) {
    const chip = document.createElement('span');
    chip.textContent = text;
    return chip;
  }

  function updatePanHint() {
    if (!panHint) return;
    panHint.style.display = viewport.scrollWidth > viewport.clientWidth + 1 ? 'inline' : 'none';
  }

  if ('ResizeObserver' in window) new ResizeObserver(updatePanHint).observe(viewport);
  else window.addEventListener('resize', updatePanHint);
  updatePanHint();

  function ensureVisible(element) {
    const view = viewport.getBoundingClientRect();
    const box = element.getBoundingClientRect();
    const margin = 24;
    if (box.left < view.left + margin) scrollViewportBy(box.left - (view.left + margin) - margin);
    else if (box.right > view.right - margin) scrollViewportBy(box.right - (view.right - margin) + margin);
  }

  function scrollViewportBy(delta) {
    viewport.scrollLeft += delta;
  }

  function setStatusForView() {
    status.style.color = '';
    status.dataset.layer = '';
    status.textContent = currentView === 'trust'
      ? 'Trust boundary · cross-cutting controls + external exception'
      : 'All layers · select a capability';
  }

  function updateView(view) {
    if (view !== 'system' && view !== 'trust') return;
    currentView = view;
    shell.classList.toggle('view-trust', view === 'trust');
    viewButtons.forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.view === view));
    });
    if (!selectedId) setStatusForView();
  }

  function selectNode(id, options = {}) {
    if (!InfraAtlas.hasNode(NODES, id)) return false;
    const node = NODES[id];
    const relations = InfraAtlas.selectRelated(EDGES, id);
    const related = new Set(relations.nodes);
    const activeEdges = new Set(relations.edges);
    const color = LAYER_COLORS[node.layer];
    selectedId = id;
    shell.classList.add('has-focus');

    nodeElements.forEach(element => {
      const nodeId = element.dataset.node;
      const active = nodeId === id;
      const isRelated = related.has(nodeId) && !active;
      element.classList.toggle('is-selected', active);
      element.classList.toggle('is-related', isRelated);
      element.setAttribute('aria-pressed', String(active));
      if (active && options.ensureMapVisible !== false) ensureVisible(element);
    });

    edgeElements.forEach(element => {
      const active = activeEdges.has(element.dataset.edge);
      element.classList.toggle('is-active', active);
      if (active) element.style.setProperty('--edge-active', color);
    });
    edgeLabels.forEach(label => label.classList.toggle('is-active', activeEdges.has(label.dataset.edge)));

    status.textContent = `${LAYER_NAMES[node.layer]} · ${node.title} · ${node.position}/${InfraAtlas.countByLayer(NODES, ORDER, node.layer)}`;
    status.dataset.layer = node.layer;
    status.style.color = color;

    const sourceIcon = document.querySelector(`[data-node="${id}"] .node-icon`);
    if (sourceIcon) detailIcon.replaceChildren(sourceIcon.cloneNode(true));
    detailKicker.textContent = `${LAYER_NAMES[node.layer]} / ${node.subtitle}`;
    detailKicker.style.color = color;
    detailTitle.textContent = node.title;
    detailDescription.textContent = node.description;
    detailBoundary.textContent = node.boundary;
    detailFailure.textContent = node.failure;
    detailTools.replaceChildren(...node.tools.map(makeChip));

    const previousId = InfraAtlas.adjacentId(ORDER, id, -1);
    const nextId = InfraAtlas.adjacentId(ORDER, id, 1);
    previousButton.disabled = false;
    nextButton.disabled = false;
    previousButton.textContent = `← ${NODES[previousId].title}`;
    nextButton.textContent = `${NODES[nextId].title} →`;
    resetButton.disabled = false;

    if (options.updateHash !== false) history.replaceState(null, '', InfraAtlas.nodeHash(id));
    if (options.scrollDetail) document.getElementById('atlas-detail').scrollIntoView({ behavior: SCROLL_BEHAVIOR, block: 'nearest' });
    return true;
  }

  function resetAtlas() {
    selectedId = null;
    viewport.scrollLeft = 0;
    shell.classList.remove('has-focus');
    nodeElements.forEach(element => {
      element.classList.remove('is-selected', 'is-related');
      element.setAttribute('aria-pressed', 'false');
    });
    edgeElements.forEach(element => {
      element.classList.remove('is-active');
      element.style.removeProperty('--edge-active');
    });
    edgeLabels.forEach(label => label.classList.remove('is-active'));
    detailIcon.replaceChildren(DEFAULT.icon.cloneNode(true));
    detailKicker.textContent = DEFAULT.kicker;
    detailKicker.style.color = '';
    detailTitle.textContent = DEFAULT.title;
    detailDescription.textContent = DEFAULT.description;
    detailBoundary.textContent = DEFAULT.boundary;
    detailFailure.textContent = DEFAULT.failure;
    detailTools.replaceChildren(...DEFAULT.tools.map(node => node.cloneNode(true)));
    previousButton.disabled = true;
    nextButton.disabled = true;
    previousButton.textContent = '← Previous';
    nextButton.textContent = 'Next station →';
    resetButton.disabled = true;
    updateView('system');
    if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  }

  nodeElements.forEach(element => {
    element.addEventListener('click', () => selectNode(element.dataset.node));
  });

  viewButtons.forEach(button => {
    button.addEventListener('click', () => updateView(button.dataset.view));
  });

  resetButton.addEventListener('click', resetAtlas);

  previousButton.addEventListener('click', () => {
    if (!selectedId) return;
    selectNode(InfraAtlas.adjacentId(ORDER, selectedId, -1));
  });

  nextButton.addEventListener('click', () => {
    if (!selectedId) return;
    selectNode(InfraAtlas.adjacentId(ORDER, selectedId, 1));
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && selectedId) resetAtlas();
  });

  function applyHash() {
    const id = InfraAtlas.nodeIdFromHash(location.hash, NODES, LEGACY_ALIASES);
    if (id) selectNode(id, { updateHash: false });
  }

  window.addEventListener('hashchange', applyHash);
  applyHash();

  // Reveal-on-scroll for editorial sections. Everything stays visible without JS or motion.
  const revealItems = [...document.querySelectorAll('[data-reveal]')];
  if (!('IntersectionObserver' in window) || reduceMotion) {
    revealItems.forEach(item => item.classList.add('is-visible'));
  } else {
    const observer = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -6% 0px' });
    revealItems.forEach(item => observer.observe(item));
  }
}
