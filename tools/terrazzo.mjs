// Terrazzo side of tools/ds.py. The configurations ds.py generates import this module, so it has
// no imports of its own: everything from node_modules is passed in by the generated configuration.

/** Every combination of modifier contexts, the first modifier varying slowest. */
function permutationsOf(modifiers) {
  return Object.entries(modifiers).reduce(
    (inputs, [name, modifier]) =>
      inputs.flatMap((input) => modifier.contexts.map((context) => ({ ...input, [name]: context }))),
    [{}],
  );
}

/**
 * Writes the semantic tokens of every permutation, aliases resolved, as JSON. The semantic tier is
 * what the resolver's set `semantic` declares, plus what its modifier contexts declare that no
 * other set does; every other set (brand, primitives) and a modifier context that overrides it
 * only feeds references. Tokens under a primitive category (`color`, the brand release's
 * palette, contexts and roles) are primitive wherever they are declared, so a `brand` modifier
 * can switch to a brand with another palette.
 */
export function resolvedPlugin({
  filename = "resolved.json",
  semanticSet = "semantic",
  primitiveCategories = ["color"],
} = {}) {
  return {
    name: "ds-resolved",
    async build({ resolver, outputFile }) {
      const modifiers = Object.fromEntries(
        Object.entries(resolver.source.modifiers ?? {}).map(([name, modifier]) => [
          name,
          { contexts: Object.keys(modifier.contexts ?? {}), default: modifier.default ?? null },
        ]),
      );
      const sets = Object.keys(resolver.source.sets ?? {});
      const others = sets.filter((name) => name !== semanticSet);
      const primitiveCategory = (id) => primitiveCategories.includes(id.split(".")[0]);
      const ids = (input, options) =>
        Object.keys(resolver.apply(input, { ...options, resolveAliases: false }));
      const permutations = permutationsOf(modifiers).map((input) => {
        const all = resolver.apply(input);
        const primitive = new Set(others.length ? ids(input, { sets: others, modifiers: [] }) : []);
        const semantic = new Set([
          ...(sets.includes(semanticSet) ? ids(input, { sets: [semanticSet], modifiers: [] }) : []),
          ...ids(input, { sets: [], modifiers: Object.keys(modifiers) }).filter(
            (id) => !primitive.has(id),
          ),
        ]);
        const tokens = {};
        for (const id of [...semantic].filter((id) => !primitiveCategory(id)).sort()) {
          const { $type, $value, $description, $deprecated } = all[id];
          tokens[id] = {
            $type,
            $value,
            ...($description ? { $description } : {}),
            ...($deprecated ? { $deprecated } : {}),
          };
        }
        return { input, tokens };
      });
      outputFile(filename, `${JSON.stringify({ sets, modifiers, permutations }, null, 2)}\n`);
    },
  };
}

/** The token variable a declaration belongs to: its own, or the one a part such as -font-size extends. */
function variableOf(name, comments) {
  while (name && !(name in comments)) {
    name = name.slice(0, Math.max(name.lastIndexOf("-"), 0));
  }
  return name;
}

/**
 * One declaration as Terrazzo writes it. A value holds no line break, brace, semicolon, comment or
 * quote outside a closed string: any of them would end the declaration early or swallow the next.
 */
const DECLARATION = /^--[\w-]+: (?:"[^"\\]*"|\/(?!\*)|[^"'{};\\/])+;$/;

/**
 * Wraps the declarations of one permutation in the rule ds.py computed for it. The comments are the
 * token's own description and deprecation, in the rule with comments and once per token.
 */
function prepare(entry, contents, comments) {
  let last = "";
  const lines = contents
    .split("\n")
    .map((line) => line.trim())
    .flatMap((line) => {
      // Terrazzo also passes //css// to find the indentation.
      if (line !== "//css//" && !DECLARATION.test(line)) {
        throw new Error(`CSS cannot hold this value of a token: ${line}`);
      }
      const token = entry.comments ? variableOf(line.split(":")[0], comments) : "";
      const notes = token && token !== last ? comments[token].map((note) => `/* ${note} */`) : [];
      last = token;
      return [...notes, line];
    });
  if (entry.scheme) {
    lines.unshift(`color-scheme: ${entry.scheme};`);
  }
  const indent = entry.media.length ? "    " : "  ";
  let rule = `:where(${entry.selectors.join(", ")}) {\n${lines.map((l) => indent + l).join("\n")}\n`;
  rule += entry.media.length ? "  }" : "}";
  if (entry.media.length) {
    rule = `@media ${entry.media.join(" and ")} {\n  ${rule}\n}`;
  }
  return `/* ${entry.label} */\n${rule}`;
}

/**
 * The plugin @terrazzo/plugin-css without its own comments. It writes a $description as it is, so one
 * with several lines or a comment end would leave the comment and become a declaration; and it gives a
 * token that others refer to the description of the referring one.
 */
export function withoutComments(plugin) {
  const meta = { "plugin-css": { description: "" } };
  return {
    ...plugin,
    transform: (context) =>
      plugin.transform({
        ...context,
        setTransform: (id, params) =>
          context.setTransform(id, { ...params, meta: { ...params.meta, ...meta } }),
      }),
  };
}

/**
 * Options of @terrazzo/plugin-css: only semantic tokens, values written out (no var() references
 * to primitives), one rule per permutation and media condition in the order ds.py gives, and
 * `comments` as {variable name: [comment texts]}.
 */
export function cssOptions({ prefix, ids, entries, comments = {} }, transformCSSValue) {
  return {
    filename: "tokens.css",
    include: ids,
    variableName: (token) => `--${prefix}-${token.id.replaceAll(".", "-")}`,
    transform: (token, options) =>
      transformCSSValue(
        { ...token, aliasOf: undefined, aliasChain: undefined, partialAliasOf: undefined },
        options,
      ),
    permutations: entries.map((entry) => ({
      input: entry.input,
      ...(entry.include ? { include: entry.include } : {}),
      prepare: (contents) => prepare(entry, contents, comments),
    })),
  };
}
