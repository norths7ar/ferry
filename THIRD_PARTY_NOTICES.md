# Third-party notices

## OpenCodex

Ferry's `backend/auth/`, `backend/providers/`, and `backend/protocols/` adapt provider endpoint definitions, discovery, ChatGPT OAuth/token handling and required subscription compatibility, and protocol/SSE behavior from OpenCodex (`backend/providers/`, `backend/auth/`, and `backend/protocols/`). The historical Google adapter at commit `ca381c45228775bd0950318117c9b3e5d16335e2`, `src/adapters/google.ts`, was also consulted for Google AI Studio wire behavior. Ferry uses its own IR, storage, bounded continuation state and lifecycle integration; OpenCodex's address-pinning, IP/DNS restrictions, generation-policy overrides and other product scope are not included.

The following license applies to the adapted portions:

Ferry's `backend/harness/` also adapts Codex configuration/catalog conventions and DSH YAML boundary-comment preservation from OpenCodex's `backend/integrations/`. Ferry uses the provider identifier `ferry`, DPAPI-backed recovery records, per-field/fragment ownership, and independent preview/apply/restore APIs. OpenCodex's native-account reuse, compaction providers, workflow orchestration, effort overrides and fallback policy are not included.

MIT License

Copyright (c) 2026 opencodex contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Inkwell

Ferry's protocol IR, request encoding and SSE parsing also draw on the organization and protocol examples in Inkwell's `backend/llm/`. Ferry implements gateway-side request decoding and downstream response encoding independently and does not retain Inkwell's effort-to-budget policy, output clamps or silent unsupported-field omission.

Copyright 2026 Inkwell Contributors

Licensed under the Apache License, Version 2.0. A copy of the license is included in [licenses/Inkwell-Apache-2.0.txt](licenses/Inkwell-Apache-2.0.txt). The adapted portions have been changed for Ferry's gateway behavior and supported protocol boundary.
