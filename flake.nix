{
  description = "Portable dotfiles and development tools";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    home-manager.url = "github:nix-community/home-manager";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs = { nixpkgs, home-manager, ... }:
    let
      systems = [ "aarch64-darwin" "aarch64-linux" "x86_64-linux" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f system nixpkgs.legacyPackages.${system});
      # Machine identity lives in ~/.config/nix/local outside this public repo,
      # so check evaluation with synthetic user settings.
      evaluateHome = system: identity: home-manager.lib.homeManagerConfiguration {
        pkgs = import nixpkgs {
          inherit system;
          config.allowUnfree = true;
        };
        modules = [
          ./nix/home
          ({ ... }: {
            home.username = "example";
            home.homeDirectory = "/homeless-shelter";
            dotfiles.user = identity;
          })
        ];
      };
      testIdentity = { name = "Example"; email = "example@example.invalid"; };
      homes = nixpkgs.lib.genAttrs systems (target: evaluateHome target testIdentity);
    in {
      packages = forAllSystems (_: pkgs: import ./nix/packages.nix { inherit pkgs; });
      overlays.default = final: _prev: import ./nix/packages.nix { pkgs = final; };
      homeManagerModules.default = ./nix/home;
      checks = forAllSystems (system: pkgs:
        let
          # Force drvPath across all target systems to verify cross-platform evaluation without building foreign derivations.
          activationPaths = map (target: homes.${target}.activationPackage.drvPath) systems;
          missingName = builtins.tryEval (evaluateHome system { email = testIdentity.email; }).config.programs.jujutsu.settings.user.name;
          missingEmail = builtins.tryEval (evaluateHome system { name = testIdentity.name; }).config.programs.jujutsu.settings.user.email;
          actualIdentity = homes.${system}.config.programs.jujutsu.settings.user;
        in {
          cross-platform-evaluation = assert builtins.deepSeq activationPaths true;
            assert actualIdentity.name == testIdentity.name && actualIdentity.email == testIdentity.email;
            pkgs.runCommand "dotfiles-cross-platform-evaluation" { } "touch $out";
          missing-user-identity-fails = assert !missingName.success && !missingEmail.success;
            pkgs.runCommand "dotfiles-missing-user-identity-fails" { } "touch $out";
        });
    };
}
