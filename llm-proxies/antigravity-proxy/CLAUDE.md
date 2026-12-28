> **Vendored in `MAIN/llm-proxies/antigravity-proxy/` (upstream `dvcrn/antigravity-proxy`).**
> This is the upstream agent file, kept for the Go proxy's architecture. These things are
> **MAIN-specific and differ from upstream**, do not "fix" them back:
> it binds on port **9878** (started manually via `MAIN/llm-proxies/antigravity-proxy/scripts/start.sh`),
> not upstream's 9877, and it binds **loopback only** (`HOST`, see `infrastructure.md`).
> `mise` is **not installed** in MAIN and the proxy is **not autostarted**; use the direct Go
> commands (`go vet ./...`, `gofmt -l .` / `gofmt -w .`, `go test ./...`) instead of the
> `mise.toml` tasks below.

## Required Steps

After making code changes, always run:
- `mise run format` - Format Go code using goimports and gofumpt
- `mise run test` - Run all tests to ensure nothing is broken

## Common Development Commands

### Building and Running
- `mise run build` - Build the proxy binary for local use
- `mise run run` - Run the proxy locally on port 9877
- `mise run build-worker` - Build for Cloudflare Workers deployment
- `mise run wrangler-dev` - Run local development server with Wrangler

### Development
- `mise run test` - Run all tests
- `go test ./internal/server -v` - Run specific package tests with verbose output

## High-Level Architecture

This is a Go proxy server that transforms standard Gemini API requests into Google's internal CloudCode format used by Gemini Code Assist API.

### Core Components

#### Server (`internal/server/`)
- `server.go` - Main HTTP server with routing and request handling
- `admin_middleware.go` - Admin API middleware (protected by `ADMIN_API_KEY`)
- `chat_completions_handler.go` - OpenAI-compatible chat completions endpoint
- `stream_generate_content_handler.go` - Gemini streaming/non-streaming content endpoints
- `models_handler.go` - OpenAI-style models listing/details endpoint
- `mcp_handler.go` - MCP server exposed at `/mcp` (stateless streamable HTTP)
- `gemini_helpers.go` - Shared helpers (model normalization, path parsing, SSE unwrap)
- `http_client*.go` - HTTP client abstractions (separate Workers vs default implementations)

#### Credentials (`internal/credentials/`)
- **provider.go** - Interface for credential management
- **file_provider.go** - File-based credentials (local development)
- **cloudflare_kv_provider.go** - KV-based credentials (Workers deployment)
- Auto-handles OAuth token refresh when expired

#### Environment (`internal/env/`)
- **env.go** - Environment variable access for standard Go
- **env_workers.go** - Environment variable access for Workers runtime

### Dual Deployment Architecture

The codebase supports two deployment modes:

1. **Local/Traditional** (`cmd/antigravity-oauth-proxy/`) - Uses FileProvider for credentials
2. **Cloudflare Workers** (`cmd/antigravity-oauth-proxy-worker/`) - Uses CloudflareKVProvider for credentials

### Key Transformations

1. **URL Rewriting**: `/v1beta/models/MODEL:ACTION` → `/v1internal:ACTION`
2. **Model Normalization**: Any model containing "pro"→"gemini-2.5-pro", "flash"→"gemini-2.5-flash"
3. **Request Wrapping**: Standard Gemini requests wrapped in CloudCode format with project ID
4. **Response Unwrapping**: CloudCode responses unwrapped from "response" field
5. **SSE Streaming**: Real-time transformation of Server-Sent Events for streaming responses

### Authentication Flow

- Uses OAuth credentials (access_token, refresh_token) to authenticate with CloudCode API
- Automatically refreshes expired tokens using refresh_token
- For Workers: Admin API allows secure credential upload/management
- Supports both environment-provided project ID or auto-discovery via CloudCode API

### Workers-Specific Considerations

- Cannot access filesystem - uses CloudflareKVProvider instead of FileProvider
- HTTP client uses Workers-compatible fetch API (`github.com/syumai/workers`)
- Graceful fallback for missing http.Flusher support in streaming responses
- Admin API required for credential management (no file access)

## Important Patterns

- All logging uses zerolog (`internal/logger`) with structured logging
- Environment variables handled through `internal/env` abstraction
- Credential providers implement common interface for different storage backends
- Server supports both regular JSON and SSE streaming responses
- Middleware applied to admin-protected routes (credentials, streaming, chat)

## Performance Considerations

### Request Compression
- **IMPORTANT**: Request body compression is intentionally disabled. Testing revealed that CloudCode API has severe performance issues with gzip-compressed requests (50+ seconds vs 2.6 seconds without compression).
- The proxy sends all requests uncompressed to ensure optimal streaming performance.
- This was discovered through debugging where direct `curl` requests to CloudCode API (without compression) were significantly faster than proxy requests with compression.

## Quota Architecture & Claude/Opus Token Economics

### Quota API Endpoints
- **`v1internal:retrieveUserQuotaSummary`**: Canonical endpoint returning the full 2x2 quota matrix:
  - `Gemini Models`: `gemini-5h` (rolling 5h sprint) + `gemini-weekly` (weekly limit)
  - `Claude and GPT models`: `3p-5h` (rolling 5h sprint) + `3p-weekly` (weekly limit)
  - Unlike `v1internal:fetchAvailableModels` (which only returns a single bottleneck quota per model), `retrieveUserQuotaSummary` gives explicit `remainingFraction` and `resetTime` for all windows.

### Claude/Opus Token Multiplier in Tool Loops
- In agentic workflows (like OpenCode), multi-step tool calls re-send the full conversation context on every single turn.
- A 10-step tool call in a 52k-token session generates **520,000+ input tokens** in under 60 seconds, which rapidly drains the weekly 3p quota.
- **Thinking Budget**: CloudCode defaults or proxy defaults of `thinkingBudget: 8192` for `claude-opus-4-6-thinking` generate up to 8k output tokens per turn. CloudCode actually supports `thinkingBudget: 0` (no thinking) and `1024` (low/minimal), reducing output token burn by up to 87%.
