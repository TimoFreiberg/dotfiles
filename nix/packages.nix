{ pkgs }:
let
  # Prefer gitignored releases.lock.json (written by nix/update-releases and included via path: inputs) over tracked defaults.
  releasesFile = if builtins.pathExists ./releases.lock.json then ./releases.lock.json else ./releases.json;
  releases = builtins.fromJSON (builtins.readFile releasesFile);
  system = pkgs.stdenv.hostPlatform.system;
  jcwTargets = {
    aarch64-darwin = "aarch64-apple-darwin";
    aarch64-linux = "aarch64-unknown-linux-gnu";
    x86_64-linux = "x86_64-unknown-linux-gnu";
  };
in
{
  jcw = pkgs.stdenvNoCC.mkDerivation {
    pname = "jcw";
    version = releases.jcw.version;
    src = pkgs.fetchurl {
      url = "https://github.com/TimoFreiberg/jj-conflict-workspace/releases/download/v${releases.jcw.version}/jcw-v${releases.jcw.version}-${jcwTargets.${system}}.tar.gz";
      sha256 = releases.jcw.sha256.${system};
    };
    dontUnpack = true;
    nativeBuildInputs = pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.autoPatchelfHook ];
    buildInputs = pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.stdenv.cc.cc.lib ];
    installPhase = ''
      runHook preInstall
      mkdir -p "$out/bin"
      tar -xzf "$src" -C "$out/bin" jcw
      chmod 755 "$out/bin/jcw"
      runHook postInstall
    '';
    meta = {
      description = "CLI tool that offers coding agents a more convenient view on jj conflicts";
      homepage = "https://github.com/TimoFreiberg/jj-conflict-workspace";
      license = pkgs.lib.licenses.mit;
      mainProgram = "jcw";
    };
  };
  lavish-hub = pkgs.stdenvNoCC.mkDerivation {
    pname = "lavish-hub";
    version = releases."lavish-hub".version;
    src = pkgs.fetchurl {
      url = "https://github.com/TimoFreiberg/lavish-hub/releases/download/v${releases."lavish-hub".version}/lavish-hub.tgz";
      sha256 = releases."lavish-hub".sha256;
    };
    nativeBuildInputs = [ pkgs.makeWrapper ];
    dontConfigure = true;
    dontBuild = true;
    dontFixup = true;
    installPhase = ''
      runHook preInstall
      mkdir -p "$out/lib/lavish-hub" "$out/bin"
      cp -r . "$out/lib/lavish-hub/"
      makeWrapper "${pkgs.nodejs}/bin/node" "$out/bin/lavish-hub" \
        --add-flags "$out/lib/lavish-hub/bin/lavish-hub"
      runHook postInstall
    '';
    meta = {
      description = "Workspace review hub for Lavish artifacts and jj diffs";
      homepage = "https://github.com/TimoFreiberg/lavish-hub";
      license = pkgs.lib.licenses.mit;
      mainProgram = "lavish-hub";
    };
  };
  lavish-axi = pkgs.buildNpmPackage {
    pname = "lavish-axi";
    version = (builtins.fromJSON (builtins.readFile ./lavish-axi/package.json)).version;
    src = ./lavish-axi;
    npmDepsHash = "sha256-Avn2nXfCvNOxttokkHN8JRpzXJ4TLIX9xFmnmDBdhYw=";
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
