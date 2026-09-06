# Skill: LuxOS system information (luxos-mcp)

Paste this block into an agent's system prompt, or reference it from a skill/agent definition. It tells the model when and how to use the three `luxos-mcp` tools.

---

## When to use these tools

Use them whenever you need facts about **the machine you are running on** in a LuxOS environment — before diagnosing hardware issues, choosing driver actions, or answering "what am I running on?". All three tools are **read-only and side-effect free**: they never load drivers, write files, or change system state. Prefer them over shelling out to `dmidecode` or reading `/sys/firmware/dmi/tables` directly — they return clean JSON and handle the LuxOS product matrix for you.

## Tools

### `get_model`
- **Purpose:** Identify this machine's LuxOS model.
- **Returns:** `{ "model": "<id>", "name": "<product name> | null, "supported": true|false }`. The model id is a short code (e.g. `addw1`) or `nonluxos` if the machine isn't a known LuxOS product.
- **Use when:** You need to branch logic on which LuxOS hardware you're on, or confirm whether this box is a supported product at all.

### `get_product_info`
- **Purpose:** Raw DMI/product identification details (system UUID, board and product names/versions, serials, etc.). Empty fields are omitted from the payload.
- **Returns:** A flat object of DMI key → value strings.
- **Use when:** You need to correlate this machine with a ticket, inventory record, or support case — i.e. you need identifiers beyond the model id.

### `get_driver_status`
- **Purpose:** Which LuxOS driver actions apply to this machine's model, per the product matrix. Read-only: it lists applicable actions without running them.
- **Returns:** `{ "model": "<id>", "supported": true|false, "name": "<product name>" | omitted, "actions": ["<action_name>", ...] }`. `actions` is empty when the model isn't in the product matrix.
- **Use when:** Deciding which driver operations are relevant before recommending or running them — e.g. "should I apply the GPU firmware update on this box?"

## Decision guide

| Question | Tool |
|---|---|
| "What LuxOS machine is this? Is it supported?" | `get_model` |
| "Give me the serial/UUID/board details for support." | `get_product_info` |
| "Which driver actions apply here?" | `get_driver_status` |

## Notes & caveats

- **No arguments.** All three tools take no input; their schemas are empty objects. Don't pass parameters.
- **Read-only, but not free of cost.** They read DMI tables and the product matrix on every call — fine to call a few times per session, don't poll in a loop.
- **`supported: false`** means the model id isn't in `luxosdriver.products.PRODUCTS`. That's an answer, not an error — report it as "not a known LuxOS product" rather than retrying.
- **Errors come back in-band.** A tool failure is returned as MCP content with `isError: true` and the exception text; surface that to the user instead of guessing.
