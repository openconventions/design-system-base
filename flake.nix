{
  description = "Open Conventions: design-system base";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "aarch64-darwin"
      ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    let
      # The pinned Terrazzo of ds.py (package-lock.json), built without `npm ci` and offline
      terrazzo = pkgs: import ./nix/terrazzo.nix { inherit pkgs; };
    in
    {
      packages = forAll (pkgs: {
        terrazzo = terrazzo pkgs;
      });
      checks = forAll (pkgs: {
        terrazzo = terrazzo pkgs;
      });
      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          # ds.py takes Terrazzo from here; scripts/check links it as node_modules for the tests
          DS_NODE_MODULES = "${terrazzo pkgs}/node_modules";
          packages = [
            pkgs.git
            pkgs.gh
            # Vendoring the release of common (vendir sync)
            pkgs.vendir
            (pkgs.python3.withPackages (ps: [ ps.jsonschema ]))
            # Token conversion (Terrazzo, pinned in package-lock.json)
            pkgs.nodejs
            # The check gate (scripts/check)
            pkgs.reuse
            pkgs.editorconfig-checker
            pkgs.markdownlint-cli2
            pkgs.lychee
            pkgs.typos
            pkgs.check-jsonschema
            pkgs.nixfmt
          ];
        };
      });
      formatter = forAll (pkgs: pkgs.nixfmt);
    };
}
