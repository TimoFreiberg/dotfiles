{ pkgs, releasesFile ? ./releases.json }:
let
  releases = builtins.fromJSON (builtins.readFile releasesFile);
  system = pkgs.stdenv.hostPlatform.system;
  jcwTargets = {
    aarch64-darwin = "aarch64-apple-darwin";
    aarch64-linux = "aarch64-unknown-linux-gnu";
    x86_64-linux = "x86_64-unknown-linux-gnu";
  };
  jjTargets = {
    aarch64-darwin = "aarch64-apple-darwin";
    aarch64-linux = "aarch64-unknown-linux-musl";
    x86_64-linux = "x86_64-unknown-linux-musl";
  };
  polytokenTargets = {
    aarch64-darwin = "macos-arm64";
    aarch64-linux = "linux-arm64";
    x86_64-linux = "linux-amd64";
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
  jj =
    if releases ? jj then
      pkgs.stdenvNoCC.mkDerivation {
        pname = "jj";
        version = releases.jj.version;
        src = pkgs.fetchurl {
          url = "https://github.com/jj-vcs/jj/releases/download/v${releases.jj.version}/jj-v${releases.jj.version}-${jjTargets.${system}}.tar.gz";
          sha256 = releases.jj.sha256.${system};
        };
        dontUnpack = true;
        dontConfigure = true;
        dontBuild = true;
        dontFixup = true;
        installPhase = ''
          runHook preInstall
          mkdir -p "$out/bin"
          tar -xzf "$src" -C "$out/bin" ./jj
          chmod 755 "$out/bin/jj"
        '' + pkgs.lib.optionalString (pkgs.stdenv.buildPlatform.canExecute pkgs.stdenv.hostPlatform) ''
          export HOME="$TMPDIR"
          mkdir -p \
            "$out/share/fish/vendor_completions.d" \
            "$out/share/bash-completion/completions" \
            "$out/share/zsh/site-functions" \
            "$out/share/man"
          COMPLETE=fish "$out/bin/jj" > "$out/share/fish/vendor_completions.d/jj.fish"
          COMPLETE=bash "$out/bin/jj" > "$out/share/bash-completion/completions/jj.bash"
          COMPLETE=zsh "$out/bin/jj" > "$out/share/zsh/site-functions/_jj"
          "$out/bin/jj" util install-man-pages "$out/share/man"
        '' + ''
          runHook postInstall
        '';
        meta = {
          description = "Git-compatible DVCS that is both simple and powerful";
          homepage = "https://github.com/jj-vcs/jj";
          license = pkgs.lib.licenses.asl20;
          mainProgram = "jj";
        };
      }
    else
      pkgs.jujutsu;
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
  polytoken = pkgs.stdenvNoCC.mkDerivation {
    pname = "polytoken";
    version = releases.polytoken.version;
    src = pkgs.fetchurl {
      url = "https://dl.polytoken.dev/${releases.polytoken.version}/${polytokenTargets.${system}}/polytoken";
      sha256 = releases.polytoken.sha256.${system};
    };
    dontUnpack = true;
    dontConfigure = true;
    dontBuild = true;
    dontFixup = true;
    installPhase = ''
      runHook preInstall
      install -Dm755 "$src" "$out/bin/polytoken"
      runHook postInstall
    '';
    meta = {
      description = "Polytoken LLM harness CLI";
      homepage = "https://docs.polytoken.dev";
      mainProgram = "polytoken";
    };
  };
}
