import { defineCloudflareConfig } from "@opennextjs/cloudflare";

// Default config: no ISR/data cache overrides. Every page here is rendered per request and
// reads its data from the API, so no R2 incremental-cache bucket is needed.
export default defineCloudflareConfig();
