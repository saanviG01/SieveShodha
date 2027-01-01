# Ollama on Windows

This machine uses Windows x64, an i7-10510U with four physical cores, 15.8 GiB usable RAM, 2.67 GiB initially free and Intel UHD graphics. No dedicated GPU was detected. The embedding worker and launcher initially occupied about 81 MiB. Initial disk space was 21.38 GiB. The runtime is Python 3.13.18 in backend/.runtime.

The [official Windows distribution](https://docs.ollama.com/windows) supports a standalone archive. This installation uses [v0.40.26](https://github.com/ollama/ollama/releases/tag/v0.40.26) extracted in .local/ollama after checking its GitHub SHA-256. The [Apache 2.0 Qwen2.5 1.5B model](https://ollama.com/library/qwen2.5:1.5b) uses Q4_K_M, 986061892 bytes, digest 65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b. Ollama reports 32768 tokens. The app limits context to 4096 and output to 512 to conserve CPU memory. Allow several GiB of headroom for workers, runtime and the operating system.

From Git Bash in the project root, start a standalone service only if needed. The development launcher can start the bundled executable. Use ollama instead of the relative path for a standard installation.

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 .local/ollama/ollama.exe serve
# In a second terminal, only when the model is missing
.local/ollama/ollama.exe pull qwen2.5:1.5b
./scripts/setup-llm.sh
./scripts/check-services.sh
```

The model checker verifies a real streaming response. Keep the model allowlist local and trusted. No web pull endpoint exists. The server uses HTTPX without redirects or proxy environment variables. Keep Ollama bound to loopback. If missing, start Ollama and confirm the configured tag with ollama list. If memory is tight close other large applications. A missing provider leaves document processing and MiniLM search available.
