'use strict';

/**
 * Bounded context dependency DAG for apps/api.
 * Keys are module names under src/modules/<context>; values are upstream contexts
 * whose public barrel (index.ts) this context may import.
 */
const CONTEXT_MAP = {
  health: [],
};

/**
 * Throws if the context map references an unknown context or contains a cycle.
 * @param {Record<string, readonly string[]>} map
 * @returns {string[]}
 */
function assertAcyclic(map) {
  const order = [];
  const state = new Map();

  const visit = (context, trail) => {
    if (!Object.hasOwn(map, context)) {
      throw new Error(`Unknown context "${context}" referenced from ${trail.at(-1) ?? 'root'}`);
    }
    if (state.get(context) === 'done') return;
    if (state.get(context) === 'visiting') {
      throw new Error(`Context cycle: ${[...trail, context].join(' -> ')}`);
    }
    state.set(context, 'visiting');
    for (const upstream of map[context]) {
      visit(upstream, [...trail, context]);
    }
    state.set(context, 'done');
    order.push(context);
  };

  for (const context of Object.keys(map)) {
    visit(context, []);
  }
  return order;
}

module.exports = { CONTEXT_MAP, assertAcyclic };
