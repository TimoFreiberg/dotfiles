{ pkgs }:
{
  lavish-axi = pkgs.buildNpmPackage {
    pname = "lavish-axi";
    version = (builtins.fromJSON (builtins.readFile ./lavish-axi/package.json)).version;
    src = ./lavish-axi;
    npmDepsHash = "sha256-sOf1J60acMt73lAMPC+mzRwCMgdTkRbiTyFQFGHN12M=";
    npmFlags = [ "--ignore-scripts" ];
    dontNpmBuild = true;
    nativeBuildInputs = [ pkgs.makeWrapper ];
    installPhase = ''
      runHook preInstall
      mkdir -p "$out/lib/lavish-axi" "$out/bin"
      cp -r package.json node_modules "$out/lib/lavish-axi/"
      makeWrapper "${pkgs.nodejs}/bin/node" "$out/bin/lavish-axi" \
        --add-flags "$out/lib/lavish-axi/node_modules/lavish-axi/dist/cli.mjs"
      runHook postInstall
    '';
    meta = {
      description = "Lavish CLI for interactive HTML artifacts";
      homepage = "https://github.com/kunchenguid/lavish-axi";
      mainProgram = "lavish-axi";
    };
  };
}
