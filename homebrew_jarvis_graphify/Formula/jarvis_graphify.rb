require "fileutils"

class JarvisGraphify < Formula
  desc "Enriched code knowledge graph generator — working summaries per node + library vulnerability analysis"
  homepage "https://github.com/drona-jarvis-org/jarvis_graphify"
  version "1.0.0"
  license "MIT"

  if Hardware::CPU.arm?
    url "https://github.com/drona-jarvis-org/jarvis_graphify/releases/download/v1.0.0/jarvis-graphify-macos-arm64.tar.gz"
    sha256 "0000000000000000000000000000000000000000000000000000000000000000"
  else
    url "https://github.com/drona-jarvis-org/jarvis_graphify/releases/download/v1.0.0/jarvis-graphify-macos-x86_64.tar.gz"
    sha256 "0000000000000000000000000000000000000000000000000000000000000000"
  end

  depends_on :macos
  depends_on "python@3.11" => :recommended

  def install
    # Install the Python package via pip
    venv = libexec/"venv"
    system "python3", "-m", "venv", venv
    system "#{venv}/bin/pip", "install", "--upgrade", "pip"
    system "#{venv}/bin/pip", "install", "jarvis-graphify==#{version}"

    # Create a wrapper script
    (bin/"jarvis-graphify").write <<~SHELL
      #!/bin/bash
      exec "#{venv}/bin/jarvis-graphify" "$@"
    SHELL
    chmod 0755, bin/"jarvis-graphify"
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

      Quick start:
        cd your-project
        jarvis-graphify .

      Configure your LLM backend by copying the example config:
        cp $(brew --prefix)/share/jarvis_graphify/cursor_gate_config.example.json .claude/cursor_gate_config.json

      For Ollama (local):
        brew install ollama && ollama pull qwen3:4b

      For LiteLLM (cloud):
        Set base_url, model, and api_key in cursor_gate_config.json

      Output will be written to ./jarvis-graphify-out/:
        graph.html             — interactive graph (open in browser)
        graph.json             — raw graph data
        graph_understanding.md — full text report

      Full documentation:
        https://github.com/drona-jarvis-org/jarvis_graphify#readme

      License: MIT
    EOS
  end

  test do
    assert_match "jarvis-graphify", shell_output("#{bin}/jarvis-graphify --version", 0)
  end
end
