# The Terrazzo that ds.py pins in package-lock.json, as a Nix derivation, so `ds.py check` and
# `ds.py build --check` run without `ds.py install` and without network, for example in
# `nix flake check`. Point DS_NODE_MODULES at its node_modules (docs/reference-tool.md):
#
#   terrazzo = import ./external/design-system-base/nix/terrazzo.nix { inherit pkgs; };
#   DS_NODE_MODULES = "${terrazzo}/node_modules";
{
  pkgs,
  # The folder with package.json and package-lock.json: the base, or its vendored release.
  base ? ./..,
}:
pkgs.importNpmLock.buildNodeModules {
  npmRoot = base;
  inherit (pkgs) nodejs;
  derivationArgs = {
    pname = "design-system-base-terrazzo";
    # The hook installs with --ignore-scripts, then runs `npm rebuild`; no install scripts there
    # either, as with `npm ci --ignore-scripts` of `ds.py install`.
    npmRebuildFlags = [ "--ignore-scripts" ];
  };
}
