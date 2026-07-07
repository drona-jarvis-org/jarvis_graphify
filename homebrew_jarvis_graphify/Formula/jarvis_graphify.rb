require "fileutils"

class JarvisGraphify < Formula
  desc "Enriched code knowledge graph generator — working summaries per node + library vulnerability analysis"
  homepage "https://github.com/drona-jarvis-org/jarvis_graphify"
  version "1.2.0"
  license "MIT"

  depends_on :macos

  if Hardware::CPU.arm?
    # Apple Silicon — self-contained binary from the public releases repo
    url "https://github.com/drona-jarvis-org/jarvis-graphify-releases/releases/download/v1.2.0/jarvis-graphify-macos-arm64"
    sha256 "2154dd34cf39318dff3cdb84a036924025b864f4f37d1c6ef6a7e12e714a2394"
  else
    # Intel Mac — no native binary; install the wheel into a private venv
    url "https://github.com/drona-jarvis-org/jarvis-graphify-releases/releases/download/v1.2.0/jarvis_graphify-1.2.0-py3-none-any.whl"
    sha256 "6507e9a30a8d46b1d201b17c2d07fd16e07daa3e0e54fc370a7d9d1e4b6aaf2d"
    depends_on "python@3.11"
  end

  def install
    if Hardware::CPU.arm?
      bin.install "jarvis-graphify-macos-arm64" => "jarvis-graphify"
    else
      venv = libexec/"venv"
      system "python3", "-m", "venv", venv
      system "#{venv}/bin/pip", "install", "--upgrade", "pip", "--quiet"
      system "#{venv}/bin/pip", "install", Dir["jarvis_graphify-*.whl"].first
      (bin/"jarvis-graphify").write <<~SHELL
        #!/bin/bash
        exec "#{venv}/bin/jarvis-graphify" "$@"
      SHELL
      chmod 0755, bin/"jarvis-graphify"
    end
  end

  def post_install
    local_bin_dir = File.expand_path("~/.local/bin")
    FileUtils.mkdir_p(local_bin_dir)
    local_bin = File.join(local_bin_dir, "jarvis-graphify")
    brew_bin  = "#{HOMEBREW_PREFIX}/bin/jarvis-graphify"
    FileUtils.rm_f(local_bin) if File.exist?(local_bin)
    FileUtils.ln_sf(brew_bin, local_bin)
  rescue StandardError
    # silently continue if symlink creation fails
  end

  def caveats
    <<~EOS
      jarvis-graphify has been installed.

      Configure (pick a mode, then a backend + url/key/model):
        jarvis-graphify configure

      Modes:
        custom_intelligence — your own model:
          jarvis_server (url + key — also becomes the scan push target)
          litellm       (any OpenAI-style hosted model — url + key + model)
          ollama        (local — url + key + model)
        claude / cursor / codex — the AI assistant performs the scan
          (⚠ sensitive project data goes to that provider)

      Non-interactive examples:
        jarvis-graphify configure --mode ollama --url http://127.0.0.1:11434 --model_name qwen3:4b
        jarvis-graphify configure --mode jarvis_server --url https://jarvis.example.com --key <KEY>

      Quick start:
        cd your-project
        jarvis-graphify .
        open jarvis-graphify-out/graph.html

      Push scan results to a Jarvis server:
        jarvis-graphify server-config --url https://jarvis.example.com --api-key <KEY>

      For Ollama (local models):
        brew install ollama && ollama pull qwen3:4b

      Output (./jarvis-graphify-out/):
        graph.html             — interactive graph (open in browser)
        graph.json             — raw graph data + scan metadata
        graph_understanding.md — full text report
        feedback.md            — per-scan feedback template
        project_meta.json      — project uuid + versioned scan history
        history/<project>_vN/  — snapshot of every scan version

      Full documentation:
        https://github.com/drona-jarvis-org/jarvis_graphify#readme

      License: MIT
    EOS
  end

  test do
    assert_match "jarvis-graphify", shell_output("#{bin}/jarvis-graphify --version", 0)
  end
end
